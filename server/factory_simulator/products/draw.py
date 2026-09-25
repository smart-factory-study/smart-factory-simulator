"""불량 추첨과 결함 파라미터 (docs/spec/04-products.md 3·4절). 순수 함수: I/O·시계·전역 상태가 없다.

제품마다 `numpy.random.default_rng([seed, 3, product_seq])` 하나로 다음 순서로 뽑는다(순서가 곧 약속이다).

1. `render_seed = rng.integers(0, 2**32)`
2. `u = rng.random()`, `u < p`면 불량
3. 불량이면 유형: `rng.choice(3, p=type_weights 비율)` (scratch, dent, contamination 순)
4. 유형별 파라미터: 크기 관련 값 → 각도·색·opacity·lobes → 중심 `u` → 중심 `v`

크기·각도는 반올림한 값으로 반폭을 구하므로, 전송하는 값으로 그린 결함이 margin 안쪽에 들어간다
(중심 좌표의 반올림 오차 5e-6 m만 남는다).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

DEFECT_TYPES: tuple[str, ...] = ("scratch", "dent", "contamination")
RNG_STREAM_PRODUCTS = 3  # default_rng([seed, 3, product_seq])의 가운데 값

# 04-products.md 4절 표(균등 분포 범위)
SCRATCH_LENGTH_M = (0.025, 0.060)
SCRATCH_ANGLE_DEG = (0.0, 180.0)
SCRATCH_WIDTH_M = (0.0006, 0.0012)
DENT_RADIUS_M = (0.004, 0.009)
DENT_DEPTH = (0.3, 1.0)
CONTAMINATION_RADIUS_M = (0.005, 0.012)
CONTAMINATION_COLORS: tuple[str, ...] = ("#C8B89A", "#9C8A6E", "#D9D4C7")
CONTAMINATION_OPACITY = (0.55, 0.90)
CONTAMINATION_LOBES = (5, 9)  # 양 끝 포함

# 반폭 계수(4절): dent는 음영 테두리, contamination은 주변 점까지
DENT_EXTENT_FACTOR = 1.2
CONTAMINATION_EXTENT_FACTOR = 1.6

DECIMALS = 5
ANGLE_DECIMALS = 2

# 가장 큰 결함의 반폭 (e_u, e_v). 설정 검증이 칩 윗면에 들어가는지 확인한다.
MAX_HALF_EXTENT_M: tuple[float, float] = (
    max(
        SCRATCH_LENGTH_M[1] / 2 + SCRATCH_WIDTH_M[1],
        DENT_EXTENT_FACTOR * DENT_RADIUS_M[1],
        CONTAMINATION_EXTENT_FACTOR * CONTAMINATION_RADIUS_M[1],
    ),
) * 2


def defect_probability(s: float, p_min: float = 0.02, p_max: float = 0.60) -> float:
    """`p(s) = p_min + (p_max − p_min) · s²`."""
    return p_min + (p_max - p_min) * s * s


@dataclass(frozen=True)
class DrawParams:
    """추첨에 필요한 설정 값(`defects`, `chip`)."""

    type_weights: tuple[float, float, float] = (1.0, 1.0, 1.0)
    chip_length_m: float = 0.11
    chip_width_m: float = 0.08
    margin_m: float = 0.004

    @classmethod
    def from_config(cls, config: Any) -> DrawParams:
        w = config.defects.type_weights
        return cls(
            type_weights=(float(w.scratch), float(w.dent), float(w.contamination)),
            chip_length_m=float(config.chip.size_m[0]),
            chip_width_m=float(config.chip.size_m[1]),
            margin_m=float(config.defects.margin_m),
        )

    @property
    def type_probabilities(self) -> np.ndarray:
        weights = np.asarray(self.type_weights, dtype=float)
        return weights / weights.sum()


@dataclass(frozen=True)
class Draw:
    render_seed: int
    defect: dict[str, Any] | None


def half_extent(defect: dict[str, Any]) -> tuple[float, float]:
    """결함의 반폭 `(e_u, e_v)` (04 4절)."""
    kind = defect["type"]
    if kind == "scratch":
        theta = math.radians(defect["angle_deg"])
        half = defect["length_m"] / 2
        return (half * abs(math.cos(theta)) + defect["width_m"], half * abs(math.sin(theta)) + defect["width_m"])
    if kind == "dent":
        e = DENT_EXTENT_FACTOR * defect["radius_m"]
        return (e, e)
    if kind == "contamination":
        e = CONTAMINATION_EXTENT_FACTOR * defect["radius_m"]
        return (e, e)
    raise ValueError(f"알 수 없는 결함 유형: {kind!r}")


def _r(value: float) -> float:
    return round(float(value), DECIMALS)


def _center(rng: np.random.Generator, extent: tuple[float, float], params: DrawParams) -> list[float]:
    e_u, e_v = extent
    half_l = params.chip_length_m / 2 - params.margin_m
    half_w = params.chip_width_m / 2 - params.margin_m
    u = rng.uniform(-half_l + e_u, half_l - e_u)
    v = rng.uniform(-half_w + e_v, half_w - e_v)
    return [_r(u), _r(v)]


def _scratch(rng: np.random.Generator, params: DrawParams) -> dict[str, Any]:
    length = _r(rng.uniform(*SCRATCH_LENGTH_M))
    width = _r(rng.uniform(*SCRATCH_WIDTH_M))
    angle = round(float(rng.uniform(*SCRATCH_ANGLE_DEG)), ANGLE_DECIMALS)
    defect: dict[str, Any] = {"type": "scratch", "center_m": None, "length_m": length, "angle_deg": angle, "width_m": width}
    defect["center_m"] = _center(rng, half_extent(defect), params)
    return defect


def _dent(rng: np.random.Generator, params: DrawParams) -> dict[str, Any]:
    radius = _r(rng.uniform(*DENT_RADIUS_M))
    depth = _r(rng.uniform(*DENT_DEPTH))
    defect: dict[str, Any] = {"type": "dent", "center_m": None, "radius_m": radius, "depth": depth}
    defect["center_m"] = _center(rng, half_extent(defect), params)
    return defect


def _contamination(rng: np.random.Generator, params: DrawParams) -> dict[str, Any]:
    radius = _r(rng.uniform(*CONTAMINATION_RADIUS_M))
    color = CONTAMINATION_COLORS[int(rng.integers(0, len(CONTAMINATION_COLORS)))]
    opacity = _r(rng.uniform(*CONTAMINATION_OPACITY))
    lobes = int(rng.integers(CONTAMINATION_LOBES[0], CONTAMINATION_LOBES[1] + 1))
    defect: dict[str, Any] = {
        "type": "contamination",
        "center_m": None,
        "radius_m": radius,
        "color": color,
        "opacity": opacity,
        "lobes": lobes,
    }
    defect["center_m"] = _center(rng, half_extent(defect), params)
    return defect


_DRAWERS = (_scratch, _dent, _contamination)


def product_rng(seed: int, product_seq: int) -> np.random.Generator:
    return np.random.default_rng([seed, RNG_STREAM_PRODUCTS, product_seq])


def draw_product(seed: int, product_seq: int, p: float, params: DrawParams) -> Draw:
    """제품 하나의 `render_seed`와 결함(양품이면 None). 같은 `(seed, product_seq, p)`면 같은 결과다."""
    rng = product_rng(seed, product_seq)
    render_seed = int(rng.integers(0, 2**32))
    if rng.random() >= p:
        return Draw(render_seed, None)
    kind = int(rng.choice(len(DEFECT_TYPES), p=params.type_probabilities))
    return Draw(render_seed, _DRAWERS[kind](rng, params))
