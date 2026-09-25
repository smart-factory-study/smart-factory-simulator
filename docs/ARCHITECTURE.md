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
| PdM 학습 진동 데이터 생성 | 데이터베이스 접근 (Operations만 기록) |
| | Vision 학습·평가 이미지 생성 (2절 결정, Shared 4.1과 다름: 12절 O12) |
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
| Vision 학습 이미지 | 생성하지 않는다. Shared 4.1 Vision Dataset Generation과 다르므로 Shared 반영이 필요하다 (12절 O12) |
| 렌더링 환경 | 맥북의 일반 브라우저만 쓴다. headless 브라우저와 브라우저 자동화(Playwright 등)는 쓰지 않는다 |
| 실행 환경 | Docker Compose로 로컬 실행. 맥북 브라우저에서 바로 시뮬레이션을 본다 |
| 3D 에셋 | 외부 에셋 없이 직접 모델링한다. 형상이 고정된 장비(컨베이어, 연마·세정 장비, 검사 카메라 하우징)는 Blender bpy 스크립트로 만들어 glTF(`.glb`)로 내보낸다. 결함·칩 마킹·애니메이션은 web 코드로 그린다. 절차는 `blender/README.md` |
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
                  MQTT Broker                    Image Storage (/data, named volume)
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
- 불량 여부와 결함은 **투입 시점의 severity**로 server가 정한다. 결함을 장비 통과 뒤에만 보이게 그리는 것은 표현일 뿐이며, 시연에서 인과가 눈에 보이도록 하기 위해서다.
- 그래서 Fault Level을 바꾼 직후 이미 컨베이어에 있는 칩은 이전 severity로 만들어진다. 투입부터 장비까지의 이동 시간만큼 반영이 늦으며, 시연에서는 이를 허용한다.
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
- 설비 기본값(임의 값): 1,800 RPM(회전 30 Hz), 베어링 형상은 CWRU 공개 데이터셋과 같은 SKF 6205를 빌린다. 이때 BPFO ≈ 107.5 Hz(3.585×), BPFI ≈ 162.5 Hz(5.415×), FTF ≈ 12.0 Hz, 볼 결함 피크 2×BSF ≈ 141.4 Hz다. 공식은 BPFO = (n·fr/2)(1 − (d/D)cosφ), BPFI = (n·fr/2)(1 + (d/D)cosφ)이다.

## 5. 상태 모델

`server`의 `LineState`만 상태를 바꾼다. `web`은 변경을 요청하고, 결과를 WebSocket으로 받아 그린다.

| 필드 | 값 | 바꾸는 주체 |
|---|---|---|
| `conveyor` | `RUNNING` / `STOPPED` | Conveyor Control 명령(MQTT), 로컬 조작(개발용) |
| `fault_level` | 정수 0~10 | UI, HTTP API |
| `severity` | 0~1 | `fault_level`에서 파생 (4.3절) |
| `product_seq` | 마지막으로 발급한 제품 번호 | Product Scheduler |
| `motor_rpm` | 설정값 또는 0 | `conveyor`에서 파생 |
| `in_flight` | 발급했지만 아직 저장되지 않은 제품 목록 (`product_id` → 발급 시각, 불량 정보) | Product Scheduler가 추가, 이미지 저장·만료·렌더러 교체 때 제거 |
| `renderer` | 현재 렌더러의 세션 ID 또는 없음 | WebSocket 연결 |
| `renderer_visible` | 브라우저 탭이 화면에 보이는지 | `web`의 `visibility` 메시지 |

상태 전이 규칙:

