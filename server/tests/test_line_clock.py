"""라인 시계, 투입, 만료 (docs/spec/02-server-core.md 5절, 04-products.md 2·5절, 10-verification.md 3.1절).

가짜 시계로 tick 0.05초 주기 작업을 돌린다. "활성 N초"는 활성이 [시작, 시작 + N) 동안이라는 뜻이고,
끝 시각에 생산을 멈춘다(그 순간의 tick은 비활성으로 처리된다).
"""

from __future__ import annotations

import asyncio
import logging

import pytest

from factory_simulator.config import load_config
from factory_simulator.products.ids import is_product_id
from factory_simulator.products.scheduler import Scheduler
from factory_simulator.state import LineState

_NS = 1_000_000_000


class DrivenClock:
    """`sleep`이 즉시 시간을 진행하는 시계. 정해 둔 시각이 되면 그 순간에 `hook`을 부른다."""

    def __init__(self) -> None:
        self._mono_ns = 1000 * _NS
        self._wall_ns = 1_790_294_400 * _NS
        self.hooks: list[tuple[int, object]] = []  # (mono ns, 함수)

    def wall_ns(self) -> int:
        return self._wall_ns

    def mono(self) -> float:
        return self._mono_ns / _NS

    def mono_ns(self) -> int:
        return self._mono_ns

    def advance(self, seconds: float) -> None:
        step = round(seconds * _NS)
        self._mono_ns += step
        self._wall_ns += step

    def at(self, seconds_from_now: float, fn) -> None:
        self.hooks.append((self._mono_ns + round(seconds_from_now * _NS), fn))
        self.hooks.sort(key=lambda h: h[0])

    async def sleep(self, seconds: float) -> None:
        target = self._mono_ns + max(0, round(seconds * _NS))
        # 도중의 hook은 그 시각에 실행한다(tick보다 먼저)
        while self.hooks and self.hooks[0][0] <= target:
            when, fn = self.hooks.pop(0)
            self._wall_ns += max(0, when - self._mono_ns)
            self._mono_ns = max(self._mono_ns, when)
            fn()
        if target > self._mono_ns:  # hook이 시계를 건너뛰었으면 뒤로 가지 않는다
            self._wall_ns += target - self._mono_ns
            self._mono_ns = target
        await asyncio.sleep(0)


class Done(Exception):
    pass


def stop_run():
    raise Done


@pytest.fixture
def config():
    return load_config({})


def make(config, clock=None):
    clock = clock or DrivenClock()
    state = LineState(config)
    return state, Scheduler(config, state, clock), clock


def activate(state: LineState, sid: str = "r1") -> None:
    state.renderer_connect(sid)
    state.set_visibility(sid, True)


def run_until_done(scheduler: Scheduler) -> None:
    async def main() -> None:
        with pytest.raises(Done):
            await scheduler.run()

    asyncio.run(main())


def spawn_times(state: LineState, spawned) -> list[float]:
    return [item.spawn_line_time for item in spawned]


def test_active_300s_spawns_150(config):
    state, scheduler, clock = make(config)
    spawned = []
    scheduler.add_spawn_listener(spawned.append)
    activate(state)
    clock.at(300.0, lambda: state.set_visibility("r1", False))
    clock.at(300.2, stop_run)
    run_until_done(scheduler)
    assert len(spawned) == 150
    assert state.counters.spawned == 150
    assert spawn_times(state, spawned)[0] == 0.0
    assert spawn_times(state, spawned)[-1] == 298.0
    # 300.0의 tick은 이미 비활성이라 마지막 활성 tick(299.95)까지 흐른다
    assert state.line_time == 299.95
    assert [item.product_id for item in spawned] == ["P-%08d" % i for i in range(1, 151)]
    assert all(is_product_id(item.product_id) for item in spawned)


def test_spawn_interval_exact(config):
    state, scheduler, clock = make(config)
    spawned = []
    scheduler.add_spawn_listener(spawned.append)
    activate(state)
    clock.at(300.0, stop_run)
    run_until_done(scheduler)
    times = spawn_times(state, spawned)
    assert len(times) >= 150
    assert all(b - a == 2.0 for a, b in zip(times, times[1:], strict=False))
    assert times == [2.0 * i for i in range(len(times))]


