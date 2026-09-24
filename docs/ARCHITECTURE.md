# Factory Simulator — Component 아키텍처 (초안)

> 상태: **초안**. 2절의 결정은 책임자(사용자)가 확정했고, 나머지는 리뷰 전이다.
> 참고한 Shared 문서: `dltndn-personal-project/smart-factory-shared-repository` `main@6bcd2aad8e374a7e96f816051585a49cb5e30f86`의 `docs/ARCHITECTURE.md`, `docs/INTERFACES.md`, `docs/CONVENTIONS.md`.
> `SHARED_CONFIG.json`의 `contract_ref`가 null이므로 위 commit은 참고 기준일 뿐 채택된 계약이 아니다. MQTT Payload에 의존하는 설계는 계약 채택 후 다시 확인한다.

이 문서는 Shared ARCHITECTURE 4.1·15·16·17절이 정한 Factory Simulator의 책임을 이 저장소에서 어떤 실행 단위와 모듈로 구현할지 적는다. 시스템 수준 규칙(Topic, Payload, ID, Timestamp)은 Shared가 원본이며 여기서 새로 정하지 않는다. 이 문서에서만 정하는 것은 Component 내부 구조, 내부 통신(web ↔ server), 그리고 이 Component가 소유하는 생성 로직(진동, 불량 확률)이다.

## 1. 책임 요약

| 한다 | 하지 않는다 (Shared 4.1 Out of Scope, 17절) |
|---|---|
| 생산라인 가동의 3D 시각화: 컨베이어, 연마·세정 장비, 칩 이동, 동작·정지 상태 | FFT, Feature Extraction, Autoencoder, Health Index, 설비 상태 판정 |
| Fault Level(0~10) 조작과 그에 따른 진동 변화 | Vision 추론, Grad-CAM |
| 합성 진동·온도 생성 (수학적 Fault Injection) | 라인 정지 여부 판단 (Operations만 결정) |
| 진동 크기에 따른 불량 확률로 칩 생산, 제품 이미지 출력 | 설비-품질 통계, Dashboard |
| Vision 학습·평가 이미지와 PdM 학습 진동 데이터 생성 | 데이터베이스 접근 (Operations만 기록) |
| MQTT 이벤트 발행, Conveyor 제어 명령 수신과 물리적 정지 표현 | Ground Truth를 AI 추론 입력으로 전달 |
| Timestamp·`sensor_id`·`product_id` 생성 | |

## 2. 확정된 결정

책임자가 확정한 결정이다. 모든 Component와 Shared 계약의 책임자는 같은 사람(사용자)이다.

| 항목 | 결정 |
|---|---|
| 시연 | 5분. 생산라인이 가동되는 모습과 생산한 제품 이미지를 보여준다. 시간 가속은 하지 않는다 |
| 인과 흐름 | Fault Level → (이 Component의 로직) → 진동 → 불량 확률. 불량 확률은 Fault Level이 아니라 진동 크기를 따른다 |
| 제품 | 패키징된 DRAM 칩 |
| 불량 원인 가정 | 연마·세정 장비의 베어링 문제가 칩 불량을 만든다. 진동 센서 `motor01`은 이 장비의 모터·베어링에 붙어 있다 |
| 라인 규모 | 컨베이어 1개, 모터 1개 |
| 생산 속도 | 분당 30개(2초에 1개). 시연 5분 동안 150개 |
| 설비 사양 | RPM, 베어링 형상 등은 임의 값을 설정으로 둔다 |
| PdM 학습 데이터 | 불량 생산 로직을 소유한 이 Component가 생성한다 |
| 실행 환경 | Docker Compose로 로컬 실행. 맥북 브라우저에서 바로 시뮬레이션을 본다 |
| 3D 에셋 | 외부 에셋 없이 직접 모델링한다 |
| 동시 접속 | 고려하지 않는다 |
| 백엔드 프레임워크 | FastAPI |
| 이미지 저장 백엔드 | Python 진동 생성기와 같은 프로세스 (`docs/COMPONENT.md`) |