- `STOPPED`에서는 칩을 새로 투입하지 않고, 이동 중인 칩은 제자리에 멈춘다. `RUNNING`이 되면 이어서 움직인다.
- 브라우저가 연결되지 않았거나 탭이 숨겨진(`renderer_visible = false`) 동안에는 칩을 투입하지 않는다. 이미지 없는 `product_id`가 발급되지 않게 하기 위해서다. 진동 생성은 브라우저 상태와 무관하게 계속한다.
- 탭이 숨겨지거나 창이 최소화·가려지면 Chrome과 Safari 모두 `requestAnimationFrame`을 멈춘다. WebSocket을 열어 두어도 예외가 아니다. 그래서 숨김 상태에서는 칩 이동과 캡처가 멈추므로 server는 투입을 멈춘다. 다시 보이면 투입을 재개한다. 업로드 제한 시간은 멈추지 않는다. 대신 넉넉한 고정값(기본 60초)으로 두어, 짧은 숨김에서는 이동 중이던 칩이 이어서 처리되고 긴 숨김에서는 만료된다.
- 운영 규칙: 시연 중에는 시뮬레이션 탭을 앞에 띄워 둔다. 숨김 감지는 `blur`가 아니라 `document.visibilityState`로 한다. 창이 다른 창에 완전히 가려졌을 때 `hidden`으로 보고되는지는 시연용 맥북에서 확인한다.
- 동시 접속은 고려하지 않는다. 연결마다 세션 ID를 붙이고, 마지막으로 연결한 세션을 렌더러로 쓴다.
- 연결이 끊기면 그 세션이 현재 렌더러일 때만 렌더러를 비운다. 새로고침할 때 이전 연결이 새 연결보다 늦게 끊겨도 새 렌더러가 지워지지 않게 하기 위해서다.
- 렌더러가 바뀌거나 없어지면 `in_flight`의 제품을 모두 버린다(Product Created 없음). 새 브라우저는 빈 컨베이어에서 시작한다.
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
- 생성 주기: `sleep(chunk_period)`를 반복하지 않고, monotonic clock 기준 `시작 시각 + k × chunk_period`를 k번째 chunk의 목표 시각으로 삼아 기다린다. 반복마다 조금씩 늦는 지연이 쌓이면 샘플 시계가 벽시계보다 뒤처져 제품 timestamp와 어긋나기 때문이다(1 ms씩이면 5분에 약 3초). 목표 시각을 이미 넘겼으면 기다리지 않고 바로 다음 chunk를 만든다.
- 재현성: 난수 seed를 설정으로 받는다.
- 샘플링 레이트, 정지 시 동작, Payload 단위(샘플 1건 vs 배열)는 Shared 계약이 정한다 (12절 O1, O2, O5).
- 계약 제안값 (O1): 샘플링 10 kHz, 0.1초마다 chunk 발행(축당 1,000샘플), JSON 숫자 배열. 메시지 약 28 KB, 초당 10개(약 275 KB/s)다. Mosquitto 2.1의 기본 `max_packet_size` 2 MB보다 훨씬 작다.
  - 10 kHz면 Nyquist 5 kHz로 BPFI 10차 고조파(약 1.6 kHz)와 2~4 kHz대에 넣을 합성 공진 성분까지 담는다.
  - 전송 단위(0.1초 chunk)와 분석 단위는 다르다. BPFO(107.5 Hz)를 인접한 3X·4X 고조파(90·120 Hz)와 나누려면 약 1 Hz 해상도, 즉 1초 윈도우가 필요하다. PdM이 chunk를 모아 분석한다는 전제를 계약에 적는다.
  - 대역폭을 줄여야 하면 base64 float32로 바꿔 약 57%로 줄일 수 있다. 시연 규모에서는 필요 없다.

### 6.2 제품과 이미지 (Shared 7.2)

```text
Product Scheduler                web (브라우저)                   server
───────────────────────────────  ──────────────────────────────  ──────────────────────────────
1. 2초마다 product_id 발급
   in_flight에 추가
   불량 추첨 p(s) (4.3절)
   결함 유형·위치·크기와
   렌더 파라미터(seed) 결정
2. ── product.spawn ────────────▶ 3. 칩 투입·이동
                                     장비 통과 후 결함 표시
                                  4. 검사 위치 도달 시
                                     검사 카메라로 offscreen 렌더 → JPEG
                                  5. POST /api/products/{id}/image ──▶ 6. 수신 시각을 제품 timestamp로 기록
                                                                         id가 in_flight에 있는지 확인
                                                                      7. products/.P-….jpg.tmp 기록 → rename
                                                                      8. Ground Truth 기록 (6.4절)
                                                                      9. Product Created 발행
                                                                         {product_id, timestamp, image_path}
                                                                         in_flight에서 제거
                                  10. 최근 제품 이미지 표시 ◀── state
```

