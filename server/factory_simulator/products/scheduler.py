"""라인 시계, 투입, 만료 (docs/spec/02-server-core.md 5·7절, 04-products.md 2·5절). I/O 없음.

`line_time`은 생산이 활성인 동안만 흐른다(D-12). 내부에서는 정수 ns로 더해서 0.05초 tick을 수천 번
반복해도 오차가 쌓이지 않는다. 투입은 예정 시각(`next_spawn_at`)을 `spawn_line_time`으로 기록하므로
tick이 늦어도 칩 간격이 유지된다. 만료는 `line_time` 기준이라 STOP·숨김 동안에는 나이도 멈춘다(D-13).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from factory_simulator.clock import Clock, iso_ms
from factory_simulator.products.draw import DrawParams, draw_product
from factory_simulator.products.ids import MAX_PRODUCT_SEQ, format_product_id
from factory_simulator.state import InFlight, LineState

log = logging.getLogger(__name__)

_NS = 1_000_000_000
SpawnListener = Callable[[InFlight], None]


class Scheduler:
    """`tick(dt)`이 라인 시계·투입·만료를 한 번의 상태 변경으로 처리한다. `run()`은 tick 주기 작업이다."""

    def __init__(self, config: Any, state: LineState, clock: Clock) -> None:
        self.state = state
        self.clock = clock
        self.seed: int = config.seed
        self.draw_params = DrawParams.from_config(config)
        self.spawn_period_s: float = config.line.spawn_period_s
        self.inflight_timeout_s: float = config.line.inflight_timeout_s
        self.tick_ns: int = max(1, round(config.line.tick_s * _NS))
        self._line_ns = round(state.line_time * _NS)
        self._spawn_listeners: list[SpawnListener] = []
        self._exhausted_logged = False

    def add_spawn_listener(self, listener: SpawnListener) -> None:
        """투입마다 `InFlight`를 받는다(WebSocket `product.spawn`). 동기 함수, I/O는 자기 대기열로."""
        self._spawn_listeners.append(listener)

    # ── tick ───────────────────────────────────────────────

    def tick(self, dt: float) -> list[InFlight]:
        """`dt`초가 지났다. 활성이면 `line_time`을 진행하고 투입·만료한다. 이번에 투입한 제품을 돌려준다.

        `tick(0)`은 시계를 진행하지 않고 투입 조건만 확인한다(렌더러가 막 활성이 된 직후 등).
        """
        return self.tick_ns_elapsed(round(dt * _NS))

    def tick_ns_elapsed(self, dt_ns: int) -> list[InFlight]:
        if dt_ns < 0:
            dt_ns = 0
        state = self.state
        spawned: list[InFlight] = []
        with state.transaction():
            if state.production_active:
                # 상한 없음: 루프가 막혔던 시간도 web의 실제 경과와 같게 흐른다(02 5절).
                self._line_ns += dt_ns
                state.line_time = self._line_ns / _NS
                while state.production_active and state.line_time >= state.next_spawn_at:
                    item = self._spawn()
                    if item is None:
                        break
                    spawned.append(item)
            self._expire()
        for item in spawned:
            for listener in list(self._spawn_listeners):
                try:
                    listener(item)
                except Exception:
                    log.exception("투입 listener 실패: %s", item.product_id)
        return spawned

    def _spawn(self) -> InFlight | None:
        """04 2절의 투입 한 번. 순번이 끝났으면 None."""
        state = self.state
        if state.product_seq >= MAX_PRODUCT_SEQ:
            if not self._exhausted_logged:
                log.error("product_id가 %d를 넘어 더 투입하지 않는다. 볼륨 초기화가 필요하다(A-09)", MAX_PRODUCT_SEQ)
                self._exhausted_logged = True
            return None
        state.product_seq += 1
        drawn = draw_product(self.seed, state.product_seq, state.defect_probability, self.draw_params)
        item = InFlight(
            product_id=format_product_id(state.product_seq),
            spawn_line_time=state.next_spawn_at,
            spawned_at=iso_ms(self.clock.wall_ns()),
            fault_level=state.fault_level,
            severity=state.severity,
            defect_probability=state.defect_probability,
            defect=drawn.defect,
            render_seed=drawn.render_seed,
        )
        state.in_flight[item.product_id] = item
        state.counters.spawned += 1
        state.next_spawn_at += self.spawn_period_s
        return item

    def _expire(self) -> None:
        state = self.state
        expired = [
            item
            for item in state.in_flight.values()
            if state.line_time - item.spawn_line_time > self.inflight_timeout_s
        ]
        for item in expired:
            del state.in_flight[item.product_id]
            state.counters.expired += 1
            log.warning(
                "in_flight 만료: %s (line_time 나이 %.2f초)", item.product_id, state.line_time - item.spawn_line_time
            )

    # ── 주기 작업 ───────────────────────────────────────────

    def _mono_ns(self) -> int:
        return round(self.clock.mono() * _NS)

    async def run(self) -> None:
        """`line.tick_s`마다 `dt = mono() − 이전 mono()`로 tick한다. 목표 시각은 절대값(시작 + k × 주기)이고,
        늦었으면 밀린 tick을 반복하지 않고 다음 목표로 넘어간다(dt에 경과가 모두 들어간다)."""
        start = prev = self._mono_ns()
        k = 0
        while True:
            k += 1
            target = start + k * self.tick_ns
            delay = target - self._mono_ns()
            await self.clock.sleep(delay / _NS if delay > 0 else 0)
            now = self._mono_ns()
            dt, prev = now - prev, now
            try:
                self.tick_ns_elapsed(dt)
            except Exception:
                # 작업은 죽지 않는다(02 7절).
                log.exception("tick 실패")
            if now >= start + (k + 1) * self.tick_ns:
                k = (now - start) // self.tick_ns
