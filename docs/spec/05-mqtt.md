# 05 MQTT adapter

> 목적: MQTT client의 연결·발행·구독 동작과 `LineState` → Payload 변환, Conveyor Control 처리를 정한다. Topic과 Payload 형식은 `AGREEMENTS.md` A-01~A-06, A-11, A-12가 원본이다.
> 읽어야 할 때: `server/factory_simulator/mqtt/`, 제어 명령 처리, MQTT 연동 테스트.

## 1. client

- 라이브러리: paho-mqtt 2.1(`DECISIONS.md` D-08).
- 생성: `mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=mqtt.client_id, protocol=MQTTv311, clean_session=True)`.
- 설정 URL `mqtt.url`은 `mqtt://host:port`만 받는다(포트 생략 시 1883). 다른 scheme이면 설정 오류.
- 기동: `will_set(status_topic, {"schema_version":1,"online":false}, qos=1, retain=True)` → `reconnect_delay_set(mqtt.reconnect_min_s, mqtt.reconnect_max_s)` → `max_queued_messages_set(mqtt.max_queued)` → `connect_async(host, port, keepalive=mqtt.keepalive_s)` → `loop_start()`.
- paho 스레드의 콜백은 루프로 넘기기만 한다: `loop.call_soon_threadsafe(handler, …)`.
- 앱과의 연결(`DECISIONS.md` D-49): lifespan이 9절 7번에서 `start(loop, hooks)`를 부르고, 아래 표의 루프 쪽 일은 `hooks`가 한다. Line Status 발행(3절)은 앱 쪽 모듈(`line_status.py`)이 `publish_status`로 한다. 종료 때 `close()`가 offline 발행·disconnect를 하고, 그 뒤의 발행은 무시한다.

| 콜백 | 루프에서 하는 일 |
|---|---|
| `on_connect`(성공) | `subscribe(control_topic, qos=1)`, `mqtt_connected = true`, Line Status 즉시 발행, INFO 로그 |
| `on_connect`(실패 reason code) | WARNING 로그. paho가 재시도한다 |
| `on_disconnect` | `mqtt_connected = false`, WARNING 로그(정상 종료 중이면 INFO) |
| `on_message`(control topic) | 4절 처리 |

| 설정 키 | 기본값 |
|---|---|
| `mqtt.url` | `mqtt://localhost:1883` (환경 변수 `MQTT_URL`) |
| `mqtt.client_id` | `factory-simulator` |
| `mqtt.topic_prefix` | `factory` |
| `mqtt.keepalive_s` | 30 |
| `mqtt.reconnect_min_s` | 1 |
| `mqtt.reconnect_max_s` | 10 |
| `mqtt.max_queued` | 1000 |

## 2. Topic

`topics(prefix, sensor_id)`가 네 Topic을 만든다: `{prefix}/sensor/{sensor_id}/vibration`, `{prefix}/product/created`, `{prefix}/line/status`, `{prefix}/control/conveyor`. QoS·retain은 A-01 표 그대로 코드 상수로 둔다(설정 아님).

## 3. 발행

| 메서드 | Payload 생성 | 끊겨 있을 때 |
|---|---|---|
| `publish_sensor` | `payloads.sensor(...)`, A-03 | 발행하지 않고 버린다. 끊긴 동안 버린 개수를 재연결 때 WARNING 로그 한 줄로 |
| `publish_product` | `payloads.product(...)`, A-06 | QoS 1이라 paho 대기열에 들어가 재연결 뒤 전송된다. 대기열이 차면(`MQTT_ERR_QUEUE_SIZE`) ERROR 로그 |
| `publish_status` | `payloads.status(state, now)`, A-12 | 발행하지 않는다. 재연결 직후 즉시 발행으로 보충한다 |

- 직렬화: `json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`. 진동 배열은 `numpy.round(a, 4).tolist()`로 바꾼다. `-0.0`은 그대로 둔다.
- Line Status 발행 조건: `status` 주기 작업(1초)과, `LineState` 변경 필드에 `conveyor`, `fault_level`, `production_active`, `last_command` 중 하나가 있을 때. 같은 루프 턴에 여러 번 바뀌어도 한 번만 발행한다(`call_soon`으로 모음).
- `payloads.status`의 `products`는 `counters`와 `len(in_flight)`, `last_product_id`는 `recent_products[0]`(없으면 null).

## 4. Conveyor Control 처리

수신 메시지 하나를 루프에서 다음 순서로 처리한다.

1. `msg.retain`이 true → 적용하지 않고 `last_command = {command: null, command_id: null, source: "mqtt", received_at, result: "REJECTED", reason: null, error: "retained_ignored"}`.
2. UTF-8 JSON 객체가 아니면 `REJECTED`, `error: "invalid_json"`.
3. 필드 검증(A-11 표). 실패하면 `REJECTED`, `error`는 첫 실패 사유: `unsupported_schema_version`, `invalid_command`, `invalid_command_id`, `invalid_timestamp`, `invalid_reason`. 검증을 통과한 필드 값은 `last_command`에 남긴다.
4. `LineState.apply_command(command)` → `APPLIED` 또는 `NO_CHANGE`.
5. `last_command` 갱신 → Line Status 즉시 발행(3절). 로그: 적용은 INFO, 거부는 WARNING(payload 앞 200바이트 포함).

- 같은 처리기를 `POST /api/conveyor`가 부른다. 이때 `source: "local"`, `command_id`는 `local-` + UUID4 16진수 12자리, `timestamp` 검증은 건너뛴다.
- `STOP`의 효과는 상태 전이로 모두 따라온다: `motor_rpm = 0` → 명령 뒤에 시작하는 첫 chunk부터 반영(샘플 시각 기준 최대 0.1초, `03-vibration.md` 5절), `production_active = false` → 라인 시계·투입 정지, WebSocket `state` 즉시 전송.

## 5. 연결 상태와 재연결

- Broker가 기동 때 없거나 도중에 끊겨도 프로세스는 계속 돈다. paho가 1초부터 10초까지 늘려 가며 재연결한다.
- 끊긴 동안: 센서 버림, 제품 이벤트 대기열, 상태 미발행. 화면 상단에 MQTT 끊김 표시(`07-web.md` 8절, `state.mqtt_connected`).
- 비정상 종료(프로세스 kill, 네트워크 단절)는 broker가 LWT로 `online: false`를 retain 발행한다. 정상 종료는 `02-server-core.md` 9절 순서로 직접 발행한다.
- clean session이므로 끊긴 동안의 제어 명령은 받지 못한다(Shared 12절 범위 밖).

## 6. 구현 규칙

- `payloads.py`는 순수 함수다: `sensor(sensor_id, ts, seq, fs, rpm, temp, xyz) -> dict`, `product(id, ts, path) -> dict`, `status(state_snapshot, ts) -> dict`, `offline() -> dict`, `parse_control(raw: bytes, retain: bool) -> ControlCommand | Rejection`.
- `client.py`만 paho를 import한다. 테스트는 `payloads.py`를 단위 테스트하고, `client.py`는 Docker broker로 연동 테스트한다(`10-verification.md` 3.4절).
