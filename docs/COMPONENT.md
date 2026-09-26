# Factory Simulator — Component 도메인 설명

시스템 내 책임은 Shared `docs/ARCHITECTURE.md` 4.1절, 16절과 17절(Responsibility Summary)이 기준이다. 이 파일은 그 범위 안에서 저장소 수준의 세부를 적는다. 구현 기준은 `docs/spec/`(먼저 `docs/spec/README.md`)이고, 설계의 배경과 근거는 `docs/ARCHITECTURE.md`(Component 아키텍처 초안)에 있다.

Agent가 계획·구현·검증할 때 참조하는 이 Component의 도메인 슬롯이다. `agent/core`의 절차는 도메인을 모르므로 도메인 지식은 이 파일에만 둔다. 사람이 리뷰한다.

## 목적과 책임

패키징된 DRAM 칩 생산라인을 맥북 브라우저에 3D로 보여 주는 시뮬레이터다. Fault Level(0~10)에 따라 연마·세정 장비의 합성 진동을 만들고, 그 진동 크기에서 정한 불량 확률로 칩을 생산해 제품 이미지를 저장하고, 센서·제품·라인 상태 이벤트를 MQTT로 발행한다(`docs/ARCHITECTURE.md` 1절, 4절).

## 경계

- 하지 않는 일: FFT·Feature Extraction·Health Index 등 PdM 분석, Vision 추론과 Vision 학습·평가 이미지 생성, 라인 정지 여부 판단(받은 Conveyor Control 명령만 수행), 데이터베이스 접근, 설비-품질 통계와 Dashboard, Ground Truth를 AI 추론 입력으로 전달. headless 브라우저와 브라우저 자동화도 쓰지 않는다.
- 소유하는 데이터·자원: `LineState`(라인 상태의 유일한 원본), 진동 모델과 불량 확률 로직, `product_id`·`sensor_id`·Timestamp 생성, Image Storage의 `products/`·`ground_truth/` 쓰기, runtime Ground Truth 기록, PdM 학습 진동 데이터(dataset-pdm 모드), 장비 3D 모델(`blender/`).
- Integration Component가 아니다. MQTT Broker와 Image Storage 볼륨의 시스템 정의는 `integration`이 소유한다. 저장소의 `compose.yaml`은 이 Component 단독 개발·시연용이다.

## 용어

| 용어 | 뜻 |
|---|---|
| Fault Level | 사람이 UI에서 정하는 0~10 정수. 장비 베어링 결함의 정도 |
| severity (`s`) | 결함 성분 진폭을 0~1로 정규화한 진동 심각도. 불량 확률은 Fault Level이 아니라 이 값을 따른다 |
| `LineState` | server가 가진 라인 상태(conveyor, fault_level, severity, in_flight 등). web은 변경을 요청하고 결과를 받아 그리기만 한다 |
| `in_flight` | 발급했지만 이미지가 아직 저장되지 않은 제품 목록 |
| `line_time` | 생산이 활성(가동 중이고 렌더러가 보임)인 동안만 흐르는 server의 시계. 칩 위치·투입·만료의 기준 |
| 렌더러 | 현재 3D 씬을 그리고 캡처하는 브라우저 세션. 마지막으로 연결한 하나만 쓴다 |
| Ground Truth | 제품별 실제 불량 여부·유형·위치. server만 기록하고 이벤트와 파일명에는 넣지 않는다 |
| interactive / dataset-pdm | 실행 모드. 시연용 / PdM 학습 진동 데이터 생성용(브라우저·MQTT 없음) |
| 에셋 | Blender bpy 스크립트로 만든 장비 `.glb`(컨베이어, 연마·세정 장비, 검사 카메라) |
| 노드 이름 약속 | web이 이름으로 찾는 `.glb` 노드와 기준점(`blender/docs/ASSET_PLAN.md` 2.3절) |

## 구조

task `scope` glob의 기준이다. 경로별 파일은 해당 task가 만들었다(`docs/spec/00-overview.md` 6절, 세부 배치는 `docs/spec/02-server-core.md` 2절과 `docs/spec/07-web.md` 1절).