## 3. 실행 단위

Component는 **맥북 브라우저에서 실행되는 `web`**과 **컨테이너 안의 Python 프로세스 하나인 `server`**로 구성한다. `server`가 빌드된 `web` 정적 파일도 서빙하므로 배포 단위는 컨테이너 하나다. 사용자는 브라우저로 `http://localhost:<포트>`에 접속한다.

```text
 맥북 브라우저                          factory-simulator 컨테이너
┌─────────────────────────┐         ┌─────────────────────────────────────────┐
│ web (Three.js)          │         │ server (Python 프로세스 1개, FastAPI)       │
│ ─ 라인·장비·칩 3D 씬       │ ◀─WS──▶ │ ─ LineState: 상태의 유일한 원본              │
│ ─ 칩 이동·결함 렌더링       │         │ ─ Vibration Model / Generator            │
│ ─ Fault Level UI        │ ─HTTP─▶ │ ─ Product Scheduler (불량 추첨)            │
│ ─ 검사 카메라 캡처         │  (JPEG) │ ─ Image Store (tmp → rename)             │
│ ─ 제품 이미지 표시         │         │ ─ MQTT Adapter (유일한 MQTT client)        │
└─────────────────────────┘         │ ─ Ground Truth Recorder                  │
                                    └──────────────┬──────────────────────────┘
                                                   │
                        ┌──────────────────────────┴───────────────┐
                        ▼                                          ▼
                  MQTT Broker                          Image Storage (/data 볼륨)
             (Shared 5.1, integration 소유)          (Shared 5.4, integration 소유)
```

### 3.1 결정과 근거

| 결정 | 근거 |
|---|---|
| MQTT client는 `server`에만 둔다. `web`은 MQTT에 직접 연결하지 않는다 | Product Created는 이미지 rename 뒤에 발행해야 한다(INTERFACES Image Reference). 저장과 발행이 같은 프로세스에 있어야 순서를 코드 한 곳에서 보장한다. Broker에 WebSocket 리스너가 필요 없고, 외부에 드러나는 구현이 한 곳뿐이다(Shared 15절) |
| 라인 상태의 원본은 `server`의 `LineState`다 | 진동과 불량 확률이 같은 진동 모델 값을 써야 한다. 브라우저를 닫아도 진동은 계속 생성되어야 한다 |
| `web`은 렌더러이자 입력 UI다. 불량 여부와 제품 ID를 결정하지 않는다 | Ground Truth를 `server`에서만 만들고 기록하여 누출 경로를 줄인다(Shared 3.4, 8절) |
| 컨테이너 하나로 배포한다 | `integration`의 compose 정의가 단순해진다. 이미지 볼륨은 이 컨테이너만 쓰기 권한으로 마운트한다 |

## 4. 도메인 모델

### 4.1 생산라인

```text
 [투입] ──▶ 컨베이어 ──▶ [연마·세정 장비] ──▶ [검사 카메라] ──▶ [배출]
                          motor01 (진동 센서)     제품 이미지 캡처
```

- 칩은 투입부에서 2초마다 하나씩 컨베이어에 올라간다.
- 연마·세정 장비를 지나는 동안 불량이 정해진다. 불량 여부는 투입 시 server가 추첨하지만, 결함은 장비를 통과한 뒤에만 보이게 그린다. 시연에서 인과가 눈에 보이도록 하기 위해서다.
- 검사 카메라 위치에서 칩 윗면을 캡처한다. 한 이미지에 칩 하나를 담는다.
- 장비는 가동 중에 회전하고, 진동이 클수록 흔들림을 크게 그린다. 정지하면 회전과 컨베이어가 멈춘다.

### 4.2 제품: 패키징된 DRAM 칩