def test_inactive_ticks_do_not_advance_line_time(config):
    state, scheduler, _ = make(config)
    # 렌더러 없음
    for _ in range(100):
        scheduler.tick(0.05)
    assert state.line_time == 0.0
    assert state.in_flight == {}
    # 렌더러 있지만 숨김
    state.renderer_connect("r1")
    for _ in range(100):
        scheduler.tick(0.05)
    assert state.line_time == 0.0
    assert state.counters.spawned == 0


def test_tick_zero_spawns_first_immediately(config):
    state, scheduler, _ = make(config)
    activate(state)
    spawned = scheduler.tick(0.0)
    assert [item.spawn_line_time for item in spawned] == [0.0]
    assert state.next_spawn_at == 2.0
    assert scheduler.tick(0.0) == []


def test_stop_and_hidden_pause_line_time(config):
    state, scheduler, clock = make(config)
    spawned = []
    scheduler.add_spawn_listener(spawned.append)
    activate(state)
    marks: dict[str, tuple[float, int]] = {}

    def mark(name):
        return lambda: marks.__setitem__(name, (state.line_time, state.counters.spawned))

    # 활성 10초 → STOP 30초 → START 10초 → 숨김 30초 → 보임 10초
    clock.at(10.0, lambda: (state.apply_command("STOP"), mark("stop")()))
    clock.at(39.99, mark("stop_end"))
    clock.at(40.0, lambda: state.apply_command("START"))
    clock.at(50.0, lambda: (state.set_visibility("r1", False), mark("hide")()))
    clock.at(79.99, mark("hide_end"))
    clock.at(80.0, lambda: state.set_visibility("r1", True))
    clock.at(90.0, lambda: (state.apply_command("STOP"), mark("end")()))
    clock.at(90.1, stop_run)
    run_until_done(scheduler)

    # 상태 변경은 그 시각의 tick보다 먼저 일어나므로 마지막 활성 tick은 변경 0.05초 전이다.
    # 재개하는 순간의 tick이 그 0.05초를 채운다.
    assert marks["stop"] == (9.95, 5)  # 0, 2, 4, 6, 8
    assert marks["stop_end"] == marks["stop"]  # STOP 동안 line_time·투입 정지
    assert marks["hide"] == (19.95, 10)  # 재개 후 이어짐: 10, 12, …, 18
    assert marks["hide_end"] == marks["hide"]  # 숨김 동안 정지
    assert marks["end"] == (29.95, 15)
    times = spawn_times(state, spawned)
    assert times == [2.0 * i for i in range(15)]


def test_late_tick_keeps_schedule(config):
    state, scheduler, _ = make(config)
    activate(state)
    first = scheduler.tick(0.0)
    assert [i.spawn_line_time for i in first] == [0.0]
    for _ in range(39):
        scheduler.tick(0.05)
    assert state.line_time == pytest.approx(1.95)
    # tick이 1초 늦었다: line_time 2.95에서 처리해도 예정 시각 2.0으로 기록된다
    late = scheduler.tick(1.0)
    assert state.line_time == pytest.approx(2.95)
    assert [i.spawn_line_time for i in late] == [2.0]
    assert state.next_spawn_at == 4.0
    # 5초가 한 번에 지나면 밀린 투입이 모두 예정 시각으로 나온다
    burst = scheduler.tick(5.0)
    assert [i.spawn_line_time for i in burst] == [4.0, 6.0]
    assert state.next_spawn_at == 8.0


def test_late_loop_iteration_keeps_schedule(config):
    # 주기 작업이 1초 막혀도(가짜 시계를 건너뜀) line_time은 경과만큼 흐르고 간격은 2.0
    state, scheduler, clock = make(config)
    spawned = []
    scheduler.add_spawn_listener(spawned.append)
    activate(state)
    clock.at(2.9, lambda: clock.advance(1.0))
    clock.at(20.0, stop_run)
    run_until_done(scheduler)
    times = spawn_times(state, spawned)
    assert times == [2.0 * i for i in range(len(times))]
    # line_time은 활성 경과(건너뛴 1초 포함)와 같다: mono 20.0 직전 tick까지
    assert state.line_time == pytest.approx(19.95)
    assert len(times) == 10  # 0 … 18


