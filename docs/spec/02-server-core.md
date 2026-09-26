# 02 server 코어

> 목적: server 프로세스의 구조, `LineState`와 상태 전이, 라인 시계, 시계·timestamp, 설정 로딩, 수명 주기, 모듈 배치를 정한다.
> 읽어야 할 때: `server/`의 어떤 task든 먼저. 진동·제품·MQTT·API 세부는 03~06.

## 1. 프로세스 구조

- Python 3.12 프로세스 하나, asyncio 이벤트 루프 하나(uvicorn 기본 루프, uvloop 없음). FastAPI 앱이 HTTP·WebSocket을 받는다.
- 스레드는 paho-mqtt 네트워크 스레드 하나만 추가된다. 그 스레드는 `LineState`를 만지지 않고, 받은 메시지를 `loop.call_soon_threadsafe`로 루프에 넘긴다(`05-mqtt.md`).
- `LineState`는 이벤트 루프 스레드에서만 바꾼다. 잠금이 없다.
- 주기 작업 세 개(7절)를 lifespan에서 `asyncio.create_task`로 띄운다.
- 실행 진입점: `python -m factory_simulator serve` (interactive 모드), `python -m factory_simulator dataset-pdm …`(`08-dataset-pdm.md`). `serve`는 `uvicorn.Server`를 코드에서 만들어 실행한다(host·port는 설정).

## 2. 모듈 배치와 의존 방향

```text
server/
├─ pyproject.toml                 # 패키지 메타데이터, pytest 설정(마커 docker, pythonpath ".")
├─ requirements.txt               # 런타임 의존 (== 고정)
├─ requirements-dev.txt           # -r requirements.txt + pytest, httpx
├─ factory_simulator/
│  ├─ __main__.py                 # CLI: serve | dataset-pdm
│  ├─ config.py                   # pydantic 설정 모델, 로딩·병합·환경 변수
│  ├─ clock.py                    # UTC 시각, ISO 문자열, 시계 주입 인터페이스
│  ├─ seeds.py                    # splitmix64, 난수 스트림 생성
│  ├─ publisher.py                # Publisher 프로토콜, NullPublisher(MQTT adapter 전까지 serve가 쓴다)
│  ├─ state.py                    # LineState, 상태 전이, 변경 알림
│  ├─ control.py                  # 제어 명령 공통 처리(05 4절): 로컬 HTTP와 MQTT가 같이 쓴다
│  ├─ vibration/
│  │  ├─ model.py                 # 순수 함수·클래스: severity, 신호 생성, 온도 (I/O 없음)
│  │  └─ loop.py                  # chunk 생성 주기 작업
│  ├─ products/
│  │  ├─ draw.py                  # 순수 함수: 불량 추첨, 결함 파라미터
│  │  ├─ scheduler.py             # 투입·만료 (LineState 사용, I/O 없음)
│  │  ├─ ids.py                   # product_id 형식, 기동 시 순번 탐색
│  │  ├─ storage.py               # tmp → rename
│  │  ├─ ground_truth.py          # JSONL 기록
│  │  └─ service.py               # 업로드 처리 순서(04 7절)
│  ├─ mqtt/
│  │  ├─ payloads.py              # 순수 함수: 상태·chunk → dict, 제어 메시지 검증
│  │  └─ client.py                # paho adapter, Publisher 프로토콜 구현
│  ├─ api/
│  │  ├─ http.py                  # HTTP 라우트
│  │  └─ ws.py                    # WebSocket, 렌더러 세션
│  ├─ app.py                      # create_app(config, publisher, clock): 조립과 lifespan
│  └─ datasets/pdm.py             # dataset-pdm
└─ tests/
```

의존 방향(화살표는 import):

```text
app, __main__ → api, mqtt/client, datasets, vibration/loop
api, mqtt/client → control
api, mqtt/client, vibration/loop, products/service, control → state, products/*, mqtt/payloads
state, products/scheduler → products/draw, vibration/model, clock, config
vibration/model, products/draw, mqtt/payloads → seeds (numpy, 표준 라이브러리만)
```

- `vibration/model.py`, `products/draw.py`, `mqtt/payloads.py`는 I/O·시계·전역 상태가 없다. interactive와 dataset-pdm이 같은 코드를 쓴다.
- 외부로 나가는 발행은 `Publisher` 프로토콜(`publisher.py`, 의존 없음) 하나로 추상화한다: `publish_sensor(payload: dict)`, `publish_product(payload: dict)`, `publish_status(payload: dict)`, `connected: bool`, 수명 주기 `start(loop, hooks)`·`close()`(`DECISIONS.md` D-49). `hooks`의 `on_connected`, `on_disconnected`, `on_control(raw, retain)`은 루프 스레드에서 불린다. 테스트는 받은 호출을 목록에 쌓는 가짜를 쓴다.
- 시계는 `Clock` 프로토콜로 주입한다: `wall_ns() -> int`(UTC epoch ns), `mono() -> float`(초), `async sleep(seconds)`. 테스트는 수동으로 진행하는 가짜 시계를 쓴다.

## 3. `LineState`

