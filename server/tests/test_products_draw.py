"""불량 추첨과 결함 파라미터 (docs/spec/04-products.md 3·4절, 10-verification.md 3.3절)."""

from __future__ import annotations

import math
from collections import Counter

import pytest

from factory_simulator.config import load_config
from factory_simulator.products import draw as d
from factory_simulator.products.draw import DrawParams, defect_probability, draw_product, half_extent
from factory_simulator.vibration.model import severity

SEED = 20260925
N = 200_000
S_TEST = 0.7482
# 중심 좌표를 소수 5자리로 반올림한 오차(04 4절). 크기·각도는 반올림한 값으로 반폭을 구한다.
CENTER_ROUNDING_M = 0.5e-5 + 1e-12


@pytest.fixture(scope="module")
def params() -> DrawParams:
    return DrawParams.from_config(load_config({}))


@pytest.fixture(scope="module")
def sample(params):
    p = defect_probability(S_TEST, 0.02, 0.60)
    return p, [draw_product(SEED, seq, p, params) for seq in range(1, N + 1)]


def test_p_table_matches_spec():
    # 04 3절 표: Fault Level, s, p, 150개 중 예상 불량
    table = [
        (0, 0.0000, 0.0200, 3.0),
        (3, 0.2091, 0.0453, 6.8),
        (5, 0.4061, 0.1157, 17.3),
        (8, 0.7482, 0.3447, 51.7),
        (10, 1.0000, 0.6000, 90.0),
    ]
    for level, s_expected, p_expected, per_150 in table:
        s = severity(level, 1.3)
        p = defect_probability(s, 0.02, 0.60)
        assert round(s, 4) == s_expected
        assert round(p, 4) == p_expected
        assert round(150 * p, 1) == per_150


def test_params_from_config(params):
    assert params.type_weights == (1.0, 1.0, 1.0)
    assert (params.chip_length_m, params.chip_width_m, params.margin_m) == (0.11, 0.08, 0.004)


def test_defect_ratio_matches_p(sample):
    p, draws = sample
    defects = sum(1 for r in draws if r.defect is not None)
    sigma = math.sqrt(p * (1 - p) / N)
    assert abs(defects / N - p) <= 4 * sigma, (defects / N, p, sigma)


def test_defect_type_ratio(sample):
    _, draws = sample
    counts = Counter(r.defect["type"] for r in draws if r.defect is not None)
    n = sum(counts.values())
    assert set(counts) == {"scratch", "dent", "contamination"}
    sigma = math.sqrt((1 / 3) * (2 / 3) / n)
    for kind, count in counts.items():
        assert abs(count / n - 1 / 3) <= 4 * sigma, (kind, count / n, sigma)


def in_range(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


def test_defect_params_in_range(sample):
    _, draws = sample
    for r in draws:
        assert isinstance(r.render_seed, int) and 0 <= r.render_seed < 2**32
        defect = r.defect
        if defect is None:
            continue
        kind = defect["type"]
        if kind == "scratch":
            assert list(defect) == ["type", "center_m", "length_m", "angle_deg", "width_m"]
            assert in_range(defect["length_m"], d.SCRATCH_LENGTH_M)
            assert in_range(defect["angle_deg"], d.SCRATCH_ANGLE_DEG)
            assert in_range(defect["width_m"], d.SCRATCH_WIDTH_M)
        elif kind == "dent":
            assert list(defect) == ["type", "center_m", "radius_m", "depth"]
            assert in_range(defect["radius_m"], d.DENT_RADIUS_M)
            assert in_range(defect["depth"], d.DENT_DEPTH)
        else:
            assert list(defect) == ["type", "center_m", "radius_m", "color", "opacity", "lobes"]
            assert in_range(defect["radius_m"], d.CONTAMINATION_RADIUS_M)
            assert defect["color"] in d.CONTAMINATION_COLORS
            assert in_range(defect["opacity"], d.CONTAMINATION_OPACITY)
            assert isinstance(defect["lobes"], int) and in_range(defect["lobes"], d.CONTAMINATION_LOBES)


def test_defect_values_rounded(sample):
    _, draws = sample
    for r in draws[:5000]:
        defect = r.defect
        if defect is None:
            continue
        for key, value in defect.items():
            if key == "center_m":
                assert all(round(c, 5) == c for c in value)
            elif key == "angle_deg":
                assert round(value, 2) == value
            elif isinstance(value, float):
                assert round(value, 5) == value


def test_defect_within_chip_top(sample, params):
    _, draws = sample
    limit_u = params.chip_length_m / 2 - params.margin_m + CENTER_ROUNDING_M
    limit_v = params.chip_width_m / 2 - params.margin_m + CENTER_ROUNDING_M
    checked = Counter()
    for r in draws:
        if r.defect is None:
            continue
        e_u, e_v = half_extent(r.defect)
        u, v = r.defect["center_m"]
        assert abs(u) + e_u <= limit_u, r.defect
        assert abs(v) + e_v <= limit_v, r.defect
        checked[r.defect["type"]] += 1
    assert min(checked.values()) > 10_000


def test_half_extent_formulas():
    scratch = {"type": "scratch", "center_m": [0, 0], "length_m": 0.04, "angle_deg": 30.0, "width_m": 0.001}
    e_u, e_v = half_extent(scratch)
    assert e_u == pytest.approx(0.02 * math.cos(math.radians(30)) + 0.001)
    assert e_v == pytest.approx(0.02 * math.sin(math.radians(30)) + 0.001)
    assert half_extent({"type": "dent", "radius_m": 0.005}) == pytest.approx((0.006, 0.006))
    assert half_extent({"type": "contamination", "radius_m": 0.01}) == pytest.approx((0.016, 0.016))
    assert d.MAX_HALF_EXTENT_M == pytest.approx((0.0312, 0.0312))


def test_same_seed_and_seq_same_result(params):
    for seq in (1, 2, 7, 12345, 99_999_999):
        for p in (0.02, 0.3447, 1.0):
            assert draw_product(SEED, seq, p, params) == draw_product(SEED, seq, p, params)


def test_render_seed_independent_of_p(params):
    # render_seed를 먼저 뽑으므로 p가 달라도 같다
    for seq in range(1, 50):
        assert draw_product(SEED, seq, 0.0, params).render_seed == draw_product(SEED, seq, 1.0, params).render_seed


def test_different_seq_or_seed_differs(params):
    a = [draw_product(SEED, seq, 1.0, params) for seq in range(1, 21)]
    b = [draw_product(SEED + 1, seq, 1.0, params) for seq in range(1, 21)]
    assert len({r.render_seed for r in a}) == 20
    assert a != b


def test_probability_edges(params):
    assert all(draw_product(SEED, seq, 0.0, params).defect is None for seq in range(1, 200))
    assert all(draw_product(SEED, seq, 1.0, params).defect is not None for seq in range(1, 200))


def test_type_weights_respected():
    only_dent = DrawParams(type_weights=(0.0, 1.0, 0.0))
    kinds = {draw_product(SEED, seq, 1.0, only_dent).defect["type"] for seq in range(1, 200)}
    assert kinds == {"dent"}


def test_chip_too_small_for_defects_is_config_error(tmp_path):
    from factory_simulator.config import ConfigError

    overlay = tmp_path / "o.yaml"
    overlay.write_text("chip:\n  size_m: [0.11, 0.07, 0.012]\n", encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(overlay)})
    assert str(err.value).startswith("chip.size_m:")
