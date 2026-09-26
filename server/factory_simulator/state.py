"""라인 상태와 상태 전이 (docs/spec/02-server-core.md 3·4절).

`LineState`는 이벤트 루프 스레드에서만 바꾼다(잠금 없음). 상태를 바꾸는 메서드는 바뀐 필드 이름 집합을
돌려주고, 같은 집합을 등록된 listener에 넘긴다. 파생 필드(`severity`, `defect_probability`, `motor_rpm`,
`production_active`)는 바뀔 때마다 다시 계산하고, 값이 바뀌었으면 집합에 들어간다.

여러 필드를 한 번에 바꾸는 호출자(스케줄러의 tick)는 `transaction()` 안에서 바꾼다. 가장 바깥
`transaction()`이 끝날 때 한 번만 알린다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal

from factory_simulator.products.draw import defect_probability
from factory_simulator.vibration.model import severity

log = logging.getLogger(__name__)

Conveyor = Literal["RUNNING", "STOPPED"]
Command = Literal["START", "STOP"]
Listener = Callable[[frozenset[str]], None]

RECENT_PRODUCTS_MAX = 6

_COMMAND_TARGET: dict[str, Conveyor] = {"START": "RUNNING", "STOP": "STOPPED"}


@dataclass
class InFlight:
    """투입했지만 아직 이미지가 저장되지 않은 제품. 투입 시점의 값을 그대로 가진다(D-15)."""

    product_id: str
    spawn_line_time: float
    spawned_at: str
    fault_level: int
    severity: float
    defect_probability: float
    defect: dict[str, Any] | None
    render_seed: int


@dataclass
class Counters:
    spawned: int = 0
    created: int = 0
    expired: int = 0

    def as_tuple(self) -> tuple[int, int, int]:
        return (self.spawned, self.created, self.expired)


# 변경 감지 대상. 값 자체를 비교할 수 없는 것은 비교용 값으로 바꾼다.
_TRACKED: tuple[str, ...] = (
    "conveyor",
    "fault_level",
    "severity",
    "defect_probability",
    "motor_rpm",
    "renderer_session",
    "renderer_visible",
    "production_active",
    "line_time",
    "next_spawn_at",
    "product_seq",
    "in_flight",
    "counters",
    "recent_products",
    "last_command",
    "mqtt_connected",
)


class LineState:
    """라인 상태의 원본. 필드는 02 3절 표와 같다."""

    def __init__(self, config: Any, product_seq: int = 0) -> None:
        self._severity_exponent: float = config.vibration.severity_exponent
        self._p_min: float = config.defects.p_min
        self._p_max: float = config.defects.p_max
        self._rpm_running: float = config.motor.rpm

        self.conveyor: Conveyor = config.line.initial_conveyor
        self.fault_level: int = config.line.initial_fault_level
        self.severity: float = 0.0
        self.defect_probability: float = 0.0
        self.motor_rpm: float = 0.0
        self.renderer_session: str | None = None
        self.renderer_visible: bool = False
        self.production_active: bool = False
        self.line_time: float = 0.0
        self.next_spawn_at: float = 0.0
        self.product_seq: int = product_seq
        self.in_flight: dict[str, InFlight] = {}
        self.counters = Counters()
        self.recent_products: list[dict[str, Any]] = []
        self.last_command: dict[str, Any] | None = None
        self.mqtt_connected: bool = False

        self._listeners: list[Listener] = []
        self._depth = 0
        self._before: dict[str, Any] | None = None
        self._derive()

    # ── 변경 알림 ─────────────────────────────────────────────

    def add_listener(self, listener: Listener) -> None:
        """listener는 동기 함수다. I/O는 자기 쪽 대기열로 미룬다(02 3절)."""
        self._listeners.append(listener)

    def remove_listener(self, listener: Listener) -> None:
        self._listeners.remove(listener)

    def _compare_values(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for name in _TRACKED:
            value = getattr(self, name)
            if name == "in_flight":
                value = tuple(value)
            elif name == "counters":
                value = value.as_tuple()
            elif name == "recent_products":
                value = tuple(p.get("product_id") for p in value)
            elif name == "last_command":
                value = None if value is None else tuple(sorted(value.items()))
            values[name] = value
        return values

    @contextmanager
    def transaction(self) -> Iterator[set[str]]:
        """안에서 필드를 바꾸고 나가면 파생 필드를 다시 계산한다. 바깥 호출이 끝날 때 한 번 알린다.

        yield하는 집합은 가장 바깥 호출이 끝난 뒤 바뀐 필드 이름으로 채워진다.
        """
        changed: set[str] = set()
        outer = self._depth == 0
        if outer:
            self._before = self._compare_values()
        self._depth += 1
        try:
            yield changed
        finally:
            self._depth -= 1
            if outer:
                self._derive()
                after = self._compare_values()
                before = self._before or {}
                self._before = None
                changed.update(name for name in _TRACKED if before.get(name) != after[name])
                if changed:
                    self._notify(frozenset(changed))

    def _notify(self, changed: frozenset[str]) -> None:
        for listener in list(self._listeners):
            try:
                listener(changed)
            except Exception:
                log.exception("상태 listener 실패")

    def _derive(self) -> None:
        self.severity = severity(self.fault_level, self._severity_exponent)
        self.defect_probability = defect_probability(self.severity, self._p_min, self._p_max)
        self.motor_rpm = self._rpm_running if self.conveyor == "RUNNING" else 0.0
        self.production_active = (
            self.conveyor == "RUNNING" and self.renderer_session is not None and self.renderer_visible
        )

    # ── 상태 전이 (02 4절) ─────────────────────────────────────

    def set_fault_level(self, value: int) -> frozenset[str]:
        """정수 0~10이 아니면 `ValueError`. 같은 값이면 빈 집합."""
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10:
            raise ValueError(f"fault_level은 0~10 정수여야 한다: {value!r}")
        with self.transaction() as changed:
            self.fault_level = value
        return frozenset(changed)

    def apply_command(self, command: Command, meta: dict[str, Any] | None = None) -> frozenset[str]:
        """`STOP` → STOPPED, `START` → RUNNING. 결과(`APPLIED`/`NO_CHANGE`)를 `last_command`에 남긴다.

        `meta`는 `command_id`, `source`, `received_at`, `reason`(05-mqtt.md 4절, A-12).
        """
        if command not in _COMMAND_TARGET:
            raise ValueError(f"알 수 없는 명령: {command!r}")
        meta = meta or {}
        target = _COMMAND_TARGET[command]
        with self.transaction() as changed:
            result = "NO_CHANGE" if self.conveyor == target else "APPLIED"
            self.conveyor = target
            self.last_command = {
                "command": command,
                "command_id": meta.get("command_id"),
                "source": meta.get("source"),
                "received_at": meta.get("received_at"),
                "result": result,
                "reason": meta.get("reason"),
                "error": None,
            }
        log.info("명령 %s %s: source=%s command_id=%s", command, result, meta.get("source"), meta.get("command_id"))
        return frozenset(changed)

    def record_command(self, last_command: dict[str, Any]) -> frozenset[str]:
        """적용하지 않은 명령(REJECTED)의 기록. 형식은 A-12 `last_command`."""
        with self.transaction() as changed:
            self.last_command = dict(last_command)
        return frozenset(changed)

    def _clear_in_flight(self, why: str) -> None:
        # 04 5절: 렌더러 교체·끊김으로 비울 때는 expired에 세지 않고 개수만 INFO로 남긴다.
        if self.in_flight:
            log.info("%s: in_flight %d개를 비운다", why, len(self.in_flight))
        self.in_flight.clear()

    def renderer_connect(self, session_id: str) -> frozenset[str]:
        """새 렌더러가 이전 렌더러를 대신한다. 이전 연결에 `superseded`를 보내는 일은 WebSocket 쪽이 한다."""
        with self.transaction() as changed:
            previous = self.renderer_session
            if previous is not None:
                log.info("렌더러 교체: %s → %s", previous, session_id)
            else:
                log.info("렌더러 연결: %s", session_id)
            self.renderer_session = session_id
            self.renderer_visible = False
            self._clear_in_flight("렌더러 연결")
            self.next_spawn_at = self.line_time
        return frozenset(changed)

    def renderer_disconnect(self, session_id: str) -> frozenset[str]:
        """현재 렌더러의 끊김만 반영한다. 이전 세션의 늦은 끊김은 무시한다(D-14)."""
        if session_id != self.renderer_session:
            return frozenset()
        with self.transaction() as changed:
            log.info("렌더러 끊김: %s", session_id)
            self.renderer_session = None
            self.renderer_visible = False
            self._clear_in_flight("렌더러 끊김")
        return frozenset(changed)

    def set_visibility(self, session_id: str, visible: bool) -> frozenset[str]:
        """현재 렌더러의 보고만 반영한다."""
        if session_id != self.renderer_session:
            return frozenset()
        with self.transaction() as changed:
            self.renderer_visible = bool(visible)
        return frozenset(changed)

    def set_mqtt_connected(self, connected: bool) -> frozenset[str]:
        with self.transaction() as changed:
            self.mqtt_connected = bool(connected)
        return frozenset(changed)

    # ── 스냅숏 ───────────────────────────────────────────────

    def counters_view(self) -> dict[str, int]:
        """`state`·Line Status의 `counters`/`products`에 쓰는 누계(`in_flight` 포함)."""
        return {
            "spawned": self.counters.spawned,
            "created": self.counters.created,
            "expired": self.counters.expired,
            "in_flight": len(self.in_flight),
        }