- 형상: 직사각형 몰드 패키지와 표면 마킹. 크기·색·마킹은 설정 파라미터로 둔다. 구체적인 패키지 형식은 구현 단계에서 정한다.
- 불량 유형: 패키지 표면의 Scratch(긁힘), Dent(찍힘·함몰), Contamination(이물·얼룩). Shared 4.1의 세 가지와 같다.
- 불량 유형 비율은 설정으로 두고 기본값은 균등이다.

### 4.3 진동 모델과 불량 확률

인과 흐름은 Fault Level → 결함 성분 진폭 → 진동 신호, 그리고 결함 성분 진폭 → 불량 확률이다.

1. **결함 성분 진폭**: Fault Level `f`(0~10)에서 베어링 결함 임펄스와 Unbalance 성분의 진폭을 정한다. 기본 곡선은 `A(f) = A_min + (A_max − A_min) × (f/10)^1.3`이다.
2. **진동 신호**: 기본 회전 1X, 2X/3X 고조파, Unbalance(1X 진폭 증가), Bearing Impulse(BPFO/BPFI 주기의 감쇠 임펄스), 가우시안 노이즈를 더한다. 1의 진폭은 해당 결함 성분에 쓰인다.
3. **진동 심각도** `s`: 결함 성분 진폭을 `A_min`과 `A_max`로 0~1 정규화한 값이다.
4. **불량 확률**: `p = p_min + (p_max − p_min) × s²`이며 기본값은 `p_min = 0.02`, `p_max = 0.60`이다.

| Fault Level | s | 불량 확률 | 시연 5분(150개) 동안 예상 불량 수 |
|---|---|---|---|
| 0 | 0 | 2% | 3개 |
| 5 | 0.41 | 12% | 17개 |
| 8 | 0.75 | 34% | 52개 |
| 10 | 1.0 | 60% | 90개 |

- `s`는 생성한 신호를 분석해 구하지 않고 진동 모델의 내부 파라미터로 계산한다. 신호에서 RMS 같은 값을 다시 계산하면 PdM의 Feature Extraction(Shared 17절)을 중복 구현하게 된다.
- 낮은 Fault Level에서는 확률이 거의 변하지 않고 높은 쪽에서 급격히 오른다. 시연에서 차이가 잘 보이고, Operations의 상관분석에서도 관계가 뚜렷하게 나오게 하기 위해서다.
- 모든 계수(`A_min`, `A_max`, 지수, `p_min`, `p_max`, RPM, 베어링 형상)는 설정 파일로 받는다(Shared 14절 Fault Parameters).

## 5. 상태 모델

`server`의 `LineState`만 상태를 바꾼다. `web`은 변경을 요청하고, 결과를 WebSocket으로 받아 그린다.

| 필드 | 값 | 바꾸는 주체 |
|---|---|---|
| `conveyor` | `RUNNING` / `STOPPED` | Conveyor Control 명령(MQTT), 로컬 조작(개발용) |
| `fault_level` | 정수 0~10 | UI, HTTP API |
| `severity` | 0~1 | `fault_level`에서 파생 (4.3절) |
| `product_seq` | 마지막으로 발급한 제품 번호 | Product Scheduler |
| `motor_rpm` | 설정값 또는 0 | `conveyor`에서 파생 |
| `renderer` | 연결된 브라우저 세션 또는 없음 | WebSocket 연결 |

상태 전이 규칙:

- `STOPPED`에서는 칩을 새로 투입하지 않고, 이동 중인 칩은 제자리에 멈춘다. `RUNNING`이 되면 이어서 움직인다.
- 브라우저가 연결되지 않은 동안에는 칩을 투입하지 않는다. 이미지 없는 `product_id`가 발급되지 않게 하기 위해서다. 진동 생성은 브라우저 연결과 무관하게 계속한다.
- 동시 접속은 고려하지 않는다. 마지막으로 연결한 세션을 렌더러로 쓴다.
- 상태가 바뀌면 즉시, 그리고 설정 주기(기본 1초)마다 Line Status를 발행한다. Dashboard 5초 갱신 요건(Shared 2절)보다 짧게 유지한다.

