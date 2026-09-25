# 사람이 할 일의 시점

> 목적: spec `HUMAN.md`의 H-1~H-4가 계획의 어느 시점에 필요한지 적는다. 방법과 건너뛸 때의 영향은 spec `HUMAN.md`가 원본이다(여기서 반복하지 않는다).
> 읽어야 할 때: 조율 agent가 다음 task를 시작하기 전, 책임자가 언제 무엇을 해야 하는지 볼 때.

| ID | 계획에서의 시점 | 필요한 task | 준비가 안 됐을 때 |
|---|---|---|---|
| 등록 | 이 계획 PR(등록 포함, `README.md` 6절)의 merge. 첫 ASSET·SRV task 전 | 모든 task | 이 PR이 main에 merge되어야 `agent.py next`가 task를 고른다 |
| H-1 | 계속. 특히 아래 task를 시작하기 전 | 아래 표 | 해당 task의 verify가 실패해 task가 멈춘다(`80-escalate.md` tool). 잘못 통과하지는 않는다 |
| H-2 | 아무 때나. 권장: SRV-6 merge 뒤(Payload·제어 형식이 테스트로 굳은 뒤), 시스템 통합 전 | 없음(PLAN task 아님) | 이 Component의 완료에는 영향 없음 |
| H-3 | RUN-2 merge 뒤 | HUM-1 | C-11 미충족 |
| H-4 | HUM-1 통과(또는 실패 항목 FIX 뒤 재확인 통과) 뒤 | HUM-2 | C-12 미충족 |

## H-1이 특히 필요한 시점

| 시작 전 task | 필요한 것 | 이유 |
|---|---|---|
| ASSET-1 | `/opt/homebrew/bin/blender` 5.2.2 | 모든 ASSET acceptance가 Blender를 실행한다 |
| SRV-1 | 인터넷(pip) | 첫 `make venv` |
| SRV-6 | Docker Desktop 실행, `eclipse-mosquitto:2.1.2-alpine` 이미지(없으면 인터넷) | Docker 연동 테스트. 이후 모든 task의 verify에 들어간다 |
| WEB-1 | 인터넷(npm) | 첫 `npm ci` |
| RUN-1, RUN-2 | Docker Desktop, 인터넷(베이스 이미지, pip, npm) | 이미지 빌드. RUN-2 뒤 모든 task의 verify에 smoke가 들어간다 |
| 모든 task | `gh auth status` 로그인 | push, PR, `validate.py --remote` |

## H-2를 PLAN task로 두지 않는 이유

Shared Issue 검토와 게시는 사용자가 명시적으로 요청할 때만 한다(AGENTS.md Shared 절). 책임자가 요청하면 그때 `type: shared-review` task를 추가한다.

## H-3·H-4의 기록

`10-verification.md` 3·4절(HUM-1·HUM-2 블록, 결과 문서 형식, 완료 기록 방법).
