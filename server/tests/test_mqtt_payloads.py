"""AGREEMENTS A-01·A-03·A-06·A-11·A-12의 MQTT Payload 단위 검사."""

import json
import re
from types import SimpleNamespace

import numpy as np
import pytest

from factory_simulator.mqtt.payloads import (
    CONTROL_QOS,
    PRODUCT_QOS,
    PRODUCT_RETAIN,
    SENSOR_QOS,
    SENSOR_RETAIN,
    STATUS_QOS,
    STATUS_RETAIN,
    ControlCommand,
    Rejection,
    offline,
    parse_control,
    product,
    sensor,
    status,
    status_snapshot,
    topics,
)

TS = "2026-09-25T05:20:13.400Z"
TIMESTAMP_MS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def test_topics_and_delivery_constants():
    assert topics("factory", "motor01")._asdict() == {
        "sensor": "factory/sensor/motor01/vibration",
        "product": "factory/product/created",
        "status": "factory/line/status",
        "control": "factory/control/conveyor",
    }
    assert (SENSOR_QOS, SENSOR_RETAIN) == (0, False)
    assert (PRODUCT_QOS, PRODUCT_RETAIN) == (1, False)
    assert (STATUS_QOS, STATUS_RETAIN) == (1, True)
    assert CONTROL_QOS == 1


def test_sensor_matches_a03_example_and_size():
    xyz = np.tile([0.01234, -0.04567, -0.00314], (1000, 1))
    payload = sensor("motor01", TS, 1234, 10000, 1800, 37.42, xyz)
    assert list(payload) == [
        "schema_version", "sensor_id", "timestamp", "seq", "sample_rate_hz", "rpm", "temperature",
        "vibration_x", "vibration_y", "vibration_z",
    ]
    assert payload["schema_version"] == 1
    assert payload["sensor_id"] == "motor01"
    assert TIMESTAMP_MS.fullmatch(payload["timestamp"])
    assert type(payload["seq"]) is int and payload["seq"] == 1234
    assert type(payload["sample_rate_hz"]) is int and payload["sample_rate_hz"] == 10000
    assert type(payload["rpm"]) is float and payload["rpm"] == 1800.0
    assert type(payload["temperature"]) is float and payload["temperature"] == 37.42
    for axis, expected in (("x", 0.0123), ("y", -0.0457), ("z", -0.0031)):
        values = payload[f"vibration_{axis}"]
        assert len(values) == 1000
        assert all(type(value) is float and value == expected for value in values)
        assert all(round(value, 4) == value for value in values)
    assert len(json.dumps(payload, separators=(",", ":")).encode("utf-8")) < 40_000


def test_product_matches_a06_example():
    payload = product("P-00000113", "2026-09-25T05:20:13.425Z", "products/P-00000113.jpg")
    assert list(payload) == ["schema_version", "product_id", "timestamp", "image_path"]
    assert payload == {
        "schema_version": 1,
        "product_id": "P-00000113",
        "timestamp": "2026-09-25T05:20:13.425Z",
        "image_path": "products/P-00000113.jpg",
    }
    assert TIMESTAMP_MS.fullmatch(payload["timestamp"])


@pytest.mark.parametrize("with_command", [False, True])
def test_status_matches_a12_example(with_command):
    last_command = {
        "command": "STOP",
        "command_id": "9f1c2e7a-4b1d-4e0a-9a51-0f3b2c7d8e11",
        "source": "mqtt",
        "received_at": "2026-09-25T05:21:00.015Z",
        "result": "APPLIED",
        "reason": "INTERLOCK_CRITICAL",
        "error": None,
    }
    state = SimpleNamespace(
        conveyor="STOPPED", fault_level=8, motor_rpm=0, production_active=False,
        recent_products=[{"product_id": "P-00000113"}] if with_command else [],
        last_command=last_command if with_command else None,
        counters_view=lambda: {"spawned": 120, "created": 113, "expired": 0, "in_flight": 7},
    )
    snapshot = status_snapshot(state, "motor01")
    payload = status(snapshot, "2026-09-25T05:21:00.020Z")
    assert list(payload) == [
        "schema_version", "online", "timestamp", "conveyor", "fault_level", "motor_rpm",
        "sensor_id", "production_active", "products", "last_command",
    ]
    assert payload["schema_version"] == 1 and payload["online"] is True
    assert TIMESTAMP_MS.fullmatch(payload["timestamp"])
    assert payload["conveyor"] == "STOPPED" and type(payload["fault_level"]) is int
    assert type(payload["motor_rpm"]) is float and payload["motor_rpm"] == 0.0
    assert payload["sensor_id"] == "motor01" and payload["production_active"] is False
    assert list(payload["products"]) == ["spawned", "created", "expired", "in_flight", "last_product_id"]
    assert payload["products"] == {
        "spawned": 120, "created": 113, "expired": 0, "in_flight": 7,
        "last_product_id": "P-00000113" if with_command else None,
    }
    assert all(type(payload["products"][key]) is int for key in ("spawned", "created", "expired", "in_flight"))
    assert payload["last_command"] == (last_command if with_command else None)
    if with_command:
        assert list(payload["last_command"]) == list(last_command)
        assert payload["last_command"] is not last_command
        assert TIMESTAMP_MS.fullmatch(payload["last_command"]["received_at"])
    json.dumps(payload, separators=(",", ":"))