| 경로 | 역할 |
|---|---|
| `web/**` | Three.js 프론트엔드(Vite + TypeScript, vitest). 3D 씬, 칩·결함 렌더링, 검사 카메라 캡처와 JPEG 업로드, Fault Level UI |
| `server/**` | Python 프로세스 하나(FastAPI, paho-mqtt, numpy). `LineState`, 진동 생성기, 제품 스케줄러, 이미지 저장, MQTT Adapter, Ground Truth 기록, dataset-pdm. 의존은 `server/.venv`(venv + pip). **이미지 저장 백엔드는 진동 생성기와 같은 프로세스에 둔다** |
| `blender/scripts/**` | 장비 모델 생성 bpy 스크립트. 모델의 원본. 공용 기준은 `blender/scripts/_lib/contract.py` |
| `blender/exports/`, `blender/renders/` | 스크립트가 명령줄 실행으로 만든 `.glb`와 미리보기 PNG(commit). server가 `.glb`를 `/models/`로 제공한다 |
| `blender/docs/**`, `blender/README.md` | 모델링 규칙과 에셋 작업 계획 |
| `config/default.yaml`, `.env.example`, `Dockerfile`, `.dockerignore` | 시연 기본 설정, 환경 변수 예시, 단일 컨테이너 빌드 |
| `compose.yaml`, `docker/**` | 로컬 개발·단독 시연용 compose(Mosquitto 포함)와 broker 설정 |
| `scripts/**` | 시연 보조(`conveyor.sh`, `mqtt_watch.sh`), 가짜 렌더러, smoke 테스트 |
| `Makefile`, `.gitignore` | venv·npm 준비와 검증 명령 진입점 |
| `docs/**` | 구현 spec(`docs/spec/`), Component 아키텍처 초안, 이 파일, 와이어프레임 |

이미지 저장과 이벤트 발행은 `docs/spec/AGREEMENTS.md` A-07(Shared `docs/INTERFACES.md` Image Reference와 같은 규칙)을 따른다: 같은 디렉터리에 임시 이름(`.P-….jpg.tmp`)으로 기록 → `rename` → Ground Truth 기록(`ground_truth/products.jsonl`) → Product Created 발행. MQTT에는 `products/P-00001024.jpg` 같은 Image Storage 루트 기준 상대 경로만 싣는다.

## 외부 의존과 계약

- 교차 Component 항목(MQTT Topic·Payload·QoS, Image Storage 배치와 이미지 형식, Ground Truth 위치·형식, `product_id`·`sensor_id` 규칙, Conveyor Control, Line Status, PdM 데이터셋 형식, integration 실행 조건)은 `docs/spec/AGREEMENTS.md`가 구현 기준이다. 책임자 결정(2026-09-25)으로 `contract_ref`를 대신하며, 다른 Component가 이에 맞춘다. `contract_ref`는 null이고 task의 `contract` 필드는 쓰지 않는다. Shared 반영은 `docs/spec/HUMAN.md` H-2다.
- Shared 문서를 참고로 읽을 때는 `agent/core/process/90-shared.md` 2절처럼 원격 commit을 고정한다. spec이 참고한 commit은 `c5f9def6cbcf59c6e0a61a24861d84204b14d590`이다.
- 그 외 의존: MQTT Broker(Mosquitto 2.1.2)와 Image Storage named volume(시스템 정의는 `integration` 소유), Blender 5.2.2 LTS(`/opt/homebrew/bin/blender`, 에셋 생성), Python 3.12·FastAPI·paho-mqtt·numpy·pytest(server), Node·Vite·TypeScript·three·vitest(web), Docker(연동 테스트와 실행). 외부 3D 모델·텍스처·HDRI는 쓰지 않는다.

## 실행·검증 환경

실행 방법의 원본은 `docs/spec/09-runtime.md`(설정 키·환경 변수 2·3절, 로컬 실행 4절, Dockerfile 5절, compose 6절, 스크립트 7절)다. 환경 변수 예시는 `.env.example`.

### 시연 (Docker Compose)

Docker Desktop이 켜져 있어야 한다. 저장소 루트에서:

