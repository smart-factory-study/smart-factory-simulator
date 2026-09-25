# 00 개요

> 목적: 무엇을 만들고 언제 끝났다고 하는지 정한다.
> 읽어야 할 때: 계획(PLAN) 작업, milestone 완료 판단, 범위가 애매할 때.

## 1. 목표

패키징된 DRAM 칩 생산라인을 맥북 브라우저에 3D로 보여 주는 시뮬레이터를 만든다. 사람이 Fault Level(0~10)을 바꾸면 연마·세정 장비의 합성 진동이 커지고, 그 진동 심각도에 따른 확률로 결함 칩이 생산된다. 칩 이미지를 저장하고 센서·제품·라인 상태를 MQTT로 발행하며, Conveyor 제어 명령을 받아 라인을 멈추고 다시 돌린다. PdM 학습용 진동 데이터셋도 만든다.

## 2. 완료 정의

아래가 모두 참이면 이 Component는 완료다. 다른 Component의 구현이나 Shared 반영은 조건이 아니다.

| ID | 관찰할 수 있는 결과 | 확인 |
|---|---|---|
| C-01 | 저장소 루트에서 `docker compose up -d --build` 한 번으로 Mosquitto와 이 Component가 뜨고, 그 명령이 끝난 뒤(이미지 빌드 제외) 30초 안에 `GET http://localhost:8000/healthz`가 200이다 | smoke(자동) |
| C-02 | 브라우저가 없어도 `factory/sensor/motor01/vibration`이 초당 10개(±1), 각 축 1,000샘플로 발행되고 `factory/line/status`가 retain으로 1초마다 발행된다 | smoke(자동) |
| C-03 | 렌더러가 연결되어 보이는 동안 투입이 `line_time` 2초마다 1건이다. 가동 300초에 150건(±1) | 단위(자동, 가짜 시계) |
| C-04 | 업로드된 제품마다 `products/P-XXXXXXXX.jpg`가 rename으로 생기고, 그 뒤 Ground Truth 한 줄과 Product Created가 이 순서로 나온다. Payload와 파일이 `AGREEMENTS.md` A-06~A-08을 만족한다 | 단위 + smoke(가짜 렌더러) |
| C-05 | MQTT `STOP`을 받으면 0.5초 안에 Line Status가 `STOPPED`·`motor_rpm 0`·`last_command.result APPLIED`로 발행되고 투입이 멈춘다. `START`로 이어서 가동한다 | 연동(자동) |
| C-06 | Fault Level이 오르면 진동 RMS와 BPFO 포락 스펙트럼 진폭이 단조 증가하고, 불량 추첨 비율이 `p(s)`와 통계적으로 맞는다 | 단위(자동) |
| C-07 | 반복마다 지연이 있어도 5분 가동하는 동안 모든 chunk의 발행 시각이 `timestamp + 0.1초` 이후, 그보다 0.1초 늦기 전이다(샘플 시계가 벽시계에서 밀리지 않는다) | 단위(자동, 가짜 시계) |
| C-08 | `dataset-pdm`이 A-13 형식의 데이터셋을 만들고, 같은 seed로 두 번 만든 `.npy`가 바이트 단위로 같다 | 단위(자동) |
| C-09 | 에셋 세 개가 `check_glb.py`와 조립 검사를 통과하고 명령줄로 다시 만들면 같은 결과다 | assets(자동) |
| C-10 | web 타입 검사·단위 테스트·빌드가 통과한다 | web(자동) |
| C-11 | 맥북 브라우저 확인 목록(`10-verification.md` 5절 M-01~M-14)을 사람이 통과시켰다 | 사람 task |
| C-12 | 3절 시연을 5분 안에 끝까지 진행했다 | 사람 task |

## 3. 시연 시나리오 (5분)

준비: `docker compose up -d --build`, 맥북 Chrome으로 `http://localhost:8000`을 열어 앞에 둔다. 터미널 하나에서 `scripts/mqtt_watch.sh`(`09-runtime.md` 7절)를 띄운다. 시작 상태는 RUNNING, Fault Level 0이다.

| 시각 | 진행 | 보여 줄 것 |
|---|---|---|
| 0:00 | 화면 소개 | 투입 → 컨베이어 → 연마·세정 장비 → 검사 카메라 → 배출. 2초마다 칩 투입, 롤러·헤드 회전 |
| 0:40 | 제품 이미지 | 칩이 검사 지점을 지날 때마다 아래 썸네일이 늘어남. 터미널에 Product Created |
| 1:10 | Fault Level 3 | 장비 흔들림이 조금 커짐. s·p 표시 변화 |
| 1:50 | Fault Level 8 | 흔들림이 크게 보임. 약 7초 뒤부터 장비를 지난 칩에 긁힘·찍힘·오염이 자주 나타나고 썸네일에도 보임 |
| 3:00 | STOP 명령 | `scripts/conveyor.sh STOP`(MQTT). 모터 0 RPM, 칩 제자리 정지, 투입 중지. 터미널 Line Status `STOPPED`·`APPLIED` |
| 3:40 | START 명령 | `scripts/conveyor.sh START`. 멈췄던 칩이 이어서 움직이고 캡처됨 |
| 4:10 | Fault Level 0 | 흔들림이 줄고, 새로 투입된 칩부터 결함이 드묾 |
| 4:40 | 정리 | 저장 수, Image Storage의 파일, 센서 발행은 브라우저와 무관하게 계속된다는 점 |