- 제품 이벤트의 `timestamp`는 **server가 이미지 POST를 받은 시각**으로 한다. 브라우저 시계를 쓰지 않고 시계를 server 하나로 통일하기 위해서다. 캡처부터 수신까지의 인코딩·전송 지연(수십 ms)은 무시한다.
- 캡처 알림을 WebSocket으로 따로 보내지 않는다. WebSocket과 HTTP는 서로 다른 연결이라 도착 순서가 보장되지 않기 때문이다. 이미지 POST 하나가 캡처 이벤트다.
- `in_flight`에 들어간 뒤 제한 시간(기본 60초) 안에 업로드가 오지 않으면 목록에서 지우고 Product Created를 발행하지 않는다. 로그만 남긴다(Shared 12절, 재시도 없음). `in_flight`에 없는 id의 업로드는 거부한다.
- `image_path`는 Image Storage 루트 기준 상대 경로다. 루트는 `IMAGE_ROOT` 설정으로 받는다.
- 저장 구현 규칙:
  - 임시 파일은 최종 파일과 **같은 디렉터리**에 점으로 시작하는 이름(`.P-….jpg.tmp`)으로 만든다. 다른 마운트로의 rename은 실패(EXDEV)하고, 점 이름은 `*.jpg` 조회에 걸리지 않는다.
  - 끝까지 쓰고 닫은 뒤 `os.rename()`한다. rename이 성공했을 때만 Product Created를 발행하고, 실패하면 임시 파일을 지운다.
  - fsync는 하지 않는다. 같은 Linux 커널 안에서 다른 컨테이너가 보는 데에는 필요 없고, 전원 차단 내구성은 범위 밖이다(Shared 12절).
- Image Storage는 Docker가 관리하는 일반 **named volume**이어야 한다. named volume은 Docker Desktop의 Linux VM 안 ext4에 있어서 두 컨테이너가 같은 파일시스템을 보고, rename 원자성이 그대로 적용된다. macOS 폴더를 연결하는 bind mount(VirtioFS)는 파일 크기·stat 갱신이 늦는 알려진 문제가 있어 쓰지 않는다. 볼륨 정의는 `integration` 소유이므로 이 조건을 전달한다 (12절 O13).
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

- 제품별 실제 불량 여부·유형·결함 위치와 크기, 불량을 정한 투입 시각과 그때의 `fault_level`·`severity`는 server의 Ground Truth Recorder만 기록한다.
- Product Created Payload와 `products/` 파일명에는 넣지 않는다(Shared 8절).
- Sensor Vibration Payload의 `fault_level`: 현재 Shared 계약(4.1절 최소 데이터, 5.2절)은 센서 데이터에 `fault_level`을 포함한다. 그런데 이 Topic은 PdM이 구독하고, Shared 8절은 Vision 예시에서 추론 입력 메시지에 정답을 싣는 것 자체를 금지로 보여 준다. 그래서 둘은 긴장 관계다. 12절 O2의 제안은 Shared 4.1·5.2절을 고쳐야 하며, **고치기 전까지는 현재 계약대로 `fault_level`을 포함해 발행한다.**
- 기록 위치와 형식은 미정이다 (12절 O4).

## 7. Component 내부 인터페이스 (web ↔ server)

Shared 계약이 아니다. 이 저장소 안에서만 쓰며 web과 server를 같은 commit으로 함께 바꾼다.

### WebSocket `/ws`

| 방향 | 메시지 | 내용 |
|---|---|---|
| server → web | `hello` | 세션 ID, 실행 모드, 렌더 설정 |
| server → web | `state` | `LineState` 스냅샷과 최근 제품 이미지 경로. 변경 시마다 |
| server → web | `product.spawn` | `product_id`, 렌더 파라미터(결함 유형·위치·크기, randomization seed) |
| web → server | `fault_level.set` | 0~10 정수. server가 범위를 확인한다 |
| web → server | `visibility` | `visible` 또는 `hidden`. 연결 직후와 `visibilitychange` 때 보낸다 |

`product.spawn`의 결함 정보는 렌더링에 필요한 값이며 Component 밖으로 나가지 않는다.

### HTTP

