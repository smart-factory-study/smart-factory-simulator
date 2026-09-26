"""공용 fixture (docs/spec/10-verification.md 2절)."""

from __future__ import annotations

from collections.abc import Iterator
import asyncio
from dataclasses import dataclass
from pathlib import Path
import socket
import subprocess
import threading
import time
from typing import Any

import anyio.lowlevel
import pytest
from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.config import Config, load_config
from factory_simulator.publisher import PublisherHooks

# 2026-09-25T00:00:00Z
FAKE_WALL_START_NS = 1_790_294_400 * 1_000_000_000
FAKE_MONO_START_S = 1000.0


class FakeClock:
    """수동으로 진행하는 시계. `sleep`은 기다리지 않고 즉시 시간을 진행한다.

    내부 값은 정수 ns라 `advance(0.05)`를 반복해도 오차가 쌓이지 않는다.
    """

    def __init__(self, wall_ns: int = FAKE_WALL_START_NS, mono_s: float = FAKE_MONO_START_S) -> None:
        self._wall_ns = wall_ns
        self._mono_ns = round(mono_s * 1_000_000_000)
        self.sleeps: list[float] = []

    def wall_ns(self) -> int:
        return self._wall_ns

    def mono(self) -> float:
        return self._mono_ns / 1_000_000_000

    def advance(self, seconds: float) -> None:
        """벽시계와 경과 시계를 함께 `seconds`만큼 진행한다."""
        step = round(seconds * 1_000_000_000)
        if step < 0:
            raise ValueError("시간은 뒤로 가지 않는다")
        self._wall_ns += step
        self._mono_ns += step

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if seconds > 0:
            self.advance(seconds)
        await anyio.lowlevel.checkpoint()


class FakePublisher:
    """발행 호출을 `(kind, payload)` 목록으로 저장한다. kind는 sensor, product, status."""

    def __init__(self, connected: bool = False) -> None:
        self.connected = connected
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.loop: asyncio.AbstractEventLoop | None = None
        self.hooks: PublisherHooks | None = None
        self.closed = False

    def start(self, loop: asyncio.AbstractEventLoop, hooks: PublisherHooks) -> None:
        self.loop, self.hooks = loop, hooks

    def close(self) -> None:
        self.closed = True

    def publish_sensor(self, payload: dict[str, Any]) -> None:
        self.calls.append(("sensor", payload))

    def publish_product(self, payload: dict[str, Any]) -> None:
        self.calls.append(("product", payload))

    def publish_status(self, payload: dict[str, Any]) -> None:
        self.calls.append(("status", payload))

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [payload for k, payload in self.calls if k == kind]


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def fake_publisher() -> FakePublisher:
    return FakePublisher()


@pytest.fixture
def tmp_image_root(tmp_path: Path) -> Path:
    """앱이 기동하며 만들 IMAGE_ROOT. fixture는 폴더를 만들지 않는다."""
    return tmp_path / "image-root"


@pytest.fixture
def app_config(tmp_image_root: Path) -> Config:
    """기본 설정에 IMAGE_ROOT만 바꾼 설정. 호스트의 환경 변수는 읽지 않는다."""
    return load_config({"IMAGE_ROOT": str(tmp_image_root)})


@pytest.fixture
def app_client(app_config: Config, fake_publisher: FakePublisher, fake_clock: FakeClock) -> Iterator[TestClient]:
    """가짜 publisher·시계로 만든 앱의 TestClient. lifespan이 실행된 상태로 넘긴다."""
    app = create_app(app_config, fake_publisher, fake_clock)
    with TestClient(app) as client:
        yield client


@dataclass(frozen=True)
class Broker:
    container_id: str
    host: str
    port: int
    url: str


def _broker(fixed_port: bool) -> Iterator[Broker]:
    # Docker restart는 임의 할당 호스트 포트를 바꾸므로 재시작 검사만 고정 포트를 쓴다.
    binding = "127.0.0.1::1883"
    if fixed_port:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            binding = f"127.0.0.1:{sock.getsockname()[1]}:1883"
    command = ["docker", "run", "-d", "--rm", "-p", binding,
               "eclipse-mosquitto:2.1.2-alpine", "mosquitto", "-c", "/mosquitto-no-auth.conf"]
    container_id = subprocess.check_output(command, text=True, timeout=30).strip()
    try:
        port_text = subprocess.check_output(["docker", "port", container_id, "1883/tcp"], text=True, timeout=10)
        port = int(port_text.strip().rsplit(":", 1)[1])
        broker = Broker(container_id, "127.0.0.1", port, f"mqtt://127.0.0.1:{port}")
        import paho.mqtt.client as mqtt
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            acknowledged = threading.Event()
            probe = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                client_id=f"probe-{time.monotonic_ns()}")

            def on_connect(client, userdata, flags, reason_code, properties):
                if not reason_code.is_failure:
                    acknowledged.set()

            probe.on_connect = on_connect
            try:
                if probe.connect(broker.host, broker.port, keepalive=5) == mqtt.MQTT_ERR_SUCCESS:
                    probe.loop_start()
                    if acknowledged.wait(min(0.5, max(0, deadline - time.monotonic()))):
                        break
            except OSError:
                pass
            finally:
                probe.disconnect()
                probe.loop_stop()
            time.sleep(0.1)
        else:
            raise TimeoutError("MQTT broker가 15초 안에 CONNECT를 받지 않았다")
        yield broker
    finally:
        subprocess.run(["docker", "rm", "-f", container_id], check=True, timeout=15,
                       stdout=subprocess.DEVNULL)


@pytest.fixture
def broker() -> Iterator[Broker]:
    yield from _broker(False)


@pytest.fixture
def restart_broker() -> Iterator[Broker]:
    yield from _broker(True)