| 필드 | 형식 | 초기값 | 바꾸는 주체 |
|---|---|---|---|
| `conveyor` | `RUNNING` \| `STOPPED` | `line.initial_conveyor` | 제어 명령(MQTT, 로컬 HTTP) |
| `fault_level` | int 0~10 | `line.initial_fault_level` | WebSocket `fault_level.set`, `PUT /api/fault-level` |
| `severity` | float | 파생 `s(fault_level)` (`03-vibration.md` 1절) | 파생 |
| `defect_probability` | float | 파생 `p(severity)` (`04-products.md` 3절) | 파생 |
| `motor_rpm` | float | 파생: `RUNNING`이면 `motor.rpm`, 아니면 0.0 | 파생 |
| `renderer_session` | str \| None | None | WebSocket 연결·끊김 |
| `renderer_visible` | bool | false | WebSocket `visibility` |
| `production_active` | bool | 파생: `conveyor == RUNNING` 이고 `renderer_session`이 있고 `renderer_visible` | 파생 |
| `line_time` | float(초) | 0.0 | 라인 시계(5절) |
| `next_spawn_at` | float(초) | 0.0 | 스케줄러 |
| `product_seq` | int | 기동 시 탐색값(`04-products.md` 6절) | 스케줄러 |
| `in_flight` | dict[`product_id`, `InFlight`] | {} | 스케줄러, 업로드, 만료, 렌더러 교체 |
| `counters` | `spawned`, `created`, `expired` (int) | 0 | 스케줄러, 업로드 |
| `recent_products` | 최대 6개, 최신이 앞 | [] | 업로드 |
| `last_command` | dict \| None | None | 제어 명령 |
| `mqtt_connected` | bool | false | MQTT adapter |

`InFlight`: `product_id`, `spawn_line_time`, `spawned_at`(ISO), `fault_level`, `severity`, `defect_probability`, `defect`(dict \| None, `04-products.md` 4절), `render_seed`(int).

변경 알림: 상태를 바꾸는 메서드는 바뀐 필드 이름 집합을 돌려주고, `LineState`는 등록된 listener(WebSocket broadcaster, Line Status publisher)에 그 집합을 넘긴다. listener는 동기 함수이고 I/O는 자기 쪽 대기열로 미룬다.

## 4. 상태 전이

| 이벤트 | 처리 |
|---|---|
| `set_fault_level(v)` | 정수 0~10이 아니면 `ValueError`(호출자가 오류 응답). 같으면 변화 없음 |
| `apply_command(cmd, meta)` | `STOP`: `conveyor = STOPPED`. `START`: `RUNNING`. 결과 `APPLIED` 또는 `NO_CHANGE`를 `last_command`에 기록(`05-mqtt.md` 4절) |
| `renderer_connect(sid)` | 이전 렌더러가 있으면 그 연결에 `superseded`를 보내고 닫는다. `renderer_session = sid`, `renderer_visible = false`, `in_flight`를 비운다(Product Created 없음, `expired`에 세지 않음), `next_spawn_at = line_time` |
| `renderer_disconnect(sid)` | `sid == renderer_session`일 때만 `renderer_session = None`, `renderer_visible = false`, `in_flight`를 비운다. 아니면 무시 |
| `set_visibility(sid, visible)` | `sid`가 현재 렌더러일 때만 반영 |
| `tick(dt)` | 5절 |
| `product_stored(id, …)` | `04-products.md` 7절 |

- `STOPPED`에서는 투입하지 않고 `line_time`이 멈추므로 칩도 멈춘다. `RUNNING`이 되면 이어서 흐른다.
- 브라우저가 없거나 숨겨져도 진동 생성과 Line Status 발행은 계속한다.

## 5. 라인 시계

`line_time`은 **생산이 활성인 동안만 흐르는 초 단위 시계**다. 칩 위치, 투입 주기, 만료가 모두 이 시계를 쓴다(`DECISIONS.md` D-12).

- tick 작업이 `line.tick_s`(기본 0.05초)마다 `dt = mono() − 이전 mono()`를 구하고, `production_active`면 `line_time += dt`. 상한을 두지 않는다(루프가 막혔던 시간도 web의 실제 경과와 같게 흐른다).
- `production_active`가 바뀌는 순간 즉시 `state`를 보낸다(web이 칩을 멈추거나 다시 움직인다).
- 투입: `while production_active and line_time >= next_spawn_at:` 제품 하나를 `spawn_line_time = next_spawn_at`으로 발급하고 `next_spawn_at += line.spawn_period_s`. 늦게 처리돼도 예정 시각이 기록되어 칩 간격이 유지된다.
- 렌더러가 새로 붙으면 `next_spawn_at = line_time`이므로 곧바로 첫 칩이 나온다. 그래서 활성 300초에 150건이다(0, 2, …, 298초).
- 만료: `line_time − spawn_line_time > line.inflight_timeout_s`인 `in_flight` 항목을 지운다(`04-products.md` 5절).
- `line_time`은 프로세스 기동 후 0부터이며 저장하지 않는다.

