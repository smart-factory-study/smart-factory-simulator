# 결정 기록

> 목적: 이 Component 안에서 내린 설계·절차 결정과 그 이유를 한 곳에 둔다. 다른 Component와의 약속은 `AGREEMENTS.md`에 있다.
> 읽어야 할 때: spec의 값이나 규칙이 왜 그런지 알아야 할 때, 결정을 바꾸려 할 때.
> 기준일: 2026-09-25. 책임자가 남은 설계 결정을 모두 위임했고(채팅 지시), 아래는 그 위임으로 확정한 것이다.

결정을 바꾸려면 새 ID로 항목을 추가하고 이전 항목의 "결정"에 `→ D-xx로 대체`를 붙인다. 지우지 않는다.

## 0. 이미 확정된 결정

`docs/ARCHITECTURE.md` 2절의 표(시연 5분·시간 가속 없음, 인과 흐름, DRAM 칩, 베어링 가정, 컨베이어·모터 1개, 분당 30개, 임의 설비 사양, PdM 데이터 생성, Vision 학습 이미지 미생성, 맥북 일반 브라우저만, Docker Compose, Blender 에셋, 동시 접속 미고려, FastAPI, 이미지 저장 백엔드 동일 프로세스)는 책임자가 확정했다. 다시 논의하지 않고 아래 결정의 전제로 쓴다. `blender/docs/ASSET_PLAN.md` 4절의 D1~D4도 그대로 채택한다.

## 1. 절차 (책임자가 이 작업에 승인한 예외)

### D-01 PR merge 주체
- 문맥: `AGENTS.md`는 "Agent는 PR을 merge하지 않는다"고 정한다.
- 선택지: (a) 규칙대로 사람이 merge (b) 작업을 조율하는 agent가 merge
- 결정: (b). 조율 agent가 `Validate Component / validate` CI 통과와 `agent.py finish` 통과를 확인한 뒤 main에 merge한다. task를 실행한 agent 자신이 아니라 조율 agent가 merge한다.
- 이유: 책임자가 채팅(2026-09-25)으로 승인했다. 사람의 확인은 끝의 사람 task(`HUMAN.md`)로 모았다.
- 영향: `HUMAN.md`, `10-verification.md` 6절

### D-02 계획 승인
- 문맥: PLAN의 새 milestone·task에는 `proposed: true`를 붙이고 사람이 지워야 착수할 수 있다.
- 선택지: (a) 매 계획 PR마다 사람이 `proposed`를 지움 (b) 책임자의 채팅 지시를 승인으로 보고 `proposed` 없이 등록
- 결정: (b). 이 spec을 따르는 계획 작업은 milestone과 task를 `proposed` 없이 등록한다. 이미 `proposed: true`가 붙은 M1·ASSET-1~5는 계획 작업이 책임자의 지시를 근거로 표시를 정리한다(PR 본문에 근거로 이 항목을 적는다).
- 이유: 책임자가 계획 승인을 이 지시로 갈음했다.
- 영향: `00-overview.md` 6절

### D-03 acceptance는 자동 검사만
- 문맥: 기존 PLAN에는 `manual` acceptance(미리보기 판정, 치수 승인, 조립 리뷰, BOOT-1 A3)가 있어 사람이 없으면 task가 끝나지 않는다.
- 선택지: (a) task마다 manual acceptance 유지 (b) 모든 task는 `command`·`artifact`·`metric`만 쓰고, 사람 확인은 끝의 `owner: human` task로 모음
- 결정: (b). 사람 확인은 `10-verification.md` 5절 목록 그대로 마지막 milestone의 사람 task 2개(브라우저 확인, 5분 시연)로 한다. 기존 task의 manual 항목은 계획 작업이 자동 검사로 바꾸거나(예: ASSET-2 A5 → `contract.py` 값이 `01-assets.md` 3절 값과 같은지 검사) 사람 task로 옮긴다. M1 exit criteria의 "사람이 리뷰했다"도 사람 task로 옮긴다.
- 이유: 책임자 승인. 외형 문제는 끝에서 한 번에 발견될 수 있지만, 치수가 `contract.py` 상수라 다시 만드는 비용이 작다.
- 영향: `10-verification.md` 5·6절, `01-assets.md` 3절

### D-04 교차 Component 항목의 구현 기준
- 문맥: `SHARED_CONFIG.json`의 `contract_ref`가 null이라 MQTT Payload 등에 의존하는 구현을 확정할 수 없었다.
- 선택지: (a) Shared 계약 채택까지 보류 (b) 이 Component가 정한 `AGREEMENTS.md`를 구현 기준으로 쓰고 다른 Component가 맞춤
- 결정: (b). `AGREEMENTS.md`가 해당 항목의 구현 기준이다. task의 `contract` 필드는 쓰지 않고, `why`나 acceptance에 `AGREEMENTS.md`의 항목 ID를 적는다. Shared와 다른 Component에는 반영하지 않는다(반영은 `HUMAN.md` H-2).
- 이유: 책임자 결정(2026-09-25).
- 영향: `AGREEMENTS.md`, `docs/COMPONENT.md` 외부 의존 절

### D-05 verify 명령 추가 방식
- 문맥: `agent/config.yaml`은 사람 관리 파일이다. 영역이 생길 때마다 공통 검사를 늘려야 한다.
- 선택지: (a) 사람이 따로 추가 (b) 영역을 처음 만드는 task가 `agent/config.yaml`을 scope에 넣고 같은 PR에서 추가
- 결정: (b). 추가할 명령과 시점은 `10-verification.md` 4절에 고정되어 있으므로 task는 그 명령을 그대로 넣는다. 약하게 바꾸지 않는다.
- 이유: 책임자가 결정을 위임했고 D-01로 PR도 agent가 merge한다. 명령을 spec에 미리 고정해 임의 변경을 막는다.
- 영향: `10-verification.md` 4절

## 2. 도구

