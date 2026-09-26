"""HTTP API와 정적 파일 제공 검사 (docs/spec/10-verification.md 3.3절)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi import Body
from fastapi.testclient import TestClient

from factory_simulator.api.ws import state_message
from factory_simulator.app import create_app
from factory_simulator.config import load_config


def _client(tmp_path: Path, fake_publisher, fake_clock, *, web_dist: Path | None = None, models_dir: Path | None = None):
    config = load_config(
        {
            "IMAGE_ROOT": str(tmp_path / "images"),
            "WEB_DIST": str(web_dist or tmp_path / "web"),
            "MODELS_DIR": str(models_dir or tmp_path / "models"),
        }
    )
    return TestClient(create_app(config, fake_publisher, fake_clock, periodic=False))


def _error(response, status: int, code: str) -> None:
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


def test_healthz_and_state(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        assert client.get("/healthz").json() == {"status": "ok", "mode": "interactive", "mqtt_connected": False}
        expected = state_message(client.app.state.line_state)
        expected.pop("type")
        response = client.get("/api/state")
        assert response.status_code == 200
        assert response.json() == expected


@pytest.mark.parametrize("value", [11, -1, 5.0, "5", True])
def test_fault_level_invalid_values(tmp_path, fake_publisher, fake_clock, value):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        before = client.get("/api/state").json()
        _error(client.put("/api/fault-level", json={"value": value}), 422, "invalid_fault_level")
        assert client.get("/api/state").json() == before


def test_fault_level_valid_and_invalid_request(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        response = client.put("/api/fault-level", json={"value": 5})
        assert response.status_code == 200
        assert response.json()["fault_level"] == 5
        assert response.json()["severity"] > 0
        before = client.get("/api/state").json()
        for body in ({}, [], None):
            _error(client.put("/api/fault-level", json=body), 422, "invalid_request")
        _error(client.put("/api/fault-level", content=b"{bad", headers={"content-type": "application/json"}), 422, "invalid_request")
        assert client.get("/api/state").json() == before


def test_conveyor_commands_and_rejections(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        first = client.post("/api/conveyor", json={"command": "STOP", "reason": "demo"})
        assert first.status_code == 200
        command = first.json()["last_command"]
        assert command["source"] == "local"
        assert re.fullmatch(r"local-[0-9a-f]{12}", command["command_id"])
        assert command["result"] == "APPLIED"
        assert command["reason"] == "demo"
        assert first.json()["state"]["conveyor"] == "STOPPED"
        assert first.json()["state"]["motor_rpm"] == 0.0
        assert client.post("/api/conveyor", json={"command": "STOP"}).json()["last_command"]["result"] == "NO_CHANGE"
        for body in ({"command": "PAUSE"}, {}):
            _error(client.post("/api/conveyor", json=body), 422, "invalid_command")
            recorded = client.app.state.line_state.last_command
            assert recorded["result"] == "REJECTED"
            assert recorded["error"] == "invalid_command"
            assert client.get("/api/state").json()["conveyor"] == "STOPPED"
        _error(client.post("/api/conveyor", json={"command": "START", "reason": 4}), 422, "invalid_reason")
        _error(client.post("/api/conveyor", content=b"{bad", headers={"content-type": "application/json"}), 422, "invalid_request")
        assert client.post("/api/conveyor", json={"command": "START"}).json()["state"]["conveyor"] == "RUNNING"


def test_conveyor_non_object_records_rejection(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        _error(client.post("/api/conveyor", json=["STOP"]), 422, "invalid_command")
        assert client.app.state.line_state.last_command["result"] == "REJECTED"


def test_models(tmp_path, fake_publisher, fake_clock):
    models = tmp_path / "models"
    models.mkdir()
    (models / "conveyor.glb").write_bytes(b"fake-glb")
    with _client(tmp_path, fake_publisher, fake_clock, models_dir=models) as client:
        response = client.get("/models/conveyor.glb")
        assert response.status_code == 200
        assert response.headers["content-type"] == "model/gltf-binary"
        assert response.content == b"fake-glb"
        for path in ("/models/missing.glb", "/models/bad!.glb", "/models/%2e%2e/secret.glb", "/models/%2e%2e%2fsecret.glb"):
            _error(client.get(path), 404, "not_found")


def test_static_files_and_api_unknown(tmp_path, fake_publisher, fake_clock):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<html>home</html>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    with _client(tmp_path, fake_publisher, fake_clock, web_dist=web) as client:
        assert client.get("/").text == "<html>home</html>"
        assert client.get("/assets/app.js").text == "console.log('ok')"
        assert client.get("/some/spa/route").text == "<html>home</html>"
        _error(client.get("/api/unknown"), 404, "not_found")
        response = client.get("/%2e%2e/secret.txt")
        assert response.status_code == 404
        assert b"secret" not in response.content
        _error(client.post("/healthz"), 405, "method_not_allowed")


def test_web_dist_missing_503(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock, web_dist=tmp_path / "nonexistent") as client:
        expected = {"error": {"code": "web_build_missing", "message": "web build가 없습니다: make web-build"}}
        response = client.get("/")
        assert response.status_code == 503
        assert response.json() == expected
        assert client.get("/some/spa/route").json() == expected


def test_fastapi_validation_error_format(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        async def probe(value: int = Body(embed=True)):
            return {"value": value}

        client.app.add_api_route("/validation-probe", probe, methods=["POST"])
        _error(client.post("/validation-probe", json={"value": "bad"}), 422, "invalid_request")


def test_websocket_receives_http_conveyor_change(tmp_path, fake_publisher, fake_clock):
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "hello"
            assert ws.receive_json()["type"] == "state"
            response = client.post("/api/conveyor", json={"command": "STOP"})
            assert response.status_code == 200
            assert ws.receive_json()["conveyor"] == "STOPPED"


def test_image_get(tmp_path, fake_publisher, fake_clock):
    """이미지 본문과 캐시 헤더, ID·누락 오류를 검사한다(06 3절)."""
    with _client(tmp_path, fake_publisher, fake_clock) as client:
        data = b"\xff\xd8\xffsome-image\xff\xd9"
        path = tmp_path / "images" / "products" / "P-00000001.jpg"
        path.write_bytes(data)
        response = client.get("/api/products/P-00000001/image")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert response.content == data
        _error(client.get("/api/products/P-1/image"), 400, "invalid_product_id")
        _error(client.get("/api/products/P-00000099/image"), 404, "not_found")
