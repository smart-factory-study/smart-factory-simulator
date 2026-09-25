"""시계 주입 인터페이스와 timestamp 문자열 (docs/spec/02-server-core.md 6절, AGREEMENTS A-02)."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Protocol

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class Clock(Protocol):
    def wall_ns(self) -> int:
        """UTC epoch 나노초."""
        ...

    def mono(self) -> float:
        """경과 시간(초). 벽시계 조정과 무관하다."""
        ...

    async def sleep(self, seconds: float) -> None: ...


class SystemClock:
    """실제 시계: `time.time_ns()`, `time.monotonic()`, `asyncio.sleep`."""

    def wall_ns(self) -> int:
        return time.time_ns()

    def mono(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds))


def iso_ms(ns: int) -> str:
    """epoch ns → `YYYY-MM-DDTHH:MM:SS.sssZ`. 밀리초 미만은 버린다(반올림하지 않음)."""
    seconds, rem = divmod(ns, 1_000_000_000)
    dt = _EPOCH + timedelta(seconds=seconds)
    return f"{dt:%Y-%m-%dT%H:%M:%S}.{rem // 1_000_000:03d}Z"