| 설정 키 | 기본값 | 의미 |
|---|---|---|
| `line.initial_conveyor` | `RUNNING` | 기동 시 상태 |
| `line.initial_fault_level` | 0 | 기동 시 Fault Level |
| `line.spawn_period_s` | 2.0 | 투입 주기(분당 30개) |
| `line.belt_speed_mps` | 0.15 | 벨트 속도. web이 `hello`로 받는다 |
| `line.inflight_timeout_s` | 60.0 | 만료(`04-products.md` 5절) |
| `line.status_period_s` | 1.0 | Line Status·`state` 주기 |
| `line.tick_s` | 0.05 | tick 작업 주기 |

## 6. 시계와 timestamp

- 벽시계는 `time.time_ns()`, 경과 시간은 `time.monotonic()`이다. 둘 다 `Clock`으로만 읽는다.
- 문자열: `iso_ms(ns) -> "YYYY-MM-DDTHH:MM:SS.sssZ"`. 밀리초 미만은 버린다(`AGREEMENTS.md` A-02).
- 어떤 시각을 쓰는지:

| 값 | 시각 |
|---|---|
| Sensor `timestamp` | 샘플 시계(`03-vibration.md` 5절) |
| Product `timestamp` | 업로드 요청 처리를 시작한 순간의 `wall_ns()` |
| Ground Truth `spawned_at` | 투입 처리 순간의 `wall_ns()` |
| Line Status `timestamp` | 발행 직전 |
| `last_command.received_at` | 명령 처리 순간 |

## 7. 주기 작업

| 작업 | 주기 | 하는 일 |
|---|---|---|
| tick | `line.tick_s` 0.05초 | 라인 시계, 투입, 만료 |
| vibration | chunk 0.1초, 절대 목표 시각 | `03-vibration.md` 5절 |
| status | `line.status_period_s` 1.0초, 절대 목표 시각 | Line Status 발행, WebSocket `state` 보내기(heartbeat) |

- 절대 목표 시각: k번째 실행의 목표를 `시작 mono + k × 주기`로 두고 그때까지 `sleep`한다. 이미 지났으면 바로 실행한다.
- 작업 안의 예외는 로그를 남기고 다음 주기로 넘어간다. 작업이 죽지 않는다.

## 8. 설정 로딩

순서: `config/default.yaml` 읽기 → `FSIM_CONFIG`가 있으면 그 YAML을 깊은 병합(딕셔너리는 재귀 병합, 리스트·값은 교체) → 환경 변수 덮어쓰기(`09-runtime.md` 3절) → pydantic 모델 검증.

- 모든 모델은 `extra="forbid"`. 모르는 키, 범위를 벗어난 값이면 기동을 멈추고 키 경로를 오류로 출력한다(종료 코드 2).
- `config/default.yaml`의 위치: 환경 변수 `FSIM_DEFAULT_CONFIG`가 있으면 그 경로, 없으면 저장소 루트의 `config/default.yaml`(`server/factory_simulator/`에서 두 단계 위). 컨테이너는 `/app/config/default.yaml`.
- 설정 절의 원본 문서는 `09-runtime.md` 1절 표에 있다.
- 병합이 끝난 설정의 JSON(키 정렬)의 sha256을 `config_sha256`으로 로그와 dataset manifest에 남긴다. 대상은 환경 변수까지 반영해 검증한 모델의 값(`model_dump(mode="json")`, 상대 경로를 저장소 루트로 바꾸기 전)이고, 직렬화는 `json.dumps(…, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`의 UTF-8이다. 그래서 같은 값이면 출처(파일, 환경 변수 문자열)와 checkout 위치가 달라도 같다.

## 9. 수명 주기

기동:
1. 설정 로드, 로그 설정.
2. `IMAGE_ROOT/products/`, `IMAGE_ROOT/ground_truth/`를 만든다(있으면 그대로).
3. `products/.P-*.jpg.tmp`를 지운다(이전 실행의 잔여).
4. `product_seq`를 탐색한다(`04-products.md` 6절).
5. `ground_truth/products.jsonl`의 끝을 정리하고 연다(`04-products.md` 8절).
6. `LineState` 생성, listener 등록.
7. MQTT adapter 시작(`connect_async`, `loop_start`). Broker가 없어도 기동을 계속한다.
8. 주기 작업 세 개 시작. 로그 한 줄: 모드, 포트, Broker URL, `IMAGE_ROOT`, seed, `config_sha256`.

종료(SIGINT·SIGTERM → uvicorn lifespan 종료):
1. 주기 작업 취소.
2. WebSocket 연결을 코드 1001로 닫는다.
3. Line Status `{"schema_version":1,"online":false}`를 retain으로 발행하고 최대 1초 기다린 뒤 disconnect, `loop_stop`.

## 10. 로그

`DECISIONS.md` D-35. 이벤트별 레벨:

| 이벤트 | 레벨 |
|---|---|
| 기동·종료, 렌더러 연결·교체·끊김, 명령 적용 | INFO |
| MQTT 연결 끊김·재연결, 명령 거부, 업로드 거부, `in_flight` 만료, chunk 건너뜀 | WARNING |
| 저장 실패, 주기 작업 예외 | ERROR |
