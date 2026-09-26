"""paho MQTT 3.1.1 발행·구독 adapter (docs/spec/05-mqtt.md 1·3·5절, DECISIONS D-08·D-49).

앱 코드에서 paho를 import하는 곳은 이 모듈뿐이다.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import paho.mqtt.client as mqtt

from factory_simulator.config import Config
from factory_simulator.mqtt import payloads
from factory_simulator.publisher import PublisherHooks

log = logging.getLogger(__name__)


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class MqttClient:
    """paho 콜백의 앱 작업을 asyncio 루프로 넘긴다."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.topics = payloads.topics(config.mqtt.topic_prefix, config.motor.sensor_id)
        self._client: mqtt.Client | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._hooks: PublisherHooks | None = None
        self._closing = False
        self._dropped_sensors = 0

    @property
    def connected(self) -> bool:
        return not self._closing and self._client is not None and self._client.is_connected()

    def start(self, loop: asyncio.AbstractEventLoop, hooks: PublisherHooks) -> None:
        """설정 순서대로 연결을 예약하고 네트워크 스레드를 시작한다."""
        if self._client is not None or self._closing:
            raise RuntimeError("MQTT client는 한 번만 시작할 수 있다")
        self._loop, self._hooks = loop, hooks
        client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                             client_id=self.config.mqtt.client_id,
                             protocol=mqtt.MQTTv311, clean_session=True)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_connect_fail = self._on_connect_fail
        client.on_message = self._on_message
        client.will_set(self.topics.status, _json_bytes(payloads.offline()),
                        qos=payloads.STATUS_QOS, retain=payloads.STATUS_RETAIN)
        client.reconnect_delay_set(self.config.mqtt.reconnect_min_s, self.config.mqtt.reconnect_max_s)
        client.max_queued_messages_set(self.config.mqtt.max_queued)
        self._client = client
        client.connect_async(self.config.mqtt.host, self.config.mqtt.port,
                             keepalive=self.config.mqtt.keepalive_s)
        client.loop_start()

    def _dispatch(self, callback: Any, *args: Any) -> None:
        if self._loop is not None and not self._closing:
            try:
                self._loop.call_soon_threadsafe(callback, *args)
            except RuntimeError:
                pass  # 종료된 루프에는 전달하지 않는다.

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any,
                    reason_code: Any, properties: Any) -> None:
        if reason_code.is_failure:
            log.warning("MQTT 연결 실패: %s", reason_code)
            return
        client.subscribe(self.topics.control, qos=payloads.CONTROL_QOS)
        log.info("MQTT 연결: %s", self.config.mqtt.url)
        if self._dropped_sensors:
            log.warning("MQTT 연결 중 센서 메시지 %d개 버림", self._dropped_sensors)
            self._dropped_sensors = 0
        if self._hooks is not None:
            self._dispatch(self._hooks.on_connected)

    def _on_connect_fail(self, client: mqtt.Client, userdata: Any) -> None:
        # TCP 연결 자체가 실패한 경우. paho가 reconnect_delay_set 간격으로 다시 시도한다.
        log.warning("MQTT 연결 실패: broker %s에 닿지 않음", self.config.mqtt.url)

    def _on_disconnect(self, client: mqtt.Client, userdata: Any, flags: Any,
                       reason_code: Any, properties: Any) -> None:
        log.log(logging.INFO if self._closing else logging.WARNING, "MQTT 연결 끊김: %s", reason_code)
        if self._hooks is not None:
            self._dispatch(self._hooks.on_disconnected)

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        if msg.topic == self.topics.control and self._hooks is not None:
            self._dispatch(self._hooks.on_control, bytes(msg.payload), bool(msg.retain))

    def publish_sensor(self, payload: dict[str, Any]) -> None:
        if self._closing:
            return
        if not self.connected:
            self._dropped_sensors += 1
            return
        assert self._client is not None
        self._client.publish(self.topics.sensor, _json_bytes(payload),
                             qos=payloads.SENSOR_QOS, retain=payloads.SENSOR_RETAIN)

    def publish_product(self, payload: dict[str, Any]) -> None:
        if self._closing:
            return
        try:
            if self._client is None:
                log.error("MQTT 제품 발행 전 client 미시작")
                return
            info = self._client.publish(self.topics.product, _json_bytes(payload),
                                        qos=payloads.PRODUCT_QOS, retain=payloads.PRODUCT_RETAIN)
            if info.rc == mqtt.MQTT_ERR_QUEUE_SIZE:
                log.error("MQTT 제품 대기열 가득 참")
            elif info.rc not in (mqtt.MQTT_ERR_SUCCESS, mqtt.MQTT_ERR_NO_CONN):
                log.error("MQTT 제품 발행 실패: rc=%s", info.rc)
        except Exception:
            log.exception("MQTT 제품 발행 실패")

    def publish_status(self, payload: dict[str, Any]) -> None:
        if self.connected:
            assert self._client is not None
            self._client.publish(self.topics.status, _json_bytes(payload),
                                 qos=payloads.STATUS_QOS, retain=payloads.STATUS_RETAIN)

    def close(self, timeout_s: float = 1.0) -> None:
        """offline retain 발행을 기다린 뒤 네트워크 스레드를 멈춘다."""
        if self._closing:
            return
        client = self._client
        was_connected = self.connected
        self._closing = True
        if client is None:
            return
        try:
            if was_connected:
                info = client.publish(self.topics.status, _json_bytes(payloads.offline()),
                                      qos=payloads.STATUS_QOS, retain=payloads.STATUS_RETAIN)
                if info.rc == mqtt.MQTT_ERR_SUCCESS:
                    try:
                        info.wait_for_publish(timeout=timeout_s)
                    except (RuntimeError, ValueError):
                        log.warning("MQTT offline 발행 확인 실패")
                else:
                    log.warning("MQTT offline 발행 실패: rc=%s", info.rc)
        finally:
            client.disconnect()
            client.loop_stop()