## 6. 주요 흐름

### 6.1 센서 데이터 (Shared 7.1)

```text
Vibration Generator (asyncio 주기 작업)
   │ chunk_period마다 fs × chunk_period개 샘플을 numpy로 생성
   │ 입력: motor_rpm, 결함 성분 진폭(4.3절), 샘플 시계
   ▼
MQTT Adapter ── publish ──▶ Sensor Vibration topic
```

- 온도: 진동 심각도와 운전 시간에 따라 천천히 수렴하는 1차 지연 모델.
- 샘플 시계: 시작 시각(UTC)에 샘플 번호 / fs를 더해 계산한다. 샘플마다 벽시계를 읽지 않으므로 간격이 일정하다.
- 재현성: 난수 seed를 설정으로 받는다.
- 샘플링 레이트, 정지 시 동작, Payload 단위(샘플 1건 vs 배열)는 Shared 계약이 정한다 (12절 O1, O2, O5).

### 6.2 제품과 이미지 (Shared 7.2)

```text
Product Scheduler                web (브라우저)                   server
───────────────────────────────  ──────────────────────────────  ──────────────────────────────
1. 2초마다 product_id 발급
   불량 추첨 p(s) (4.3절)
   결함 유형·위치·크기와
   렌더 파라미터(seed) 결정
2. ── product.spawn ────────────▶ 3. 칩 투입·이동
                                     장비 통과 후 결함 표시
                                  4. 검사 위치 도달 시 product.captured 전송
                                     검사 카메라로 offscreen 렌더 → JPEG
                                  5. POST /api/products/{id}/image ──▶ 6. 요청이 발급한 id와 일치하는지 확인
                                                                      7. products/.P-….jpg.tmp 기록 → rename
                                                                      8. Ground Truth 기록 (6.4절)
                                                                      9. Product Created 발행
                                                                         {product_id, timestamp, image_path}
                                  10. 최근 제품 이미지 표시 ◀── state
```

- 제품 이벤트의 `timestamp`는 **server가 `product.captured` 메시지를 받은 시각**으로 한다. 브라우저 시계를 쓰지 않고 시계를 server 하나로 통일하기 위해서다. 캡처와 수신 사이의 지연은 무시한다. 업로드 완료 시각은 쓰지 않는다(인코딩·전송 시간이 섞인다).
- 업로드가 설정 시간 안에 오지 않으면 그 제품은 Product Created를 발행하지 않고 로그만 남긴다(Shared 12절, 재시도 없음).
- `image_path`는 Image Storage 루트 기준 상대 경로다. 루트는 `IMAGE_ROOT` 설정으로 받는다.
- 시연용 "생산한 제품 이미지 출력"은 `web`이 저장된 이미지를 server에서 받아 화면에 표시하는 것으로 한다. 불량 여부는 표시하지 않는다. 판정은 Vision의 책임이다(Shared 17절).

### 6.3 Conveyor 제어 (Shared 7.3)

```text
Conveyor Control topic ──▶ MQTT Adapter ──▶ LineState.conveyor = STOPPED
                                              ├─▶ motor_rpm = 0 → Vibration Generator에 반영
                                              ├─▶ Product Scheduler 중지
                                              ├─▶ WebSocket state → web이 컨베이어·장비·칩 애니메이션 정지
                                              └─▶ Line Status 발행 (명령 결과 확인용)
```

정지 여부는 판단하지 않는다. 받은 명령을 그대로 수행한다(Shared 4.4 Interlock, 17절).

### 6.4 Ground Truth