### D-06 Python 의존성 관리
- 문맥: 이 맥에는 uv가 없다. Python 3.12.13과 `venv`·`pip`는 있다. 초안(ARCHITECTURE 10절)은 uv를 제안했다.
- 선택지: (a) `python3 -m venv server/.venv` + `pip install -r`(버전 고정) (b) Homebrew로 uv 설치 (c) 시스템 Python에 직접 설치
- 결정: (a). `server/requirements.txt`(런타임)와 `server/requirements-dev.txt`(테스트, `-r requirements.txt` 포함)에 모든 직접 의존을 `==`로 고정한다. 간접 의존은 고정하지 않는다.
- 이유: 새 도구 설치가 없고 agent가 비대화식으로 만들 수 있다. Docker 이미지도 같은 파일을 쓴다. (c)는 다른 프로젝트와 섞인다. lock 파일이 없어 간접 의존이 바뀔 수 있지만 시연 규모에서 허용한다.
- 영향: `09-runtime.md` 4·5절, `10-verification.md` 2절

### D-07 테스트 도구와 실행 진입점
- 선택지: (a) pytest(venv 안) + vitest, 저장소 루트 `Makefile`이 venv·node_modules를 준비하고 테스트 실행 (b) 셸 스크립트 모음 (c) 각 명령을 verify에 직접 나열
- 결정: (a). 비동기 테스트는 anyio에 들어 있는 pytest 플러그인(`@pytest.mark.anyio`)을 쓰고 pytest-asyncio는 쓰지 않는다. Make는 macOS 기본 `/usr/bin/make`(GNU Make 3.81)다.
- 이유: Make의 파일 의존(stamp)으로 요구사항이 바뀔 때만 재설치한다. verify 명령이 짧아진다.
- 영향: `10-verification.md` 2절

### D-08 MQTT client 라이브러리
- 선택지: (a) paho-mqtt 2.1 + `loop_start()` 네트워크 스레드 (b) aiomqtt(asyncio) (c) gmqtt
- 결정: (a). MQTT 3.1.1, `CallbackAPIVersion.VERSION2`.
- 이유: 재연결(`reconnect_delay_set`), 연결 전 기동(`connect_async`), QoS 1 대기열이 내장되어 직접 쓸 재연결 루프가 없다. `publish()`는 스레드 안전하다. 수신 콜백만 `loop.call_soon_threadsafe`로 이벤트 루프에 넘기면 된다. aiomqtt는 재연결 루프를 직접 써야 한다.
- 영향: `05-mqtt.md` 1절

### D-09 테스트용 MQTT Broker
- 선택지: (a) 단위 테스트는 가짜 publisher, 연동 테스트는 Docker `eclipse-mosquitto:2.1.2-alpine` 컨테이너 (b) 프로세스 안 Python broker(amqtt) (c) 가짜만
- 결정: (a). 연동 테스트는 pytest 마커 `docker`로 분리하고, fixture가 `docker run -d --rm -p 127.0.0.1::1883 eclipse-mosquitto:2.1.2-alpine mosquitto -c /mosquitto-no-auth.conf`로 띄운 뒤 할당된 포트를 읽는다. Docker를 쓸 수 없으면 건너뛰지 않고 실패한다.
- 이유: integration이 쓸 broker와 같은 구현으로 retain·LWT·QoS를 확인한다. amqtt는 동작이 Mosquitto와 다르다. 2026-09-25에 이 맥에서 이미지와 `/mosquitto-no-auth.conf` 존재를 확인했다.
- 영향: `10-verification.md` 3절

### D-10 web 스택
- 선택지: (a) Vite + TypeScript + three, UI는 DOM 직접 조작 (b) React + react-three-fiber (c) 번들러 없이 ES module
- 결정: (a). 테스트는 vitest(node 환경). 린터는 두지 않고 `tsc --noEmit`만 쓴다. `package-lock.json`을 commit한다.
- 이유: 화면이 와이어프레임 한 장이라 UI 프레임워크가 필요 없다. three의 수학 클래스는 node에서 동작해 좌표·투영 로직을 단위 테스트할 수 있다.
- 영향: `07-web.md` 1절

### D-11 버전 고정
- 결정: 구현 task가 추가하는 시점의 최신 안정 버전을 exact로 고정한다. 2026-09-25 조회값: fastapi 0.141.1, uvicorn 0.54.0, websockets 17.1, paho-mqtt 2.1.0, numpy 2.5.3, pydantic 2.13.5, pyyaml 6.0.3, pytest 9.1.1, httpx 0.28.1, three 0.186.1, @types/three 0.186.0, vite 8.3.1, typescript 7.0.2, vitest 5.0.2. 조합이 동작하지 않으면 동작하는 가장 최신 조합으로 내리고 PR 본문에 적는다.
- 이유: 재현 가능한 빌드. 선택지(범위 지정, 최신 추종)는 시연 직전 변경 위험이 있다.

## 3. server

### D-12 라인 시계(`line_time`)
- 문맥: 칩 위치(web), 투입 주기와 만료(server)가 같은 시간축을 봐야 한다. 초안은 web이 자기 프레임 시간으로 칩을 움직였다.
- 선택지: (a) server가 생산이 활성인 동안만 흐르는 `line_time`을 소유하고, web은 칩 위치를 `v × (line_time − spawn_line_time)`으로 계산 (b) web 로컬 이동(프레임 dt) + server 벽시계 (c) server가 칩 위치를 매 프레임 전송
- 결정: (a). 규칙은 `02-server-core.md` 5절, web 쪽은 `07-web.md` 3절.
- 이유: 탭 숨김·STOP·재연결 뒤에도 칩 간격(0.30 m)과 캡처 위치가 어긋나지 않는다. 투입이 밀려도 각 칩의 `spawn_line_time`이 예정 시각이라 간격이 유지된다. (c)는 전송량이 크고 (b)는 rAF 정지 시 server와 어긋난다.
- 영향: `02-server-core.md`, `04-products.md`, `06-internal-api.md`, `07-web.md`

