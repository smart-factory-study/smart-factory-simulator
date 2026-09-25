# Factory Simulator 구현 계획

> 상태: Codex 리뷰 반영(`docs/reviews/plan-codex-1.md`), 이 계획 PR에서 `agent/PLAN.yaml`에 등록했다(2026-09-25, 책임자 채팅 승인 D-02).
> 읽어야 할 때: task를 시작·실행·merge할 때, 다음 task를 고를 때, 계획을 바꿀 때. 무엇을 만드는지는 `docs/spec/README.md`부터.

## 1. 읽는 규칙

1. 이 폴더는 `docs/spec/`과 파일 이름이 같다. 영역 NN을 작업하면 `docs/spec/NN-*.md`와 `docs/plan/NN-*.md`를 같이 읽는다. 어느 파일인지는 2절 표.
2. 계획 파일은 사람이 읽는 원본이고, `agent/PLAN.yaml`은 도구(`agent.py`)가 실행하는 사본이다. 두 곳의 task 블록(id, milestone, type, title, why, depends_on, scope, acceptance, size, owner)은 같아야 한다.
3. 다르면 **PLAN.yaml이 이긴다**. 발견한 agent는 작업을 계속하고 PR 본문에 차이를 적는다. 조율 agent가 계획 파일을 PLAN.yaml에 맞게 고친다.
4. 계획 파일의 단계 개요와 "읽을 spec"은 PLAN.yaml에 없다. `20-plan.md`에서 `SESSION.yaml` steps를 쓸 때 출발점으로 쓴다(8개 이하).
5. 설계 결정은 `docs/spec/DECISIONS.md` 하나에 둔다. 이 계획의 결정은 D-39~D-48이다(D-48은 Codex 리뷰 반영).

## 2. task → 계획 파일 → spec

| task | 계획 파일 | 읽을 spec(모두 `docs/spec/`, 절은 계획 파일의 "읽을 spec") |
|---|---|---|
| ASSET-1~5 | `01-assets.md` | `01-assets.md`, `blender/README.md`, `blender/docs/ASSET_PLAN.md` |
| SRV-1 | `02-server-core.md` | `02-server-core.md`, `09-runtime.md`, `10-verification.md` 2·3.1절 |
| SRV-2 | `03-vibration.md` | `03-vibration.md`, `AGREEMENTS.md` A-03 |
| SRV-3 | `02-server-core.md` | `02-server-core.md`, `04-products.md` 2~6절 |
| SRV-4 | `06-internal-api.md` | `06-internal-api.md`, `02-server-core.md` |
| SRV-5 | `04-products.md` | `04-products.md` 7·8절, `06-internal-api.md` 3절, `AGREEMENTS.md` A-06~A-09 |
| SRV-6 | `05-mqtt.md` | `05-mqtt.md`, `AGREEMENTS.md` A-01~A-06·A-11·A-12 |
| SRV-7 | `08-dataset-pdm.md` | `08-dataset-pdm.md`, `AGREEMENTS.md` A-13 |
| WEB-1~3 | `07-web.md` | `07-web.md`, `06-internal-api.md`, WEB-2는 `01-assets.md` 2절 |
| RUN-1, RUN-2 | `09-runtime.md` | `09-runtime.md`, `10-verification.md` 3.6절 |
| HUM-1, HUM-2 | `10-verification.md` 3·4절 | `10-verification.md` 5절, `00-overview.md` 3절, `HUMAN.md` |
| verify 명령 추가 | `10-verification.md` 1절 | `10-verification.md` 4절 |
| 단계, 의존, C-xx | `00-overview.md` | `00-overview.md` |
| 사람 할 일 시점 | `HUMAN.md` | `HUMAN.md` |

모든 task는 `DECISIONS.md`의 관련 항목과 `AGENTS.md`를 따른다. `AGREEMENTS.md`는 교차 Component 형식의 구현 기준이다(D-04, task의 `contract` 필드는 쓰지 않는다).

## 3. 단계와 milestone

단계 = milestone M1~M6(M0은 BOOT-1). 결과, 종료 조건, task, 완료 정의 대응은 `00-overview.md` 1~3절.

## 4. 실행 순서와 병렬

기본은 **한 번에 task 하나, PLAN 순서**다(`00-overview.md` 2절 표 순서). task 하나 = 브랜치 하나 = PR 하나이고, 다음 task는 앞 PR이 merge된 최신 main에서 시작한다. `agent.py start`는 `depends_on`이 모두 `done`일 때만 시작한다.

