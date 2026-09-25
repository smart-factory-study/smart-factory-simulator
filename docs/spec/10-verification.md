# 10 검증

> 목적: 영역별 테스트 전략, `agent/config.yaml` `verify`에 넣을 명령과 시점, 끝에 사람이 할 수동 확인 목록을 정한다.
> 읽어야 할 때: 모든 구현 task의 acceptance를 정할 때, verify를 추가할 때, 사람 task(HUM-1, HUM-2).

## 1. 원칙

- task acceptance는 `command`·`artifact`·`metric`만 쓴다. 사람 확인은 5절 목록으로 모아 M6의 사람 task에서 한 번 한다(`DECISIONS.md` D-03).
- 시간이 걸리는 성질(5분 150건, 샘플 시계 드리프트, 만료)은 가짜 시계로 빠르게 확인한다. 실제 시간을 기다리는 테스트는 smoke 한 개(약 1분)뿐이다.
- 무작위 결과는 seed를 고정하고, 통계 검사는 ±4σ 범위로 둔다(거짓 실패 확률 1e-4 미만).
- Docker·네트워크가 없으면 해당 테스트는 **실패**한다. 건너뛰어 통과로 만들지 않는다.
- 테스트 안에서만 numpy FFT를 쓴다. 런타임 분석 기능이 아니다.

## 2. 도구와 `Makefile`

저장소 루트 `Makefile`(SRV-1이 만들고 각 task가 대상을 추가한다):

| 대상 | 하는 일 |
|---|---|
| `venv` | `server/.venv/.installed` stamp가 `server/requirements*.txt`보다 오래됐거나 없으면 `python3 -m venv server/.venv && server/.venv/bin/python -m pip install -q --disable-pip-version-check -r server/requirements-dev.txt && touch server/.venv/.installed` |
| `server-test` | `venv` 후 `server/.venv/bin/python -m pytest -q -m "not docker" server/tests` |
| `server-docker-test` | `venv` 후 `server/.venv/bin/python -m pytest -q -m docker server/tests` |
| `web-install` | `web/node_modules/.installed`가 `web/package-lock.json`보다 오래됐거나 없으면 `cd web && npm ci --no-audit --no-fund && touch node_modules/.installed` |
| `web-check` | `web-install` 후 `cd web && npm run typecheck && npm test && npm run build` |
| `web-build` | `web-install` 후 `cd web && npm run build` |
| `smoke` | `venv` 후 `server/.venv/bin/python scripts/smoke.py` |

- pytest 설정은 `server/pyproject.toml`의 `[tool.pytest.ini_options]`: `pythonpath = ["."]`, `markers = ["docker: Docker로 Mosquitto를 띄우는 연동 테스트"]`, `testpaths = ["tests"]`. 비동기 테스트는 `@pytest.mark.anyio`(`DECISIONS.md` D-07).
- 공용 fixture(`server/tests/conftest.py`): `FakeClock`(`wall_ns`, `mono`, `sleep`이 즉시 시간을 진행), `FakePublisher`(호출을 `(kind, payload)` 목록으로 저장), `tmp_image_root`, `app_client`(FastAPI `TestClient`와 가짜들로 만든 앱).

## 3. 영역별 테스트

### 3.1 코어 (`server/tests/test_config.py`, `test_clock.py`, `test_state.py`, `test_line_clock.py`)

- 설정: 기본값 로드, overlay 깊은 병합, 환경 변수 우선, 모르는 키·범위 밖 값이 키 경로와 함께 오류.
- `iso_ms`: 밀리초 3자리, 버림(…999.9 ms가 다음 초로 올라가지 않음), `Z` 접미사, A-02 정규식.
- 상태 전이: `production_active` 파생, 렌더러 교체 시 `in_flight` 비움, 이전 세션의 늦은 끊김이 새 렌더러를 지우지 않음, 현재 렌더러가 아닌 세션의 `visibility` 무시.
- 라인 시계(가짜 시계, tick 0.05초): 활성 300초에 투입 150건(C-03). 모든 `spawn_line_time` 간격이 정확히 2.0. STOP·숨김 동안 `line_time`과 투입이 멈추고 재개 후 이어짐. tick이 1초 늦어도 칩 예정 시각이 밀리지 않음. 만료는 `line_time` 60초 기준(STOP 중 벽시계 120초가 지나도 만료되지 않음).

### 3.2 진동 (`test_vibration_model.py`, `test_vibration_loop.py`)

