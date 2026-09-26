"""외부 발행 추상화 (docs/spec/02-server-core.md 2절). MQTT adapter(`mqtt/client.py`)가 구현한다."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class PublisherHooks:
    """루프 스레드에서 실행할 MQTT 이벤트 처리기."""

    on_connected: Callable[[], None]
    on_disconnected: Callable[[], None]
    on_control: Callable[[bytes, bool], None]


class Publisher(Protocol):
    connected: bool

    def start(self, loop: asyncio.AbstractEventLoop, hooks: PublisherHooks) -> None: ...

    def close(self) -> None: ...

    def publish_sensor(self, payload: dict[str, Any]) -> None: ...

    def publish_product(self, payload: dict[str, Any]) -> None: ...

    def publish_status(self, payload: dict[str, Any]) -> None: ...


class NullPublisher:
    """Broker 없이 기동할 때 쓰는 발행기. 모든 메시지를 버리고 `connected`는 항상 False다."""

    connected: bool = False

    def start(self, loop: asyncio.AbstractEventLoop, hooks: PublisherHooks) -> None:
        pass

    def close(self) -> None:
        pass

    def publish_sensor(self, payload: dict[str, Any]) -> None:
        pass

    def publish_product(self, payload: dict[str, Any]) -> None:
        pass

    def publish_status(self, payload: dict[str, Any]) -> None:
        pass
