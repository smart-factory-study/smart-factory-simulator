"""외부 발행 추상화 (docs/spec/02-server-core.md 2절). MQTT adapter(`mqtt/client.py`)가 구현한다."""

from __future__ import annotations

from typing import Any, Protocol


class Publisher(Protocol):
    connected: bool

    def publish_sensor(self, payload: dict[str, Any]) -> None: ...

    def publish_product(self, payload: dict[str, Any]) -> None: ...

    def publish_status(self, payload: dict[str, Any]) -> None: ...


class NullPublisher:
    """Broker 없이 기동할 때 쓰는 발행기. 모든 메시지를 버리고 `connected`는 항상 False다."""

    connected: bool = False

    def publish_sensor(self, payload: dict[str, Any]) -> None:
        pass

    def publish_product(self, payload: dict[str, Any]) -> None:
        pass

    def publish_status(self, payload: dict[str, Any]) -> None:
        pass