병렬은 조율 agent가 속도가 필요할 때만 쓴다(D-46). 조건:
- 두 task 모두 선행이 `done`이다.
- scope가 겹치지 않는다(`fnmatch`, `*`는 `/`를 포함). `agent/config.yaml`, `Makefile`, `docs/spec/*` 파일 하나라도 겹치면 안 된다. 예외는 `docs/spec/DECISIONS.md`(끝에 추가만 하므로 아래 merge 절차로 해결).
- smoke(RUN-2)가 들어간 뒤로는 병렬로 돌리지 않는다(고정 포트, 긴 verify).
- 병렬 task는 각자 다른 worktree(`git worktree add ../fsim-<ID> -b agent/<ID> origin/main`)에서 돈다. `SESSION.yaml`, `server/.venv`, `web/node_modules`가 worktree마다 따로다.

scope가 겹치지 않는 조합:

| 그룹 | 동시에 돌릴 수 있는 것 | 안 되는 것(겹치는 파일) |
|---|---|---|
| P1 | ASSET-1~4 중 하나 ∥ SRV-1~7 중 하나 | (없음) |
| P2 | ASSET-5 ∥ SRV-2·3·4·5·7 중 하나 | SRV-1, SRV-6, WEB-1 (`agent/config.yaml`) |
| P3 | WEB-1 ∥ ASSET-1~4 또는 SRV-2·3·4·5·7 | SRV-6(`Makefile`, `agent/config.yaml`), ASSET-5 |
| P4 | WEB-2 또는 WEB-3 ∥ SRV-3~7 중 하나 | (없음) |

SRV끼리(`server/**`), WEB끼리(`web/**`), ASSET끼리(`blender/**`)는 서로 겹치므로 줄기 안에서는 항상 순서대로다. 현실적인 최대는 세 줄기: 에셋 줄기(ASSET-1~5 → WEB-2 → WEB-3), server 줄기(SRV-1~7), WEB-1 한 번.

병렬 task의 merge 절차(먼저 끝난 쪽은 평소대로 merge):
1. 나중 브랜치에 `git merge origin/main`(rebase 금지: `agent/tasks/<ID>.yaml`의 evidence commit이 이력에 남아야 한다).
2. `DECISIONS.md` 충돌이면 나중 브랜치의 새 ID를 뒤 번호로 바꾸고 그 ID를 가리키는 곳도 고친다.
3. `agent/config.yaml`의 verify 명령을 모두 다시 실행하고 결과를 PR 코멘트에 붙인다. main에 새로 생긴 verify 명령도 포함한다.
4. 하나라도 실패하면 merge하지 않는다. 조율 agent가 원인을 보고 FIX task를 만들거나, 브랜치에서 `agent/tasks/<ID>.yaml`을 지우고 그 task를 다시 연다(`80-escalate.md` 해제와 같은 방식).

## 5. task 하나 실행하기 (실행 agent)

실행 agent는 조율 agent가 띄운 subagent 하나이고 task 하나만 한다. 먼저 `AGENTS.md`, `agent/core/process/00-session.md`를 읽는다.

```sh
git switch main && git pull --ff-only
git switch -c agent/<ID>
python3 agent/core/tools/agent.py next            # 병렬 실행이 아니면 <ID>가 나와야 한다
python3 agent/core/tools/agent.py start <ID>
# plan: 20-plan.md. 계획 파일의 단계 개요로 SESSION.yaml steps 작성(do, check, done: false)
git add agent/SESSION.yaml && git commit -m "<ID>: 계획"
python3 agent/core/tools/agent.py phase execute
# execute: 30-execute.md. step마다 check 실행 → done: true → commit "<ID>: <한 일>"
python3 agent/core/tools/agent.py verify           # 40-verify.md. 실패하면 고치고 commit 뒤 다시(같은 항목 3회까지)
python3 agent/core/tools/agent.py finish
git add agent/tasks/<ID>.yaml agent/SESSION.yaml && git commit -m "<ID>: 완료 기록"
python3 agent/core/tools/validate.py --remote
git push -u origin agent/<ID>
gh pr create --base main --head agent/<ID> --title "<ID>: <title>" --body-file <본문 파일>
```

- 회고(`agent.py retro`)는 책임자가 요청할 때만 쓴다. 요청이 없으면 verify 다음에 바로 finish.
- commit 메시지: `<ID>: <한 일>`(00-session.md). 서명 줄은 실행 환경이 정한 규칙을 따른다.
- `agent/config.yaml`을 바꾸는 task(ASSET-5, SRV-1, SRV-6, WEB-1, RUN-2)는 추가할 명령을 먼저 직접 실행해 통과를 확인한다.
- spec을 고쳐야 하면 자기 scope의 spec 파일과 `DECISIONS.md`만 고친다(D-41). `10-verification.md`, `AGREEMENTS.md`, `00-overview.md`, `README.md`는 고치지 않는다.
- Agent는 PR을 merge하지 않는다. merge는 조율 agent가 한다(D-01).

PR 본문:

