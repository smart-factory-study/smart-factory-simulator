"""루프 소유의 MQTT 연결 상태와 Line Status 발행 (docs/spec/05-mqtt.md 1·3·4절, DECISIONS D-49)."""

from __future__ import annotations

import asyncio

from factory_simulator import control
from factory_simulator.clock import Clock, iso_ms
from factory_simulator.config import Config
from factory_simulator.mqtt import payloads
from factory_simulator.publisher import Publisher, PublisherHooks
from factory_simulator.state import LineState

_STATUS_FIELDS = frozenset({"conveyor", "fault_level", "production_active", "last_command"})


class LineLink:
    """상태 변경을 한 루프 턴에 한 번 모아 발행한다."""

    def __init__(self, config: Config, state: LineState, publisher: Publisher,
                 clock: Clock, loop: asyncio.AbstractEventLoop) -> None:
        self.config = config
        self.state = state
        self.publisher = publisher
        self.clock = clock
        self.loop = loop
        self.closed = False
        self._pending = False
        state.add_listener(self._changed)

    @property
    def hooks(self) -> PublisherHooks:
        return PublisherHooks(self.on_connected, self.on_disconnected, self.on_control)

    def _changed(self, changed: frozenset[str]) -> None:
        if not self.closed and changed & _STATUS_FIELDS and not self._pending:
            self._pending = True
            self.loop.call_soon(self._flush)

    def _flush(self) -> None:
        self._pending = False
        self.publish_now()

    def publish_now(self) -> None:
        """현재 상태와 발행 직전 시각으로 Line Status를 보낸다."""
        if not self.closed:
            snapshot = payloads.status_snapshot(self.state, self.config.motor.sensor_id)
            self.publisher.publish_status(payloads.status(snapshot, iso_ms(self.clock.wall_ns())))

    def on_connected(self) -> None:
        if not self.closed:
            self.state.set_mqtt_connected(True)
            self.publish_now()

    def on_disconnected(self) -> None:
        if not self.closed:
            self.state.set_mqtt_connected(False)

    def on_control(self, raw: bytes, retain: bool) -> None:
        if not self.closed:
            control.handle_mqtt_message(self.state, self.clock, raw, retain)

    def close(self) -> None:
        self.closed = True
        self.state.remove_listener(self._changed)