### D-13 `in_flight` 만료 기준
- 문맥: 초안은 벽시계 60초였다. Interlock STOP이 60초를 넘으면 벨트 위 칩이 모두 만료되고, 재가동 뒤 업로드가 거부된다.
- 선택지: (a) 벽시계 60초 (b) `line_time` 기준 60초 (c) 만료 없음
- 결정: (b). 정상 이동(투입→검사 13.3초)의 4배 이상이다.
- 이유: 칩이 멈춰 있는 동안(STOP, 숨김)에는 나이도 멈춘다. 캡처 실패만 걸러 낸다. 브라우저를 닫으면 렌더러 해제로 `in_flight`가 비워지므로 긴 숨김도 문제없다.
- 영향: `04-products.md` 5절

### D-14 렌더러 교체
- 선택지: (a) 마지막 연결을 렌더러로 하고 이전 연결은 `superseded` 알림 후 닫음(코드 4001) (b) 이전 연결을 열어 둠 (c) 새 연결 거부
- 결정: (a). 끊김은 현재 렌더러일 때만 렌더러를 비운다(초안 5절 유지).
- 이유: 이전 탭이 계속 그리며 업로드하는 혼란을 없앤다. 새로고침이 곧 교체다.
- 영향: `02-server-core.md` 4절, `06-internal-api.md` 2절

### D-15 불량 결정 시점
- 선택지: (a) 투입 시점 severity(초안 4.1절) (b) 칩이 장비를 지날 때 severity
- 결정: (a) 유지.
- 이유: 결함 파라미터를 `product.spawn` 한 메시지로 보낼 수 있다. (b)는 server가 장비 위치를 알아야 하고 메시지가 하나 더 필요하다. Fault Level 변경이 화면에 보이기까지 약 6.7초 지연은 시연에서 허용한다.
- 영향: `04-products.md` 3절, `AGREEMENTS.md` A-06(시간 지연 안내)

### D-16 설정 로딩
- 선택지: (a) `config/default.yaml`(commit) 위에 선택적 overlay YAML(`FSIM_CONFIG`)을 깊은 병합하고, 환경 변수가 마지막으로 덮어씀. pydantic 모델로 검증(`extra="forbid"`) (b) 환경 변수만 (c) 파일 하나만
- 결정: (a).
- 이유: 검증한 기본값은 파일로 리뷰하고, 환경마다 다른 값(Broker URL, `IMAGE_ROOT`, 포트)만 환경 변수로 바꾼다(Shared 14절). 오타 키를 기동 시 거부한다.
- 영향: `02-server-core.md` 8절, `09-runtime.md`

### D-17 샘플 시계와 chunk 발행 시각
- 선택지: (a) 샘플 격자(`t0 + k × 0.1 s`)에 고정하고 chunk 구간이 끝난 뒤 발행, 1초 넘게 밀리면 건너뛰고 `seq`를 k로 둠 (b) 생성할 때마다 벽시계로 timestamp (c) 밀린 chunk를 모두 보충
- 결정: (a).
- 이유: 샘플 간격이 일정하고 벽시계와의 차이가 chunk 주기 이내로 유지된다(초안 6.1절 요구). 맥북 잠자기 뒤에 수백 개를 한꺼번에 보내지 않는다. 빈 구간은 `seq` 건너뜀으로 드러난다.
- 영향: `03-vibration.md` 5절
- 보충(2026-09-25 리뷰): chunk에 쓰는 라인 상태의 시점은 D-36이 정한다.

### D-18 진동 신호 모델
- 선택지: (a) 회전 고조파 + Unbalance + BPFO/BPFI 감쇠 임펄스(공진 3.2 kHz) + 가우시안 노이즈, 결함 성분 진폭은 `s`에 선형 (b) CWRU 실측 신호 재생 (c) 스펙트럼 합성(주파수 영역에서 역FFT)
- 결정: (a). 식과 기본값은 `03-vibration.md`.
- 이유: 외부 데이터 없이 PdM이 요구하는 특징(RMS, Kurtosis, BPFO/BPFI 진폭)이 Fault Level에 따라 뚜렷하게 변한다. chunk 경계에서 연속이다. (b)는 외부 데이터 의존, (c)는 임펄스성(Kurtosis)을 만들기 어렵다.

### D-19 온도 모델
- 결정: 1차 지연(`τ = 60 s`), 목표 온도 = 주변 + (rpm 비율) × (가동 상승 + 결함 상승 × s). 초기값은 기동 상태의 목표 온도.
- 선택지: (a) 1차 지연 (b) 상수 + 노이즈 (c) 진동 RMS 적분
- 이유: 5분 시연 안에서 변화가 보이고, 신호를 다시 분석하지 않는다(PdM 기능 중복 방지).

### D-20 제품 이미지 업로드 형식
- 선택지: (a) `POST` 본문에 JPEG 그대로(`image/jpeg`), bbox는 query (b) multipart/form-data (c) WebSocket에 base64
- 결정: (a).
- 이유: 추가 의존(python-multipart)이 없고 크기 검사가 단순하다. (c)는 순서 보장이 필요 없는 대용량을 제어 채널에 섞는다.
- 영향: `06-internal-api.md` 3절

### D-21 기동 시 `product_id` 순번과 임시 파일
- 선택지: (a) `products/`의 최대 번호 + 1, 남은 `.P-*.jpg.tmp` 삭제 (b) 카운터 파일 유지 (c) 매번 1부터
- 결정: (a).
- 이유: 파일이 곧 사실이라 별도 상태가 없다. (c)는 rename이 기존 이미지를 덮어쓴다. 외부 규칙은 `AGREEMENTS.md` A-09.
- 영향: `04-products.md` 6절

### D-22 로컬 조작 경로
- 선택지: (a) HTTP `POST /api/conveyor`(개발·시연 보조) + MQTT 명령 둘 다 같은 처리기 (b) MQTT만
- 결정: (a). 화면에는 정지 버튼을 두지 않는다(와이어프레임). 기록의 `source`로 구분한다.
- 이유: Operations 없이 이 Component만으로 STOP/START를 시연·테스트한다. 시연에서는 실제 인터페이스를 보여 주기 위해 MQTT로 보낸다(`09-runtime.md` 7절).

## 4. web

