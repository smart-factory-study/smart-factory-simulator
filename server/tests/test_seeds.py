"""splitmix64 (docs/spec/03-vibration.md 2절)."""

from __future__ import annotations

from factory_simulator.seeds import M, splitmix64

GOLDEN = 0x9E3779B97F4A7C15


def test_splitmix64_zero():
    assert splitmix64(0) == 0xE220A8397B1DCDAF


def test_splitmix64_reference_sequence():
    # 표준 SplitMix64 생성기(state 0에서 시작)의 첫 출력 세 개. 상태 k·GOLDEN을 넣은 것과 같다.
    assert [splitmix64(k * GOLDEN & M) for k in range(3)] == [
        0xE220A8397B1DCDAF,
        0x6E789E6AA1B965F4,
        0x06C45D188009454F,
    ]


def test_splitmix64_stays_in_64_bits():
    for x in (0, 1, M, M - 1, 2**63, 20260925):
        y = splitmix64(x)
        assert 0 <= y <= M
    assert splitmix64(M + 1) == splitmix64(0)  # 하위 64비트만 쓴다