```sh
GIT_COMMIT=$(git rev-parse HEAD) docker compose up -d --build   # Mosquitto + factory-simulator
open http://localhost:8000                                       # 맥북의 일반 브라우저로 연다
scripts/mqtt_watch.sh             # Line Status, Product Created, Conveyor Control 보기 (Ctrl-C로 끝)
scripts/mqtt_watch.sh --sensor    # 센서 메시지 수 "sensor msgs/s: N" (약 10)
scripts/conveyor.sh STOP demo     # Conveyor Control(A-11)을 MQTT로 발행. command_id는 demo-<epoch ms>
scripts/conveyor.sh START
docker compose exec factory-simulator ls /data/products | tail  # 저장된 제품 이미지
docker compose down -v            # 끝내고 Image Storage 볼륨까지 비운다(product_id가 1부터 다시)
```

- 컨테이너 하나(`factory-simulator:local`, 저장소 루트 `Dockerfile`)가 server, 빌드된 web 정적 파일, `/models/`의 `.glb`를 함께 서빙한다(D-33). compose 프로젝트 이름은 `factory-simulator`, 호스트 포트는 `127.0.0.1:8000`(화면·HTTP)과 `127.0.0.1:1883`(Mosquitto)이다.
- 포트와 프로젝트는 `FSIM_HTTP_PORT`, `FSIM_MQTT_PORT`, `COMPOSE_PROJECT_NAME`으로 바꾼다. 두 스크립트는 저장소 루트의 `compose.yaml`로 `docker compose exec -T mosquitto ...`를 실행하므로 같은 변수를 따른다.
- `GIT_COMMIT`은 이미지 빌드 인자다. 주지 않으면 `unknown`이고 dataset manifest의 commit도 `unknown`이 된다(`docs/spec/08-dataset-pdm.md` 2절).
- 이미지로 PdM 학습 데이터셋 만들기: `docker run --rm -v "$PWD/pdm-data:/out" factory-simulator:local dataset-pdm --out /out/v1`.
- 이 compose는 이 Component 단독 개발·시연용이다. 시스템 구성은 integration이 소유한다(`docs/spec/AGREEMENTS.md` A-17).

### 로컬 실행 (Docker 없이, 개발용)

```sh
make venv                                          # server/.venv (처음 한 번, 요구사항이 바뀌면 다시)
make web-build                                     # web/dist
docker compose up -d mosquitto                     # broker만 (127.0.0.1:1883)
server/.venv/bin/python -m factory_simulator serve # http://localhost:8000
# web을 고치면서 볼 때: (cd web && npm run dev) → http://localhost:5173 (API는 8000으로 프록시)
```

- broker 없이도 `serve`는 뜨고 WARNING을 남기며 재연결을 시도한다. `web/dist`가 없으면 화면은 503이다.
- 설정은 `config/default.yaml`이 기본값이고 환경 변수(`HTTP_PORT`, `MQTT_URL`, `IMAGE_ROOT`, `LOG_LEVEL`, `FSIM_SEED` 등)가 우선한다.

### 이미지 저장, 에셋, 렌더링

- 이미지 저장 백엔드: 같은 server 프로세스의 `POST /api/products/{product_id}/image`가 브라우저 캡처 JPEG를 받아 Image Storage 볼륨에 위 규칙대로 저장한다.
- 에셋: `blender --background --factory-startup --python blender/scripts/<model>.py`로 만들고, 검사는 Blender 없이 `python3 blender/scripts/check_glb.py <model>`로 한다(`blender/docs/ASSET_PLAN.md` 3절). 외형은 `blender/renders/`의 미리보기로 사람이 리뷰한다.
- 렌더링과 캡처는 사람이 연 맥북 브라우저에서만 일어난다. server의 제품 흐름(업로드 → 저장 → 발행)은 가짜 렌더러(`scripts/fake_renderer.py`)로 자동 검증하고, 실제 렌더링·캡처와 브라우저 동작은 프로젝트 끝의 사람 task에서 수동으로 확인한다(`docs/spec/10-verification.md` 5절).

### 검증

공통 검증 명령은 `agent/config.yaml`의 `verify`에 둔다(`make server-test`, `make server-docker-test`, `make web-check`, 에셋 검사 등). 영역별로 추가할 명령과 시점은 `docs/spec/10-verification.md` 4절이다.
