# Factory Simulator — Component 아키텍처 (초안)

> 상태: **초안**. 사람 리뷰 전이며 구현 기준이 아니다.
> 참고한 Shared 문서: `dltndn-personal-project/smart-factory-shared-repository` `main@6bcd2aad8e374a7e96f816051585a49cb5e30f86`의 `docs/ARCHITECTURE.md`, `docs/INTERFACES.md`, `docs/CONVENTIONS.md`.
> `SHARED_CONFIG.json`의 `contract_ref`가 null이므로 위 commit은 참고 기준일 뿐 채택된 계약이 아니다. MQTT Payload에 의존하는 설계는 계약 채택 후 다시 확인한다.

이 문서는 Shared ARCHITECTURE 4.1·15·16·17절이 정한 Factory Simulator의 책임을 이 저장소에서 어떤 실행 단위와 모듈로 구현할지 적는다. 시스템 수준 규칙(Topic, Payload, ID, Timestamp)은 Shared가 원본이며 여기서 새로 정하지 않는다. 이 문서에서만 정하는 것은 Component 내부 구조와 내부 통신(web ↔ server)이다.

## 1. 책임 요약

| 한다 | 하지 않는다 (Shared 4.1 Out of Scope, 17절) |
|---|---|
| 공장 3D 시각화: Conveyor, Motor/Bearing, 제품 이동, 동작·정지 상태 | FFT, Feature Extraction, Autoencoder, Health Index, 설비 상태 판정 |
| Fault Level(0~10) 조작과 그에 따른 진동·불량 확률 변화 | Vision 추론, Grad-CAM |
| 합성 진동·온도 생성 (수학적 Fault Injection) | 라인 정지 여부 판단 (Operations만 결정) |
| 제품 생성, 불량(Scratch·Dent·Contamination) 부여, 제품 이미지 생성 | 설비-품질 통계, Dashboard |
| Domain Randomization을 적용한 학습·평가 이미지 생성 | 데이터베이스 접근 (Operations만 기록) |
| MQTT 이벤트 발행, Conveyor 제어 명령 수신과 물리적 정지 표현 | Ground Truth를 AI 추론 입력으로 전달 |
| Timestamp·`sensor_id`·`product_id` 생성 | |

## 2. 실행 단위

Component는 **브라우저에서 실행되는 `web`**과 **Python 프로세스 하나인 `server`**로 구성한다. 배포 단위는 컨테이너 하나이며, `server`가 빌드된 `web` 정적 파일도 서빙한다.

```text
┌───────────────────────── factory-simulator (컨테이너 1개) ─────────────────────────┐
│                                                                                 │
│   web (브라우저, Three.js)                    server (Python 프로세스 1개)            │
│   ─ 3D 씬, 제품 이동·결함 렌더링                ─ LineState: 상태의 유일한 원본          │
│   ─ Fault Level UI           ── WebSocket ──▶  (running, fault_level, 제품 순번)     │
│   ─ 검사 카메라 캡처           ◀── WebSocket ──  ─ Vibration Generator               │
│                              ── HTTP POST ──▶  ─ Product Scheduler (불량 추첨)      │
│                                  (JPEG)        ─ Image Store (tmp → rename)       │
│                                                ─ MQTT Adapter (유일한 MQTT client) │
│                                                ─ Ground Truth Recorder            │
└─────────────────────────────────────────────────────────┬───────────────────────┘
                                                          │
                         ┌────────────────────────────────┼────────────────────┐
                         ▼                                ▼                    │
                   MQTT Broker                  Image Storage (/data 볼륨)       │
              (Shared 5.1, integration 소유)   (Shared 5.4, integration 소유)     │
```

### 2.1 결정과 근거