Operations가 있으면 3:00의 STOP은 Interlock으로 대신할 수 있다. 명령 형식은 같다(A-11).

## 4. 범위

| 한다 | 하지 않는다 |
|---|---|
| 3D 라인 시각화, 칩 이동, 동작·정지 표현 | FFT, Feature Extraction, Health Index, 설비 상태 판정 |
| Fault Level 조작, 합성 진동·온도 생성 | Vision 추론과 Vision 학습·평가 전용 이미지 생성 |
| 진동 심각도 기반 불량 추첨, 칩 이미지 캡처·저장 | 라인 정지 여부 판단(받은 명령만 수행) |
| Sensor Vibration·Product Created·Line Status 발행, Conveyor Control 수신 | 데이터베이스 접근, Dashboard, 설비-품질 통계 |
| runtime Ground Truth 기록, PdM 학습 진동 데이터셋 생성 | Ground Truth를 MQTT로 전달 |
| 로컬 단독 실행용 compose(Mosquitto 포함) | 시스템 compose(integration 소유), headless 브라우저, 브라우저 자동화 |
| 가짜 렌더러를 쓴 server 자동 E2E | 실제 렌더링을 포함한 자동 E2E, 동시 접속, 시간 가속 |

## 5. 경계와 외부 의존

- 외부와 주고받는 것은 `AGREEMENTS.md`가 전부다. 그 밖의 경로(HTTP, WebSocket)는 이 저장소 안에서만 쓴다(`06-internal-api.md`).
- 소유: `LineState`, 진동 모델, 불량 확률, `product_id`·`sensor_id`·timestamp 생성, `products/`·`ground_truth/` 쓰기, 장비 3D 모델.
- 의존: MQTT Broker(Mosquitto 2.1.2), Image Storage named volume, 맥북 Chrome(시연 기준 브라우저. Safari는 M-13에서 확인만).

## 6. 구현 순서 (계획 입력)

계획 작업이 `agent/PLAN.yaml`에 옮길 milestone과 task 후보다. 각 task는 한 PR이고 앞 task가 merge된 뒤 시작한다. acceptance는 자동 검사만 쓴다(`DECISIONS.md` D-03). scope 열은 glob이다.

| milestone | task | 내용 | scope | 읽을 spec |
|---|---|---|---|---|
| M1 에셋 | ASSET-1~5 (기존) | `blender/docs/ASSET_PLAN.md` 5절. manual 항목은 `01-assets.md` 3절대로 바꾼다. ASSET-5는 verify `assets`를 추가한다(`10-verification.md` 4절) | `blender/**`, ASSET-5만 `agent/config.yaml` 추가 | 01 |
| M2 server 코어 | SRV-1 골격 | `server/` 패키지, 설정, 시계, `Makefile`, `.gitignore`, `/healthz`, verify에 server-unit 추가 | `server/**`, `config/**`, `Makefile`, `.gitignore`, `agent/config.yaml` | 02, 09, 10 |
| | SRV-2 진동 | 진동·온도 모델, chunk 생성 루프(가짜 publisher) | `server/**`, `config/**` | 03 |
| | SRV-3 상태와 API | `LineState`, 라인 시계, WebSocket, HTTP(이미지 제외) | `server/**`, `config/**` | 02, 06 |
| M3 제품과 연동 | SRV-4 제품 | 스케줄러, 불량 추첨, 이미지 저장, Ground Truth | `server/**`, `config/**` | 04, 06 |
| | SRV-5 MQTT | paho adapter, Payload, 제어 처리, Docker 연동 테스트, verify에 server-docker 추가 | `server/**`, `config/**`, `agent/config.yaml` | 05, AGREEMENTS |
| | SRV-6 dataset-pdm | CLI와 출력 | `server/**`, `config/**` | 08 |
| M4 web | WEB-1 골격 | Vite 프로젝트, WS client, 라인 시계, UI 틀, verify에 web 추가 | `web/**`, `Makefile`, `agent/config.yaml` | 07, 06 |
| | WEB-2 씬 | `.glb` 로드·배치, 칩 이동, 애니메이션 | `web/**` | 07, 01 |
| | WEB-3 결함과 캡처 | 결함 그리기, 캡처, bbox, 업로드, 썸네일 | `web/**` | 07 |
| M5 패키징 | RUN-1 컨테이너 | Dockerfile, `compose.yaml`, `scripts/`, smoke 테스트, verify에 smoke 추가, `docs/COMPONENT.md` 실행 절 갱신 | `Dockerfile`, `.dockerignore`, `compose.yaml`, `docker/**`, `scripts/**`, `Makefile`, `agent/config.yaml`, `docs/COMPONENT.md` | 09, 10 |
| M6 사람 확인 | HUM-1 (`owner: human`) | 브라우저 확인 M-01~M-14 | 없음 | 10 5절 |
| | HUM-2 (`owner: human`) | 5분 시연 리허설 | 없음 | 00 3절 |

- M2~M4의 task는 M1과 독립이지만, `00-session.md`의 순서 규칙에 따라 PLAN 순서대로 진행한다. WEB-2는 M1이 끝나야 한다.
- 발견된 결함은 해당 영역의 수정 task로 추가한다. 사람 task에서 발견한 문제도 같다.
