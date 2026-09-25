"""결정적 난수 도구 (docs/spec/03-vibration.md 2절). 표준 라이브러리만 쓴다."""

from __future__ import annotations

M = 2**64 - 1


def splitmix64(x: int) -> int:
    """64비트 부호 없는 splitmix64 한 단계. 입력은 하위 64비트만 쓴다."""
    x = (x + 0x9E3779B97F4A7C15) & M
    x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & M
    x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & M
    return x ^ (x >> 31)
