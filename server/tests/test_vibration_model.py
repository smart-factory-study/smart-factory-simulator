"""진동·온도 모델 (docs/spec/10-verification.md 3.2절, 03-vibration.md 1~4·6절)."""

from __future__ import annotations

import time

import numpy as np
import pytest

from factory_simulator.config import load_config
from factory_simulator.seeds import splitmix64
from factory_simulator.vibration.model import ModelParams, ThermalModel, VibrationModel, severity

SEED = 20260925
N = 1000  # chunk 샘플 수(기본 fs 10 kHz × 0.1초)
RPM = 1800.0


@pytest.fixture(scope="module")
def params() -> ModelParams:
    return ModelParams.from_config(load_config({}))


def run_chunks(model: VibrationModel, seconds: float, rpm: float, s: float, start_chunk: int = 0) -> np.ndarray:
    """runtime 루프와 같은 경계(chunk 단위)로 `seconds`초를 만든다."""
    chunks = round(seconds * 10)
    return np.vstack([model.generate((start_chunk + i) * N, N, rpm, s) for i in range(chunks)])


# ---- 1절 심각도 -----------------------------------------------------------------------------

SEVERITY_TABLE = [0.0000, 0.0501, 0.1234, 0.2091, 0.3039, 0.4061, 0.5148, 0.6290, 0.7482, 0.8720, 1.0000]


def test_severity_table(params):
    assert [round(severity(f, params.severity_exponent), 4) for f in range(11)] == SEVERITY_TABLE
    values = [severity(f, params.severity_exponent) for f in range(11)]
    assert all(a < b for a, b in zip(values, values[1:], strict=False))


def test_default_bearing_frequencies(params):
    # 3절 파생값: r_o 3.5847, r_i 5.4153, BPFO 107.54 Hz, BPFI 162.46 Hz
    assert abs(params.outer_passes_per_rev - 3.5847) < 1e-3
    assert abs(params.inner_passes_per_rev - 5.4153) < 1e-3
    assert round(params.bpfo_hz(RPM), 2) == 107.54
    assert round(params.bpfi_hz(RPM), 2) == 162.46
    assert params.chunk_samples == N


# ---- 6절 chunk 불변성과 결정성 ----------------------------------------------------------------


@pytest.mark.parametrize("s", [0.0, severity(5), 1.0])
def test_chunk_invariance(params, s):
    whole = VibrationModel(params, SEED).generate(0, 2 * N, RPM, s)
    split_model = VibrationModel(params, SEED)
    split = np.vstack([split_model.generate(0, N, RPM, s), split_model.generate(N, N, RPM, s)])
    assert whole.shape == split.shape == (2 * N, 3)
    np.testing.assert_allclose(split, whole, rtol=0, atol=1e-9)


def test_chunk_invariance_uneven_split(params):
    # 경계가 임펄스 꼬리 한가운데에 와도 같다
    whole = VibrationModel(params, SEED).generate(0, 3 * N, RPM, 1.0)
    model = VibrationModel(params, SEED)
    parts = [model.generate(a, b - a, RPM, 1.0) for a, b in [(0, 137), (137, 1501), (1501, 1502), (1502, 3000)]]
    np.testing.assert_allclose(np.vstack(parts), whole, rtol=0, atol=1e-9)


def test_same_seed_same_result_different_seed_different(params):
    a = run_chunks(VibrationModel(params, SEED), 0.5, RPM, 0.5)
    b = run_chunks(VibrationModel(params, SEED), 0.5, RPM, 0.5)
    c = run_chunks(VibrationModel(params, SEED + 1), 0.5, RPM, 0.5)
    np.testing.assert_array_equal(a, b)
    assert np.abs(a - c).max() > 0.01


def test_noise_stream_is_default_rng_seed_1(params):
    # 2절: 노이즈는 default_rng([model_seed, 1]).standard_normal((N, 3))를 chunk마다 순서대로
    model = VibrationModel(params, SEED)
    first = model.generate(0, N, 0.0, 0.0)
    second = model.generate(N, N, 0.0, 0.0)
    rng = np.random.default_rng([SEED, 1])
    np.testing.assert_allclose(first, params.noise_g * rng.standard_normal((N, 3)), rtol=0, atol=1e-12)
    np.testing.assert_allclose(second, params.noise_g * rng.standard_normal((N, 3)), rtol=0, atol=1e-12)


def test_rpm_zero_is_noise_only(params):
    # 10 3.2절 "평균 |x| < 0.003 g"는 평균의 절댓값(|mean x|)으로 확인한다.
    # 표준편차가 noise_g(0.01)이면 |x|의 평균은 0.01·√(2/π) ≈ 0.008이라 문자 그대로는 표준편차 조건과 모순이다.
    x = run_chunks(VibrationModel(params, SEED), 1.0, 0.0, 1.0)[:, 0]
    assert abs(x.mean()) < 0.003
    assert abs(x.std() - params.noise_g) <= 0.1 * params.noise_g