```markdown
## <ID>: <title>
계획: docs/plan/<파일> · spec: <읽은 spec 절>

### acceptance
| ID | 결과 | 증거 요약(명령 출력 마지막 줄, 측정값) |

### 공통 verify
| name | 결과 | 걸린 시간 |
evidence commit: <SHA> (agent/tasks/<ID>.yaml)

### 바꾼 spec과 새 결정
- docs/spec/…: <무엇을, 왜> / D-xx: <한 줄>

### 계획과 다르게 한 점
- step note 요약. PLAN.yaml과 계획 파일의 차이를 발견했으면 여기에

### 사람 확인
- 이 task의 결과는 HUM-1 M-xx에서 사람이 본다 (해당할 때)
```

멈출 때(`80-escalate.md`). 이 계획에서 예상되는 경우:

| stops | 예 |
|---|---|
| scope | RUN task에서 server·web 코드 수정이 필요함, web task에서 06 변경이 필요함, 어느 task든 `10-verification.md`·`AGREEMENTS.md` 변경이 필요함 |
| ambiguity | spec 두 곳이 모순, 테스트 기대값이 spec 식과 맞지 않음(기대값을 바꾸지 않는다) |
| contract | AGREEMENTS 형식을 바꿔야 함 |
| repeated-failure | 같은 verify 항목 3회, 같은 step 3회 실패. 예: 성능 5 ms, 재현성 비교 |
| tool | Docker·Blender·네트워크·`gh`를 쓸 수 없음(H-1) |

절차: 변경을 commit → `python3 agent/core/tools/agent.py block --reason "<stops>: <무엇이 막혔나>" --unblock-when "<해제 조건>" --owner "<조율 agent 또는 책임자>"` → commit(`<ID>: block`) → push → draft PR 본문에 질문과 선택지 → 조율 agent에 보고. 다른 task로 넘어가지 않는다(다음 task는 조율 agent가 고른다).

## 6. 조율 agent

- 시작 전: `HUMAN.md`의 H-1 조건 확인(다음 task에 Docker·Blender·인터넷이 필요한지).
- merge 조건(D-01): PR에 `agent/tasks/<ID>.yaml`이 `status: done`으로 있고, `Validate Component / validate` CI가 통과했고, PR 본문의 acceptance·verify가 모두 pass다. 병렬이면 4절 절차까지. 그 뒤 main에 merge하고 다음 task를 최신 main에서 띄운다.
- merge 방식은 merge commit(`gh pr merge <번호> --merge`)이다. squash·rebase는 쓰지 않는다: `agent/tasks/<ID>.yaml`의 `commit`(evidence commit)이 main 이력에 남아야 한다(D-48).
- block을 받으면: 해제 조건을 해결한다(계획 수정 PR, FIX task 추가, spec 수정 task). 해결되면 `agent/tasks/<ID>.yaml`을 지워 다시 연다.
- 사람 task: RUN-2 merge 뒤 책임자에게 HUM-1을 요청하고, 결과를 `10-verification.md` 4절대로 기록한다.

### 등록(완료: 이 계획 PR에 포함)

책임자의 채팅 지시(D-02)를 근거로 조율 agent가 계획과 같은 PR에서 했다. 계획을 다시 등록할 때도 같은 순서다. 바꾼 파일은 `agent/PLAN.yaml`, `agent/tasks/BOOT-1.yaml`.

1. `agent/PLAN.yaml`: M1의 `proposed`를 지우고 exit criteria를 `00-overview.md` 1절 블록으로 바꾼다. M2~M6을 추가한다.
2. ASSET-1~5를 `01-assets.md`의 블록으로 바꾼다(`proposed` 없음). 이어서 SRV-1~7, WEB-1~3, RUN-1·2, HUM-1·2 블록을 `00-overview.md` 2절 표 순서로 붙인다.
3. `agent/tasks/BOOT-1.yaml`: `status: verifying`(A3 pending)을 `status: done`으로 바꾼다. `commit`은 그대로, `finished_at` 추가, `checks` 모두 `pass`. 근거는 D-02(책임자의 승인). BOOT-1이 `done`이어야 ASSET-1·SRV-1이 시작된다.
4. `python3 agent/core/tools/validate.py --remote`와 `python3 agent/core/tools/agent.py next`(ASSET-1이 나와야 한다).
5. PR 본문에 근거(D-02, D-03, 이 계획 PR)를 적는다. PR merge 뒤 `agent.py next`가 첫 task를 고른다.

## 7. 계획 바꾸기

- 계획 변경은 계획 파일과 `agent/PLAN.yaml`을 같은 PR에서 고친다. 결정이면 `DECISIONS.md`에 새 ID를 추가한다.
- 실행 agent는 승인된 task의 acceptance·check·scope를 바꾸지 않는다(`20-plan.md`). 필요하면 멈추고, 조율 agent가 계획 변경 PR을 올린다.
- 새 task는 `proposed` 없이 넣는다(D-02). FIX task 형식은 `00-overview.md` 4절.