- 제품별 실제 불량 여부·유형·결함 위치와 크기, 발생 시점의 `fault_level`과 `severity`는 server의 Ground Truth Recorder만 기록한다.
- Product Created Payload와 `products/` 파일명에는 넣지 않는다(Shared 8절).
- Sensor Vibration Payload의 `fault_level` 포함 여부는 Shared 4.1·5.2절과 8절이 서로 긴장 관계에 있다. 계약에서 정한 대로 따른다 (12절 O2).
- 기록 위치와 형식은 미정이다 (12절 O4).

## 7. Component 내부 인터페이스 (web ↔ server)

Shared 계약이 아니다. 이 저장소 안에서만 쓰며 web과 server를 같은 commit으로 함께 바꾼다.

### WebSocket `/ws`

| 방향 | 메시지 | 내용 |
|---|---|---|
| server → web | `hello` | 실행 모드, 렌더 설정 |
| server → web | `state` | `LineState` 스냅샷과 최근 제품 이미지 경로. 변경 시마다 |
| server → web | `product.spawn` | `product_id`, 렌더 파라미터(결함 유형·위치·크기, randomization seed) |
| web → server | `fault_level.set` | 0~10 정수. server가 범위를 확인한다 |
| web → server | `product.captured` | `product_id`. server가 이 시점을 제품 timestamp로 쓴다 |

`product.spawn`의 결함 정보는 렌더링에 필요한 값이며 Component 밖으로 나가지 않는다.

### HTTP

| 경로 | 용도 |
|---|---|
| `GET /` | 빌드된 web 정적 파일 |
| `POST /api/products/{product_id}/image` | 브라우저가 캡처한 JPEG 업로드 |
| `GET /api/products/{product_id}/image` | 시연 화면의 제품 이미지 표시 |
| `GET /api/state`, `PUT /api/fault-level` | 브라우저 UI 없이 상태 조회·조작 (E2E, 스크립트) |
| `GET /healthz` | 컨테이너 기동 확인 |

인증은 두지 않는다(Shared 13절).

## 8. 실행 모드

| 모드 | 용도 | 렌더러 | MQTT | 출력 |
|---|---|---|---|---|
| interactive | 시연. 맥북 브라우저에서 Fault Level을 바꾼다 | 맥북 브라우저 | 연결 | 이벤트, `products/` |
| dataset-vision | Vision 학습·평가 이미지 대량 생성 | Playwright가 구동하는 Chromium | 연결하지 않음 | `training/`, `evaluation/`와 라벨 |
| dataset-pdm | PdM 학습 진동 데이터 생성 | 없음 (server만 실행) | 연결하지 않음 | 라벨을 붙인 진동 파일 |

- **dataset-vision**: `tools/dataset/`의 실행기가 server를 dataset 설정으로 띄우고 결과를 `training/`, `evaluation/`에 쓴다. Chromium을 컨테이너 안에서 돌릴지 맥 호스트에서 돌릴지는 12절 O9에서 정한다. 라벨 형식도 미정이다(O6).
- **dataset-pdm**: 4.3절과 같은 진동 모델로 Fault Level별 구간을 벽시계와 무관하게 실시간보다 빠르게 생성한다. 각 구간에 `fault_level`과 `severity`를 라벨로 붙인다. 파일 형식과 저장 위치는 PdM과의 계약이다(O10).
- runtime(interactive)의 Randomization 강도는 dataset-vision보다 약하게 두되 설정으로 조정한다. 학습 분포와 운영 분포의 차이는 Vision mAP(Shared 2절)에 영향을 주므로 두 강도를 같은 설정 파일에서 관리한다.
- `integration`의 E2E에서 사람 없이 제품 이미지를 만들려면 브라우저를 자동으로 구동해야 한다. 방식은 O9 결과를 따른다.

## 9. 디렉터리 구조 (제안)

task `scope` glob의 기준이 된다. 확정되면 `docs/COMPONENT.md` 구조 절에 요약한다.

