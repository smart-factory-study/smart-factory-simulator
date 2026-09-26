"""로컬 HTTP와 MQTT가 공유할 제어 명령의 적용·거부 처리 (05-mqtt.md 4절)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from factory_simulator.clock import Clock, iso_ms
from factory_simulator.mqtt import payloads
from factory_simulator.state import Command, LineState

log = logging.getLogger(__name__)

_ERROR_MESSAGES = {
    "invalid_command": "command는 START 또는 STOP이어야 합니다",
    "invalid_reason": "reason은 200자 이하 문자열이어야 합니다",
}


@dataclass(frozen=True)
class ControlResult:
    """제어 처리 결과와 A-12 형식의 마지막 명령 기록."""

    ok: bool
    error: str | None
    message: str
    last_command: dict[str, Any]


def new_local_command_id() -> str:
    """로컬 명령에 고유한 12자리 UUID 접두부를 붙인다."""
    return "local-" + uuid.uuid4().hex[:12]


def apply_validated(state: LineState, command: Command, meta: dict[str, Any]) -> ControlResult:
    """검증을 끝낸 명령을 적용한다. 호출자가 출처와 수신 시각을 제공한다."""
    state.apply_command(command, meta)
    last_command = dict(state.last_command or {})
    message = "명령을 적용했습니다" if last_command["result"] == "APPLIED" else "이미 요청한 상태입니다"
    return ControlResult(ok=True, error=None, message=message, last_command=last_command)


def reject(
    state: LineState,
    *,
    command: Command | None,
    command_id: str | None,
    source: str,
    received_at: str,
    reason: str | None,
    error: str,
    body: Any = None,
) -> ControlResult:
    """검증된 필드만 남기고 거부 결과를 기록한다."""
    last_command = {
        "command": command,
        "command_id": command_id,
        "source": source,
        "received_at": received_at,
        "result": "REJECTED",
        "reason": reason,
        "error": error,
    }
    state.record_command(last_command)
    log.warning("명령 거부: source=%s error=%s body=%s", source, error, repr(body)[:200])
    return ControlResult(
        ok=False,
        error=error,
        message=_ERROR_MESSAGES.get(error, "제어 명령을 처리할 수 없습니다"),
        last_command=dict(last_command),
    )


def handle_local_command(state: LineState, clock: Clock, body: Any) -> ControlResult:
    """로컬 요청의 command, reason을 순서대로 검증해 적용하거나 거부한다."""
    command_id = new_local_command_id()
    received_at = iso_ms(clock.wall_ns())
    command = body.get("command") if isinstance(body, dict) else None
    if not isinstance(command, str) or command not in ("START", "STOP"):
        return reject(
            state,
            command=None,
            command_id=command_id,
            source="local",
            received_at=received_at,
            reason=None,
            error="invalid_command",
            body=body,
        )

    reason = body.get("reason")
    if reason is not None and (not isinstance(reason, str) or len(reason) > 200):
        return reject(
            state,
            command=command,
            command_id=command_id,
            source="local",
            received_at=received_at,
            reason=None,
            error="invalid_reason",
            body=body,
        )

    return apply_validated(
        state,
        command,
        {"command_id": command_id, "source": "local", "received_at": received_at, "reason": reason},
    )


def handle_mqtt_message(state: LineState, clock: Clock, raw: bytes, retain: bool) -> ControlResult:
    """MQTT 제어 메시지를 검증하고 라인에 적용한다."""
    received_at = iso_ms(clock.wall_ns())
    parsed = payloads.parse_control(raw, retain)
    if isinstance(parsed, payloads.Rejection):
        return reject(
            state,
            command=parsed.command,
            command_id=parsed.command_id,
            source="mqtt",
            received_at=received_at,
            reason=parsed.reason,
            error=parsed.error,
            body=raw[:200],
        )
    return apply_validated(state, parsed.command, {
        "command_id": parsed.command_id,
        "source": "mqtt",
        "received_at": received_at,
        "reason": parsed.reason,
    })
