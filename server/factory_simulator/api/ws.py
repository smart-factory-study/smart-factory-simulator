"""렌더러 WebSocket 세션과 메시지 (docs/spec/06-internal-api.md 1·2절)."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, WebSocket
from pydantic import BaseModel, Field, StrictInt, ValidationError
from starlette.websockets import WebSocketDisconnect

from factory_simulator.clock import Clock, iso_ms
from factory_simulator.config import Config
from factory_simulator.products.scheduler import Scheduler
from factory_simulator.state import InFlight, LineState

log = logging.getLogger(__name__)
router = APIRouter()


class VisibilityMessage(BaseModel):
    type: Literal["visibility"]
    state: Literal["visible", "hidden"]


class FaultLevelSetMessage(BaseModel):
    type: Literal["fault_level.set"]
    value: StrictInt = Field(ge=0, le=10)


class HelloMessage(BaseModel):
    type: Literal["hello"] = "hello"
    session_id: str
    mode: Literal["interactive"] = "interactive"
    server_time: str
    line: dict[str, float]
    chip: dict[str, Any]
    capture: dict[str, Any]
    render: dict[str, Any]


class StateMessage(BaseModel):
    type: Literal["state"] = "state"
    line_time: float
    conveyor: Literal["RUNNING", "STOPPED"]
    fault_level: int
    severity: float
    defect_probability: float
    motor_rpm: float
    production_active: bool
    renderer_visible: bool
    mqtt_connected: bool
    counters: dict[str, int]
    recent_products: list[dict[str, Any]]


class SpawnMessage(BaseModel):
    type: Literal["product.spawn"] = "product.spawn"
    product_id: str
    spawn_line_time: float
    render_seed: int
    defect: dict[str, Any] | None


class SupersededMessage(BaseModel):
    type: Literal["superseded"] = "superseded"


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    code: Literal["invalid_json", "unknown_type", "invalid_fault_level", "invalid_visibility"]
    message: str


def hello_message(config: Config, session_id: str, clock: Clock) -> dict[str, Any]:
    """연결 시 렌더러에 필요한 설정 절 전체를 보낸다."""
    return HelloMessage(
        session_id=session_id,
        server_time=iso_ms(clock.wall_ns()),
        line={"belt_speed_mps": config.line.belt_speed_mps, "spawn_period_s": config.line.spawn_period_s},
        chip=config.chip.model_dump(mode="json"),
        capture=config.capture.model_dump(mode="json"),
        render=config.render.model_dump(mode="json"),
    ).model_dump(mode="json")


def state_message(state: LineState) -> dict[str, Any]:
    """호출 순간의 라인 상태를 복사한다. HTTP 상태 응답도 이 값을 재사용한다."""
    return StateMessage(
        line_time=state.line_time,
        conveyor=state.conveyor,
        fault_level=state.fault_level,
        severity=state.severity,
        defect_probability=state.defect_probability,
        motor_rpm=state.motor_rpm,
        production_active=state.production_active,
        renderer_visible=state.renderer_visible,
        mqtt_connected=state.mqtt_connected,
        counters=state.counters_view(),
        recent_products=[dict(product) for product in state.recent_products],
    ).model_dump(mode="json")


def spawn_message(item: InFlight) -> dict[str, Any]:
    """투입 시 고정된 렌더링 값만 전달한다."""
    return SpawnMessage(
        product_id=item.product_id,
        spawn_line_time=item.spawn_line_time,
        render_seed=item.render_seed,
        defect=item.defect,
    ).model_dump(mode="json")


def error_message(code: str, message: str) -> dict[str, Any]:
    return ErrorMessage(code=code, message=message).model_dump(mode="json")


@dataclass
class _Connection:
    sid: str
    websocket: WebSocket
    queue: asyncio.Queue[dict[str, Any] | int]
    sender: asyncio.Task[None]


class RendererHub:
    """현재 렌더러의 대기열만 갱신한다. 네트워크 전송은 연결별 sender가 맡는다."""

    _IMMEDIATE = frozenset(
        {"conveyor", "fault_level", "production_active", "renderer_visible", "mqtt_connected", "last_command", "recent_products"}
    )

    def __init__(self, config: Config, state: LineState, scheduler: Scheduler, clock: Clock) -> None:
        self.config = config
        self.state = state
        self.scheduler = scheduler
        self.clock = clock
        self.current: _Connection | None = None
        state.add_listener(self._on_state_change)
        scheduler.add_spawn_listener(self._on_spawn)

    def _enqueue(self, message: dict[str, Any]) -> None:
        if self.current is not None:
            self.current.queue.put_nowait(message)

    def _on_state_change(self, changed: frozenset[str]) -> None:
        if changed & self._IMMEDIATE:
            self._enqueue(state_message(self.state))

    def _on_spawn(self, item: InFlight) -> None:
        self._enqueue(spawn_message(item))

    def heartbeat(self) -> None:
        """status 주기마다 현재 상태를 보낸다."""
        self._enqueue(state_message(self.state))

    async def _send(self, websocket: WebSocket, queue: asyncio.Queue[dict[str, Any] | int]) -> None:
        try:
            while True:
                item = await queue.get()
                if isinstance(item, int):
                    await websocket.close(code=item)
                    return
                await websocket.send_json(item)
        except (WebSocketDisconnect, RuntimeError):
            # 수신 쪽이 이미 연결을 닫은 경우다.
            pass
        except Exception:
            log.exception("렌더러 WebSocket 전송 실패")

    def connect(self, websocket: WebSocket) -> str:
        """새 세션을 먼저 현재 렌더러로 바꾸고 이전 연결의 종료를 예약한다."""
        sid = uuid.uuid4().hex[:12]
        queue: asyncio.Queue[dict[str, Any] | int] = asyncio.Queue()
        sender = asyncio.create_task(self._send(websocket, queue), name=f"renderer-{sid}")
        previous = self.current
        self.current = _Connection(sid, websocket, queue, sender)
        if previous is not None:
            log.info("렌더러 WebSocket 교체: %s → %s", previous.sid, sid)
            previous.queue.put_nowait(SupersededMessage().model_dump(mode="json"))
            previous.queue.put_nowait(4001)
        else:
            log.info("렌더러 WebSocket 연결: %s", sid)
        queue.put_nowait(hello_message(self.config, sid, self.clock))
        self.state.renderer_connect(sid)
        queue.put_nowait(state_message(self.state))
        return sid

    async def disconnect(self, sid: str, sender: asyncio.Task[None]) -> None:
        self.state.renderer_disconnect(sid)
        if self.current is not None and self.current.sid == sid:
            self.current = None
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
        log.info("렌더러 WebSocket 끊김: %s", sid)

    async def close_all(self, code: int = 1001) -> None:
        """종료 시 현재 연결을 지정 코드로 닫고 sender를 마친다."""
        connection = self.current
        if connection is None:
            return
        self.current = None
        connection.queue.put_nowait(code)
        await connection.sender
        self.state.renderer_disconnect(connection.sid)

    def receive(self, sid: str, raw: str | bytes | None) -> None:
        """수신 메시지를 검증하고 상태를 바꾼다. 오류도 대기열로 보내 연결을 유지한다."""
        if self.current is None or sid != self.current.sid:
            return
        try:
            if raw is None or isinstance(raw, bytes):
                raise ValueError("JSON 텍스트가 아닙니다")
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            self._enqueue(error_message("invalid_json", "올바른 JSON 텍스트여야 합니다"))
            return
        if not isinstance(data, dict) or not isinstance(data.get("type"), str):
            self._enqueue(error_message("unknown_type", "알 수 없는 메시지 유형입니다"))
            return
        kind = data["type"]
        if kind == "visibility":
            try:
                message = VisibilityMessage.model_validate(data)
            except ValidationError:
                self._enqueue(error_message("invalid_visibility", "visible 또는 hidden이어야 합니다"))
                return
            self.state.set_visibility(sid, message.state == "visible")
            if message.state == "visible" and sid == self.state.renderer_session:
                self.scheduler.tick(0.0)
        elif kind == "fault_level.set":
            try:
                message = FaultLevelSetMessage.model_validate(data)
            except ValidationError:
                self._enqueue(error_message("invalid_fault_level", "0~10 정수여야 합니다"))
                return
            self.state.set_fault_level(message.value)
        else:
            self._enqueue(error_message("unknown_type", "알 수 없는 메시지 유형입니다"))


@router.websocket("/ws")
async def renderer_websocket(websocket: WebSocket) -> None:
    """텍스트 JSON 프레임을 처리하고 연결 해제를 현재 세션에만 반영한다."""
    await websocket.accept()
    hub: RendererHub = websocket.app.state.ws_hub
    sid = hub.connect(websocket)
    sender = hub.current.sender
    try:
        while True:
            frame = await websocket.receive()
            if frame["type"] == "websocket.disconnect":
                break
            if frame["type"] == "websocket.receive":
                hub.receive(sid, frame.get("text") if frame.get("text") is not None else frame.get("bytes"))
    finally:
        await hub.disconnect(sid, sender)