```text
factory-simulator/
├─ web/                          # Three.js 프론트엔드 (Vite + TypeScript)
│  ├─ src/
│  │  ├─ scene/                  # 라인, 컨베이어, 연마·세정 장비, 칩 메시와 애니메이션 (직접 모델링)
│  │  ├─ defects/                # scratch, dent, contamination 렌더링
│  │  ├─ randomization/          # 조명·카메라·위치·회전·배경·결함 파라미터 적용
│  │  ├─ capture/                # 검사 카메라, offscreen 렌더, JPEG 업로드
│  │  ├─ ui/                     # Fault Level 조작, 상태·제품 이미지 표시
│  │  ├─ bridge/                 # WebSocket client와 메시지 타입
│  │  └─ main.ts
│  └─ tests/
├─ server/                       # Python 백엔드
│  ├─ factory_simulator/
│  │  ├─ app.py                  # FastAPI 앱, lifespan에서 주기 작업 등록
│  │  ├─ config.py               # 설정 파일·환경 변수 로드
│  │  ├─ clock.py                # UTC ISO 8601 timestamp, 샘플 시계
│  │  ├─ state.py                # LineState
│  │  ├─ vibration/              # 결함 성분 진폭, 신호 성분(순수 함수), 생성 루프
│  │  ├─ products.py             # product_id 발급, 불량 추첨, 렌더 파라미터
│  │  ├─ storage.py              # tmp 기록 → rename
│  │  ├─ ground_truth.py         # Ground Truth 기록
│  │  ├─ mqtt/                   # client, topic 이름(설정), payload 생성
│  │  ├─ api/                    # WebSocket, HTTP 핸들러
│  │  └─ datasets/               # dataset-pdm 생성기
│  ├─ tests/
│  └─ pyproject.toml
├─ tools/dataset/                # dataset-vision 실행기 (Playwright)
├─ config/config.example.yaml    # 설정 예시 (실제 값은 commit하지 않음)
├─ .env.example
└─ Dockerfile                    # web 빌드 후 server 이미지에 포함
```

의존 방향: `api`·`mqtt`·`datasets` → `state`·`products`·`vibration`·`storage`. `vibration`과 `products`의 추첨 로직은 I/O가 없는 순수 함수로 두어 단위 테스트하고, interactive와 dataset-pdm이 같은 코드를 쓴다.

## 10. 기술 선택

| 영역 | 선택 | 상태 |
|---|---|---|
| server | Python 3.12, FastAPI(uvicorn), numpy | FastAPI는 확정, 나머지 제안 |
| Python 의존성 관리 | uv | 제안 |
| server 테스트 | pytest | 제안 |
| web | Vite, TypeScript, three, npm | 제안. npm은 도구 수를 줄이기 위해 |
| MQTT client | aiomqtt 또는 paho-mqtt 2.x | 미정. asyncio 루프 안에서 발행·구독 가능한 것 |
| 브라우저 자동화 | Playwright Chromium | 제안. dataset-vision과 E2E |

진동은 chunk 단위로 벡터화해 생성하므로 한 asyncio 프로세스로 충분하다. 성능 최적화는 하지 않는다(Shared 2절).

## 11. 설정과 검증

### 설정 (Shared 14절, CONVENTIONS)

코드에 두지 않고 `config.yaml`과 환경 변수로 받는다: MQTT Broker URL, Topic 이름, `IMAGE_ROOT`, HTTP 포트, sampling rate, chunk 주기, motor RPM, 베어링 형상, 결함 성분 진폭 곡선, 불량 확률 계수, 불량 유형 비율, 생산 주기(기본 2초), Randomization 강도, 업로드 제한 시간, Line Status 주기, 난수 seed, `sensor_id`.

### 검증 전략

