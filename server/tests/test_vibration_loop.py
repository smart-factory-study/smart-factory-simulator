"""진동 chunk 루프 (docs/spec/10-verification.md 3.2절, 03-vibration.md 5절, C-07, D-17, D-36)."""

from __future__ import annotations

import asyncio
import logging
import random
import re
from contextlib import suppress
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from factory_simulator.config import Config, load_config
from factory_simulator.vibration.loop import VibrationLoop
from factory_simulator.vibration.model import ModelParams, VibrationModel, severity

NS = 1_000_000_000
CHUNK_NS = 100_000_000
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")  # AGREEMENTS A-02
LOGGER = "factory_simulator.vibration.loop"


@pytest.fixture(scope="module")
def config() -> Config:
    return load_config({})


def iso_to_ns(ts: str) -> int:
    assert ISO_RE.match(ts), ts
    dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    return (int(dt.replace(microsecond=0).timestamp()) * NS) + dt.microsecond * 1000


class ScriptedClock:
    """FakeClock을 감싸 sleep 도중·뒤에 시험용 동작(지연, 상태 변경)을 끼운다."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.oversleep: Any = None  # () -> 초. 깨어날 때 더 늦는 시간
        self.during_sleep: dict[int, Any] = {}  # 양수 sleep 번호 → 구간 가운데에서 부를 함수
        self.positive_sleeps = 0

    def wall_ns(self) -> int:
        return self.inner.wall_ns()

    def mono(self) -> float:
        return self.inner.mono()

    async def sleep(self, seconds: float) -> None:
        if seconds > 0:
            index = self.positive_sleeps
            self.positive_sleeps += 1
            hook = self.during_sleep.get(index)
            if hook is not None:
                await self.inner.sleep(seconds / 2)
                hook()
                await self.inner.sleep(seconds - seconds / 2)
            else:
                await self.inner.sleep(seconds)
            if self.oversleep is not None:
                self.inner.advance(self.oversleep())
        else:
            await self.inner.sleep(seconds)


class RecordingPublisher:
    """sensor 발행을 (발행 순간의 벽시계 ns, payload)로 저장한다. `after_publish`로 시험 동작을 끼운다."""

    connected = True

    def __init__(self, clock: Any) -> None:
        self.clock = clock
        self.sensor: list[tuple[int, dict[str, Any]]] = []
        self.after_publish: Any = None

    def publish_sensor(self, payload: dict[str, Any]) -> None:
        self.sensor.append((self.clock.wall_ns(), payload))
        if self.after_publish is not None:
            self.after_publish(payload)

    def publish_product(self, payload: dict[str, Any]) -> None:
        raise AssertionError("진동 루프는 product를 발행하지 않는다")

    def publish_status(self, payload: dict[str, Any]) -> None:
        raise AssertionError("진동 루프는 status를 발행하지 않는다")


class SpyModel(VibrationModel):
    """generate 호출 인자를 기록한다."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.calls: list[tuple[int, int, float, float]] = []
        self.skips: list[int] = []

    def generate(self, n_start, n, rpm, s):  # type: ignore[override]
        self.calls.append((n_start, n, rpm, s))
        return super().generate(n_start, n, rpm, s)

    def skip_to(self, n):  # type: ignore[override]
        self.skips.append(n)
        super().skip_to(n)


def running_state(fault_level: int = 0) -> SimpleNamespace:
    return SimpleNamespace(motor_rpm=1800.0, severity=severity(fault_level))


async def _run_until(loop: VibrationLoop, publisher: RecordingPublisher, count: int) -> None:
    task = asyncio.create_task(loop.run())
    try:
        while len(publisher.sensor) < count:
            if task.done():
                task.result()  # 루프가 끝났으면 예외를 올린다
                raise AssertionError("루프가 끝났다")
            await asyncio.sleep(0)
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def run_until(loop: VibrationLoop, publisher: RecordingPublisher, count: int) -> list[tuple[int, dict[str, Any]]]:
    asyncio.run(_run_until(loop, publisher, count))
    return publisher.sensor[:count]


def test_publish_times_stay_on_sample_clock(config, fake_clock):
    # C-07: 반복마다 0~5 ms 무작위 지연, 300초 동안 3,000 chunk
    clock = ScriptedClock(fake_clock)
    rng = random.Random(7)
    clock.oversleep = lambda: rng.uniform(0.0, 0.005)
    publisher = RecordingPublisher(clock)
    start_wall = fake_clock.wall_ns()
    loop = VibrationLoop(config, running_state(3), publisher, clock)

    records = run_until(loop, publisher, 3000)

    assert [payload["seq"] for _, payload in records] == list(range(3000))
    t0 = start_wall // 1_000_000 * 1_000_000
    for published_ns, payload in records:
        ts = iso_to_ns(payload["timestamp"])
        assert ts == t0 + payload["seq"] * CHUNK_NS  # 100 ms 격자
        assert ts + CHUNK_NS <= published_ns < ts + 2 * CHUNK_NS, payload["seq"]
    # 300초 동안: 마지막 chunk(2999)는 300.0초에 끝나고 300.2초 전에 발행된다
    assert 300 * NS <= records[-1][0] - start_wall < 300 * NS + 2 * CHUNK_NS
    # 지연이 쌓이지 않도록 절대 목표 시각까지 잔다(sleep(chunk_s) 반복이 아님)
    assert min(s for s in fake_clock.sleeps if s > 0) < 0.1 - 0.001


