"""로컬 Conveyor Control 처리 (05-mqtt.md 4절, AGREEMENTS A-12)."""

from __future__ import annotations

import re
from typing import Any

import pytest

from factory_simulator.clock import iso_ms
from factory_simulator.config import load_config
from factory_simulator.control import handle_local_command, handle_mqtt_message
from factory_simulator.state import LineState


@pytest.fixture
def state(tmp_path) -> LineState:
    return LineState(load_config({"IMAGE_ROOT": str(tmp_path / "images")}))


def test_stop_repeat_and_start(state, fake_clock):
    received_at = iso_ms(fake_clock.wall_ns())
    stopped = handle_local_command(state, fake_clock, {"command": "STOP", "reason": "demo"})
    assert stopped.ok and stopped.error is None
    assert state.conveyor == "STOPPED"
    assert stopped.last_command == state.last_command
    assert stopped.last_command["result"] == "APPLIED"
    assert stopped.last_command["command"] == "STOP"
    assert stopped.last_command["source"] == "local"
    assert re.fullmatch(r"local-[0-9a-f]{12}", stopped.last_command["command_id"])
    assert stopped.last_command["received_at"] == received_at
    assert stopped.last_command["reason"] == "demo"
    assert stopped.last_command["error"] is None

    repeated = handle_local_command(state, fake_clock, {"command": "STOP"})
    assert repeated.ok and repeated.last_command["result"] == "NO_CHANGE"
    assert repeated.last_command["reason"] is None
    assert repeated.last_command["command_id"] != stopped.last_command["command_id"]
    assert state.conveyor == "STOPPED"

    started = handle_local_command(state, fake_clock, {"command": "START"})
    assert started.ok and started.last_command["result"] == "APPLIED"
    assert state.conveyor == "RUNNING"


@pytest.mark.parametrize("body", [{"command": "PAUSE"}, {}, {"command": "stop"}, ["STOP"]])
def test_invalid_command_is_rejected(state, fake_clock, body: Any):
    before = state.conveyor
    result = handle_local_command(state, fake_clock, body)
    assert not result.ok and result.error == "invalid_command"
    assert result.message
    assert state.conveyor == before
    assert result.last_command == state.last_command
    assert result.last_command["result"] == "REJECTED"
    assert result.last_command["command"] is None
    assert result.last_command["reason"] is None
    assert result.last_command["source"] == "local"
    assert result.last_command["received_at"] == iso_ms(fake_clock.wall_ns())
    assert re.fullmatch(r"local-[0-9a-f]{12}", result.last_command["command_id"])


def test_invalid_reason_keeps_valid_command(state, fake_clock):
    result = handle_local_command(state, fake_clock, {"command": "STOP", "reason": "x" * 201})
    assert not result.ok and result.error == "invalid_reason"
    assert state.conveyor == "RUNNING"
    assert result.last_command == state.last_command
    assert result.last_command["result"] == "REJECTED"
    assert result.last_command["command"] == "STOP"
    assert result.last_command["reason"] is None


def test_mqtt_command_and_rejections(state, fake_clock):
    raw = b'{"schema_version":1,"command":"STOP","command_id":"c1","timestamp":"2026-09-25T00:00:00Z"}'
    applied = handle_mqtt_message(state, fake_clock, raw, False)
    assert applied.ok and applied.last_command["result"] == "APPLIED"
    assert applied.last_command["source"] == "mqtt"
    assert applied.last_command["command_id"] == "c1"
    assert applied.last_command["received_at"] == iso_ms(fake_clock.wall_ns())
    repeated = handle_mqtt_message(state, fake_clock, raw, False)
    assert repeated.last_command["result"] == "NO_CHANGE"
    retained = handle_mqtt_message(state, fake_clock, raw, True)
    assert retained.error == "retained_ignored"
    assert retained.last_command["command"] is None and retained.last_command["command_id"] is None
    invalid = handle_mqtt_message(state, fake_clock, b"{", False)
    assert invalid.error == "invalid_json" and state.conveyor == "STOPPED"
