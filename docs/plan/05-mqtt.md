# 05 MQTT 계획 (M3)

> 목적: SRV-6(MQTT adapter, 제어 수신, Docker 연동 테스트)의 PLAN 정의와 단계 개요.
> 읽어야 할 때: SRV-6을 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/05-mqtt.md`, `AGREEMENTS.md` A-01~A-06·A-11·A-12. server task 공통 규칙은 `02-server-core.md` 2절.

## 1. 요약

| task | 선행 | size | 내용 |
|---|---|---|---|
| SRV-6 | SRV-5 | M | `payloads.status/offline/parse_control`, `mqtt/client.py`, 제어 처리기 연결, 종료 순서, `test_mqtt_broker.py`(docker), Makefile `server-docker-test`, verify `server-docker` |

- `payloads.sensor`(SRV-2)와 `payloads.product`(SRV-5)는 이미 있다. 이 task가 A-03·A-06 형식 테스트를 `test_mqtt_payloads.py`에 모은다.
- 로컬 제어 처리기(`POST /api/conveyor`)는 SRV-4가 만든다. 이 task는 MQTT 수신을 같은 처리기에 연결한다(05 4절).
- Docker가 꺼져 있으면 연동 테스트는 실패한다(건너뛰지 않는다, 10 1절). 실행 전 `docker info`로 확인하고, 꺼져 있으면 H-1 문제로 멈춘다(`80-escalate.md` tool).
- 이 task부터 모든 task의 verify에 `server-docker`(약 1~1.5분, 추정)가 붙는다.

## 2. task

### SRV-6 MQTT adapter

```yaml
  - id: SRV-6
    milestone: M3
    type: feature
    title: MQTT adapter와 Conveyor Control 수신
    why: 센서·제품·라인 상태를 AGREEMENTS 형식으로 발행하고 STOP/START를 받아 즉시 적용해야 다른 Component와 연동된다 (A-01~A-06, A-11, A-12, D-08, D-09, C-02, C-05)
    depends_on: [SRV-5]
    scope: [server/**, config/**, Makefile, agent/config.yaml, docs/spec/05-mqtt.md, docs/spec/02-server-core.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: payloads.sensor/product/status/offline이 A-03·A-06·A-12 예시와 필드·형식이 같고, parse_control이 A-11의 정상·오류 입력마다 올바른 결과와 error 코드(retained_ignored 포함)를 낸다 (10 3.4절 단위)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_payloads.py server/tests/test_mqtt_payloads.py::test_parse_control_cases"}
      - id: A2
        text: Docker Mosquitto에 붙은 앱이 3초 동안 센서 30 ± 3개(각 1,000샘플, JSON 40 KB 미만, seq 연속, timestamp 100 ms 간격)를 발행하고, 새 구독자가 retained Line Status(online true)를 받으며, 상태 변화 없이 4초 동안 Line Status를 1초 ± 0.3초 간격으로 3개 이상 받는다 (C-02, D-48)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_broker.py::test_sensor_rate_and_size server/tests/test_mqtt_broker.py::test_retained_status_online server/tests/test_mqtt_broker.py::test_status_published_every_second"}
      - id: A3
        text: STOP 발행 뒤 0.5초 안에 Line Status가 STOPPED, motor_rpm 0, last_command.result APPLIED, 같은 command_id다. START → RUNNING, 같은 명령 반복 → NO_CHANGE (C-05)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_broker.py::test_stop_applied_within_half_second server/tests/test_mqtt_broker.py::test_start_and_repeat"}
      - id: A4
        text: 앱 시작 전 retained STOP은 적용되지 않고(RUNNING, error retained_ignored), 잘못된 JSON은 REJECTED invalid_json이다 (A-11)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_broker.py::test_retained_command_ignored server/tests/test_mqtt_broker.py::test_invalid_json_rejected"}
      - id: A5
        text: broker 컨테이너 재시작 뒤 15초 안에 재연결해 Line Status를 다시 발행하고, 정상 종료하면 retained Line Status가 {"schema_version":1,"online":false}다 (05 5절, 02 9절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_broker.py::test_reconnect_after_broker_restart server/tests/test_mqtt_broker.py::test_offline_on_shutdown"}
      - id: A6
        text: in_flight 제품을 업로드하면 Product Created를 QoS 1로 받는다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_mqtt_broker.py::test_product_created_qos1"}
      - id: A7
        text: 연동 테스트에 skip 경로가 없다(Docker를 못 쓰면 실패, 10 1절, D-09)
        check: {type: command, run: "test -f server/tests/test_mqtt_broker.py && ! grep -Eq 'pytest\\.skip|mark\\.skip|skipif|importorskip' server/tests/test_mqtt_broker.py server/tests/conftest.py"}
      - id: A8
        text: agent/config.yaml verify에 spec 10 4절의 server-docker 명령이 그대로 있고 통과한다
        check: {type: command, run: "python3 -c \"import sys, yaml; v = yaml.safe_load(open('agent/config.yaml'))['verify']; sys.exit(0 if {'name': 'server-docker', 'run': 'make server-docker-test'} in v else 1)\" && make server-docker-test"}
      - id: A9
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: M
```

단계 개요:
1. 설정 `mqtt` 나머지 키, `topics()`, QoS·retain 상수(A-01).
2. `payloads.py`: `status`, `offline`, `parse_control`(검증 순서 05 4절), 형식 테스트. → A1
3. `client.py`: 생성·LWT·재연결·대기열(05 1절), 콜백 → `call_soon_threadsafe`, 발행 규칙(3절), 끊긴 동안 센서 버림 수 로그.
4. 제어 수신을 SRV-4의 처리기에 연결(source `mqtt`), Line Status 즉시 발행 모음(`call_soon`), `mqtt_connected` 반영.
5. lifespan 종료 순서(02 9절: 작업 취소 → WS 1001 → offline retain → disconnect).
6. `conftest.py` broker fixture(D-09 명령, 할당 포트 읽기)와 `test_mqtt_broker.py`. → A2~A7
7. `Makefile` `server-docker-test`, `agent/config.yaml` `server-docker` → `validate.py --remote`. → A8, A9

읽을 spec: 05 전체, 02 1·9절, 06 3절(`/api/conveyor`), AGREEMENTS A-01~A-06·A-11·A-12, 10 3.4절, D-08·D-09·D-22.