- `s(f)` 표(`03-vibration.md` 1절) 소수 4자리 일치, f에 대해 단조 증가.
- chunk 불변성: `generate(0, 2000)` = `generate(0,1000)` + `generate(1000,1000)`(새 인스턴스), `atol 1e-9`.
- 결정성: 같은 seed 같은 결과, 다른 seed 다른 결과.
- rpm 0: |평균 x| < 0.003 g (평균의 절댓값. 표준편차 0.01이면 평균 |x|는 약 0.008이라 두 조건이 함께 성립하지 않는다), 표준편차가 `noise_g`의 ±10%.
- f = 0, 2, …, 10(1초씩): x축 RMS가 단조 증가. f=10의 Kurtosis가 f=0보다 1 이상 크다.
- 스펙트럼(1초, fs 10 kHz): f=5에서 30 Hz와 60 Hz가 각각 주변 ±5 Hz 중앙값의 10배 이상.
- 포락 스펙트럼(y축 1초, 2.8~3.6 kHz 대역 통과 후 해석 신호 크기의 진폭 스펙트럼, 테스트 안에서 FFT로 구현). BPFO 진폭 = BPFO ±1 Hz 구간의 최댓값. f = 0, 2, …, 10에서 이 값이 순증가한다(C-06). f=10에서 20~300 Hz 중앙값의 10배 이상, f=0에서는 3배 미만.
- 상태 스냅숏(D-36): chunk 구간 도중에 Fault Level을 바꾸면 그 chunk는 이전 `s`, 다음 chunk부터 새 `s`로 만들어진다(가짜 시계, 모델 호출 인자로 확인).
- 온도: f=10 가동으로 5τ(300초) 뒤 55.0 ± 0.3 °C, STOPPED 5τ 뒤 25.0 ± 0.3 °C.
- 루프(가짜 시계, C-07): 반복마다 0~5 ms 무작위 지연을 넣어 300초 동안 3,000 chunk, 모든 발행 시각이 `timestamp + 0.1초` 이상 `+ 0.2초` 미만, `seq` 0~2999 연속, timestamp가 100 ms 격자. 가짜 시계를 5초 건너뛰면 WARNING 한 번과 `seq`가 50 증가.
- 성능: chunk 하나 생성 평균 5 ms 이하(100회 평균, `metric` 대신 assert).

### 3.3 제품과 API (`test_products_draw.py`, `test_products_ids.py`, `test_upload.py`, `test_ws.py`, `test_http.py`)

- `p(s)` 표(`04-products.md` 3절) 일치.
- 추첨: s = 0.7482에서 200,000개의 불량 비율이 `p ± 4σ`. 불량 중 유형 비율이 각 1/3 ± 4σ. 모든 파라미터가 범위 안이고 반폭이 칩 윗면 안(margin 포함).
- 결정성: `(seed, product_seq)`가 같으면 같은 `defect`와 `render_seed`.
- ID 탐색: `products/`에 `P-00000007.jpg`, `.P-00000009.jpg.tmp`, `readme.txt`가 있으면 다음 발급 `P-00000008`, tmp는 지워짐.
- 업로드 순서(C-04): `FakePublisher.publish_product`가 불릴 때 최종 파일이 있고 Ground Truth 마지막 줄이 그 제품이며 tmp 파일이 없음을 그 안에서 확인한다.
- 업로드 오류: `06-internal-api.md` 3절 표의 각 코드가 해당 입력에서 나온다. 실패 뒤 `in_flight`가 남아 있다(storage_error 제외).
- Ground Truth 쓰기 실패(D-37, 쓰기를 실패하게 만든 가짜): 500 `storage_error`, 최종 이미지 없음, `publish_product` 호출 없음, `products.jsonl` 크기가 쓰기 전과 같음.
- Ground Truth 끝 정리: 마지막 줄이 `\n` 없이 잘린 `products.jsonl`로 기동한 뒤 업로드하면 파일의 모든 줄이 JSON으로 읽히고 새 제품 줄이 마지막이다.
- Payload 검사: Product Created에 A-06 네 필드만 있고 A-08 Ground Truth 필드 이름(`defect`, `defect_type`, `bbox`, `fault_level`, `severity`, …)이 없다. `product_id` 정규식, timestamp 정규식.
- WebSocket: 연결 → `hello`, `state` 순서. `visibility visible` 직후 첫 `product.spawn`, 가짜 시계로 2초 뒤 두 번째. 두 번째 연결 → 첫 연결이 `superseded` 받고 4001로 닫힘. `hidden`이면 투입 멈춤. 잘못된 메시지에 `error`.
- HTTP: `/healthz`, `/api/state`, `PUT /api/fault-level`(범위 오류 422), `POST /api/conveyor`(`source: local`), 이미지 GET(404, 400), `web_dist` 없음 503.

