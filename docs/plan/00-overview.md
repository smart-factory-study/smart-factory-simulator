# 00 계획 개요

> 목적: 단계(= milestone M1~M6)의 결과와 종료 조건, 모든 task의 의존 관계, 완료 정의 C-01~C-12를 어느 task가 만족시키는지 정한다.
> 읽어야 할 때: 계획을 등록·수정할 때, 다음에 무엇을 할지 정할 때, milestone 완료를 판단할 때. 같이 읽을 spec: `docs/spec/00-overview.md`.

## 1. 단계

단계 하나가 milestone 하나다. spec 00 6절의 milestone 이름을 그대로 쓴다. M0(BOOT-1)은 이미 있다.

| 단계 | 결과 | task | 새 verify 명령 |
|---|---|---|---|
| M1 에셋 | web이 배치만 하면 되는 `.glb` 세트 | ASSET-1~5 | `assets` |
| M2 server 코어 | 설정·시계·진동·상태·라인 시계·투입·WebSocket·HTTP가 가짜 publisher로 동작 | SRV-1~4 | `server-unit` |
| M3 제품과 연동 | 이미지 저장·Ground Truth, MQTT, dataset-pdm | SRV-5~7 | `server-docker` |
| M4 web | 씬, 칩 이동, 결함, 캡처·업로드 | WEB-1~3 | `web` |
| M5 패키징 | compose 한 번으로 시연, smoke 자동 확인 | RUN-1, RUN-2 | `smoke` |
| M6 사람 확인 | 브라우저 확인과 5분 시연 | HUM-1, HUM-2 (`owner: human`) | 없음 |

PLAN.yaml에 넣을 milestone 블록(M0은 그대로 두고, M1은 `proposed`와 사람 리뷰 조건을 뺀다. D-02·D-03):

```yaml
  - id: M1
    outcome: web이 불러와 배치만 하면 와이어프레임의 3D 생산라인(투입 → 컨베이어 → 연마·세정 장비 → 검사 카메라 → 배출)이 되는 .glb 세트가 있다
    exit_criteria:
      - conveyor, polisher, inspection_camera의 .glb가 blender/exports/에 있고, 각 스크립트를 명령줄로 다시 실행한 결과가 check_glb.py --same으로 같다 (sha256 동일, 아니면 D-32 정규화 비교)
      - ASSET_PLAN 2.3절의 노드 이름과 기준점이 모두 있고 check_glb.py(세 모델과 --assembly)가 통과한다
      - 전체 라인 조립 미리보기 blender/renders/line.png가 있다. 외형 판정은 HUM-1 M-01로 옮겼다 (D-03)
      - agent/config.yaml verify에 assets가 있다
  - id: M2
    outcome: server가 설정을 읽어 기동하고, 샘플 시계에 맞춘 진동 chunk, LineState·라인 시계·투입·불량 추첨, WebSocket·HTTP 렌더러 세션이 가짜 publisher로 동작한다
    exit_criteria:
      - make server-test가 통과하고 C-03(활성 300초 150건), C-06(진동 단조 증가, 불량 비율), C-07(샘플 시계) 테스트가 그 안에 있다
      - 저장소 루트에서 server/.venv/bin/python -m factory_simulator serve가 Broker 없이 기동해 /healthz가 200이다
      - agent/config.yaml verify에 server-unit이 있다
  - id: M3
    outcome: 업로드된 제품이 이미지 → Ground Truth → Product Created 순서로 저장·발행되고, MQTT로 센서·상태를 발행하며 STOP/START를 받고, dataset-pdm이 결정적인 데이터셋을 만든다
    exit_criteria:
      - C-04(단위), C-02·C-05(Docker Mosquitto 연동), C-08 테스트가 통과한다
      - agent/config.yaml verify에 server-docker가 있다
  - id: M4
    outcome: 브라우저 앱이 에셋으로 라인을 배치하고 line_time으로 칩을 움직이며, 결함을 그리고 검사 지점에서 캡처해 bbox와 함께 업로드한다
    exit_criteria:
      - make web-check(타입 검사·단위 테스트·빌드)가 통과한다 (C-10)
      - web 테스트가 blender/exports의 GLB에서 web이 찾는 노드 이름을 확인한다
      - agent/config.yaml verify에 web이 있다
  - id: M5
    outcome: docker compose up -d --build 한 번으로 시연 환경이 뜨고, 가짜 렌더러를 쓴 smoke가 compose 전체를 자동으로 확인한다
    exit_criteria:
      - make smoke가 통과한다 (C-01, C-02, C-04)
      - docs/COMPONENT.md 실행 절이 실제 실행 방법과 같다
      - agent/config.yaml verify에 smoke가 있다
  - id: M6
    outcome: 사람이 맥북 브라우저에서 확인 목록과 5분 시연을 통과시켰다
    exit_criteria:
      - HUM-1의 M-01~M-14가 모두 통과다 (C-11)
      - HUM-2의 5분 시연 리허설이 통과다 (C-12)
```