| 결정 | 근거 |
|---|---|
| 진동 생성기와 이미지 저장 백엔드를 한 Python 프로세스에 둔다 | 사람이 확정한 결정 (`docs/COMPONENT.md`), Shared 16절 |
| MQTT client는 `server`에만 둔다. `web`은 MQTT에 직접 연결하지 않는다 | Product Created는 이미지 rename 뒤에 발행해야 한다(INTERFACES Image Reference). 저장과 발행이 같은 프로세스에 있어야 순서를 코드 한 곳에서 보장한다. Broker에 WebSocket 리스너가 필요 없고, 외부에 드러나는 구현이 한 곳뿐이다(Shared 15절) |
| 라인 상태의 원본은 `server`의 `LineState`다 | Fault Level은 진동과 불량 확률에 함께 쓰인다(Shared 4.1). 원본이 둘이면 어긋난다. 브라우저가 연결되지 않아도 진동은 생성되어야 한다 |
| `web`은 렌더러이자 입력 UI다. 불량 여부와 제품 ID를 결정하지 않는다 | Ground Truth를 `server`에서만 만들고 기록하여 누출 경로를 줄인다(Shared 3.4, 8절) |
| 컨테이너 하나로 배포한다 | `integration`의 compose 정의가 단순해진다. 볼륨은 이 컨테이너 하나만 쓰기 권한으로 마운트한다 |

## 3. 상태 모델

`server`의 `LineState`만 상태를 바꾼다. `web`은 변경을 요청하고, 결과를 WebSocket으로 받아 그린다.

| 필드 | 값 | 바꾸는 주체 |
|---|---|---|
| `conveyor` | `RUNNING` / `STOPPED` | Conveyor Control 명령(MQTT), 로컬 조작(개발용) |
| `fault_level` | 정수 0~10 | UI, HTTP API(headless 실행) |
| `product_seq` | 마지막으로 발급한 제품 번호 | Product Scheduler |
| `motor_rpm` | 설정값 또는 0 | `conveyor`에서 파생 |
| `renderer` | 연결된 렌더러 세션 또는 없음 | WebSocket 연결 |

상태 전이 규칙:

- `STOPPED`에서는 제품을 새로 만들지 않고, 이동 중인 제품은 제자리에 멈춘다. `RUNNING`이 되면 이어서 움직인다.
- 렌더러가 연결되지 않은 동안에는 제품을 만들지 않는다. 이미지 없는 `product_id`가 발급되지 않게 하기 위해서다. 진동 생성은 렌더러와 무관하게 계속한다.
- 렌더러는 한 번에 하나다. 먼저 연결한 세션이 렌더러가 되고, 이후 세션은 관람자(상태 수신만)가 된다.
- 상태가 바뀌면 즉시, 그리고 설정 주기(기본 1초)마다 Line Status를 발행한다. Dashboard 5초 갱신 요건(Shared 2절)보다 짧게 유지한다.

## 4. 주요 흐름

### 4.1 센서 데이터 (Shared 7.1)

```text
Vibration Generator (asyncio 주기 작업)
   │ chunk_period마다 fs × chunk_period개 샘플을 numpy로 생성
   │ 입력: motor_rpm, fault_level, 결함 파라미터, 샘플 시계
   ▼
MQTT Adapter ── publish ──▶ Sensor Vibration topic
```

- 신호 모델: 기본 회전 1X + 2X/3X 고조파 + Unbalance(1X 진폭 증가) + Bearing Impulse(BPFO/BPFI 주기의 감쇠 임펄스) + 가우시안 노이즈. 각 성분의 크기는 `fault_level`의 함수이며, 계수는 설정 파일로 받는다(Shared 14절 Fault Parameters).
- 온도: `fault_level`과 운전 시간에 따라 천천히 수렴하는 1차 지연 모델.
- 샘플 시계: 시작 시각(UTC)에 샘플 번호 / fs를 더해 계산한다. 샘플마다 벽시계를 읽지 않으므로 간격이 일정하다.
- 재현성: 난수 seed를 설정으로 받는다.
- 정지 시 동작과 Payload 단위(샘플 1건 vs 배열)는 Shared 계약이 정한다 (10절 O1, O2, O5).

### 4.2 제품과 이미지 (Shared 7.2)