### D-23 `.glb` 제공 경로
- 문맥: `blender/README.md` 8절, `ASSET_PLAN.md` 8절 미결.
- 선택지: (a) server가 `/models/`로 `blender/exports/`를 제공하고 Vite 개발 서버는 프록시 (b) `web/public/models/`로 복사해 commit (c) Vite 플러그인으로 빌드 때 복사
- 결정: (a). Docker 이미지에는 `blender/exports/*.glb`를 `/app/models/`로 복사한다.
- 이유: 원본이 한 곳이고 코드가 없다. (b)는 같은 파일이 두 벌 생긴다.
- 영향: `07-web.md` 2절, `09-runtime.md` 5절

### D-24 결함 표현 방식
- 선택지: (a) 칩 윗면 CanvasTexture에 그림(긁힘 선, 찍힘 음영, 오염 얼룩) (b) 형상 변형(displacement) (c) decal 메시
- 결정: (a). 형상 생성(순수 함수)과 그리기를 분리한다.
- 이유: 검사 카메라가 위에서 찍는 이미지에서 결함이 보이면 된다. 같은 형상 데이터로 bbox를 계산한다. (b)는 정점이 많이 필요하고 (c)는 겹침 처리가 필요하다.
- 영향: `07-web.md` 5절

### D-25 캡처 렌더링
- 선택지: (a) 캡처 전용 두 번째 `WebGLRenderer`(640×640 canvas, `preserveDrawingBuffer`)로 같은 scene을 렌더하고 `toBlob('image/jpeg')` (b) 주 renderer의 render target + `readPixels` (c) 주 화면 캡처
- 결정: (a). 캡처할 때 칩을 검사 지점 정확한 위치에 두고 렌더한 뒤 되돌린다.
- 이유: 색 공간·톤 매핑이 주 화면과 같게 적용되고 픽셀 뒤집기·인코딩 코드가 없다. GPU 자원이 두 벌 올라가지만 시연 규모에서 작다. 프레임 타이밍과 무관하게 칩이 항상 같은 위치에서 찍힌다.
- 영향: `07-web.md` 7절

### D-26 bbox 계산 주체
- 선택지: (a) web이 캡처 시점에 결함 형상의 칩 로컬 AABB를 캡처 카메라로 투영해 업로드에 붙이고 server가 Ground Truth에만 기록 (b) server가 카메라 모델을 흉내 내 계산 (c) bbox 없음
- 결정: (a).
- 이유: 실제로 그린 형상과 실제 카메라로 계산하므로 정확하다. Vision이 runtime 이미지를 평가(mAP)에 쓸 수 있다(`AGREEMENTS.md` A-16). bbox는 Ground Truth이므로 MQTT에 싣지 않는다.
- 영향: `07-web.md` 7절, `04-products.md` 8절

### D-27 이미지 크기와 촬영 범위
- 결정: 640 × 640 JPEG, 품질 0.92, 칩 윗면 높이에서 가로·세로 0.16 m를 담는다(칩 길이가 이미지 폭의 약 69%).
- 선택지: (a) 640 × 640 (b) 640 × 480 (c) 1024 × 1024
- 이유: YOLO 계열 기본 입력(640)과 같아 letterbox가 없다. 결함 최소 폭(0.6 mm)이 약 2.4 px로 보인다.

### D-28 칩 외형
- 결정: 크기는 `ASSET_PLAN.md` 2.1절 값(실제 FBGA의 약 10배, 원본 설정 `chip.size_m`), 몰드 색 `#1E2124`, 윗면 마킹은 실존 제조사 표기가 아닌 고정 문자열(`SF-D8G`, `DDR4-3200`)과 1번 핀 표시 점.
- 이유: 실존 상표를 흉내 내지 않는다. 마킹을 제품마다 바꾸지 않아 결함만 달라진다.

### D-29 약한 Randomization
- 결정: 설정 `render.randomization.enabled`, 기본 false. 켜면 제품별 `render_seed`로 벨트 방향 ±0.01 m, 폭 방향 ±0.02 m, yaw ±10°, 캡처 조명 세기 ±15%를 준다. 칩은 투입부터 배출까지 같은 자세를 유지한다.
- 이유: 초안 8절. 값은 캡처 범위(0.16 m) 안에 칩이 항상 들어가도록 계산했다(`07-web.md` 10절).

### D-30 수동 확인 보조 표시
- 결정: URL query `?debug=bbox`는 썸네일 위에 web이 계산한 bbox를 그리고, `?debug=stats`는 FPS를 표시한다. 기본 화면에는 없다.
- 이유: 끝의 사람 확인(`10-verification.md` 5절)에서 Ground Truth와 프레임률을 눈으로 확인할 수단이다. 불량 여부는 기본 화면에 표시하지 않는다(Vision의 몫).

## 5. 에셋

### D-31 `ASSET_PLAN.md` 미결 사항
- 결정: 2.1절 초안 치수를 확정값으로 채택한다(값과 원본 위치는 `01-assets.md` 3절). 컨베이어 정지 색 표시 없음, Git LFS 없음.
- 선택지: (a) 초안 값 확정, 조정은 끝의 사람 확인에서 (b) ASSET-2에서 사람이 승인
- 이유: D-03. 치수는 `contract.py` 상수라 바꾸기 쉽다.
- 영향: `01-assets.md` 3절

### D-32 재현성 대체 기준
- 문맥: `ASSET_PLAN.md` 3.5절은 sha256 동일이 성립하지 않으면 멈추고 사람 승인을 받아 대체 기준을 쓰게 한다.
- 결정: sha256 동일을 먼저 시도한다. 성립하지 않고 원인이 exporter의 비결정성(순서·부동소수 표현)이면 3.5절이 예로 든 정규화 비교(glTF JSON을 키 정렬해 노드 계층·transform·재질을 비교하고, 메시 데이터는 accessor별 sha256 비교)를 사람 승인 없이 쓴다. 노드 목록·삼각형 수·바운딩 박스만 비교하는 기준은 쓰지 않는다.
- 이유: 책임자 위임. 3.5절이 이미 안전한 대체 기준을 정의했다.
- 영향: `01-assets.md` 3절