## 2. task 목록과 의존

PLAN 순서(= `agent.py next`의 우선순위):

| # | task | 단계 | 선행 | size | 내용 | 계획 파일 |
|---|---|---|---|---|---|---|
| 1 | ASSET-1 | M1 | BOOT-1 | M | 공용 도구, `check_glb.py`(`--same`) | `01-assets.md` |
| 2 | ASSET-2 | M1 | ASSET-1 | M | 컨베이어, 치수 확정 검사 | `01-assets.md` |
| 3 | ASSET-3 | M1 | ASSET-2 | M | 연마·세정 장비 | `01-assets.md` |
| 4 | ASSET-4 | M1 | ASSET-2 | S | 검사 카메라, `--assembly` | `01-assets.md` |
| 5 | ASSET-5 | M1 | ASSET-3, ASSET-4 | S | 조립 미리보기, verify `assets` | `01-assets.md` |
| 6 | SRV-1 | M2 | BOOT-1 | M | 골격, 설정, 시계, Makefile, verify `server-unit` | `02-server-core.md` |
| 7 | SRV-2 | M2 | SRV-1 | M | 진동·온도, chunk 루프 | `03-vibration.md` |
| 8 | SRV-3 | M2 | SRV-2 | M | `LineState`, 라인 시계, 투입, 불량 추첨, ID | `02-server-core.md` |
| 9 | SRV-4 | M2 | SRV-3 | M | WebSocket, HTTP, 로컬 제어 | `06-internal-api.md` |
| 10 | SRV-5 | M3 | SRV-4 | M | 업로드, 이미지 저장, Ground Truth | `04-products.md` |
| 11 | SRV-6 | M3 | SRV-5 | M | MQTT, Docker 연동, verify `server-docker` | `05-mqtt.md` |
| 12 | SRV-7 | M3 | SRV-2 | S | dataset-pdm | `08-dataset-pdm.md` |
| 13 | WEB-1 | M4 | SRV-1 | M | web 골격, WS client, 화면 틀, verify `web` | `07-web.md` |
| 14 | WEB-2 | M4 | WEB-1, ASSET-5 | M | 씬, 칩 이동, 장비 동작 | `07-web.md` |
| 15 | WEB-3 | M4 | WEB-2 | M | 결함, 캡처, bbox, 업로드 | `07-web.md` |
| 16 | RUN-1 | M5 | SRV-6, SRV-7, WEB-3, ASSET-5 | M | Dockerfile, compose, 시연 스크립트 | `09-runtime.md` |
| 17 | RUN-2 | M5 | RUN-1 | M | 가짜 렌더러, smoke, verify `smoke` | `09-runtime.md` |
| 18 | HUM-1 | M6 | RUN-2 | M | 브라우저 확인 M-01~M-14 (`owner: human`) | `10-verification.md` |
| 19 | HUM-2 | M6 | HUM-1 | S | 5분 시연 리허설 (`owner: human`) | `10-verification.md` |

의존 그래프(화살표는 "먼저 끝나야 한다"):