```text
Product Scheduler                web (렌더러)                    server
───────────────────────────────  ──────────────────────────────  ──────────────────────────────
1. 생산 주기마다 product_id 발급
   불량 추첨 p(fault_level)
   렌더 파라미터(seed) 결정
2. ── product.spawn ────────────▶ 3. 제품 생성·결함 적용·이동
                                  4. 검사 위치 도달 시 product.captured 전송
                                     검사 카메라로 offscreen 렌더 → JPEG
                                  5. POST /api/products/{id}/image ──▶ 6. 요청이 발급한 id와 일치하는지 확인
                                                                      7. products/.P-….jpg.tmp 기록 → rename
                                                                      8. Ground Truth 기록 (4.4절)
                                                                      9. Product Created 발행
                                                                         {product_id, timestamp, image_path}
```

- 제품 이벤트의 `timestamp`는 **server가 `product.captured` 메시지를 받은 시각**으로 한다. 브라우저 시계를 쓰지 않고 시계를 server 하나로 통일하기 위해서다. 캡처와 수신 사이의 지연은 무시한다. 업로드 완료 시각은 쓰지 않는다(인코딩·전송 시간이 섞인다).
- 업로드가 설정 시간 안에 오지 않으면 그 제품은 Product Created를 발행하지 않고 로그만 남긴다(Shared 12절, 재시도 없음).
- `image_path`는 Image Storage 루트 기준 상대 경로다. 루트는 `IMAGE_ROOT` 설정으로 받는다.

### 4.3 Conveyor 제어 (Shared 7.3)

```text
Conveyor Control topic ──▶ MQTT Adapter ──▶ LineState.conveyor = STOPPED
                                              ├─▶ motor_rpm = 0 → Vibration Generator에 반영
                                              ├─▶ Product Scheduler 중지
                                              ├─▶ WebSocket state → web이 컨베이어·제품 애니메이션 정지
                                              └─▶ Line Status 발행 (명령 결과 확인용)
```

정지 여부는 판단하지 않는다. 받은 명령을 그대로 수행한다(Shared 4.4 Interlock, 17절).

### 4.4 Ground Truth

- 제품별 실제 불량 여부·종류·결함 위치와 크기, 발생 시점의 `fault_level`은 server의 Ground Truth Recorder만 기록한다.
- Product Created Payload와 `products/` 파일명에는 넣지 않는다(Shared 8절).
- Sensor Vibration Payload의 `fault_level` 포함 여부는 Shared 4.1·5.2절과 8절이 서로 긴장 관계에 있다. 계약에서 정한 대로 따른다 (10절 O2).
- 기록 위치와 형식은 미정이다 (10절 O4).

## 5. Component 내부 인터페이스 (web ↔ server)

Shared 계약이 아니다. 이 저장소 안에서만 쓰며 web과 server를 같은 commit으로 함께 바꾼다.

### WebSocket `/ws`

| 방향 | 메시지 | 내용 |
|---|---|---|
| server → web | `hello` | 역할(`renderer`/`viewer`), 실행 모드, 렌더 설정 |
| server → web | `state` | `LineState` 스냅샷. 변경 시마다 |
| server → web | `product.spawn` | `product_id`, 렌더 파라미터(결함 종류·위치·크기, randomization seed) |
| web → server | `fault_level.set` | 0~10 정수. server가 범위를 확인한다 |
| web → server | `product.captured` | `product_id`. server가 이 시점을 제품 timestamp로 쓴다 |

`product.spawn`의 결함 정보는 렌더링에 필요한 값이며 Component 밖으로 나가지 않는다.

### HTTP

| 경로 | 용도 |
|---|---|
| `GET /` | 빌드된 web 정적 파일 |
| `POST /api/products/{product_id}/image` | 렌더러가 캡처한 JPEG 업로드 |
| `GET /api/state`, `PUT /api/fault-level` | headless 실행과 E2E에서 브라우저 UI 없이 상태 조회·조작 |
| `GET /healthz` | 컨테이너 기동 확인 |

인증은 두지 않는다(Shared 13절).

## 6. 실행 모드