| 경로 | 용도 |
|---|---|
| `GET /` | 빌드된 web 정적 파일 |
| `POST /api/products/{product_id}/image` | 브라우저가 캡처한 JPEG 업로드. 수신 시각이 제품 timestamp다 |
| `GET /api/products/{product_id}/image` | 시연 화면의 제품 이미지 표시 |
| `GET /api/state`, `PUT /api/fault-level` | 브라우저 UI 없이 상태 조회·조작 (스크립트, 디버깅) |
| `GET /healthz` | 컨테이너 기동 확인 |

인증은 두지 않는다(Shared 13절).

## 8. 실행 모드

| 모드 | 용도 | 렌더러 | MQTT | 출력 |
|---|---|---|---|---|
| interactive | 시연. 맥북 브라우저에서 Fault Level을 바꾼다 | 맥북 브라우저 | 연결 | 이벤트, `products/` |
| dataset-pdm | PdM 학습 진동 데이터 생성 | 없음 (server만 실행) | 연결하지 않음 | 라벨을 붙인 진동 파일 |

- **dataset-pdm**: 4.3절과 같은 진동 모델로 Fault Level별 구간을 벽시계와 무관하게 실시간보다 빠르게 생성한다. 각 구간에 `fault_level`과 `severity`를 라벨로 붙인다. 파일 형식과 저장 위치는 PdM과의 계약이다(O10).
- 렌더링은 사람이 연 맥북 브라우저에서만 일어난다. headless 브라우저를 쓰지 않으므로, 브라우저를 열지 않은 상태에서는 진동과 Line Status만 발행되고 제품은 생성되지 않는다(5절). 사람 없이 제품 이미지까지 만드는 자동 E2E는 범위 밖이다.
- interactive 모드의 제품 이미지에는 약한 Randomization(위치·회전·조명의 작은 변화)을 설정으로 적용할 수 있다. 기본값은 끈다.

## 9. 디렉터리 구조 (제안)

task `scope` glob의 기준이 된다. 확정되면 `docs/COMPONENT.md` 구조 절에 요약한다.

