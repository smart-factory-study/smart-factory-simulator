"""앱 조립, 기동, /healthz (docs/spec/02-server-core.md 9절, 06-internal-api.md 3절)."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.publisher import NullPublisher


def test_healthz_ok(app_client):
    response = app_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "interactive", "mqtt_connected": False}


def test_healthz_reports_publisher_connection(app_client, fake_publisher):
    fake_publisher.connected = True
    assert app_client.get("/healthz").json()["mqtt_connected"] is True


def test_startup_creates_image_root_folders(app_client, tmp_image_root):
    assert (tmp_image_root / "products").is_dir()
    assert (tmp_image_root / "ground_truth").is_dir()


def test_startup_keeps_existing_folders(app_config, fake_publisher, fake_clock, tmp_image_root):
    (tmp_image_root / "products").mkdir(parents=True)
    keep = tmp_image_root / "products" / "P-00000001.jpg"
    keep.write_bytes(b"jpeg")
    with TestClient(create_app(app_config, fake_publisher, fake_clock)):
        pass
    assert keep.read_bytes() == b"jpeg"
    assert (tmp_image_root / "ground_truth").is_dir()


def test_startup_log_line(app_config, fake_publisher, fake_clock, caplog):
    caplog.set_level(logging.INFO, logger="factory_simulator")
    with TestClient(create_app(app_config, fake_publisher, fake_clock)):
        pass
    lines = [r.getMessage() for r in caplog.records if r.name == "factory_simulator.app"]
    startup = [line for line in lines if "mode=interactive" in line]
    assert len(startup) == 1
    line = startup[0]
    for part in (
        f"port={app_config.http.port}",
        f"broker={app_config.mqtt.url}",
        f"image_root={app_config.paths.image_root}",
        f"seed={app_config.seed}",
        f"config_sha256={app_config.config_sha256}",
    ):
        assert part in line


def test_null_publisher_drops_messages():
    publisher = NullPublisher()
    assert publisher.connected is False
    publisher.publish_sensor({})
    publisher.publish_product({})
    publisher.publish_status({})


@pytest.mark.anyio
async def test_fake_clock_sleep_advances_immediately(fake_clock):
    start_mono, start_wall = fake_clock.mono(), fake_clock.wall_ns()
    for _ in range(20):
        await fake_clock.sleep(0.05)
    assert fake_clock.mono() - start_mono == pytest.approx(1.0, abs=0)
    assert fake_clock.wall_ns() - start_wall == 1_000_000_000
    await fake_clock.sleep(-1)
    assert fake_clock.wall_ns() - start_wall == 1_000_000_000
    assert fake_clock.sleeps[-1] == -1


def test_fake_publisher_records_calls(fake_publisher):
    fake_publisher.publish_sensor({"a": 1})
    fake_publisher.publish_status({"b": 2})
    fake_publisher.publish_product({"c": 3})
    assert fake_publisher.calls == [("sensor", {"a": 1}), ("status", {"b": 2}), ("product", {"c": 3})]
    assert fake_publisher.of("status") == [{"b": 2}]


def test_startup_scans_product_seq_and_removes_tmp(app_config, fake_publisher, fake_clock, tmp_image_root):
    # 04 6절, 02 9절 3·4번: 기동 뒤 다음 발급은 최댓값 + 1, 임시 파일은 지워진다
    products = tmp_image_root / "products"
    products.mkdir(parents=True)
    (products / "P-00000007.jpg").write_bytes(b"jpeg")
    (products / ".P-00000009.jpg.tmp").write_bytes(b"partial")
    (products / "readme.txt").write_text("x", encoding="utf-8")
    app = create_app(app_config, fake_publisher, fake_clock, periodic=False)
    with TestClient(app):
        state = app.state.line_state
        assert state.product_seq == 7
        assert not (products / ".P-00000009.jpg.tmp").exists()
        state.renderer_connect("r1")
        state.set_visibility("r1", True)
        spawned = app.state.scheduler.tick(0.0)
        assert [item.product_id for item in spawned] == ["P-00000008"]


def test_startup_creates_line_state_from_config(app_client):
    state = app_client.app.state.line_state
    assert state.conveyor == "RUNNING"
    assert state.fault_level == 0
    assert state.product_seq == 0
    assert app_client.app.state.scheduler.state is state
    assert app_client.app.state.vibration.state is state


def test_periodic_tasks_run_and_are_cancelled(app_config, fake_publisher, fake_clock):
    import time

    app = create_app(app_config, fake_publisher, fake_clock)
    with TestClient(app):
        tasks = app.state.tasks
        assert sorted(t.get_name() for t in tasks) == ["tick", "vibration"]
        deadline = time.monotonic() + 5
        while not fake_publisher.of("sensor") and time.monotonic() < deadline:
            time.sleep(0.01)
        # vibration 루프가 LineState를 읽는다: RUNNING이면 motor.rpm
        assert fake_publisher.of("sensor")
        assert fake_publisher.of("sensor")[0]["rpm"] == app_config.motor.rpm
    assert all(t.done() for t in tasks)
    assert all(t.cancelled() for t in tasks)
    count = len(fake_publisher.calls)
    time.sleep(0.05)
    assert len(fake_publisher.calls) == count


def test_periodic_false_starts_no_tasks(app_config, fake_publisher, fake_clock):
    app = create_app(app_config, fake_publisher, fake_clock, periodic=False)
    with TestClient(app):
        assert app.state.tasks == []
    assert fake_publisher.calls == []


def test_vibration_follows_line_state(app_config, fake_publisher, fake_clock):
    # STOP이면 motor_rpm 0으로 chunk가 만들어진다(상태 스냅숏은 LineState)
    import time

    app = create_app(app_config, fake_publisher, fake_clock)
    with TestClient(app) as client:
        state = client.app.state.line_state
        client.portal.call(lambda: state.apply_command("STOP"))
        mark = len(fake_publisher.of("sensor"))
        deadline = time.monotonic() + 5
        while len(fake_publisher.of("sensor")) < mark + 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        later = fake_publisher.of("sensor")[mark + 2 :]
        assert later and all(p["rpm"] == 0.0 for p in later)