def test_offline_exact():
    assert offline() == {"schema_version": 1, "online": False}


BASE = {"schema_version": 1, "command": "STOP", "command_id": "id-1", "timestamp": TS, "reason": "INTERLOCK_CRITICAL"}


def encoded(**changes):
    return json.dumps({**BASE, **changes}).encode("utf-8")


@pytest.mark.parametrize(
    ("raw", "retain", "expected", "passed"),
    [
        (encoded(), False, ControlCommand, ("STOP", "id-1", "INTERLOCK_CRITICAL")),
        (json.dumps({k: v for k, v in {**BASE, "command": "START"}.items() if k != "reason"}).encode(),
         False, ControlCommand, ("START", "id-1", None)),
        (encoded(timestamp="2026-09-25T05:20:13Z"), False, ControlCommand, ("STOP", "id-1", "INTERLOCK_CRITICAL")),
        (encoded(timestamp="2026-09-25T05:20:13.123456Z"), False, ControlCommand, ("STOP", "id-1", "INTERLOCK_CRITICAL")),
        (encoded(extra="ignored"), False, ControlCommand, ("STOP", "id-1", "INTERLOCK_CRITICAL")),
        (encoded(), True, "retained_ignored", (None, None, None)),
        (b"not json", False, "invalid_json", (None, None, None)),
        (b"\xff\xfe", False, "invalid_json", (None, None, None)),
        (b"[1,2]", False, "invalid_json", (None, None, None)),
        (b'"str"', False, "invalid_json", (None, None, None)),
        (json.dumps({k: v for k, v in BASE.items() if k != "schema_version"}).encode(), False,
         "unsupported_schema_version", (None, None, None)),
        (encoded(schema_version=2), False, "unsupported_schema_version", (None, None, None)),
        (encoded(schema_version="1"), False, "unsupported_schema_version", (None, None, None)),
        (encoded(schema_version=True), False, "unsupported_schema_version", (None, None, None)),
        (encoded(command="stop"), False, "invalid_command", (None, None, None)),
        (json.dumps({k: v for k, v in BASE.items() if k != "command"}).encode(), False,
         "invalid_command", (None, None, None)),
        (encoded(command=1), False, "invalid_command", (None, None, None)),
        (encoded(command_id=""), False, "invalid_command_id", ("STOP", None, None)),
        (encoded(command_id="x" * 65), False, "invalid_command_id", ("STOP", None, None)),
        (encoded(command_id=123), False, "invalid_command_id", ("STOP", None, None)),
        (json.dumps({k: v for k, v in BASE.items() if k != "timestamp"}).encode(), False,
         "invalid_timestamp", ("STOP", "id-1", None)),
        (encoded(timestamp="2026-09-25T05:20:13"), False, "invalid_timestamp", ("STOP", "id-1", None)),
        (encoded(timestamp="2026-13-01T00:00:00.000Z"), False, "invalid_timestamp", ("STOP", "id-1", None)),
        (encoded(timestamp="2026-09-25T05:20:13.1234567Z"), False, "invalid_timestamp", ("STOP", "id-1", None)),
        (encoded(timestamp=123), False, "invalid_timestamp", ("STOP", "id-1", None)),
        (encoded(reason="x" * 201), False, "invalid_reason", ("STOP", "id-1", None)),
        (encoded(reason=5), False, "invalid_reason", ("STOP", "id-1", None)),
    ],
)
def test_parse_control_cases(raw, retain, expected, passed):
    result = parse_control(raw, retain)
    if expected is ControlCommand:
        assert isinstance(result, ControlCommand)
        assert (result.command, result.command_id, result.reason) == passed
        assert result.timestamp == json.loads(raw)["timestamp"]
    else:
        assert isinstance(result, Rejection)
        assert result.error == expected
        assert (result.command, result.command_id, result.reason) == passed
        if expected == "invalid_reason":
            assert result.timestamp == TS
        else:
            assert result.timestamp is None
