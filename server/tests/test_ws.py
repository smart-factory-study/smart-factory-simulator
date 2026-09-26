"""WebSocket 렌더러 계약과 status 주기 작업 (06 2절, 02 7절)."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from factory_simulator.app import StatusTask, create_app


def _client(app_config, fake_publisher, fake_clock):
    return TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False))


def _until(ws, kind: str, limit: int = 5) -> list[dict]:
    """최대 limit개를 읽고 원하는 메시지에서 멈춘다."""
    messages = []
    for _ in range(limit):
        message = ws.receive_json()
        messages.append(message)
        if message["type"] == kind:
            return messages
    pytest.fail(f"{limit}개 안에 {kind} 메시지가 없다: {messages}")


def _opened(ws):
    hello = ws.receive_json()
    state = ws.receive_json()
    assert hello["type"] == "hello"
    assert state["type"] == "state"
    return hello, state


def test_hello_then_state(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            hello, state = _opened(ws)
            assert set(hello) == {
                "type", "session_id", "mode", "server_time", "line", "chip", "capture", "render"
            }
            assert re.fullmatch(r"[0-9a-f]{12}", hello["session_id"])
            assert hello["mode"] == "interactive"
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", hello["server_time"])
            assert hello["line"] == {
                "belt_speed_mps": app_config.line.belt_speed_mps,
                "spawn_period_s": app_config.line.spawn_period_s,
            }
            for section in ("chip", "capture", "render"):
                assert hello[section] == getattr(app_config, section).model_dump(mode="json")
            assert set(state) == {
                "type", "line_time", "conveyor", "fault_level", "severity", "defect_probability",
                "motor_rpm", "production_active", "renderer_visible", "mqtt_connected", "counters",
                "recent_products",
            }
            assert state["line_time"] == 0.0
            assert state["production_active"] is False
            assert state["counters"] == {"spawned": 0, "created": 0, "expired": 0, "in_flight": 0}


def test_first_spawn_after_visible(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            _opened(ws)
            ws.send_json({"type": "visibility", "state": "visible"})
            state = ws.receive_json()
            spawn = ws.receive_json()
            assert state["type"] == "state" and state["production_active"] is True
            assert spawn["type"] == "product.spawn"
            assert set(spawn) == {"type", "product_id", "spawn_line_time", "render_seed", "defect"}
            assert spawn["product_id"] == "P-00000001"
            assert spawn["spawn_line_time"] == 0.0
            assert isinstance(spawn["render_seed"], int)
            client.portal.call(fake_clock.advance, 2.0)
            client.portal.call(client.app.state.scheduler.tick, 2.0)
            second = ws.receive_json()
            assert second["type"] == "product.spawn"
            assert second["product_id"] == "P-00000002"
            assert second["spawn_line_time"] == 2.0


def test_second_connection_supersedes_first(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws1:
            _opened(ws1)
            with client.websocket_connect("/ws") as ws2:
                assert ws1.receive_json() == {"type": "superseded"}
                with pytest.raises(WebSocketDisconnect) as exc:
                    ws1.receive_json()
                assert exc.value.code == 4001
                hello2, _ = _opened(ws2)
                assert client.portal.call(lambda: client.app.state.line_state.renderer_session) == hello2["session_id"]
            assert client.portal.call(lambda: client.app.state.line_state.renderer_session) is None


def test_hidden_stops_spawning(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            _opened(ws)
            ws.send_json({"type": "visibility", "state": "visible"})
            assert ws.receive_json()["production_active"] is True
            assert ws.receive_json()["type"] == "product.spawn"
            ws.send_json({"type": "visibility", "state": "hidden"})
            hidden = ws.receive_json()
            assert hidden["type"] == "state" and hidden["production_active"] is False
            client.portal.call(client.app.state.scheduler.tick, 10.0)
            ws.send_text("{")
            assert _until(ws, "error") == [{"type": "error", "code": "invalid_json", "message": "올바른 JSON 텍스트여야 합니다"}]


def test_errors_keep_connection_usable(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            _opened(ws)
            cases = [
                ("text", "{", "invalid_json"),
                ("bytes", b"{}", "invalid_json"),
                ("json", [], "unknown_type"),
                ("json", {}, "unknown_type"),
                ("json", {"type": "other"}, "unknown_type"),
                ("json", {"type": "visibility", "state": "other"}, "invalid_visibility"),
            ]
            cases += [("json", {"type": "fault_level.set", "value": value}, "invalid_fault_level")
                      for value in (11, -1, 5.0, "5", True)]
            for encoding, value, code in cases:
                if encoding == "text":
                    ws.send_text(value)
                elif encoding == "bytes":
                    ws.send_bytes(value)
                else:
                    ws.send_json(value)
                answer = ws.receive_json()
                assert answer["type"] == "error"
                assert answer["code"] == code
                assert isinstance(answer["message"], str) and answer["message"]
            ws.send_json({"type": "fault_level.set", "value": 5})
            result = ws.receive_json()
            assert result["type"] == "state" and result["fault_level"] == 5


def test_disconnect_and_stale_disconnect(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        first_session = client.websocket_connect("/ws")
        ws1 = first_session.__enter__()
        first_closed = False
        try:
            _opened(ws1)
            with client.websocket_connect("/ws") as ws2:
                hello2, _ = _opened(ws2)
                assert ws1.receive_json() == {"type": "superseded"}
                first_session.__exit__(None, None, None)
                first_closed = True
                assert client.portal.call(lambda: client.app.state.line_state.renderer_session) == hello2["session_id"]
            assert client.portal.call(lambda: client.app.state.line_state.renderer_session) is None
        finally:
            if not first_closed:
                first_session.__exit__(None, None, None)


def test_heartbeat_sends_state(app_config, fake_publisher, fake_clock):
    with _client(app_config, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            _opened(ws)
            client.portal.call(client.app.state.ws_hub.heartbeat)
            assert ws.receive_json()["type"] == "state"


@pytest.mark.anyio
async def test_status_uses_absolute_targets_and_survives_callback_error(fake_clock, caplog):
    task = StatusTask(fake_clock, 1.0)
    beats = []

    def broken():
        raise RuntimeError("실패")

    def collect():
        beats.append(fake_clock.mono())
        if len(beats) == 3:
            raise StopAfterBeats()

    class StopAfterBeats(BaseException):
        pass

    task.add(broken)
    task.add(collect)
    with pytest.raises(StopAfterBeats):
        await task.run()
    assert beats == pytest.approx([1001.0, 1002.0, 1003.0])
    assert fake_clock.sleeps == pytest.approx([1.0, 1.0, 1.0])
    assert sum("status 주기 콜백 실패" in rec.message for rec in caplog.records) == 3


@pytest.mark.anyio
async def test_status_skips_missed_beats(fake_clock):
    """한 주기가 5초 밀리면 밀린 주기를 몰아서 실행하지 않고 다음 격자 시각으로 넘어간다."""
    task = StatusTask(fake_clock, 1.0)
    beats = []

    class StopAfterBeats(BaseException):
        pass

    def collect():
        beats.append(fake_clock.mono())
        if len(beats) == 1:
            fake_clock.advance(5.2)
        if len(beats) == 3:
            raise StopAfterBeats()

    task.add(collect)
    with pytest.raises(StopAfterBeats):
        await task.run()
    assert beats == pytest.approx([1001.0, 1007.0, 1008.0])