| 모드 | 용도 | 렌더러 | MQTT |
|---|---|---|---|
| interactive | 데모. 사람이 브라우저로 접속해 Fault Level을 바꾼다 | 사람의 브라우저 | 연결 |
| headless | `integration` E2E. 사람 없이 제품 이미지까지 생성 | server가 띄운 headless Chromium(Playwright)이 web을 연다 | 연결 |
| dataset | Vision 학습·평가 이미지 대량 생성 | headless Chromium. 강한 Domain Randomization | 연결하지 않음 |

- dataset 모드는 `tools/dataset/`의 실행기가 server를 dataset 설정으로 띄우고 결과를 `training/`, `evaluation/`에 쓴다. 라벨 형식은 Vision과 합의해야 한다 (10절 O6).
- runtime(interactive·headless)의 Randomization 강도는 dataset보다 약하게 두되, 설정으로 조정한다. 학습 분포와 운영 분포의 차이는 Vision mAP(Shared 2절)에 영향을 주므로 두 강도를 같은 설정 파일에서 관리한다.

## 7. 디렉터리 구조 (제안)

task `scope` glob의 기준이 된다. 확정되면 `docs/COMPONENT.md` 구조 절에 요약한다.

```text
factory-simulator/
├─ web/                          # Three.js 프론트엔드 (Vite + TypeScript)
│  ├─ src/
│  │  ├─ scene/                  # 공장, 컨베이어, 모터, 제품 메시와 애니메이션
│  │  ├─ defects/                # scratch, dent, contamination 렌더링
│  │  ├─ randomization/          # 조명·카메라·위치·회전·배경·결함 파라미터 적용
│  │  ├─ capture/                # 검사 카메라, offscreen 렌더, JPEG 업로드
│  │  ├─ ui/                     # Fault Level 조작, 상태 표시
│  │  ├─ bridge/                 # WebSocket client와 메시지 타입
│  │  └─ main.ts
│  └─ tests/
├─ server/                       # Python 백엔드
│  ├─ factory_simulator/
│  │  ├─ app.py                  # FastAPI 앱, 기동 시 주기 작업 등록
│  │  ├─ config.py               # 설정 파일·환경 변수 로드
│  │  ├─ clock.py                # UTC ISO 8601 timestamp, 샘플 시계
│  │  ├─ state.py                # LineState
│  │  ├─ vibration/              # 신호 성분(순수 함수)과 생성 루프
│  │  ├─ products.py             # product_id 발급, 불량 추첨, 렌더 파라미터
│  │  ├─ storage.py              # tmp 기록 → rename
│  │  ├─ ground_truth.py         # Ground Truth 기록
│  │  ├─ mqtt/                   # client, topic 이름(설정), payload 생성
│  │  ├─ api/                    # WebSocket, HTTP 핸들러
│  │  └─ renderer.py             # headless 모드의 Chromium 구동
│  ├─ tests/
│  └─ pyproject.toml
├─ tools/dataset/                # dataset 모드 실행기
├─ config/config.example.yaml    # 설정 예시 (실제 값은 commit하지 않음)
├─ .env.example
└─ Dockerfile                    # web 빌드 후 server 이미지에 포함
```

의존 방향: `api`·`mqtt` → `state`·`products`·`vibration`·`storage`. `vibration`과 `products`의 추첨 로직은 I/O가 없는 순수 함수로 두어 단위 테스트한다.

## 8. 기술 선택 (제안)

| 영역 | 선택 | 이유 |
|---|---|---|
| web | Vite, TypeScript, three | Shared 4.1의 Three.js. 빌드 결과를 정적 파일로 server에 포함 |
| server | Python 3.11+, FastAPI(uvicorn), numpy | Shared 16절의 Python 생성기. HTTP와 WebSocket을 한 asyncio 프로세스에서 처리 |
| MQTT | aiomqtt (paho-mqtt 기반) | asyncio 루프 안에서 발행·구독 |
| headless 렌더 | Playwright Chromium | WebGL 렌더링이 되는 브라우저를 사람 없이 구동 |

진동은 chunk 단위로 벡터화해 생성하므로 한 asyncio 프로세스로 충분하다. 성능 최적화는 하지 않는다(Shared 2절).

