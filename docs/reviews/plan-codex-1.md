# 계획 리뷰 기록 1 (Codex)

- 날짜: 2026-09-25
- 리뷰어: Codex CLI `codex-cli 0.155.0-alpha.16.4`, `codex exec -s read-only`(파일 수정 금지를 지시했고, 실행 뒤 `git status`가 깨끗한 것을 확인했다)
- 대상: `docs/plan/**`와 계획 파일에서 모은 후보 PLAN(등록 전 `agent/PLAN.yaml` 사본) (branch `docs/plan`, commit `bf15fdd`). 기준: `docs/spec/**`, `agent/core/process/*.md`, `agent/core/tools/validate.py`·`agent.py`의 실제 동작, `agent/config.yaml`
- 요청 요지: 통과할 수 없거나 불안정하거나 spec 테스트보다 약하거나 기능 없이 통과하는 acceptance, 빠진 scope, 의존·순서 오류(`agent.py`는 `depends_on`이 모두 `done`일 때만 시작하고, 모든 task의 verify가 config의 verify 명령 전체를 돈다), 너무 큰 task, C-01~C-12 공백, 병렬 위험, 계획 파일과 후보 PLAN의 불일치, 실행 agent가 막힐 곳. D-01~D-05(책임자 결정)는 논쟁 대상에서 뺐다.
- Codex 확인 사항: 후보 PLAN이 `validate.py` 스키마를 통과하고(7 milestone, 20 task) 계획 파일 블록과 값이 같다. 8단계를 넘는 task나 빠진 scope는 없다.
- 판정 방법: 지적마다 spec·도구 코드를 읽고 확인했다. 새 acceptance 명령은 `/bin/sh -n`으로 모두 문법을 확인했고, compose 기본 포트 검사와 RUN-1 A3의 상태 판정 함수는 시험 입력으로 실행해 봤다.
- 결과: 지적 8개. 반영 5, 부분 반영 2, 미반영 1. 판정 중 추가로 찾은 것 4개(모두 반영).

| 번호 | 요지 | 판정 | 이유 / 반영 위치 |
|---|---|---|---|
| 1 | spec 10 4절은 `server-docker`를 SRV-5, `smoke`를 RUN-1에 두는데 계획은 SRV-6·RUN-2. 계획의 "spec 10 4절 그대로"와 충돌 (high) | 반영 | spec 표가 D-39·D-40 분해 전 이름이다. 구현 task는 spec 10을 고칠 수 없으므로(D-41) 이 PR에서 표를 SRV-6·RUN-2로 정정했다. `docs/spec/10-verification.md` 4절, D-48 |
| 2 | C-02는 센서 초당 10개·Line Status 1초마다인데 SRV-6 A2와 smoke는 3초 합계와 retained 수신만 봐서, 몰아서 보내거나 status를 한 번만 보내도 통과 (high) | 부분 반영 | Line Status 주기는 검사가 없었다. SRV-6에 `test_status_published_every_second`(상태 변화 없이 4초 동안 1초 ± 0.3초 간격 3개 이상)를 추가하고, `test_sensor_rate_and_size`에 `seq` 연속·`timestamp` 100 ms 간격을 넣었다. 센서 발행 시각이 몰리지 않는 것은 C-07(SRV-2 A5, 가짜 시계)이 이미 검사한다. smoke는 회귀용이라 그대로 둔다(연동 테스트는 `server-docker`로 이후 모든 task에서 돈다). 수신 시각의 1초 구간별 개수 검사는 네트워크 지연으로 불안정해서 쓰지 않았다. `docs/plan/05-mqtt.md` SRV-6 A2, `00-overview.md` 3절, spec 10 3.4절, D-48 |
| 3 | C-01은 기본 `docker compose up -d --build`와 `localhost:8000`인데 RUN-1·smoke는 포트·프로젝트를 덮어써서 기본 설정이 틀려도 통과. RUN-1 A2의 60회 폴링은 경과 시간을 재지 않음 (medium) | 반영 | 기본 포트로 실제 기동하면 개발·시연 중인 compose와 부딪히므로, 환경 변수와 `.env` 없이 해석한 `docker compose config`가 프로젝트 `factory-simulator`, `127.0.0.1:8000`, `127.0.0.1:1883`인지 보는 A7을 추가했다. A2는 `up`이 끝난 시각부터 `date +%s`로 30초를 재고 `curl --max-time 1`을 쓴다. `docs/plan/09-runtime.md` RUN-1 A2·A7, `00-overview.md` 3절 |
| 4 | C-05의 "STOP 뒤 투입 정지"가 MQTT 연동 acceptance에 없음. 보이는 가짜 렌더러를 붙여 spawn 정지·재개를 보자는 제안 (medium) | 미반영 | 투입은 `LineState`(conveyor, 렌더러 가시성)의 함수이고 STOP·재개 때 투입과 `line_time`이 멈추고 이어지는 것은 SRV-3 A3이 검사한다. MQTT·로컬 제어는 같은 처리기로 `conveyor`를 바꾸고(SRV-4·SRV-6), SRV-6 A3이 MQTT STOP 뒤 그 값(`STOPPED`)을 Line Status로 확인한다. 연동 테스트에 WebSocket 렌더러까지 붙이면 테스트가 커지고 실제 시계라 느려진다. C-05 대응 표에 이 연결을 적었다. `00-overview.md` 3절 |
| 5 | WEB-3는 shapes·camera·bbox 순수 함수만 검사해서 캡처·업로드가 비어 있어도 통과 (medium) | 부분 반영 | 업로드 요청은 fetch를 주입받는 함수(`capture/upload.ts`)로 분리해 `tests/upload.test.ts`(URL·bbox query·Content-Type·한 번만 요청·409와 500의 실패 수)를 A5로 추가했다. WebGL 캡처와 JPEG 내용은 node 환경에서 검사할 수 없어 HUM-1 M-07·M-08에 둔다. `docs/plan/07-web.md` WEB-3 A5, spec 10 3.5절, D-48 |
| 6 | ASSET-1 A2·A4의 음성 검사가 변형 GLB의 존재를 확인하지 않아, 파일이 없어 실패해도 `!` 때문에 통과 (medium) | 반영 | 변형 파일마다 `test -f`를 먼저 둔다. `docs/plan/01-assets.md` ASSET-1 A2·A4 |
| 7 | ASSET-1 A5의 `git status --porcelain`은 commit된 시험용 파일을 찾지 못함 (low) | 반영 | `git ls-files blender/exports blender/renders`에 `selftest`가 없는지도 본다. 아래 추가 1과 함께 `blender/` 전체를 `--untracked-files=all`로 본다. `docs/plan/01-assets.md` ASSET-1 A5 |
| 8 | RUN-1 A3의 고정 `sleep 1`은 느린 환경에서 실패하고 MQTT 연결 전에 명령을 보낼 수 있음 (low) | 반영 | retained Line Status `online: true`를 먼저 기다리고, STOP·START마다 기대 상태를 0.5초 간격 20회까지 폴링한다. 실패하면 compose 로그를 낸다. `docs/plan/09-runtime.md` RUN-1 A3 |