```text
factory-simulator/
├─ web/                          # Three.js 프론트엔드 (Vite + TypeScript)
│  ├─ src/
│  │  ├─ scene/                  # 장비 .glb 로드와 배치, 칩 메시(코드), 애니메이션
│  │  ├─ defects/                # scratch, dent, contamination 렌더링
│  │  ├─ randomization/          # 제품 위치·회전·조명의 약한 변화 (선택)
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
├─ blender/                      # 장비 3D 모델 (절차: blender/README.md)
│  ├─ scripts/                   # 모델 생성 bpy 스크립트. 모델의 원본
│  ├─ exports/                   # 스크립트가 만든 .glb (commit)
│  ├─ renders/                   # 리뷰용 미리보기 이미지 (commit)
│  └─ sources/                   # GUI로 편집한 .blend (예외일 때만)
├─ config/default.yaml           # 검증한 시연 기본값 (비밀값이 없으므로 그대로 commit)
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
| 3D 모델링 | Blender(bpy 스크립트, 공식 Claude 커넥터), glTF 2.0 바이너리(`.glb`) | 확정. web의 `.glb` 로드 방식은 web 구조 task에서 정한다 |
| MQTT client | aiomqtt 또는 paho-mqtt 2.x | 미정. asyncio 루프 안에서 발행·구독 가능한 것 |

진동은 chunk 단위로 벡터화해 생성하므로 한 asyncio 프로세스로 충분하다. 성능 최적화는 하지 않는다(Shared 2절).

## 11. 설정과 검증

### 설정 (Shared 14절, CONVENTIONS)

코드에 두지 않고 설정 파일과 환경 변수로 받는다. 검증한 시연 기본값은 `config/default.yaml`에 commit해 별도 준비 없이 실행되게 하고, 환경마다 다른 값(Broker URL, `IMAGE_ROOT`, 포트)만 환경 변수로 덮어쓴다. 대상: MQTT Broker URL, Topic 이름, `IMAGE_ROOT`, HTTP 포트, sampling rate, chunk 주기, motor RPM, 베어링 형상, 결함 성분 진폭 곡선, 불량 확률 계수, 불량 유형 비율, 생산 주기(기본 2초), Randomization 강도, 업로드 제한 시간, Line Status 주기, 난수 seed, `sensor_id`.

### 검증 전략

| 대상 | 방법 |
|---|---|
| 진동 생성 | 알려진 입력에서 기대 주파수(1X, 2X, BPFO)에 성분이 있는지 테스트한다. 테스트 안에서만 numpy FFT를 쓰며 런타임 분석 기능이 아니다 |
| 불량 확률 | 추첨 결과가 아니라 함수를 테스트한다. `A(f)`, `s`, `p(s)`가 4.3절 식·표의 값과 일치하고 Fault Level에 대해 단조 증가하는지 확인한다 |
| 이미지 저장 | 최종 경로에 불완전한 파일이 나타나지 않는지, 발행이 rename 뒤인지 확인한다 |
| Payload | ID 형식(`^P-[0-9]{8}$`), timestamp 형식, Product Created에 Ground Truth 필드가 없는지 확인한다 |
| 제어 | STOP 수신 후 칩 투입 중지, `motor_rpm` 0, Line Status 발행 |
| 생산 속도 | 가동 5분 동안 투입이 150건인지 확인한다. Product Created는 이동 시간만큼 늦게 발행되므로, 투입을 멈춘 뒤 컨베이어 위 칩이 모두 처리되면 150건인지 확인한다 |
| 탭 숨김 | `visibility: hidden` 수신 시 투입이 멈추고 `visible`에서 재개되는지 테스트한다. 실제 브라우저 동작은 맥북에서 탭 전환·최소화·창 가림으로 수동 확인한다 |
| 렌더러 교체 | 이전 세션의 끊김이 새 렌더러를 지우지 않는지, 교체 시 `in_flight`가 비워지는지, 만료된 id의 업로드가 거부되는지 테스트한다 |
| 샘플 시계 | 5분 가동 뒤 마지막 chunk의 timestamp와 벽시계 차이가 chunk 주기 이내인지 확인한다 |
| 3D 모델 | 스크립트를 명령줄(`--background`)로 다시 실행해 같은 `.glb`가 나오는지, web이 쓰는 노드 이름이 있는지 확인한다. 외형은 미리보기 이미지로 사람이 리뷰한다 (`blender/README.md` 7절) |
| web | 타입 검사, 빌드, 순수 로직 단위 테스트. 페이지 로드와 캡처 업로드는 맥북 브라우저에서 수동으로 확인한다 |

실제로 실행해 본 명령만 `agent/config.yaml`의 `verify`에 올린다.

## 12. 미결 사항

모든 항목의 최종 결정자는 책임자(사용자)다. "Shared"로 표시한 항목은 계약 문서에 반영해야 하므로 Shared 절차(`agent/core/process/90-shared.md` 5절)로 제안하고, 결정 전에는 해당 Payload에 의존하는 구현을 확정하지 않는다.

| ID | 질문 | 반영 위치 | 초안의 가정·제안 |
|---|---|---|---|
| O1 | Sensor Vibration Payload가 샘플 1건인지 배열(chunk)인지, 샘플링 레이트는 얼마인지. BPFO/BPFI를 보려면 kHz 샘플링이 필요해 샘플당 메시지는 비현실적이다 | Shared (INTERFACES) | 10 kHz, 0.1초 chunk, JSON 배열: `timestamp`(첫 샘플), `sample_rate`, `vibration_x/y/z[]`, `temperature`. PdM은 chunk를 모아 1초 윈도우로 분석 (6.1절) |
| O2 | 센서 Payload에 `fault_level`을 넣는지. PdM이 같은 Topic을 구독하므로 8절과 충돌한다 | Shared | Sensor Topic에서 빼고 Line Status에만 싣는다. TSDB 적재에 필요하면 Operations가 Line Status와 결합. Shared 4.1·5.2절 변경이 필요하며, 변경 전까지는 현재 계약대로 포함한다 (6.4절) |
| O3 | `product_id` 유일성 범위와 재기동 시 순번. 순번이 초기화되면 rename이 기존 이미지를 덮어쓴다 | Shared (CONVENTIONS) + 이 Component | 기동 시 `products/`의 최대 번호 다음부터 발급 |
| O4 | runtime Ground Truth의 기록 위치와 형식 | Shared (ARCHITECTURE 5.4, INTERFACES) | O12로 `evaluation/`을 이 Component가 쓰지 않게 되므로, Image Storage에 `ground_truth/` 디렉터리를 새로 두고 JSON Lines로 기록. 평가에만 사용 |
| O5 | Conveyor 정지 시 진동 발행을 멈추는지, 저진폭 노이즈를 계속 보내는지 | Shared | 모터 정지 상태의 노이즈를 계속 발행 |
| O7 | Conveyor Control 명령 집합(STOP만인지 START 포함인지)과 Line Status 필드 | Shared | STOP·START 둘 다. Shared 16절 "Conveyor Start / Stop Control" |
| O8 | `sensor_id` 형식 | Shared (CONVENTIONS) | `motor01` |
| O10 | PdM 학습 진동 데이터의 파일 형식과 저장 위치. Shared 5.4절 Image Storage에는 진동 데이터 디렉터리가 없다 | Shared (ARCHITECTURE 5.4, INTERFACES) | 미정 |
| O11 | PdM Inference 100 ms 이내(Shared 2절)를 어느 시점부터 재는지. 메시지 수신부터면 윈도우 길이와 무관하고, 샘플 생성부터면 chunk 주기가 예산을 차지한다 | Shared (ARCHITECTURE 2절, INTERFACES) | 메시지 수신부터 결과 발행까지 |
| O12 | Vision 학습·평가 이미지를 이 Component가 만들지 않기로 했다. Shared ARCHITECTURE 4.1 Vision Dataset Generation과 INTERFACES Image Reference의 `training/`·`evaluation/` 기록 주체를 고쳐야 한다 | Shared (ARCHITECTURE 4.1, 17절, INTERFACES) | 학습 데이터 출처는 Vision이 정한다 |
| O13 | `integration`의 Shared Infrastructure 정의에 반영할 조건 | `integration` | Image Storage는 일반 named volume(호스트 bind 금지). Mosquitto는 2.1.x로 버전을 고정한다(2.1부터 `max_packet_size` 기본 2 MB, 넘으면 연결이 끊긴다) |

O6(학습 이미지 라벨 형식)과 O9(headless 브라우저 구동 위치)는 Vision 학습 이미지를 만들지 않고 headless를 쓰지 않기로 하면서 없앴다.

## 13. 조사 근거

2026-09-24에 Aside 브라우저로 조사했다. 시연용 수준으로 줄여 조사했으므로 "확인되지 않음"으로 적은 부분은 구현하면서 맥북에서 직접 확인한다.

| 주제 | 결론 | 주요 출처 |
|---|---|---|
| 컨테이너 안 WebGL | Docker Desktop for Mac은 컨테이너에 GPU를 넘기지 않는다. 최신 Chrome은 SwiftShader로 자동 전환하지 않는다. headless는 쓰지 않기로 해 설계에서 뺐다 | docs.docker.com/desktop/features/gpu, developer.chrome.com/blog/chrome-138-beta |
| 탭 숨김 | Chrome·Safari 모두 숨김·최소화·가림 상태에서 rAF를 멈추고, WebSocket은 타이머 제한 면제 조건이 아니다. 창 가림 시 `hidden` 보고 여부는 확인되지 않음 | developer.chrome.com/blog/background_tabs, webkit.org/blog/8970, developer.chrome.com/blog/timer-throttling-in-chrome-88 |
| 진동 부하 | 베어링 결함 주파수 공식, CWRU 12/48 kHz 샘플링, Mosquitto 2.1 `max_packet_size` 기본 2 MB. payload 크기는 계산값이다 | engineering.case.edu/bearingdatacenter, mosquitto.org/man/mosquitto-conf-5.html |
| 볼륨 rename | POSIX·Linux rename은 같은 파일시스템 안에서 원자적이다. named volume은 VM 안 ext4다. VirtioFS bind mount에는 stat 갱신 지연 이슈가 열려 있다. named volume에서의 보장은 문서가 아니라 추론이다 | man7.org rename(2), docs.docker.com/engine/storage/volumes, github.com/docker/for-mac/issues/7501 |
