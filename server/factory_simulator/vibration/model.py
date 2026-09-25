"""진동 심각도, 진동 신호, 온도 모델 (docs/spec/03-vibration.md 1~4·6절).

I/O·시계·전역 상태가 없다. interactive 루프(`vibration/loop.py`)와 dataset-pdm이 같은 코드를 쓴다.
설정 모듈을 import하지 않도록 필요한 값만 `ModelParams`로 옮겨 받는다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from factory_simulator.seeds import M, splitmix64

_TWO_PI = 2.0 * math.pi
_AXES = ("x", "y", "z")
_TAIL_DECAYS = 5.0  # 임펄스 하나를 5·τ_d까지 그린다
_OUTER, _INNER = 0, 1  # race 번호(흔들림 난수 스트림)


def severity(fault_level: float, exponent: float = 1.3) -> float:
    """`s(f) = (f / 10)^γ`. 결함 성분 진폭을 0~1로 정규화한 값(1절)."""
    return (fault_level / 10.0) ** exponent


@dataclass(frozen=True)
class ModelParams:
    """진동·온도 모델 파라미터(3·4절 표). 축별 값은 (x, y, z) 순서."""

    rated_rpm: float
    balls: int
    ball_diameter_mm: float
    pitch_diameter_mm: float
    contact_angle_deg: float
    sample_rate_hz: int
    chunk_s: float
    severity_exponent: float
    harmonics_g: tuple[float, float, float]
    harmonic_growth: tuple[float, float, float]
    harmonic_phases_rad: tuple[float, float, float]
    unbalance_max_g: float
    impulse_max_g: float
    impulse_outer_weight: float
    impulse_inner_weight: float
    impulse_jitter: float
    resonance_hz: float
    resonance_decay_s: float
    noise_g: float
    axis_gain_rot: tuple[float, float, float]
    axis_gain_imp: tuple[float, float, float]
    axis_phase_rad: tuple[float, float, float]
    round_decimals: int
    ambient_c: float
    run_rise_c: float
    fault_rise_c: float
    tau_s: float
    noise_c: float

    @classmethod
    def from_config(cls, config: Any) -> ModelParams:
        """검증된 설정(`config.Config`)의 `motor`·`bearing`·`vibration`·`temperature` 절에서 만든다."""
        motor, bearing, vib, temp = config.motor, config.bearing, config.vibration, config.temperature

        def axes(values: Any) -> tuple[float, float, float]:
            return tuple(float(getattr(values, a)) for a in _AXES)  # type: ignore[return-value]

        return cls(
            rated_rpm=float(motor.rpm),
            balls=int(bearing.balls),
            ball_diameter_mm=float(bearing.ball_diameter_mm),
            pitch_diameter_mm=float(bearing.pitch_diameter_mm),
            contact_angle_deg=float(bearing.contact_angle_deg),
            sample_rate_hz=int(vib.sample_rate_hz),
            chunk_s=float(vib.chunk_s),
            severity_exponent=float(vib.severity_exponent),
            harmonics_g=tuple(float(v) for v in vib.harmonics_g),  # type: ignore[arg-type]
            harmonic_growth=tuple(float(v) for v in vib.harmonic_growth),  # type: ignore[arg-type]
            harmonic_phases_rad=tuple(float(v) for v in vib.harmonic_phases_rad),  # type: ignore[arg-type]
            unbalance_max_g=float(vib.unbalance_max_g),
            impulse_max_g=float(vib.impulse_max_g),
            impulse_outer_weight=float(vib.impulse_outer_weight),
            impulse_inner_weight=float(vib.impulse_inner_weight),
            impulse_jitter=float(vib.impulse_jitter),
            resonance_hz=float(vib.resonance_hz),
            resonance_decay_s=float(vib.resonance_decay_s),
            noise_g=float(vib.noise_g),
            axis_gain_rot=axes(vib.axis_gain_rot),
            axis_gain_imp=axes(vib.axis_gain_imp),
            axis_phase_rad=axes(vib.axis_phase_rad),
            round_decimals=int(vib.round_decimals),
            ambient_c=float(temp.ambient_c),
            run_rise_c=float(temp.run_rise_c),
            fault_rise_c=float(temp.fault_rise_c),
            tau_s=float(temp.tau_s),
            noise_c=float(temp.noise_c),
        )

    @property
    def chunk_samples(self) -> int:
        """`N = fs × chunk_s`."""
        return round(self.sample_rate_hz * self.chunk_s)

    def _geometry(self) -> float:
        return (self.ball_diameter_mm / self.pitch_diameter_mm) * math.cos(math.radians(self.contact_angle_deg))

    @property
    def outer_passes_per_rev(self) -> float:
        """`r_o = BPFO / fr = (N_b / 2)·(1 − (d/D)·cos φ)`. 기본 3.5847."""
        return self.balls / 2.0 * (1.0 - self._geometry())

    @property
    def inner_passes_per_rev(self) -> float:
        """`r_i = BPFI / fr = (N_b / 2)·(1 + (d/D)·cos φ)`. 기본 5.4153."""
        return self.balls / 2.0 * (1.0 + self._geometry())

    def bpfo_hz(self, rpm: float) -> float:
        return self.outer_passes_per_rev * rpm / 60.0

    def bpfi_hz(self, rpm: float) -> float:
        return self.inner_passes_per_rev * rpm / 60.0


class VibrationModel:
    """3축 가속도(g) 생성기(2절). 회전각 기준점, 임펄스 꼬리, 노이즈 난수기를 상태로 가진다.

    `generate`를 절대 샘플 번호 순서대로 부르면 chunk를 어떻게 나누어도 rpm·s가 일정한 구간의 결과가 같다
    (6절 chunk 불변성).
    """

    def __init__(self, params: ModelParams, model_seed: int) -> None:
        self.params = params
        self.model_seed = model_seed & M
        fs = params.sample_rate_hz
        self._fs = float(fs)
        # 회전각 기준점: θ[n] = θ_b + 2π·fr_b·(n − n_b)/fs
        self._n_b = 0
        self._theta_b = 0.0
        self._fr_b = 0.0
        # race별 다음 임펄스 번호(아직 발생시키지 않은 첫 통과 k). None이면 다음 generate에서 정한다.
        self._next_k: list[int | None] = [None, None]
        self._jitter_keys = (
            splitmix64((self.model_seed * 2 + _OUTER) & M),
            splitmix64((self.model_seed * 2 + _INNER) & M),
        )
        # 다음 chunk로 이어 그릴 임펄스: (t_k 초, c_k g)
        self._tails: list[tuple[float, float]] = []
        self._noise = np.random.default_rng([self.model_seed, 1])
        self._tail_s = _TAIL_DECAYS * params.resonance_decay_s
        self._harm_order = np.arange(1, 4, dtype=np.float64)

    # ---- 회전각 -------------------------------------------------------------------------

    def _theta_at(self, n: float) -> float:
        return self._theta_b + _TWO_PI * self._fr_b * (n - self._n_b) / self._fs

    def _rebase(self, n: int, fr: float) -> None:
        """샘플 `n`에서 회전 속도를 `fr`로 바꾼다. 그 시점의 θ로 기준점을 옮긴다."""
        if fr != self._fr_b:
            self._theta_b = self._theta_at(n)
            self._n_b = n
            self._fr_b = fr

    def skip_to(self, n: int) -> None:
        """빈 구간 뒤 샘플 `n`으로 건너뛴다(5절). 회전각은 해석적으로 진행하고 임펄스 꼬리는 버린다.

        노이즈 난수열은 이어서 뽑는다.
        """
        self._theta_b = self._theta_at(n)
        self._n_b = n
        self._tails = []
        self._next_k = [None, None]

    # ---- 임펄스 -------------------------------------------------------------------------

    def _jitter_u(self, race: int, k: int) -> float:
        return splitmix64(self._jitter_keys[race] ^ (k & M)) / 2.0**64

    def _new_impulses(self, race: int, t_start: float, t_end: float, s: float) -> list[tuple[float, float]]:
        """`[t_start, t_end)`에 발생하는 race의 임펄스 (t_k, c_k). 회전 중(fr_b > 0)에만 부른다."""
        p = self.params
        fr = self._fr_b
        r = p.outer_passes_per_rev if race == _OUTER else p.inner_passes_per_rev
        # 통과 위상 φ = r·θ/(2π). φ(t) = r·(θ_b/(2π) + fr·(t − n_b/fs))
        phase_b = r * self._theta_b / _TWO_PI
        t_b = self._n_b / self._fs
        phase_start = phase_b + r * fr * (t_start - t_b)
        # 흔들림은 주기의 j(< 0.5)배 이내라, 공칭 위상이 phase_start − 0.5 이하인 통과는 이미 발생했다.
        lower = math.floor(phase_start - 0.5) + 1
        k = self._next_k[race]
        k = lower if k is None else max(k, lower)
        jitter = p.impulse_jitter / (r * fr)
        amp = (p.impulse_outer_weight if race == _OUTER else p.impulse_inner_weight) * p.impulse_max_g * s
        found: list[tuple[float, float]] = []
        while True:
            t_nom = t_b + (k - phase_b) / (r * fr)
            t_k = t_nom + jitter * (2.0 * self._jitter_u(race, k) - 1.0)
            if t_k >= t_end:
                break
            if race == _OUTER:
                c_k = amp
            else:
                # 하중 영역 1X 변조
                theta_k = self._theta_b + _TWO_PI * fr * (t_k - t_b)
                c_k = amp * 0.5 * (1.0 + math.cos(theta_k))
            if c_k != 0.0:
                found.append((t_k, c_k))
            k += 1
        self._next_k[race] = k
        return found

    def _draw_impulses(self, out: np.ndarray, n_start: int, impulses: list[tuple[float, float]]) -> None:
        """감쇠 공진 임펄스의 합(축 이득 전)을 `out`(길이 n)에 더한다."""
        p = self.params
        fs = self._fs
        n = out.shape[0]
        tail = self._tail_s
        for t_k, c_k in impulses:
            lo = max(n_start, math.floor(t_k * fs))
            hi = min(n_start + n, math.floor((t_k + tail) * fs) + 2)
            if lo >= hi:
                continue
            tau = np.arange(lo, hi, dtype=np.float64) / fs - t_k
            active = (tau >= 0.0) & (tau < tail)
            tau = tau[active]
            idx = np.arange(lo - n_start, hi - n_start)[active]
            out[idx] += c_k * np.exp(-tau / p.resonance_decay_s) * np.sin(_TWO_PI * p.resonance_hz * tau)

    # ---- 생성 ---------------------------------------------------------------------------

    def generate(self, n_start: int, n: int, rpm: float, s: float) -> np.ndarray:
        """절대 샘플 `n_start`부터 `n`개. rpm·s는 이 구간 동안 일정하다. 반올림 전 `(n, 3)` float64."""
        p = self.params
        fs = self._fs
        fr = rpm / 60.0
        self._rebase(n_start, fr)
        t_start = n_start / fs
        t_end = (n_start + n) / fs
        out = np.empty((n, 3), dtype=np.float64)

        # R: 회전 고조파 + Unbalance
        if fr > 0.0:
            idx = np.arange(n_start, n_start + n, dtype=np.int64)
            theta = self._theta_b + _TWO_PI * self._fr_b * (idx - self._n_b).astype(np.float64) / fs
            b = p.harmonics_g
            g = p.harmonic_growth
            amps = np.array([b[0] + p.unbalance_max_g * s, b[1] * (1.0 + g[1] * s), b[2] * (1.0 + g[2] * s)])
            phases = np.asarray(p.harmonic_phases_rad)
            for a in range(3):
                # (n, 3): h·(θ + ψ_a) + ϕ_h
                arg = np.multiply.outer(theta + p.axis_phase_rad[a], self._harm_order) + phases
                out[:, a] = p.axis_gain_rot[a] * (np.sin(arg) @ amps)
        else:
            out[:] = 0.0

        # P: 새 임펄스(회전 중에만)와 이전 chunk에서 이어지는 꼬리
        impulses = self._tails
        if fr > 0.0 and s > 0.0:
            impulses = impulses + self._new_impulses(_OUTER, t_start, t_end, s)
            impulses = impulses + self._new_impulses(_INNER, t_start, t_end, s)
        elif fr > 0.0:
            # s = 0이면 진폭이 0이지만 통과 번호는 진행해 둔다
            self._new_impulses(_OUTER, t_start, t_end, s)
            self._new_impulses(_INNER, t_start, t_end, s)
        if impulses:
            pulse = np.zeros(n, dtype=np.float64)
            self._draw_impulses(pulse, n_start, impulses)
            out += np.multiply.outer(pulse, np.asarray(p.axis_gain_imp))
        self._tails = [(t_k, c_k) for t_k, c_k in impulses if t_k + self._tail_s > t_end]

        # 노이즈: chunk마다 순서대로 (n, 3)
        out += p.noise_g * self._noise.standard_normal((n, 3))
        return out


class ThermalModel:
    """베어링 하우징 온도(4절). 1차 지연, 초기값은 기동 상태의 목표 온도."""

    def __init__(self, params: ModelParams, model_seed: int, rpm0: float, s0: float) -> None:
        self.params = params
        self._alpha = 1.0 - math.exp(-params.chunk_s / params.tau_s)
        self._noise = np.random.default_rng([model_seed & M, 2])
        self.value = self.target(rpm0, s0)  # T_k (노이즈 전)

    def target(self, rpm: float, s: float) -> float:
        """`T*(rpm, s) = T_amb + (rpm / motor.rpm)·(ΔT_run + ΔT_fault·s)`."""
        p = self.params
        return p.ambient_c + (rpm / p.rated_rpm) * (p.run_rise_c + p.fault_rise_c * s)

    def step(self, rpm: float, s: float) -> float:
        """이번 chunk의 발행값 `round(T_k + σ_T·η_k, 2)`를 돌려주고 T_{k+1}로 갱신한다."""
        published = round(self.value + self.params.noise_c * float(self._noise.standard_normal()), 2)
        self.value += (self.target(rpm, s) - self.value) * self._alpha
        return published
