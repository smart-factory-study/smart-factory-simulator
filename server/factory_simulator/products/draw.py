"""불량 추첨과 결함 파라미터 (docs/spec/04-products.md 3·4절). 순수 함수: I/O·시계·전역 상태가 없다."""

from __future__ import annotations


def defect_probability(s: float, p_min: float = 0.02, p_max: float = 0.60) -> float:
    """`p(s) = p_min + (p_max − p_min) · s²`."""
    return p_min + (p_max - p_min) * s * s
