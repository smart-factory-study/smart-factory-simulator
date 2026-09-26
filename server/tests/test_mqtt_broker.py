"""실제 Mosquitto의 MQTT 전달·retain·재연결 검사."""

from __future__ import annotations

import json
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest
from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.clock import SystemClock, iso_ms
from factory_simulator.config import load_config
from factory_simulator.mqtt.client import MqttClient
from factory_simulator.mqtt.payloads import topics
from factory_simulator.state import InFlight

pytestmark = pytest.mark.docker


class Subscriber:
    """메시지를 수신 시각과 함께 잠금 아래 모은다."""

    def __init__(self, broker, topic: str = "factory/#", qos: int = 1) -> None:
        self.messages: list[tuple[float, str, bytes, int, bool]] = []
        self.cv = threading.Condition()
        self.topic = topic
        self.qos = qos
        self.ready = threading.Event()
        self.client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"test-sub-{uuid.uuid4().hex}")

        def on_connect(client, userdata, flags, reason_code, properties):
            if not reason_code.is_failure:
                client.subscribe(topic, qos=qos)

        def on_message(client, userdata, msg):
            with self.cv:
                self.messages.append((time.monotonic(), msg.topic, bytes(msg.payload), msg.qos, bool(msg.retain)))
                self.cv.notify_all()

        def on_subscribe(client, userdata, mid, reason_codes, properties):
            self.ready.set()

        self.client.on_connect = on_connect
        self.client.on_message = on_message
        self.client.on_subscribe = on_subscribe
        self.client.connect(broker.host, broker.port, keepalive=5)
        self.client.loop_start()
        if not self.ready.wait(5):
            self.close()
            raise AssertionError("MQTT 구독 확인 시간 초과")

    def wait(self, predicate, timeout: float = 5):
        deadline = time.monotonic() + timeout
        with self.cv:
            while True:
                for message in self.messages:
                    if predicate(message):
                        return message
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise AssertionError(f"MQTT 메시지 대기 시간 초과: {self.topic}")
                self.cv.wait(remaining)

    def snapshot(self):
        with self.cv:
            return list(self.messages)

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()


@contextmanager
def subscribed(broker, topic="factory/#", qos=1):
    sub = Subscriber(broker, topic, qos)
    try:
        yield sub
    finally:
        sub.close()


def _app(tmp_path: Path, broker):
    config = load_config({"IMAGE_ROOT": str(tmp_path / "images"), "MQTT_URL": broker.url})
    return create_app(config, MqttClient(config), SystemClock()), topics(config.mqtt.topic_prefix,
                                                                          config.motor.sensor_id)


def _status(message):
    return json.loads(message[2]) if message[1].endswith("/line/status") else {}


def _online(sub):
    return sub.wait(lambda m: _status(m).get("online") is True)


def _command(broker, topic, command, command_id=None, retain=False):
    command_id = command_id or str(uuid.uuid4())
    body = {"schema_version": 1, "command": command, "command_id": command_id,
            "timestamp": "2026-09-25T00:00:00.000Z"}
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"test-pub-{uuid.uuid4().hex}")
    try:
        client.connect(broker.host, broker.port, keepalive=5)
        client.loop_start()
        info = client.publish(topic, json.dumps(body).encode(), qos=1, retain=retain)
        info.wait_for_publish(timeout=2)
    finally:
        client.disconnect()
        client.loop_stop()
    return command_id


def _result(sub, command_id, result, timeout=5):
    return sub.wait(lambda m: (_status(m).get("last_command") or {}).get("command_id") == command_id
                    and _status(m)["last_command"]["result"] == result, timeout)