def test_sensor_payload_fields(config, fake_clock):
    publisher = RecordingPublisher(fake_clock)
    loop = VibrationLoop(config, running_state(10), publisher, fake_clock)
    records = run_until(loop, publisher, 3)
    payload = records[0][1]
    assert list(payload) == [
        "schema_version",
        "sensor_id",
        "timestamp",
        "seq",
        "sample_rate_hz",
        "rpm",
        "temperature",
        "vibration_x",
        "vibration_y",
        "vibration_z",
    ]
    assert payload["schema_version"] == 1
    assert payload["sensor_id"] == "motor01"
    assert payload["sample_rate_hz"] == 10000
    assert payload["rpm"] == 1800.0 and isinstance(payload["rpm"], float)
    assert payload["temperature"] == pytest.approx(55.0, abs=0.3)  # 기동 상태 f=10의 목표 온도
    for axis in ("vibration_x", "vibration_y", "vibration_z"):
        values = payload[axis]
        assert len(values) == 1000
        assert all(isinstance(v, float) and round(v, 4) == v for v in values)
    # 같은 seed로 모델을 직접 돌린 값을 반올림한 것과 같다(interactive와 dataset-pdm이 같은 코드)
    model = VibrationModel(loop.params, config.seed)
    expected = model.generate(0, 1000, 1800.0, severity(10)).round(4)
    assert payload["vibration_y"] == expected[:, 1].tolist()


def test_gap_skips_with_warning(config, fake_clock, caplog):
    clock = ScriptedClock(fake_clock)
    publisher = RecordingPublisher(clock)
    jumped = []

    def jump(payload: dict[str, Any]) -> None:
        if payload["seq"] == 20 and not jumped:
            jumped.append(True)
            fake_clock.advance(5.0)  # 호스트 잠자기: 가짜 시계를 5초 건너뛴다

    publisher.after_publish = jump
    model = SpyModel(ModelParams.from_config(config), config.seed)
    loop = VibrationLoop(config, running_state(5), publisher, clock, model=model)
    start_wall = fake_clock.wall_ns()

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        records = run_until(loop, publisher, 40)

    seqs = [payload["seq"] for _, payload in records]
    assert seqs[:21] == list(range(21))
    assert seqs[21] == seqs[20] + 50  # seq가 50 증가
    assert seqs[21:] == list(range(70, 70 + len(seqs) - 21))
    warnings = [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert model.skips == [70 * 1000]
    # 건너뛴 뒤에도 timestamp는 격자 위, 발행은 구간이 끝난 뒤
    for published_ns, payload in records:
        ts = iso_to_ns(payload["timestamp"])
        assert ts == start_wall + payload["seq"] * CHUNK_NS
        assert ts + CHUNK_NS <= published_ns < ts + 2 * CHUNK_NS


def test_short_delay_catches_up_without_skip(config, fake_clock, caplog):
    # max_gap_s(1초) 이하로 밀리면 건너뛰지 않고 연달아 만든다(보충)
    publisher = RecordingPublisher(fake_clock)
    publisher.after_publish = lambda p: fake_clock.advance(0.9) if p["seq"] == 10 else None
    loop = VibrationLoop(config, running_state(5), publisher, fake_clock)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        records = run_until(loop, publisher, 40)
    assert [payload["seq"] for _, payload in records] == list(range(40))
    assert not [r for r in caplog.records if r.name == LOGGER and r.levelno >= logging.WARNING]


def test_state_snapshot_at_chunk_start(config, fake_clock):
    # D-36: chunk 구간 도중의 변경은 다음 chunk부터 반영된다
    state = running_state(0)
    clock = ScriptedClock(fake_clock)
    publisher = RecordingPublisher(clock)
    s10 = severity(10)

    def set_fault_10() -> None:
        state.severity = s10

    clock.during_sleep[5] = set_fault_10  # 6번째 sleep = chunk 5 구간의 가운데

    def stop_motor(payload: dict[str, Any]) -> None:
        if payload["seq"] == 10:
            state.motor_rpm = 0.0  # chunk 10 발행 = chunk 11이 시작한 뒤

    publisher.after_publish = stop_motor
    model = SpyModel(ModelParams.from_config(config), config.seed)
    loop = VibrationLoop(config, state, publisher, clock, model=model)

    records = run_until(loop, publisher, 15)

    calls = {n_start // 1000: (rpm, s) for n_start, n, rpm, s in model.calls if n == 1000}
    for k in range(6):
        assert calls[k] == (1800.0, 0.0), k
    for k in range(6, 12):
        assert calls[k] == (1800.0, s10), k
    for k in range(12, 15):
        assert calls[k] == (0.0, s10), k
    rpms = [payload["rpm"] for _, payload in records]
    assert rpms[:12] == [1800.0] * 12 and rpms[12:] == [0.0] * 3


def test_exception_in_iteration_does_not_kill_loop(config, fake_clock, caplog):
    publisher = RecordingPublisher(fake_clock)
    failed = []

    def fail_once(payload: dict[str, Any]) -> None:
        if payload["seq"] == 3 and not failed:
            failed.append(True)
            raise RuntimeError("발행 실패")

    publisher.after_publish = fail_once
    loop = VibrationLoop(config, running_state(0), publisher, fake_clock)
    with caplog.at_level(logging.ERROR, logger=LOGGER):
        records = run_until(loop, publisher, 8)
    assert [payload["seq"] for _, payload in records] == list(range(8))
    assert any(r.levelno == logging.ERROR for r in caplog.records if r.name == LOGGER)