### 3.4 MQTT (`test_mqtt_payloads.py`는 단위, `test_mqtt_broker.py`는 `@pytest.mark.docker`)

- 단위: `payloads.sensor/product/status/offline`이 A-03·A-06·A-12의 필드·형식과 같다(예시 JSON을 테스트 데이터로 둔다). `parse_control`이 A-11의 정상·오류 입력마다 올바른 결과와 `error` 코드.
- 연동(Docker `eclipse-mosquitto:2.1.2-alpine`, `DECISIONS.md` D-09): 가짜 시계가 아닌 실제 시계로 앱을 띄운다.
  - 3초 동안 센서 30 ± 3개, 각 1,000샘플, JSON 크기 40 KB 미만, `seq` 연속, `timestamp` 100 ms 간격.
  - 새 구독자가 retained Line Status(`online: true`)를 받는다.
  - 상태 변화 없이 4초 동안 Line Status를 1초 ± 0.3초 간격으로 3개 이상 받는다(C-02 "1초마다", `DECISIONS.md` D-48).
  - STOP 발행 → 0.5초 안에 Line Status `STOPPED`, `motor_rpm 0`, `last_command.result APPLIED`, 같은 `command_id`(C-05). START → `RUNNING`. 같은 명령 반복 → `NO_CHANGE`.
  - 앱 시작 전에 retained STOP을 발행해 둠 → 앱은 `RUNNING` 유지, `last_command.error == "retained_ignored"`.
  - 잘못된 JSON → `REJECTED`, `invalid_json`.
  - broker 컨테이너 재시작 → 15초 안에 재연결하고 Line Status를 다시 발행.
  - 정상 종료 → retained Line Status가 `{"schema_version":1,"online":false}`.
  - Product Created: 테스트가 `in_flight`에 제품을 넣고 업로드 → 메시지 수신, QoS 1.

### 3.5 web (`web/tests/*.test.ts`, vitest node 환경)

- `protocol.ts`: `06-internal-api.md`의 예시 메시지가 파싱되고, 필드가 빠지거나 타입이 틀리면 null.
- `lineClock.ts`: 활성 중 추정값이 경과만큼 증가, 1.5초 상한, 비활성이면 고정, 새 `state`로 맞춤.
- `kinematics.ts`: `d`가 `defectDist`, `inspectDist`, `endDist`를 지날 때 각 판정이 한 번만 참. 큰 dt로 여러 지점을 한 번에 지나도 결함 표시와 캡처가 모두 일어난다.
- `shapes.ts`: 같은 입력 같은 출력. 세 유형 × 파라미터 범위 양 끝에서 `bounds`가 `04-products.md` 4절 반폭 안.
- `camera.ts`: `h = 0.3`, `field 0.16`에서 fov 29.86° ± 0.05°. 칩 윗면의 +X 점이 이미지 중앙보다 오른쪽, −Z 점이 위쪽.
- `bbox.ts`: 알려진 카메라에서 칩 윗면 전체 AABB의 투영이 이미지 중앙에 대칭이고 폭이 `640 × 0.11 / 0.16 ± 2 px`. 범위 밖 점은 잘림. 결과가 정수이고 `x1 < x2`, `y1 < y2`.
- `prng.ts`: mulberry32 알려진 값.
- 업로드(`capture/upload.ts`, fetch 주입): 불량이면 `?bbox=x1,y1,x2,y2`, 양품이면 query 없음, `Content-Type: image/jpeg`, 요청 한 번. 201 성공, 409는 실패 수 그대로, 500·네트워크 오류는 재시도 없이 실패 수 +1(`07-web.md` 7절, D-38, D-48).
- typecheck와 build 성공.

### 3.6 smoke와 가짜 렌더러 (`scripts/smoke.py`, `scripts/fake_renderer.py`)