def test_rpm_zero_keeps_tail_but_no_new_impulses(params):
    # 5절: rpm 0이면 새 임펄스가 없고, 기억한 꼬리는 마저 그린다
    tail_len = round(5 * params.resonance_decay_s * params.sample_rate_hz)  # 30 샘플
    with_tail = 0
    for seed in range(SEED, SEED + 20):
        model = VibrationModel(params, seed)
        model.generate(0, N, RPM, 1.0)
        tails = list(model._tails)
        rng = np.random.default_rng([seed, 1])
        rng.standard_normal((N, 3))
        stopped = model.generate(N, N, 0.0, 1.0) - params.noise_g * rng.standard_normal((N, 3))
        assert np.abs(stopped[tail_len:]).max() < 1e-12  # 꼬리가 끝난 뒤에는 노이즈뿐
        if tails:
            with_tail += 1
            assert np.abs(stopped[:tail_len]).max() > 1e-3
        else:
            assert np.abs(stopped).max() < 1e-12
    assert with_tail > 0  # 이 검사가 꼬리가 있는 경우를 실제로 거쳤다


def test_rotation_angle_continuous_across_rpm_change(params):
    # 2절: rpm이 바뀌어도 θ는 연속. 고조파만 보려고 결함·노이즈를 끈다.
    quiet = ModelParams(**{**params.__dict__, "noise_g": 0.0})
    model = VibrationModel(quiet, SEED)
    a = model.generate(0, N, RPM, 0.0)
    b = model.generate(N, N, 900.0, 0.0)
    # 경계 전후 한 샘플 차이는 한 샘플 동안의 변화 폭 정도여야 한다(불연속이면 진폭 수준으로 뛴다)
    step_inside = np.abs(np.diff(a[:, 0])).max()
    assert abs(b[0, 0] - a[-1, 0]) <= step_inside * 1.01
    # 900 rpm 구간은 fr 15 Hz 고조파: 1초 동안 영점 교차 수로 확인
    c = np.vstack([b] + [model.generate((2 + i) * N, N, 900.0, 0.0) for i in range(9)])
    spectrum = np.abs(np.fft.rfft(c[:, 0]))
    assert int(np.argmax(spectrum)) == 15


def test_skip_to_advances_angle_and_drops_tails(params):
    quiet = ModelParams(**{**params.__dict__, "noise_g": 0.0})
    model = VibrationModel(quiet, SEED)
    model.generate(0, N, RPM, 1.0)
    model.skip_to(50 * N)
    after_skip = model.generate(50 * N, N, RPM, 0.0)
    # 같은 절대 샘플 번호를 처음부터 연속으로 만든 결과와 고조파(θ)가 같다(s = 0이라 임펄스 없음)
    reference = VibrationModel(quiet, SEED)
    reference.generate(0, N, RPM, 1.0)
    for k in range(1, 50):
        reference.generate(k * N, N, RPM, 0.0)
    expected = reference.generate(50 * N, N, RPM, 0.0)
    np.testing.assert_allclose(after_skip, expected, rtol=0, atol=1e-9)


def test_impulse_jitter_is_pure_function_of_seed_race_k(params):
    # 2절: u_k = splitmix64(splitmix64(model_seed·2 + race) ^ k) / 2^64
    model = VibrationModel(params, SEED)
    for race in (0, 1):
        for k in (0, 1, 12345):
            expected = splitmix64(splitmix64(SEED * 2 + race) ^ k) / 2**64
            assert model._jitter_u(race, k) == expected
            assert 0.0 <= expected < 1.0


# ---- 4절 온도 -------------------------------------------------------------------------------


def test_thermal_initial_value_is_target_at_start(params):
    thermal = ThermalModel(params, SEED, RPM, 0.0)
    assert thermal.value == pytest.approx(37.0)
    assert ThermalModel(params, SEED, RPM, 1.0).value == pytest.approx(55.0)
    assert ThermalModel(params, SEED, 0.0, 1.0).value == pytest.approx(25.0)


def test_thermal_fault_10_running_reaches_55_after_5_tau(params):
    thermal = ThermalModel(params, SEED, RPM, 0.0)  # 기본 기동(37.0 °C)에서 Fault Level 10으로
    steps = round(5 * params.tau_s / params.chunk_s)  # 300초 = 3,000 chunk
    values = [thermal.step(RPM, severity(10, params.severity_exponent)) for _ in range(steps + 1)]
    assert values[-1] == pytest.approx(55.0, abs=0.3)
    assert values[0] == pytest.approx(37.0, abs=0.3)


def test_thermal_stopped_cools_to_ambient_after_5_tau(params):
    thermal = ThermalModel(params, SEED, RPM, 0.0)
    steps = round(5 * params.tau_s / params.chunk_s)
    values = [thermal.step(0.0, 0.0) for _ in range(steps + 1)]
    assert values[-1] == pytest.approx(25.0, abs=0.3)


