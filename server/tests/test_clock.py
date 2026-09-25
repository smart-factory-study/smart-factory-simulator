"""시계와 timestamp 문자열 (docs/spec/10-verification.md 3.1절, 02-server-core.md 6절, AGREEMENTS A-02)."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime

import pytest

from factory_simulator.clock import Clock, SystemClock, iso_ms

A02_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def ns_of(year, month, day, hour, minute, second) -> int:
    return int(datetime(year, month, day, hour, minute, second, tzinfo=UTC).timestamp()) * 1_000_000_000


def test_iso_ms_epoch():
    assert iso_ms(0) == "1970-01-01T00:00:00.000Z"


def test_iso_ms_three_digit_milliseconds():
    base = ns_of(2026, 9, 25, 12, 34, 56)
    assert iso_ms(base) == "2026-09-25T12:34:56.000Z"
    assert iso_ms(base + 1_000_000) == "2026-09-25T12:34:56.001Z"
    assert iso_ms(base + 42_000_000) == "2026-09-25T12:34:56.042Z"
    assert iso_ms(base + 123_000_000) == "2026-09-25T12:34:56.123Z"


def test_iso_ms_truncates_sub_millisecond():
    base = ns_of(2026, 9, 25, 12, 34, 56)
    # …999.9 ms는 다음 초로 올라가지 않는다
    assert iso_ms(base + 999_900_000) == "2026-09-25T12:34:56.999Z"
    assert iso_ms(base + 999_999_999) == "2026-09-25T12:34:56.999Z"
    assert iso_ms(base + 1_999_999) == "2026-09-25T12:34:56.001Z"
    # 날짜 경계도 올라가지 않는다
    end_of_year = ns_of(2026, 12, 31, 23, 59, 59) + 999_999_999
    assert iso_ms(end_of_year) == "2026-12-31T23:59:59.999Z"


def test_iso_ms_matches_a02_regex():
    for ns in (0, 1, 999_999, time.time_ns(), ns_of(2099, 1, 2, 3, 4, 5) + 7_654_321):
        text = iso_ms(ns)
        assert A02_TIMESTAMP.match(text), text
        assert text.endswith("Z")


def test_system_clock_reads_real_clocks():
    clock: Clock = SystemClock()
    before = time.time_ns()
    wall = clock.wall_ns()
    after = time.time_ns()
    assert before <= wall <= after
    m1 = clock.mono()
    m2 = clock.mono()
    assert m2 >= m1


@pytest.mark.anyio
async def test_system_clock_sleep():
    clock = SystemClock()
    start = clock.mono()
    await clock.sleep(0.02)
    assert clock.mono() - start >= 0.015
    await clock.sleep(-1.0)  # 음수는 바로 돌아온다