`scripts/fake_renderer.py --url <http 주소> --count N [--timeout 60] [--image scripts/fixtures/gray_640.jpg]`:
- WebSocket에 연결해 `visibility visible`을 보내고, `product.spawn`마다 즉시 이미지 파일을 업로드한다(불량이면 `bbox=300,300,340,340`). 이동 시간을 흉내 내지 않는다.
- N개가 201이면 종료 코드 0, 결과 JSON(`product_id` 목록)을 stdout에 쓴다. 제한 시간 안에 못 채우면 1.
- 업로드 이미지 `scripts/fixtures/gray_640.jpg`: 640 × 640 단색(#808080) JPEG. 만드는 방법(스크립트 주석에 적는다): 표준 라이브러리 `zlib`·`struct`로 PNG를 쓰고 macOS `sips -s format jpeg -s formatOptions 90 in.png --out gray_640.jpg`. 결과 파일을 commit한다.
- integration도 이 스크립트를 컨테이너 안에서 쓸 수 있다(`AGREEMENTS.md` A-17).

`scripts/smoke.py`(C-01·C-02·C-04):
1. `FSIM_HTTP_PORT=18000 FSIM_MQTT_PORT=11883 docker compose -p fsim-smoke up -d --build`.
2. `up` 명령이 끝난 시각부터 `/healthz`를 0.5초 간격으로 부르고, 200까지 걸린 시간이 30초 이하인지 확인한다(C-01). 이미지 빌드 시간은 여기에 넣지 않고 출력만 한다.
3. paho로 `factory/#` 구독, 3초간 센서 30 ± 3개와 retained Line Status 확인.
4. `PUT /api/fault-level {"value": 10}`, `fake_renderer.py --url http://127.0.0.1:18000 --count 3` 실행.
5. 세 `product_id`의 Product Created 수신, `docker compose -p fsim-smoke exec -T factory-simulator test -f /data/products/<id>.jpg`, Ground Truth에 세 줄.
6. `mosquitto_pub`(컨테이너 안)으로 STOP → 2초 안에 Line Status `STOPPED`·`APPLIED`, START → `RUNNING`.
7. 성공·실패와 무관하게 `docker compose -p fsim-smoke down -v`. 실패하면 compose 로그 마지막 100줄을 출력하고 종료 코드 1.

### 3.7 dataset-pdm (`test_dataset_pdm.py`)

- `--levels 0,10 --seconds-per-level 2`로 두 번 만들어 모든 `.npy`와 `manifest.json`이 바이트 단위로 같다(C-08).
- manifest가 A-13 필드를 갖고 sha256이 파일과 맞다. 배열 shape `(20000, 3)`, `(20,)`, dtype float32, 값이 소수 4자리로 양자화.
- L10의 첫 1,000샘플이 같은 `model_seed`의 `VibrationModel.generate(0, 1000, 1800, 1.0)`을 반올림한 값과 같다.
- 비어 있지 않은 `--out`이면 종료 코드 2.

### 3.8 에셋

`blender/docs/ASSET_PLAN.md` 3.4·3.5절과 기존 ASSET task의 command acceptance. 추가로 ASSET-4의 `--assembly` 검사에 `capture_origin` 높이 범위(칩 윗면 = 벨트 윗면 + 칩 두께 위 0.20~0.45 m, `DECISIONS.md` D-44)를 넣는다.

## 4. verify 명령과 추가 시점

각 영역을 처음 만드는 task가 `agent/config.yaml`의 `verify`에 아래 명령을 그대로 추가한다(`DECISIONS.md` D-05). 먼저 실제로 실행해 통과를 확인한다.

| 순서 | 추가하는 task | 항목 |
|---|---|---|
| 기존 | | `{name: agent-files, run: "python3 agent/core/tools/validate.py"}` |
| 1 | ASSET-5 (scope에 `agent/config.yaml` 추가) | `{name: assets, run: "python3 blender/scripts/check_glb.py conveyor && python3 blender/scripts/check_glb.py polisher && python3 blender/scripts/check_glb.py inspection_camera && python3 blender/scripts/check_glb.py --assembly"}` |
| 2 | SRV-1 | `{name: server-unit, run: "make server-test"}` |
| 3 | SRV-6 (MQTT task, D-39) | `{name: server-docker, run: "make server-docker-test"}` |
| 4 | WEB-1 | `{name: web, run: "make web-check"}` |
| 5 | RUN-2 (smoke task, D-40) | `{name: smoke, run: "make smoke"}` |

- 전제: Docker Desktop이 실행 중이다(`HUMAN.md` H-1). smoke는 이미지 빌드 때문에 처음에 수 분 걸린다(`check_timeout` 1800초 안).
- Blender 재생성 비교(ASSET task의 A3)는 느려서 공통 verify에 넣지 않는다.

## 5. 수동 확인 목록 (사람 task)

HUM-1(브라우저 확인)의 항목이다. 준비: `docker compose up -d --build`, 맥북 Chrome으로 `http://localhost:8000`, 터미널에 `scripts/mqtt_watch.sh`. 각 항목은 통과/실패와 메모를 task 결과에 남긴다.

| ID | 확인 | 통과 기준 |
|---|---|---|
| M-01 | 에셋 외형 | `blender/renders/*.png`, `line.png`(원본과 약 750 px 축소본)와 브라우저 화면에서 부품(`ASSET_PLAN.md` 4절)이 보이고 비례가 어색하지 않다. 칩이 식별되고 장비가 칩 경로를 가리지 않는다 |
| M-02 | 첫 화면 | 5초 안에 라인이 보이고 콘솔 오류가 없다. overlay가 없다. 상단 표시 세 개가 정상 |
| M-03 | 배치와 움직임 | 장비가 벨트 위 제자리에 있다. 롤러 윗면이 칩과 같은 방향으로 돈다. 헤드가 수직축으로 흔들림 없이 돈다. 흔들리는 것은 장비 몸체뿐이고 다리는 고정 |
| M-04 | 칩 흐름 | 2초 간격으로 투입되어 일정 간격으로 이동하고 배출부에서 사라진다. 끊김이 눈에 띄지 않는다 |
| M-05 | Fault Level | 슬라이더를 0 → 8 → 10으로 바꾸면 s·p 표시가 바뀌고 흔들림 차이가 눈에 보인다 |
| M-06 | 결함 | Fault Level 10에서 1분: 결함이 장비를 지난 뒤에만 나타나고 세 유형이 서로 구별된다 |
| M-07 | 제품 이미지 | 투입 약 13초 뒤 썸네일이 생긴다. `/api/products/<id>/image`가 640 × 640이고 칩이 가운데, 위에서 본 모습, 오른쪽이 벨트 진행 방향, 결함이 보인다 |
| M-08 | bbox | `?debug=bbox`로 불량 썸네일 10개의 사각형이 결함을 빠짐없이, 여백 10 px 이내로 감싼다 |
| M-09 | STOP/START | `scripts/conveyor.sh STOP` → 칩·롤러·헤드·흔들림이 멈추고 정지 띠가 보이며 터미널에 `STOPPED`·`APPLIED`. 90초 뒤 START → 이어서 움직이고 멈췄던 칩도 캡처된다. 만료 수 0 |
| M-10 | 탭 숨김 | 다른 탭으로 30초 → 돌아오면 칩이 겹치지 않고 이어서 움직인다. 숨긴 동안 투입 수가 늘지 않았다. 창 최소화도 같다 |
| M-11 | 창 가림 | 다른 창으로 완전히 30초 가린다. 투입이 멈췄는지(=`hidden`으로 보고되는지) 결과를 기록한다. 어느 쪽이든 돌아온 뒤 칩이 겹치지 않으면 통과 |
| M-12 | 재연결과 교체 | 같은 주소를 새 탭으로 열면 이전 탭에 교체 overlay, 새 탭은 빈 벨트에서 시작. 새로고침 정상. `docker compose restart factory-simulator` → 연결 overlay 뒤 자동 복구 |
| M-13 | Safari | Safari에서 화면이 뜨고 썸네일이 생긴다(시연 브라우저는 Chrome) |
| M-14 | 성능 | `?debug=stats`로 Fault Level 10에서 1분 동안 FPS 50 이상. 5분 뒤 Chrome 작업 관리자의 탭 메모리 증가가 100 MB 미만 |

HUM-2(5분 시연 리허설): `00-overview.md` 3절을 그대로 진행한다. 통과 기준: 5분 안에 끝남, 각 단계의 "보여 줄 것"이 모두 보임, 끝난 뒤 Line Status `products.expired`가 0.

## 6. PLAN 반영 규칙

- 사람 task 두 개는 M6에 `owner: human`으로 두고, acceptance는 `{type: manual, how: "docs/spec/10-verification.md 5절 M-01~M-14"}`와 `{type: manual, how: "docs/spec/10-verification.md 5절 HUM-2"}`로 쓴다. 이 두 task만 manual을 쓴다.
- 사람 task에서 실패한 항목은 계획 작업이 수정 task로 추가하고, 수정 뒤 해당 항목만 다시 확인한다.
- PR merge는 조율 agent가 CI 통과와 `finish` 통과 뒤에 한다(`DECISIONS.md` D-01).
