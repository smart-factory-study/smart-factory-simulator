# Factory Simulator — Component 도메인 설명

시스템 내 책임은 Shared `docs/ARCHITECTURE.md` 4.1절, 16절과 17절(Responsibility Summary)이 기준이다. 이 파일은 그 범위 안에서 저장소 수준의 세부를 적는다. 설계의 근거와 세부는 `docs/ARCHITECTURE.md`(Component 아키텍처 초안)에 있다.

Agent가 계획·구현·검증할 때 참조하는 이 Component의 도메인 슬롯이다. `agent/core`의 절차는 도메인을 모르므로 도메인 지식은 이 파일에만 둔다. 사람이 리뷰한다.

## 목적과 책임

패키징된 DRAM 칩 생산라인을 맥북 브라우저에 3D로 보여 주는 시뮬레이터다. Fault Level(0~10)에 따라 연마·세정 장비의 합성 진동을 만들고, 그 진동 크기에서 정한 불량 확률로 칩을 생산해 제품 이미지를 저장하고, 센서·제품·라인 상태 이벤트를 MQTT로 발행한다(`docs/ARCHITECTURE.md` 1절, 4절).

## 경계

- 하지 않는 일: FFT·Feature Extraction·Health Index 등 PdM 분석, Vision 추론과 Vision 학습·평가 이미지 생성, 라인 정지 여부 판단(받은 Conveyor Control 명령만 수행), 데이터베이스 접근, 설비-품질 통계와 Dashboard, Ground Truth를 AI 추론 입력으로 전달. headless 브라우저와 브라우저 자동화도 쓰지 않는다.
- 소유하는 데이터·자원: `LineState`(라인 상태의 유일한 원본), 진동 모델과 불량 확률 로직, `product_id`·`sensor_id`·Timestamp 생성, Image Storage의 `products/` 쓰기, runtime Ground Truth 기록, PdM 학습 진동 데이터(dataset-pdm 모드), 장비 3D 모델(`blender/`).
- Integration Component가 아니다. MQTT Broker와 Image Storage 볼륨 정의는 `integration`이 소유한다.

## 용어

| 용어 | 뜻 |
|---|---|
| Fault Level | 사람이 UI에서 정하는 0~10 정수. 장비 베어링 결함의 정도 |
| severity (`s`) | 결함 성분 진폭을 0~1로 정규화한 진동 심각도. 불량 확률은 Fault Level이 아니라 이 값을 따른다 |
| `LineState` | server가 가진 라인 상태(conveyor, fault_level, severity, in_flight 등). web은 변경을 요청하고 결과를 받아 그리기만 한다 |
| `in_flight` | 발급했지만 이미지가 아직 저장되지 않은 제품 목록 |
| 렌더러 | 현재 3D 씬을 그리고 캡처하는 브라우저 세션. 마지막으로 연결한 하나만 쓴다 |
| Ground Truth | 제품별 실제 불량 여부·유형·위치. server만 기록하고 이벤트와 파일명에는 넣지 않는다 |
| interactive / dataset-pdm | 실행 모드. 시연용 / PdM 학습 진동 데이터 생성용(브라우저·MQTT 없음) |
| 에셋 | Blender bpy 스크립트로 만든 장비 `.glb`(컨베이어, 연마·세정 장비, 검사 카메라) |
| 노드 이름 약속 | web이 이름으로 찾는 `.glb` 노드와 기준점(`blender/docs/ASSET_PLAN.md` 2.3절) |

## 구조

task `scope` glob의 기준이다. 현재 저장소에는 `blender/`와 `docs/`만 있고, `web/`·`server/`는 해당 task가 만든다(`docs/ARCHITECTURE.md` 9절).

| 경로 | 역할 |
|---|---|
| `web/**` | Three.js 프론트엔드(Vite + TypeScript). 3D 씬, 칩·결함 렌더링, 검사 카메라 캡처와 JPEG 업로드, Fault Level UI |
| `server/**` | Python 프로세스 하나(FastAPI). `LineState`, 진동 생성기, 제품 스케줄러, 이미지 저장, MQTT Adapter, Ground Truth 기록. **이미지 저장 백엔드는 진동 생성기와 같은 프로세스에 둔다** |
| `blender/scripts/**` | 장비 모델 생성 bpy 스크립트. 모델의 원본. 공용 기준은 `blender/scripts/_lib/contract.py` |
| `blender/exports/`, `blender/renders/` | 스크립트가 명령줄 실행으로 만든 `.glb`와 미리보기 PNG(commit) |
| `blender/docs/**`, `blender/README.md` | 모델링 규칙과 에셋 작업 계획 |
| `config/default.yaml`, `.env.example`, `Dockerfile` | 시연 기본 설정, 환경 변수 예시, 단일 컨테이너 빌드 |
| `docs/**` | Component 아키텍처, 이 파일, 와이어프레임 |

이미지 저장과 이벤트 발행은 Shared `docs/INTERFACES.md`의 Image Reference 규칙을 따른다: 같은 디렉터리에 임시 이름(`.P-….jpg.tmp`)으로 기록 → `rename` → 성공했을 때만 Product Created 발행. MQTT에는 `products/P-00001024.jpg` 같은 Image Storage 루트 기준 상대 경로만 싣는다.

## 외부 의존과 계약

- Shared 계약: task의 `contract`에 적고 `agent/core/process/90-shared.md` 1절로 `contract_ref` 기준 문서를 읽는다. 현재 `contract_ref`는 null이므로 MQTT Payload·Topic에 의존하는 구현은 계약 채택 전에 확정하지 않는다(`docs/ARCHITECTURE.md` 12절 미결 사항).
- 그 외 의존: MQTT Broker와 Image Storage named volume(`integration` 소유), Blender 5.2.2 LTS(`/opt/homebrew/bin/blender`, 에셋 생성), Python 3.12·FastAPI·numpy(server), Vite·TypeScript·three(web). 외부 3D 모델·텍스처·HDRI는 쓰지 않는다.

## 실행·검증 환경

- 실행: Docker Compose로 로컬에서 컨테이너 하나(server가 빌드된 web 정적 파일도 서빙)를 띄우고 맥북의 일반 브라우저로 `http://localhost:<포트>`에 접속한다. Broker URL, `IMAGE_ROOT`, 포트는 환경 변수로 받는다. server·web·Docker 구성은 아직 없다.
- 이미지 저장 백엔드: 같은 server 프로세스의 `POST /api/products/{product_id}/image`가 브라우저 캡처 JPEG를 받아 Image Storage 볼륨에 위 규칙대로 저장한다.
- 에셋: `blender --background --factory-startup --python blender/scripts/<model>.py`로 만들고, 검사는 Blender 없이 `python3 blender/scripts/check_glb.py <model>`로 한다(`blender/docs/ASSET_PLAN.md` 3절). 외형은 `blender/renders/`의 미리보기로 사람이 리뷰한다.
- 렌더링과 캡처는 사람이 연 맥북 브라우저에서만 일어나므로 제품 이미지까지 포함한 자동 E2E는 범위 밖이다. 브라우저 동작은 수동으로 확인한다.

공통 검증 명령은 `agent/config.yaml`의 `verify`에 둔다.