## 6. 실행 환경

### D-33 배포 단위와 로컬 구성
- 선택지: (a) 컨테이너 하나(server + 빌드된 web + `.glb`), 저장소에 로컬용 `compose.yaml`(Mosquitto 포함) (b) web·server 분리 컨테이너 (c) compose 없이 `docker run`
- 결정: (a). 로컬 `compose.yaml`은 개발·단독 시연용이며 시스템 구성은 integration이 소유한다(`AGREEMENTS.md` A-17).
- 이유: 다른 Component 없이 이 Component만으로 5분 시연을 할 수 있다.

### D-34 컨테이너 사용자
- 선택지: (a) root로 실행 (b) 전용 사용자 + 볼륨 소유권 조정
- 결정: (a).
- 이유: named volume은 먼저 마운트한 컨테이너에 따라 소유권이 달라진다. 보안은 범위 밖이다(Shared 13절).

### D-35 로그
- 결정: 표준 `logging`, stdout, 한 줄 텍스트(`시각 레벨 모듈 메시지`). 레벨은 `LOG_LEVEL`(기본 `INFO`). 만료, 업로드 거부, 명령 거부, MQTT 연결 변화는 `WARNING` 이상으로 남긴다.
- 이유: Shared 12절(최소 오류 로그). 구조화 로그는 소비자가 없다.

## 7. 리뷰 뒤 추가한 결정

2026-09-25 spec 리뷰(`docs/reviews/spec-codex-1.md`)에서 나온 결정이다.

### D-36 chunk에 쓰는 라인 상태의 시점
- 문맥: 생성 루프는 chunk 구간이 끝난 뒤 chunk를 만든다. 그때 읽은 상태를 쓰면, 구간 도중의 Fault Level·STOP 변경이 그보다 이른 `timestamp`(구간 시작)의 chunk에 들어가 A-04의 as-of join과 한 chunk 어긋난다.
- 선택지: (a) 구간이 끝난 뒤 읽은 상태(첫 판) (b) 구간이 시작하는 순간(직전 chunk의 목표 시각에 깨어난 직후) 스냅숏한 상태 (c) 상태 변경 시각에서 chunk를 둘로 나눠 샘플 단위로 반영
- 결정: (b). 식은 `03-vibration.md` 5절.
- 이유: chunk의 라벨(`timestamp` 시점의 상태)과 내용이 일치해 소비자의 as-of join이 단순해진다. 반영 지연은 샘플 시각 기준 최대 0.1초로 (a)와 같다. (c)는 chunk 불변성 검사와 dataset 경계를 복잡하게 만든다.
- 영향: `03-vibration.md` 5절, `AGREEMENTS.md` A-03·A-04, `10-verification.md` 3.2절

### D-37 Ground Truth 기록 실패 처리
- 문맥: 첫 판은 Ground Truth 기록이 실패해도 Product Created를 발행했다. A-06(발행 전제: Ground Truth 기록 완료)·A-08(발행한 제품마다 한 줄)과 모순이다.
- 선택지: (a) 실패해도 발행하고 로그만 (b) 업로드 실패로 처리: rename한 최종 파일을 지우고 500, 발행하지 않음 (c) Ground Truth를 rename 전에 기록
- 결정: (b). 한 줄 쓰기가 실패하면 쓰기 전 크기로 truncate하고, 기동 때 `\n`으로 끝나지 않은 마지막 줄을 잘라 낸다.
- 이유: 발행된 제품과 Ground Truth가 항상 1:1이어서 Vision 평가와 integration 검사가 빠짐없이 맞는다. 최종 파일은 발행 전이라 지워도 외부 약속(A-07 "발행한 파일은 지우지 않는다")을 어기지 않는다. (c)는 rename이 실패하면 이미지 없는 Ground Truth 줄이 남는다.
- 영향: `04-products.md` 7·8절, `02-server-core.md` 9절, `10-verification.md` 3.3절

### D-38 업로드 재시도 없음
- 문맥: server는 검증 실패한 업로드의 `in_flight`를 남겨 두지만 web은 재시도하지 않는다. 리뷰는 일시적 실패의 재시도를 제안했다.
- 선택지: (a) 재시도 없음, 실패 수를 화면에 표시 (b) 네트워크 오류·5xx에 한해 제한된 재시도
- 결정: (a). 재연결로 새 `hello`를 받으면 보내지 않은 캡처·업로드 대기열도 버린다.
- 이유: 같은 호스트의 요청이라 일시적 실패는 사실상 server 재기동뿐이고, 그때는 `in_flight`가 비어 재시도가 409가 된다. 4xx 검증 실패와 `storage_error`는 다시 보내도 같다. Shared 12절도 재시도를 두지 않는다. 대기열을 버리지 않으면 재기동 뒤 다시 발급된 같은 `product_id`(A-09)에 이전 칩 이미지가 올라갈 수 있다.
- 영향: `07-web.md` 3·7절, `04-products.md` 7절

## 8. 계획

2026-09-25 계획 작업(`docs/plan/`)에서 정한 것이다. 책임자가 위임한 범위(D-02 계획 승인, D-05)에서 Agent가 정했다.