## 9. 설정과 검증

### 설정 (Shared 14절, CONVENTIONS)

코드에 두지 않고 `config.yaml`과 환경 변수로 받는다: MQTT Broker URL, Topic 이름, `IMAGE_ROOT`, HTTP 포트, sampling rate, chunk 주기, motor RPM, Fault 파라미터, 생산 주기, 불량 확률 함수 계수, Randomization 강도, 업로드 제한 시간, Line Status 주기, 난수 seed, `sensor_id`.

### 검증 전략

| 대상 | 방법 |
|---|---|
| 진동 생성 | 알려진 입력에서 기대 주파수(1X, 2X, BPFO)에 성분이 있는지 테스트한다. 테스트 안에서만 numpy FFT를 쓰며 런타임 분석 기능이 아니다 |
| 불량 추첨 | 고정 seed에서 `fault_level`에 따라 불량률이 단조 증가하는지 확인한다 |
| 이미지 저장 | 최종 경로에 불완전한 파일이 나타나지 않는지, 발행이 rename 뒤인지 확인한다 |
| Payload | ID 형식(`^P-[0-9]{8}$`), timestamp 형식, Product Created에 Ground Truth 필드가 없는지 확인한다 |
| 제어 | STOP 수신 후 제품 생성 중지, `motor_rpm` 0, Line Status 발행 |
| web | 타입 검사, 빌드, 순수 로직 단위 테스트, Playwright로 페이지 로드와 캡처 업로드 확인 |

실제로 실행해 본 명령만 `agent/config.yaml`의 `verify`에 올린다.

## 10. 미결 사항

| ID | 질문 | 결정 주체 | 초안의 가정·제안 |
|---|---|---|---|
| O1 | Sensor Vibration Payload가 샘플 1건인지 배열(윈도우)인지. BPFO/BPFI를 보려면 kHz 샘플링이 필요해 샘플당 메시지는 비현실적이다 | Shared (INTERFACES) | 배열 chunk: `timestamp`(첫 샘플), `sample_rate`, `vibration_x/y/z[]`, `temperature` |
| O2 | 센서 Payload에 `fault_level`을 넣는지. PdM이 같은 Topic을 구독하므로 8절과 충돌한다 | Shared | Sensor Topic에서 빼고 Line Status에만 싣는다. TSDB 적재에 필요하면 Operations가 Line Status와 결합 |
| O3 | `product_id` 유일성 범위와 재기동 시 순번. 순번이 초기화되면 rename이 기존 이미지를 덮어쓴다 | Shared (CONVENTIONS) + 이 Component | 기동 시 `products/`의 최대 번호 다음부터 발급 |
| O4 | runtime Ground Truth의 기록 위치와 형식 | 이 Component, Vision·Integration과 합의 | `evaluation/runtime/` 아래 JSON Lines. Vision은 평가에만 사용 |
| O5 | Conveyor 정지 시 진동 발행을 멈추는지, 저진폭 노이즈를 계속 보내는지 | Shared | 모터 정지 상태의 노이즈를 계속 발행 |
| O6 | `training/`·`evaluation/` 라벨 형식(YOLO txt, COCO JSON 등) | Shared (INTERFACES), Vision과 합의 | 미정 |
| O7 | Conveyor Control 명령 집합(STOP만인지 START 포함인지)과 Line Status 필드 | Shared | STOP·START 둘 다. Shared 16절 "Conveyor Start / Stop Control" |
| O8 | `sensor_id` 형식과 센서 개수 | Shared (CONVENTIONS) | `motor01` 하나 |
| O9 | headless 모드에서 Chromium을 이 컨테이너에 넣을지, `integration`이 별도 컨테이너로 띄울지 | 이 Component, Integration과 합의 | 이 컨테이너에 포함 |

Shared가 결정할 항목(O1, O2, O3, O5~O8)은 Shared 절차(`agent/core/process/90-shared.md` 5절)로 제안하고, 결정 전에는 해당 Payload에 의존하는 구현을 확정하지 않는다.
