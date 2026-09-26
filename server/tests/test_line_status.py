"""루프의 Line Status 발행과 MQTT hook."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.mqtt import payloads


def _command(command: str, command_id: str) -> bytes:
    return json.dumps({"schema_version": 1, "command": command, "command_id": command_id,
                       "timestamp": "2026-09-25T00:00:00.000Z"}).encode()


def test_changes_coalesce(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        def change():
            state = client.app.state.line_state
            state.set_fault_level(4)
            state.apply_command("STOP", {"command_id": "one", "source": "local"})
        client.portal.call(change)
        client.portal.call(lambda: None)
        statuses = fake_publisher.of("status")
        assert len(statuses) == 1
        assert statuses[0] == payloads.status(payloads.status_snapshot(client.app.state.line_state,
                                                                        app_config.motor.sensor_id),
                                               statuses[0]["timestamp"])
        assert statuses[0]["online"] is True


def test_heartbeat_and_hooks(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        link = client.app.state.line_link
        assert link.publish_now in client.app.state.status_beats.callbacks
        client.portal.call(link.publish_now)
        assert len(fake_publisher.of("status")) == 1
        client.portal.call(fake_publisher.hooks.on_connected)
        assert client.portal.call(lambda: client.app.state.line_state.mqtt_connected)
        assert len(fake_publisher.of("status")) == 2
        client.portal.call(fake_publisher.hooks.on_disconnected)
        assert not client.portal.call(lambda: client.app.state.line_state.mqtt_connected)


def test_control_hooks(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        hook = fake_publisher.hooks.on_control
        client.portal.call(hook, _command("STOP", "first"), False)
        client.portal.call(lambda: None)
        state = client.app.state.line_state
        assert state.conveyor == "STOPPED"
        assert fake_publisher.of("status")[-1]["last_command"]["command_id"] == "first"
        assert state.last_command["source"] == "mqtt" and state.last_command["result"] == "APPLIED"
        client.portal.call(hook, _command("START", "ignored"), True)
        client.portal.call(lambda: None)
        assert state.conveyor == "STOPPED"
        assert state.last_command["error"] == "retained_ignored"
        assert state.last_command["command"] is None and state.last_command["command_id"] is None
        client.portal.call(hook, b"{", False)
        client.portal.call(lambda: None)
        assert state.last_command["error"] == "invalid_json"
        client.portal.call(hook, _command("STOP", "repeat"), False)
        client.portal.call(lambda: None)
        assert state.last_command["result"] == "NO_CHANGE"


def test_shutdown_closes_publisher(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        link = client.app.state.line_link
    assert fake_publisher.closed
    before = len(fake_publisher.of("status"))
    link.publish_now()
    assert len(fake_publisher.of("status")) == before