### D-39 server task 분해와 설정 절 추가 시점
- 문맥: `00-overview.md` 6절 후보는 SRV-3(상태와 API)과 SRV-4(제품: 스케줄러, 불량 추첨, ID)를 나눴다. 그런데 SRV-3의 테스트(`10-verification.md` 3.1절 "활성 300초에 투입 150건", 3.3절 WebSocket "visibility 직후 첫 `product.spawn`")에는 투입·불량 추첨·`product_id` 발급이 필요하다. SRV-3에 WebSocket·HTTP까지 넣으면 한 세션(size M)을 넘는다.
- 선택지: (a) 후보 그대로 두고 SRV-3에 임시 투입 코드 (b) 상태·라인 시계·투입·추첨·ID를 SRV-3으로 당기고, WebSocket·HTTP를 SRV-4로, 저장·Ground Truth를 SRV-5로, MQTT를 SRV-6으로, dataset-pdm을 SRV-7로 (c) server를 큰 task 두세 개로
- 결정: (b). SRV-1 골격 → SRV-2 진동 → SRV-3 상태·라인 시계·투입 → SRV-4 WebSocket·HTTP → SRV-5 제품 저장 → SRV-6 MQTT → SRV-7 dataset-pdm. milestone은 SRV-1~4가 M2, SRV-5~7이 M3. 설정 절은 처음 쓰는 task가 `config/default.yaml`과 모델에 추가한다(SRV-1 `seed`·`http`·`mqtt.url`·`paths`·`logging`, SRV-2 `motor`·`bearing`·`vibration`·`temperature`, SRV-3 `line`·`defects`·`chip`, SRV-4 `render`·`capture`, SRV-6 `mqtt` 나머지, SRV-7 `dataset_pdm`). `payloads.sensor`는 SRV-2, `payloads.product`는 SRV-5가 만든다.
- 이유: 각 task가 자기 테스트를 임시 코드 없이 통과할 수 있고, 테스트 순서가 모듈 의존 방향(`02-server-core.md` 2절)과 같다. server task는 모두 `server/**`를 쓰므로 어차피 순서대로 진행한다.
- 영향: `docs/plan/02-server-core.md` 1절, `00-overview.md` 6절의 task 이름은 후보로 남긴다

### D-40 패키징 task 분해와 가짜 렌더러 출력
- 문맥: 후보 RUN-1은 Dockerfile·compose·스크립트·가짜 렌더러·fixture·smoke·verify·COMPONENT.md를 한 task에 넣어 step이 8개에 닿는다. `fake_renderer.py`의 결과 JSON 형식은 "`product_id` 목록"으로만 적혀 있다.
- 선택지: (a) 한 task (b) RUN-1 컨테이너·compose·시연 스크립트·COMPONENT.md, RUN-2 가짜 렌더러·fixture·smoke·verify `smoke`
- 결정: (b). verify `smoke`는 RUN-2가 넣는다(`10-verification.md` 4절의 "RUN-1"은 이 분해 전 이름이다). 가짜 렌더러의 stdout은 `{"product_ids": ["P-…", …]}` 한 줄이다.
- 이유: 이미지 빌드 문제와 E2E 문제를 따로 고칠 수 있다. 결과 형식을 정해야 acceptance가 파싱할 수 있다.
- 영향: `docs/plan/09-runtime.md`

### D-41 task가 고칠 수 있는 spec 파일
- 문맥: 구현 중 spec의 작은 오류가 나올 수 있다. 모든 spec 수정을 별도 task로 하면 task가 자주 멈춘다. 반대로 검증 기준까지 고칠 수 있으면 acceptance를 약하게 만들 수 있다.
- 선택지: (a) spec 수정 금지(멈추고 별도 task) (b) 자기 영역 spec 파일과 `DECISIONS.md`만 scope에 넣음 (c) `docs/spec/**` 전부
- 결정: (b). 각 task의 scope에 자기 영역 spec 파일(계획 파일의 scope 참고)과 `DECISIONS.md`를 넣는다. `10-verification.md`, `AGREEMENTS.md`, `00-overview.md`, `README.md`, `HUMAN.md`는 어느 구현 task의 scope에도 넣지 않는다. `06-internal-api.md`는 SRV-4·SRV-5만 고치고, WEB-1이 merge된 뒤에는 `server/**`와 `web/**`를 함께 가진 task만 고친다. 고친 내용과 이유는 PR 본문에 적고, 결정이면 새 ID로 남긴다.
- 이유: 구현이 가장 잘 아는 곳의 사실 오류는 바로 고치되, 검증 기준·교차 Component 약속·완료 정의는 조율 agent의 계획 변경으로만 바뀐다.
- 영향: 모든 task의 scope

### D-42 acceptance를 이름 붙인 테스트에 묶는다
- 문맥: "테스트 파일이 통과한다"만으로는 spec 10의 특정 성질(예: C-03 150건)이 실제로 검사되는지 보이지 않는다.
- 선택지: (a) 파일 단위 명령만 (b) 완료 정의·핵심 성질마다 pytest node id(`server/tests/<파일>::<이름>`)나 vitest 파일을 acceptance에 적음
- 결정: (b). node id가 없으면 pytest가 실패하므로 테스트가 존재해야 통과한다. 이름은 `docs/plan/` 각 task 블록에 있다. 이름 변경은 acceptance 변경이다. 추가로 WEB-2는 web이 찾는 노드 목록(`REQUIRED_NODES`)이 `blender/exports`의 실제 GLB에 있는지 vitest로 확인한다(spec 10 3.5절에 없는 검사를 더한 것).
- 이유: acceptance가 관찰할 수 있는 결과를 가리킨다(`20-plan.md`). 에셋 노드 이름 약속(`ASSET_PLAN.md` 2.3절)이 web과 어긋나면 브라우저 없이 드러난다.
- 영향: `docs/plan/` 모든 server·web task

### D-43 에셋 재현성 검사와 치수 상수 이름
- 문맥: 기존 ASSET task의 A3는 `cmp`(바이트 동일)다. D-32는 sha256이 안 맞으면 정규화 비교를 승인 없이 쓰게 했는데, `cmp`로 적힌 승인된 acceptance는 agent가 바꿀 수 없다(`20-plan.md`). ASSET-2 A5를 command로 바꾸려면 `contract.py`의 상수 이름이 정해져 있어야 한다.
- 선택지: (a) `cmp` 유지, 실패하면 계획 변경 (b) `check_glb.py --same A B`: sha256 동일이면 통과, 아니면 D-32 정규화 비교, 통과 기준을 출력. 느슨한 구현을 막기 위해 ASSET-1에 음성 검사(정점 1 mm 이동, 재질 값 변경이면 실패)를 둠
- 결정: (b). `contract.py` 치수 상수 이름은 `BELT_WIDTH`, `BELT_TOP_HEIGHT`, `BELT_LENGTH`, `POLISHER_OFFSET`, `INSPECT_OFFSET`(벨트 시작 기준), `CHIP_SIZE`(길이, 폭, 두께), 단위 m.
- 이유: D-32의 판정을 처음부터 acceptance에 넣어 도중에 멈추지 않는다. 음성 검사가 "노드 목록만 비교" 같은 약한 기준을 막는다.
- 영향: `docs/plan/01-assets.md`, `blender/docs/ASSET_PLAN.md` 3.5절(ASSET-1이 고침)