## 판정 중 추가로 찾은 것

| 번호 | 요지 | 판정 | 이유 / 반영 위치 |
|---|---|---|---|
| 추가 1 | ASSET task의 `python3 check_glb.py`, `import contract`, Blender의 `_lib` import가 `blender/scripts/_lib/__pycache__`를 만드는데 무시 규칙이 없다(루트 `.gitignore`는 SRV-1이 만들고, `blender/.gitignore`에는 없다). `agent.py verify`는 untracked 파일이 있으면 거부하고, `finish`는 검증 뒤 생긴 파일로 거부한다 (high) | 반영 | `git check-ignore`로 현재 무시되지 않는 것을 확인했다. ASSET-1이 `blender/.gitignore`에 `__pycache__/`를 넣고 A5가 확인한다. `docs/plan/01-assets.md` ASSET-1 7단계·A5, D-48 |
| 추가 2 | spec 10 3.8절이 캡처 높이를 "벨트 윗면 위 0.20~0.45 m"로 적어 D-44(칩 윗면 기준)와 다르다. ASSET-4는 spec 10을 고칠 수 없다(D-41) (medium) | 반영 | 이 PR에서 3.8절을 D-44 기준으로 고쳤다. spec 01 3절은 계획대로 ASSET-4가 고친다. `docs/spec/10-verification.md` 3.8절 |
| 추가 3 | merge 방식이 정해지지 않았다. CI의 자동 승인 경로와 같은 squash를 쓰면 `agent/tasks/<ID>.yaml`의 evidence commit이 main 이력에서 사라진다(README 4절이 rebase를 금지한 이유와 같다) (medium) | 반영 | 조율 agent는 merge commit(`gh pr merge --merge`)으로 merge한다. `docs/plan/README.md` 6절, D-48 |
| 추가 4 | WEB-1 A4의 `https?://` 검사가 SVG 등 XML 네임스페이스(`http://www.w3.org/…`)에도 걸린다 (low) | 반영 | 그 주소만 제외한다. `sh`로 두 경우(네임스페이스만, CDN 주소)를 시험했다. `docs/plan/07-web.md` WEB-1 A4 |

## 바뀌지 않은 것

- task 목록, `depends_on`, size, PLAN 순서는 후보와 같다. acceptance가 늘어난 task: ASSET-1(A2·A4·A5 강화), SRV-6(A2), WEB-1(A4), WEB-3(A5 추가), RUN-1(A2·A3 강화, A7 추가).