def test_thermal_publishes_two_decimals_with_noise_stream_2(params):
    thermal = ThermalModel(params, SEED, RPM, 0.0)
    rng = np.random.default_rng([SEED, 2])
    expected_t = 37.0
    alpha = 1 - np.exp(-params.chunk_s / params.tau_s)
    for _ in range(20):
        value = thermal.step(RPM, 1.0)
        assert value == round(expected_t + params.noise_c * rng.standard_normal(), 2)
        assert round(value, 2) == value
        # T_k는 chunk를 만든 뒤 한 번 갱신한다
        expected_t += (55.0 - expected_t) * alpha


# ---- 스펙트럼·포락 (C-06). FFT는 테스트 안에서만 쓴다 --------------------------------------------

LEVELS = [0, 2, 4, 6, 8, 10]


@pytest.fixture(scope="module")
def level_signals(params) -> dict[int, np.ndarray]:
    """f = 0, 2, …, 10을 1초씩 한 생성기로 이어서 만든다(runtime과 같은 chunk 경계)."""
    model = VibrationModel(params, SEED)
    signals = {}
    for i, f in enumerate(LEVELS):
        signals[f] = run_chunks(model, 1.0, RPM, severity(f, params.severity_exponent), start_chunk=10 * i)
    return signals


def amplitude_spectrum(x: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    spec = np.abs(np.fft.rfft(x)) * 2.0 / len(x)
    return np.fft.rfftfreq(len(x), 1.0 / fs), spec


def envelope_spectrum(x: np.ndarray, fs: float, band: tuple[float, float] = (2800.0, 3600.0)):
    """대역 통과(FFT 영역) 후 해석 신호 크기의 진폭 스펙트럼."""
    n = len(x)
    spectrum = np.fft.fft(x)
    freqs = np.fft.fftfreq(n, 1.0 / fs)
    analytic = np.zeros(n, dtype=complex)
    in_band = (freqs >= band[0]) & (freqs <= band[1])
    analytic[in_band] = 2.0 * spectrum[in_band]  # 양의 주파수만 두 배: 해석 신호
    envelope = np.abs(np.fft.ifft(analytic))
    return amplitude_spectrum(envelope - envelope.mean(), fs)


def bpfo_ratio(signal: np.ndarray, params: ModelParams) -> tuple[float, float]:
    freqs, env = envelope_spectrum(signal[:, 1], params.sample_rate_hz)
    bpfo = params.bpfo_hz(RPM)
    peak = env[np.abs(freqs - bpfo) <= 1.0].max()
    floor = np.median(env[(freqs >= 20.0) & (freqs <= 300.0)])
    return float(peak), float(peak / floor)


def kurtosis(x: np.ndarray) -> float:
    d = x - x.mean()
    return float(np.mean(d**4) / np.mean(d**2) ** 2)


def test_rms_increases_with_fault_level(level_signals):
    rms = [float(np.sqrt(np.mean(level_signals[f][:, 0] ** 2))) for f in LEVELS]
    assert all(a < b for a, b in zip(rms, rms[1:], strict=False)), rms


def test_kurtosis_higher_at_fault_10(level_signals):
    assert kurtosis(level_signals[10][:, 0]) >= kurtosis(level_signals[0][:, 0]) + 1.0


def test_harmonics_30_and_60_hz_at_fault_5(params):
    signal = run_chunks(VibrationModel(params, SEED), 1.0, RPM, severity(5, params.severity_exponent))
    freqs, spec = amplitude_spectrum(signal[:, 0], params.sample_rate_hz)
    for target in (30.0, 60.0):
        center = int(np.argmin(np.abs(freqs - target)))
        around = np.abs(freqs - target) <= 5.0
        around[center] = False
        assert spec[center] >= 10.0 * np.median(spec[around]), target


def test_bpfo_envelope_increases_with_fault_level(level_signals, params):
    results = {f: bpfo_ratio(level_signals[f], params) for f in LEVELS}
    peaks = [results[f][0] for f in LEVELS]
    assert all(a < b for a, b in zip(peaks, peaks[1:], strict=False)), peaks
    assert results[10][1] >= 10.0, results[10]
    assert results[0][1] < 3.0, results[0]


# ---- 성능 ----------------------------------------------------------------------------------


def test_chunk_generation_under_5ms(params):
    model = VibrationModel(params, SEED)
    s = severity(10, params.severity_exponent)  # 임펄스가 가장 많은 경우
    model.generate(0, N, RPM, s)  # 첫 호출(import·캐시)을 빼고 잰다
    started = time.perf_counter()
    for k in range(1, 101):
        chunk = model.generate(k * N, N, RPM, s)
    average_ms = (time.perf_counter() - started) / 100 * 1000
    assert chunk.shape == (N, 3)
    assert average_ms <= 5.0, f"chunk 평균 {average_ms:.3f} ms"
