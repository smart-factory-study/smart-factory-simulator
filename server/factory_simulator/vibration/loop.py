"""진동 chunk 생성 주기 작업 (docs/spec/03-vibration.md 5절, DECISIONS D-17·D-36).

샘플 시계: chunk k의 첫 샘플 시각은 `t0 + k × chunk_s`이고, 루프는 chunk 구간이 끝나는
`m0 + (k + 1) × chunk_s`(절대 목표 시각)까지 잔 뒤 그 chunk를 만든다. chunk는 구간이 시작하는 순간의
상태(`motor_rpm`, `severity`)로 만든다. 시각 계산은 정수 ns로 해서 오차가 쌓이지 않는다.
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from factory_simulator.clock import Clock, iso_ms
from factory_simulator.mqtt import payloads
from factory_simulator.publisher import Publisher
from factory_simulator.vibration.model import ModelParams, ThermalModel, VibrationModel

log = logging.getLogger(__name__)

_NS = 1_000_000_000
_MS = 1_000_000


class SensorState(Protocol):
    """루프가 읽는 라인 상태. `LineState`(SRV-3)가 구현한다."""

    motor_rpm: float
    severity: float


class VibrationLoop:
    """`run()`이 끝나지 않는 주기 작업이다. lifespan이 task로 띄우고 취소한다."""

    def __init__(
        self,
        config: Any,
        state: SensorState,
        publisher: Publisher,
        clock: Clock,
        *,
        model_seed: int | None = None,
        model: VibrationModel | None = None,
    ) -> None:
        self.params = ModelParams.from_config(config)
        self.sensor_id: str = config.motor.sensor_id
        self.max_gap_s: float = config.vibration.max_gap_s
        self.model_seed: int = config.seed if model_seed is None else model_seed
        self.model = model if model is not None else VibrationModel(self.params, self.model_seed)
        self.state = state
        self.publisher = publisher
        self.clock = clock
        self.thermal: ThermalModel | None = None

    def _snapshot(self) -> tuple[float, float]:
        return float(self.state.motor_rpm), float(self.state.severity)

    def _mono_ns(self) -> int:
        return round(self.clock.mono() * _NS)

    async def run(self) -> None:
        p = self.params
        fs = p.sample_rate_hz
        n = p.chunk_samples
        chunk_ns = n * _NS  # chunk 길이 × fs (정수 나눗셈으로 ns를 구한다)

        def offset_ns(k: int) -> int:
            """chunk k의 시작 시각(루프 시작 기준 ns) = k × chunk_s."""
            return k * chunk_ns // fs

        t0_ns = self.clock.wall_ns() // _MS * _MS  # 밀리초로 내림
        m0_ns = self._mono_ns()
        k = 0
        snap = self._snapshot()  # chunk 0이 시작하는 순간의 상태
        self.thermal = thermal = ThermalModel(p, self.model_seed, *snap)

        while True:
            # chunk k 구간이 끝날 때까지 잔다. 이미 지났으면 양보만 하고 바로 만든다(보충).
            target_ns = m0_ns + offset_ns(k + 1)
            delay_ns = target_ns - self._mono_ns()
            if delay_ns <= 0:
                await self.clock.sleep(0)
            while delay_ns > 0:
                await self.clock.sleep(delay_ns / _NS)
                delay_ns = target_ns - self._mono_ns()

            next_snap = self._snapshot()  # 방금 시작한 다음 chunk의 상태
            k_done = (self._mono_ns() - m0_ns) * fs // chunk_ns - 1  # 끝난 마지막 chunk 번호
            if (k_done - k) * n / fs > self.max_gap_s:
                # 호스트 잠자기 등. 밀린 chunk를 보충하지 않고 건너뛴다(D-17).
                log.warning(
                    "진동 chunk %d개(%.1f초)를 건너뛴다: seq %d → %d", k_done - k, (k_done - k) * n / fs, k, k_done
                )
                k = k_done
                self.model.skip_to(k * n)
                snap = next_snap  # 건너뛴 구간의 시작 상태는 모르므로 현재 상태

            rpm, s = snap  # chunk 하나 동안 고정
            try:
                xyz = self.model.generate(k * n, n, rpm, s)
                temp = thermal.step(rpm, s)
                payload = payloads.sensor(
                    self.sensor_id, iso_ms(t0_ns + offset_ns(k)), k, fs, rpm, temp, xyz, p.round_decimals
                )
                self.publisher.publish_sensor(payload)
            except Exception:
                # 작업은 죽지 않는다(02 7절). 이 chunk는 버리고 다음 주기로 간다.
                log.exception("진동 chunk seq %d 생성·발행 실패", k)
            k += 1
            snap = next_snap