def test_sensor_rate_and_size(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with subscribed(broker) as sub, TestClient(app):
        _online(sub)
        start = time.monotonic()
        time.sleep(3)
        rows = [m for m in sub.snapshot() if m[1] == topic.sensor and start <= m[0] < start + 3]
        assert 27 <= len(rows) <= 33
        bodies = [json.loads(m[2]) for m in rows]
        assert all(len(m[2]) < 40_000 for m in rows)
        assert all(len(body[axis]) == 1000 for body in bodies
                   for axis in ("vibration_x", "vibration_y", "vibration_z"))
        assert all(b["seq"] == a["seq"] + 1 for a, b in zip(bodies, bodies[1:]))
        stamps = [datetime.fromisoformat(b["timestamp"].replace("Z", "+00:00")) for b in bodies]
        assert all((b - a).total_seconds() == 0.1 for a, b in zip(stamps, stamps[1:]))


def test_retained_status_online(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with TestClient(app):
        with subscribed(broker, topic.status) as first:
            _online(first)
        with subscribed(broker, topic.status) as fresh:
            assert _status(fresh.wait(lambda m: m[4] and _status(m).get("online") is True))["online"]


def test_status_published_every_second(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with TestClient(app), subscribed(broker, topic.status) as sub:
        _online(sub)
        start = time.monotonic()
        time.sleep(4)
        times = [m[0] for m in sub.snapshot() if m[1] == topic.status and not m[4]
                 and start <= m[0] < start + 4]
        assert len(times) >= 3
        assert all(0.7 <= b - a <= 1.3 for a, b in zip(times, times[1:]))


def test_stop_applied_within_half_second(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with subscribed(broker, topic.status) as sub, TestClient(app):
        _online(sub)
        start = time.monotonic()
        command_id = _command(broker, topic.control, "STOP")
        message = _result(sub, command_id, "APPLIED", timeout=0.5)
        status = _status(message)
        assert message[0] - start <= 0.5
        assert status["conveyor"] == "STOPPED" and status["motor_rpm"] == 0


def test_start_and_repeat(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with subscribed(broker, topic.status) as sub, TestClient(app):
        _online(sub)
        _result(sub, _command(broker, topic.control, "STOP"), "APPLIED")
        started = _result(sub, _command(broker, topic.control, "START"), "APPLIED")
        assert _status(started)["conveyor"] == "RUNNING"
        _result(sub, _command(broker, topic.control, "START"), "NO_CHANGE")


def test_retained_command_ignored(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    _command(broker, topic.control, "STOP", retain=True)
    with subscribed(broker, topic.status) as sub, TestClient(app):
        message = sub.wait(lambda m: (_status(m).get("last_command") or {}).get("error") == "retained_ignored")
        status = _status(message)
        assert status["conveyor"] == "RUNNING"
        assert status["last_command"]["result"] == "REJECTED"


def test_invalid_json_rejected(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with subscribed(broker, topic.status) as sub, TestClient(app):
        _online(sub)
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                             client_id=f"invalid-{uuid.uuid4().hex}")
        try:
            client.connect(broker.host, broker.port)
            client.loop_start()
            info = client.publish(topic.control, b"{not json", qos=1)
            info.wait_for_publish(timeout=2)
        finally:
            client.disconnect()
            client.loop_stop()
        status = _status(sub.wait(lambda m: (_status(m).get("last_command") or {}).get("error") == "invalid_json"))
        assert status["last_command"]["result"] == "REJECTED"


def test_reconnect_after_broker_restart(restart_broker, tmp_path):
    broker = restart_broker
    app, topic = _app(tmp_path, broker)
    with subscribed(broker, topic.status) as sub, TestClient(app) as client:
        _online(sub)
        subprocess.run(["docker", "restart", "-t", "1", broker.container_id], check=True, timeout=20,
                       stdout=subprocess.DEVNULL)
        # 재시작이 끝난 뒤의 시각. 재시작 전에 발행된 Line Status로 통과하지 않도록 이 뒤에 만든 것만 센다.
        since = time.monotonic()
        since_iso = iso_ms(time.time_ns())
        message = sub.wait(lambda m: m[0] >= since and _status(m).get("online") is True
                           and _status(m)["timestamp"] >= since_iso, timeout=15)
        assert message[0] - since <= 15
        assert client.portal.call(lambda: client.app.state.line_state.mqtt_connected)


def test_offline_on_shutdown(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    with subscribed(broker, topic.status) as sub, TestClient(app):
        _online(sub)
    with subscribed(broker, topic.status) as fresh:
        message = fresh.wait(lambda m: m[4] and m[1] == topic.status)
        assert json.loads(message[2]) == {"schema_version": 1, "online": False}


def test_product_created_qos1(broker, tmp_path):
    app, topic = _app(tmp_path, broker)
    product_id = "P-00000001"
    jpeg = b"\xff\xd8\xff" + b"\x00" * 64 + b"\xff\xd9"
    with subscribed(broker, topic.product, qos=1) as sub, TestClient(app) as client:
        _online_status = client.portal.call(lambda: client.app.state.line_state.mqtt_connected)
        deadline = time.monotonic() + 5
        while not _online_status and time.monotonic() < deadline:
            time.sleep(0.05)
            _online_status = client.portal.call(lambda: client.app.state.line_state.mqtt_connected)
        assert _online_status

        def insert():
            state = client.app.state.line_state
            item = InFlight(product_id, 1.25, "2026-09-25T00:00:00.100Z", 0, 0.0, 0.01, None, 123)
            with state.transaction():
                state.in_flight[product_id] = item

        client.portal.call(insert)
        response = client.post(f"/api/products/{product_id}/image", content=jpeg,
                               headers={"content-type": "image/jpeg"})
        assert response.status_code == 201
        message = sub.wait(lambda m: m[1] == topic.product and json.loads(m[2]).get("product_id") == product_id)
        assert message[3] == 1