### D-44 `capture_origin` 높이 범위의 기준면
- 문맥: `01-assets.md` 3절은 "벨트 윗면보다 0.20~0.45 m 위"라고 하고, `07-web.md` 7절은 `h = captureOrigin.y − (beltTopY + 칩 두께)`가 0.20~0.45 m 밖이면 시작 오류라고 한다. 벨트 윗면 위 0.20~0.212 m이면 에셋 검사는 통과하고 web은 시작하지 못한다.
- 선택지: (a) 에셋 검사를 web과 같은 식(칩 윗면 기준)으로 (b) web 검사를 벨트 윗면 기준으로
- 결정: (a). `check_glb.py --assembly`는 `capture_height_above_chip_m = capture_origin.y − (벨트 윗면 + CHIP_SIZE 두께)`를 내고 0.20~0.45 m를 검사한다. ASSET-4가 `01-assets.md` 3절 문장을 고친다. 목표 높이는 칩 윗면 위 약 0.30 m(`10-verification.md` 3.5절 fov 기준값).
- 이유: 두 검사가 같은 값을 보면 에셋이 통과했는데 화면이 뜨지 않는 경우가 없다. 화각 계산은 web 식이 맞다.
- 영향: `docs/plan/01-assets.md` ASSET-4, `01-assets.md` 3절

### D-45 사람 task의 표현과 완료 기록
- 문맥: `00-overview.md` 6절은 사람 task의 scope를 "없음"으로 적었지만 검사 스크립트는 승인된 task에 scope와 acceptance를 요구한다. `10-verification.md` 5절은 결과를 "task 결과에 남긴다"고 하지만 `agent/tasks/<id>.yaml`에는 메모 필드가 없다. 사람 task는 `agent.py`가 시작·검증하지 않는다.
- 선택지: (a) acceptance 하나(M-01~M-14 묶음) (b) 항목마다 manual acceptance, 결과 문서는 `docs/reviews/HUM-<n>.md`
- 결정: (b). HUM-1은 `M01`~`M14`, HUM-2는 `T1`~`T3`(5분 안, 보여 줄 것, `expired` 0). `type: chore`, `owner: human`, scope `[docs/reviews/HUM-<n>.md]`. 책임자가 결과 문서를 쓰거나 채팅으로 알리면 조율 agent가 그대로 옮기고 `agent/tasks/HUM-<n>.yaml`을 쓴다(모두 통과면 `done`, 아니면 `verifying`에 실패 항목 `pending`). `10-verification.md` 6절의 "acceptance는 `{type: manual, how: "…M-01~M-14"}`"는 이 형식으로 대신한다.
- 이유: 실패 항목만 다시 확인하는 규칙(`10-verification.md` 6절)을 도구 상태로 추적할 수 있다. 사람의 확인 없이 `pass`를 쓰지 않는다.
- 영향: `docs/plan/10-verification.md` 3·4절

### D-46 실행 순서와 병렬
- 문맥: task마다 subagent가 한 브랜치·한 PR로 실행하고 조율 agent가 merge한다(D-01). 순서대로만 하면 에셋과 server처럼 독립인 줄기도 기다린다. 공통 verify는 모든 task에서 돌므로 병렬로 끝난 두 PR은 서로의 verify를 거치지 않았다.
- 선택지: (a) 항상 순서대로 (b) scope가 겹치지 않는 task만 병렬, 나중 PR은 main을 merge하고 verify 전체를 다시 돌림 (c) 자유 병렬
- 결정: 기본 (a), 필요하면 (b). 병렬 조합과 merge 절차는 `docs/plan/README.md` 4절. `depends_on`은 실제 선행만 적어, 한 줄기가 막혀도 `agent.py next`가 다른 줄기를 고를 수 있게 한다. smoke가 들어간 뒤(RUN-2)는 병렬 금지.
- 이유: 기본을 단순하게 두고, 속도가 필요할 때 겹침 없는 조합만 허용한다. rebase 대신 merge를 써서 evidence commit이 이력에 남는다.
- 영향: `docs/plan/README.md` 4·6절, `00-overview.md` 2절

### D-47 저장소 루트에서 `python -m factory_simulator`
- 문맥: spec은 저장소 루트에서 `server/.venv/bin/python -m factory_simulator serve`(09 4절), `dataset-pdm`(08 4절)을 실행한다. 그러나 `make venv`는 `requirements-dev.txt`만 설치하므로 `server/`가 import 경로에 없다(Docker는 `PYTHONPATH=/app/server`).
- 선택지: (a) `make venv`가 venv site-packages에 `server/` 절대 경로를 담은 `.pth` 파일을 쓴다 (b) `pip install -e server`(빌드 백엔드와 네트워크 필요) (c) 명령마다 `PYTHONPATH=server`
- 결정: (a). stamp(`server/.venv/.installed`)를 만들기 전에 쓴다. pytest는 `server/pyproject.toml`의 `pythonpath`를 그대로 쓴다.
- 이유: 추가 의존이 없고 spec의 명령이 그대로 동작한다. (c)는 문서의 모든 명령을 바꿔야 한다.
- 영향: SRV-1(`Makefile`), `09-runtime.md` 4절(SRV-1이 한 줄 보충)

