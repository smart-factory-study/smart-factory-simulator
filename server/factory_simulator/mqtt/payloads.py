"""상태·chunk → Payload dict (docs/spec/05-mqtt.md 3·6절, AGREEMENTS A-02·A-03).

순수 함수다(I/O·시계·전역 상태 없음).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NamedTuple

import numpy as np

SCHEMA_VERSION = 1
SENSOR_QOS, SENSOR_RETAIN = 0, False
PRODUCT_QOS, PRODUCT_RETAIN = 1, False
STATUS_QOS, STATUS_RETAIN = 1, True
CONTROL_QOS = 1

_CONTROL_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$", re.ASCII)


class Topics(NamedTuple):
    sensor: str
    product: str
    status: str
    control: str


def topics(prefix: str, sensor_id: str) -> Topics:
    """A-01의 네 MQTT Topic."""
    return Topics(
        sensor=f"{prefix}/sensor/{sensor_id}/vibration",
        product=f"{prefix}/product/created",
        status=f"{prefix}/line/status",
        control=f"{prefix}/control/conveyor",
    )


@dataclass(frozen=True)
class ControlCommand:
    command: str
    command_id: str
    timestamp: str
    reason: str | None


@dataclass(frozen=True)
class Rejection:
    error: str
    command: str | None = None
    command_id: str | None = None
    timestamp: str | None = None
    reason: str | None = None


def product(product_id: str, ts: str, image_path: str) -> dict[str, Any]:
    """Product Created Payload (AGREEMENTS A-06)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "product_id": product_id,
        "timestamp": ts,
        "image_path": image_path,
    }


def sensor(
    sensor_id: str,
    ts: str,
    seq: int,
    fs: int,
    rpm: float,
    temp: float,
    xyz: np.ndarray,
    decimals: int = 4,
) -> dict[str, Any]:
    """Sensor Vibration(A-03). `ts`는 첫 샘플의 ISO 시각, `xyz`는 `(n, 3)` 가속도(g, 반올림 전)."""
    values = np.round(np.asarray(xyz, dtype=np.float64), decimals)
    if values.ndim != 2 or values.shape[1] != 3:
        raise ValueError(f"xyz는 (n, 3)이어야 한다: {values.shape}")
    return {
        "schema_version": SCHEMA_VERSION,
        "sensor_id": sensor_id,
        "timestamp": ts,
        "seq": int(seq),
        "sample_rate_hz": int(fs),
        "rpm": float(rpm),
        "temperature": float(temp),
        "vibration_x": values[:, 0].tolist(),
        "vibration_y": values[:, 1].tolist(),
        "vibration_z": values[:, 2].tolist(),
    }


def status_snapshot(state: Any, sensor_id: str) -> dict[str, Any]:
    """LineState 형태 객체의 현재 값을 순수한 status 입력으로 복사한다."""
    recent = state.recent_products
    return {
        "conveyor": state.conveyor,
        "fault_level": state.fault_level,
        "motor_rpm": state.motor_rpm,
        "sensor_id": sensor_id,
        "production_active": state.production_active,
        "counters": dict(state.counters_view()),
        "last_product_id": recent[0]["product_id"] if recent else None,
        "last_command": dict(state.last_command) if state.last_command is not None else None,
    }


def status(state_snapshot: Mapping[str, Any], ts: str) -> dict[str, Any]:
    """A-12 Line Status. 입력 키: conveyor, fault_level, motor_rpm, sensor_id,
    production_active, counters(spawned/created/expired/in_flight),
    last_product_id, last_command.
    """
    counters = state_snapshot["counters"]
    return {
        "schema_version": SCHEMA_VERSION,
        "online": True,
        "timestamp": ts,
        "conveyor": state_snapshot["conveyor"],
        "fault_level": state_snapshot["fault_level"],
        "motor_rpm": float(state_snapshot["motor_rpm"]),
        "sensor_id": state_snapshot["sensor_id"],
        "production_active": state_snapshot["production_active"],
        "products": {
            "spawned": counters["spawned"],
            "created": counters["created"],
            "expired": counters["expired"],
            "in_flight": counters["in_flight"],
            "last_product_id": state_snapshot["last_product_id"],
        },
        "last_command": (
            dict(state_snapshot["last_command"]) if state_snapshot["last_command"] is not None else None
        ),
    }


def offline() -> dict[str, Any]:
    """A-12의 LWT와 정상 종료 상태."""
    return {"schema_version": SCHEMA_VERSION, "online": False}


def parse_control(raw: bytes, retain: bool) -> ControlCommand | Rejection:
    """A-11 명령을 순서대로 검증하고 통과한 값만 거부 결과에 남긴다."""
    if retain:
        return Rejection(error="retained_ignored")
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return Rejection(error="invalid_json")
    if not isinstance(body, dict):
        return Rejection(error="invalid_json")

    version = body.get("schema_version")
    if type(version) is not int or version != SCHEMA_VERSION:
        return Rejection(error="unsupported_schema_version")
    command = body.get("command")
    if not isinstance(command, str) or command not in ("START", "STOP"):
        return Rejection(error="invalid_command")
    command_id = body.get("command_id")
    if not isinstance(command_id, str) or not 1 <= len(command_id) <= 64:
        return Rejection(error="invalid_command_id", command=command)
    timestamp = body.get("timestamp")
    if not isinstance(timestamp, str) or not _CONTROL_TIMESTAMP.fullmatch(timestamp):
        return Rejection(error="invalid_timestamp", command=command, command_id=command_id)
    try:
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return Rejection(error="invalid_timestamp", command=command, command_id=command_id)
    reason = body.get("reason")
    if reason is not None and (not isinstance(reason, str) or len(reason) > 200):
        return Rejection(error="invalid_reason", command=command, command_id=command_id, timestamp=timestamp)
    return ControlCommand(command=command, command_id=command_id, timestamp=timestamp, reason=reason)