| 대상 | 방법 |
|---|---|
| 진동 생성 | 알려진 입력에서 기대 주파수(1X, 2X, BPFO)에 성분이 있는지 테스트한다. 테스트 안에서만 numpy FFT를 쓰며 런타임 분석 기능이 아니다 |
| 불량 확률 | 고정 seed에서 Fault Level이 오를수록 불량률이 단조 증가하고, 4.3절 표의 값 근처인지 확인한다 |
| 이미지 저장 | 최종 경로에 불완전한 파일이 나타나지 않는지, 발행이 rename 뒤인지 확인한다 |
| Payload | ID 형식(`^P-[0-9]{8}$`), timestamp 형식, Product Created에 Ground Truth 필드가 없는지 확인한다 |
| 제어 | STOP 수신 후 칩 투입 중지, `motor_rpm` 0, Line Status 발행 |
| 생산 속도 | 가동 5분 동안 Product Created가 약 150건 발행되는지 확인한다 |
| web | 타입 검사, 빌드, 순수 로직 단위 테스트, Playwright로 페이지 로드와 캡처 업로드 확인 |

실제로 실행해 본 명령만 `agent/config.yaml`의 `verify`에 올린다.

## 12. 미결 사항

모든 항목의 최종 결정자는 책임자(사용자)다. "Shared"로 표시한 항목은 계약 문서에 반영해야 하므로 Shared 절차(`agent/core/process/90-shared.md` 5절)로 제안하고, 결정 전에는 해당 Payload에 의존하는 구현을 확정하지 않는다.

| ID | 질문 | 반영 위치 | 초안의 가정·제안 |
|---|---|---|---|
| O1 | Sensor Vibration Payload가 샘플 1건인지 배열(chunk)인지, 샘플링 레이트는 얼마인지. BPFO/BPFI를 보려면 kHz 샘플링이 필요해 샘플당 메시지는 비현실적이다 | Shared (INTERFACES) | 배열 chunk: `timestamp`(첫 샘플), `sample_rate`, `vibration_x/y/z[]`, `temperature` |
| O2 | 센서 Payload에 `fault_level`을 넣는지. PdM이 같은 Topic을 구독하므로 8절과 충돌한다 | Shared | Sensor Topic에서 빼고 Line Status에만 싣는다. TSDB 적재에 필요하면 Operations가 Line Status와 결합 |
| O3 | `product_id` 유일성 범위와 재기동 시 순번. 순번이 초기화되면 rename이 기존 이미지를 덮어쓴다 | Shared (CONVENTIONS) + 이 Component | 기동 시 `products/`의 최대 번호 다음부터 발급 |
| O4 | runtime Ground Truth의 기록 위치와 형식 | 이 Component, Vision과 맞춤 | `evaluation/runtime/` 아래 JSON Lines. Vision은 평가에만 사용 |
| O5 | Conveyor 정지 시 진동 발행을 멈추는지, 저진폭 노이즈를 계속 보내는지 | Shared | 모터 정지 상태의 노이즈를 계속 발행 |
| O6 | `training/`·`evaluation/` 라벨 형식(YOLO txt, COCO JSON 등) | Shared (INTERFACES) | 미정 |
| O7 | Conveyor Control 명령 집합(STOP만인지 START 포함인지)과 Line Status 필드 | Shared | STOP·START 둘 다. Shared 16절 "Conveyor Start / Stop Control" |
| O8 | `sensor_id` 형식 | Shared (CONVENTIONS) | `motor01` |
| O9 | dataset-vision과 E2E에서 브라우저를 어디서 구동할지 (컨테이너 안 headless Chromium vs 맥 호스트 Playwright) | 이 Component, `integration`과 맞춤 | GPU 없는 컨테이너에서 WebGL 렌더링이 되는지 확인한 뒤 결정 |
| O10 | PdM 학습 진동 데이터의 파일 형식과 저장 위치. Shared 5.4절 Image Storage에는 진동 데이터 디렉터리가 없다 | Shared (ARCHITECTURE 5.4, INTERFACES) | 미정 |