### D-48 계획 리뷰(Codex 1) 반영: 검증 보강과 merge 방식
- 문맥: `docs/reviews/plan-codex-1.md`. C-02의 "Line Status 1초마다"와 "초당 10개"를 3초 합계만으로는 확인하지 못한다. WEB-3의 업로드 요청은 자동 검사가 없다. spec 10 4절의 verify 추가 task 이름이 D-39·D-40 분해 전 이름이다. 에셋 `_lib`를 import하면 `blender/` 아래 `__pycache__`가 생기는데 무시 규칙이 없어 `agent.py verify`·`finish`가 거부한다. merge 방식이 정해지지 않아 squash면 evidence commit이 main 이력에서 사라진다.
- 결정: (1) SRV-6에 `test_status_published_every_second`(4초 동안 1초 ± 0.3초 간격 3개 이상)를 추가하고 `test_sensor_rate_and_size`에 `seq` 연속·`timestamp` 100 ms 간격을 넣는다. (2) WEB-3에 `web/tests/upload.test.ts`(fetch 주입 업로드 함수)를 추가한다. (3) spec 10 4절의 `server-docker`는 SRV-6, `smoke`는 RUN-2가 넣는다. spec 10 3.8절의 캡처 높이 기준은 D-44(칩 윗면). (4) ASSET-1이 `blender/.gitignore`에 `__pycache__/`를 넣고 A5로 확인한다. (5) 조율 agent는 PR을 merge commit으로 merge한다(squash·rebase 금지). (6) RUN-1에 기본 compose 포트(8000·1883) 검사 A7을 둔다.
- 이유: 완료 정의의 문장과 acceptance가 같은 성질을 가리켜야 한다. 도구가 거부하는 조건은 계획 단계에서 없앤다.
- 영향: `10-verification.md` 3.4·3.5·3.8·4절, `docs/plan/01-assets.md`·`05-mqtt.md`·`07-web.md`·`09-runtime.md`·`README.md` 6절

### D-49 MQTT adapter 수명 주기와 broker 재시작 테스트 포트
- 문맥: `create_app(config, publisher, clock)`은 lifespan 안에서 `LineState`를 만들므로 MQTT adapter는 앱 생성 뒤에 콜백을 받아야 한다. 또 D-09 명령(`-p 127.0.0.1::1883`)으로 띄운 컨테이너는 `docker restart` 뒤 호스트 포트가 바뀐다(2026-09-26 이 맥에서 확인). 그러면 앱이 같은 URL로 재연결할 수 없어 05 5절의 재연결을 확인하지 못한다.
- 선택지: (a) `Publisher` 프로토콜에 `start(loop, hooks)`·`close()`를 두고 lifespan이 9절 7번에서 `start`, 종료 3번에서 `close`를 부른다. 재시작 테스트만 빈 포트를 골라 `-p 127.0.0.1:<port>:1883`으로 띄운다 (b) `create_app`이 MQTT adapter를 직접 만든다 (c) 재시작 테스트에서 새 포트로 앱 설정을 바꾼다
- 결정: (a). hooks(`on_connected`, `on_disconnected`, `on_control`)는 루프 스레드에서 불리고, adapter가 `call_soon_threadsafe`로 넘긴다. Line Status 발행(1초 주기, 변경 즉시 모음, 연결 직후)은 발행기와 무관한 앱 쪽 모듈이 맡아 가짜 publisher로 단위 테스트한다. `close()`가 시작되면 모든 발행이 무시되어 늦은 `online: true`가 retained offline을 덮지 않는다.
- 이유: 가짜 publisher와 실제 adapter가 같은 경로를 탄다. 재시작 테스트의 포트 고정은 테스트 fixture 안의 차이이고 broker 이미지·설정은 D-09와 같다. (c)는 재연결이 아니라 새 연결을 확인하게 된다.
- 영향: `05-mqtt.md` 1절, `02-server-core.md` 2절(Publisher 프로토콜), `server/tests/conftest.py`

## 9. 교차 Component

2026-09-27 책임자가 채팅으로 조율 agent에게 위임한 결정이다.

### D-50 Vision pass-through의 결함 정보 입력 경로
- 문맥: Shared Issue I-1(`ISSUE-a47146af-bbf3-4aa3-bfed-5cdcc64a16b5`, vision-inspection)은 Vision AI 판정을 빼고 Simulator의 불량 여부·결함 유형을 그대로 Vision Result로 발행하는 pass-through를 제안했고, 입력 경로는 I-2로 미뤘다. 그런데 A-06은 Product Created에 결함 정보를 넣지 않고, A-08은 `ground_truth/products.jsonl`을 평가·검증 용도로 제한한다("AI 추론 입력으로 읽지 않는다"). 두 약속은 Shared 계약에도 들어갔다(Shared PR #4, main `8b1efb06325f711814152f4867d86e4413b4a404`, DOCUMENT_CHANGE `ISSUE-9f81b8ac-d26e-422b-aaed-02adad6ff320`).
- 선택지: (a) Product Created에 결함 필드 추가 (b) Vision이 runtime에 `ground_truth/products.jsonl`을 `product_id`로 읽음 (c) 결함 정보를 싣는 새 MQTT Topic (d) Simulator가 Vision Result를 직접 발행
- 결정: (b). Vision AI 판정이 범위 밖인 동안(I-1 채택)만 허용하는 A-08의 예외다. 조건은 A-18.
- 이유: 이 Component의 코드 변경이 없다. 순서가 이미 보장된다: Product Created는 Ground Truth 줄을 쓴 뒤에만 발행하므로(A-06 발행 전제, D-37 실패 시 되돌림) Vision이 Product Created를 받을 때 그 줄이 있다. MQTT Payload에 Ground Truth가 없는 상태가 유지된다. 파일이 작다(시연 5분 약 60 KB). (a)는 Ground Truth가 모든 구독자(factory-operations 등)에 퍼지고 Shared 8절 원칙과 integration의 "MQTT Payload에 Ground Truth 없음" 검사를 깬다. (c)는 MQTT에 Ground Truth를 싣고 유지할 Interface가 늘어난다. (d)는 검사 책임이 Simulator로 옮겨 Component 경계를 깬다.
- 영향: `AGREEMENTS.md` A-07·A-08·A-15·A-18. A-08의 용도 제한은 Shared 계약에 있으므로 예외도 Shared에 반영해야 한다(DOCUMENT_CHANGE 또는 vision-inspection의 I-2). 미반영이고 이 결정은 Shared에 게시하지 않았다(`HUMAN.md` H-2).