```text
BOOT-1 ─┬─▶ ASSET-1 ─▶ ASSET-2 ─┬─▶ ASSET-3 ─┬─▶ ASSET-5 ─────────────┬──────────────┐
        │                        └─▶ ASSET-4 ─┘                        │              │
        │                                                              ▼              │
        └─▶ SRV-1 ─┬─▶ WEB-1 ─────────────────────────────────────▶ WEB-2 ─▶ WEB-3 ─┤
                   └─▶ SRV-2 ─┬─▶ SRV-3 ─▶ SRV-4 ─▶ SRV-5 ─▶ SRV-6 ─────────────────┤
                              └─▶ SRV-7 ─────────────────────────────────────────────┤
                                                                                     ▼
                                                                  RUN-1 ─▶ RUN-2 ─▶ HUM-1 ─▶ HUM-2
```

- `depends_on`은 실제 선행만 적는다. 그래서 한 줄기가 막혀도(`agent.py block`) `next`가 다른 줄기의 task를 고른다.
- 병렬로 돌릴 수 있는 조합은 `README.md` 4절.

## 3. 완료 정의 대응

모든 C-xx가 하나 이상의 task acceptance로 덮인다. "테스트"는 acceptance가 가리키는 이름 붙은 테스트다(D-42).

| ID | 확인 | task(acceptance) |
|---|---|---|
| C-01 | compose 기동 뒤 30초 안 `/healthz` 200 | RUN-1(A2 사전 확인, A7 기본 포트 8000·1883), RUN-2(A1 `make smoke`) |
| C-02 | 센서 초당 10개(±1)·1,000샘플, Line Status retain 1초 | SRV-6(A2 `test_sensor_rate_and_size`, `test_retained_status_online`, `test_status_published_every_second`), RUN-2(A1) |
| C-03 | 활성 300초 150건(±1) | SRV-3(A2 `test_active_300s_spawns_150`) |
| C-04 | rename → Ground Truth → Product Created 순서, A-06~A-08 | SRV-5(A1 `test_publish_after_file_and_ground_truth`, A3, A5), SRV-6(A6), RUN-2(A1, A3) |
| C-05 | STOP 0.5초 안 STOPPED·0 RPM·APPLIED, 투입 정지, START 재개 | SRV-6(A3 `test_stop_applied_within_half_second`, `test_start_and_repeat`), 투입 정지·재개는 SRV-3(A3, `LineState.conveyor`에서 파생. MQTT·로컬 제어가 같은 처리기로 이 값을 바꾼다), RUN-1(A3), RUN-2(A1) |
| C-06 | RMS·BPFO 포락 진폭 단조 증가, 불량 비율이 `p(s)`와 맞음 | SRV-2(A2 `test_rms_increases_with_fault_level`, `test_bpfo_envelope_increases_with_fault_level`), SRV-3(A4 `test_defect_ratio_matches_p`) |
| C-07 | 5분 동안 발행 시각이 `timestamp + 0.1초` 이후, 0.1초 안 | SRV-2(A5 `test_publish_times_stay_on_sample_clock`) |
| C-08 | 같은 seed 두 번 `.npy` 바이트 동일 | SRV-7(A1 `test_same_seed_identical_bytes`) |
| C-09 | 에셋 `check_glb.py`·조립 검사, 명령줄 재생성 동일 | ASSET-1(A3·A4 `--same`), ASSET-2~4(A2·A3), ASSET-4(A4 `--assembly`), ASSET-5(A4, verify `assets`) |
| C-10 | web 타입 검사·단위 테스트·빌드 | WEB-1(A1), WEB-2(A3), WEB-3(A4, A5 업로드 요청), verify `web` |
| C-11 | M-01~M-14 사람 통과 | HUM-1(M01~M14) |
| C-12 | 5분 시연 | HUM-2(T1~T3) |

한 번 들어간 verify 명령은 이후 모든 task에서 돈다. 그래서 C-01·C-02·C-04(smoke), C-02·C-05(server-docker), C-03·C-06·C-07(server-unit), C-09(assets), C-10(web)은 해당 task 뒤의 모든 변경에서 다시 확인된다.

## 4. 사람 task에서 문제가 나오면

HUM-1·HUM-2에서 실패한 항목은 조율 agent가 해당 영역의 `type: fix` task(ID `FIX-<번호>`, milestone M6, scope는 그 영역, acceptance는 가능한 한 command)로 추가한다. 수정이 merge되면 사람은 실패했던 항목만 다시 확인한다(spec 10 6절, `10-verification.md` 4절).