def test_expiry_uses_line_time(config, caplog):
    caplog.set_level(logging.WARNING, logger="factory_simulator")
    state, scheduler, clock = make(config)
    activate(state)
    clock.at(1.0, lambda: state.apply_command("STOP"))
    # STOP 중 벽시계 120초
    clock.at(121.0, lambda: state.apply_command("START"))
    clock.at(180.01, stop_run)  # 재개 뒤 180.0의 tick까지 → line_time 60.0
    run_until_done(scheduler)
    assert state.line_time == pytest.approx(60.0)
    assert "P-00000001" in state.in_flight
    assert state.counters.expired == 0

    # line_time이 60초를 넘으면(0.05초 뒤) 첫 제품이 만료된다
    scheduler.tick(0.05)
    assert "P-00000001" not in state.in_flight
    assert "P-00000002" in state.in_flight  # spawn_line_time 2.0
    assert state.counters.expired == 1
    assert state.counters.created == 0
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("P-00000001" in w for w in warnings)

    scheduler.tick(2.0)
    assert state.counters.expired == 2


def test_expiry_not_counted_on_renderer_replace(config):
    state, scheduler, _ = make(config)
    activate(state)
    for _ in range(100):
        scheduler.tick(0.05)
    assert len(state.in_flight) == 3
    activate(state, "r2")
    scheduler.tick(0.0)
    assert state.counters.expired == 0
    # 새 렌더러는 바로 첫 칩을 받는다(next_spawn_at = line_time)
    assert [i.spawn_line_time for i in state.in_flight.values()] == [5.0]


def test_spawn_records_state_at_spawn(config):
    state, scheduler, clock = make(config)
    state.set_fault_level(8)
    activate(state)
    item = scheduler.tick(0.0)[0]
    assert item.fault_level == 8
    assert item.severity == state.severity
    assert item.defect_probability == pytest.approx(0.3447, abs=5e-5)
    assert item.spawned_at == "2026-09-25T00:00:00.000Z"
    assert isinstance(item.render_seed, int)
    assert state.in_flight[item.product_id] is item
    # 투입 뒤 Fault Level이 바뀌어도 기록은 그대로(D-15)
    state.set_fault_level(0)
    assert item.fault_level == 8


def test_spawn_same_as_draw(config):
    from factory_simulator.products.draw import DrawParams, draw_product

    state, scheduler, _ = make(config)
    state.set_fault_level(10)
    activate(state)
    item = scheduler.tick(0.0)[0]
    drawn = draw_product(config.seed, 1, 0.6, DrawParams.from_config(config))
    assert (item.render_seed, item.defect) == (drawn.render_seed, drawn.defect)


def test_product_seq_continues_from_scan(config):
    state = LineState(config, product_seq=7)
    scheduler = Scheduler(config, state, DrivenClock())
    activate(state)
    assert scheduler.tick(0.0)[0].product_id == "P-00000008"


def test_product_seq_exhausted_stops_spawning(config, caplog):
    caplog.set_level(logging.ERROR, logger="factory_simulator")
    state = LineState(config, product_seq=99_999_998)
    scheduler = Scheduler(config, state, DrivenClock())
    activate(state)
    assert [i.product_id for i in scheduler.tick(0.0)] == ["P-99999999"]
    assert scheduler.tick(2.0) == []
    assert scheduler.tick(2.0) == []
    assert state.product_seq == 99_999_999
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1


def test_tick_notifies_listener_once(config):
    state, scheduler, _ = make(config)
    activate(state)
    calls = []
    state.add_listener(calls.append)
    scheduler.tick(0.05)
    assert len(calls) == 1
    assert {"line_time", "in_flight", "counters", "next_spawn_at", "product_seq"} <= calls[0]
    calls.clear()
    state.apply_command("STOP")
    scheduler.tick(0.05)  # 비활성: 아무것도 바뀌지 않는다
    assert len(calls) == 1


def test_loop_survives_tick_exception(config, caplog):
    state, scheduler, clock = make(config)
    activate(state)
    calls = {"n": 0}

    def boom(item):
        raise RuntimeError("listener")

    original = scheduler.tick_ns_elapsed

    def flaky(dt_ns):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("tick")
        return original(dt_ns)

    scheduler.add_spawn_listener(boom)
    scheduler.tick_ns_elapsed = flaky
    clock.at(5.0, stop_run)
    with caplog.at_level(logging.ERROR, logger="factory_simulator"):
        run_until_done(scheduler)
    assert calls["n"] >= 99
    assert state.counters.spawned == 3  # 0, 2, 4
    assert any("tick 실패" in r.getMessage() for r in caplog.records)
