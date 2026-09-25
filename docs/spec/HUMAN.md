# 사람이 할 일

> 목적: 프로젝트 완료까지 책임자(사람)만 할 수 있는 일을 최소로 모은다. 그 밖의 결정과 작업은 agent가 한다(`DECISIONS.md` 1절).
> 읽어야 할 때: 책임자가 무엇을 언제 해야 하는지 볼 때, 계획 작업이 사람 task를 만들 때.

| ID | 무엇 | 언제 |
|---|---|---|
| H-1 | agent 작업 환경 유지 | 구현 기간 내내 |
| H-2 | `AGREEMENTS.md`를 Shared와 다른 Component에 반영 | 아무 때나. 시스템 통합(integration E2E) 전까지 |
| H-3 | 브라우저 확인(HUM-1) | M5(패키징) merge 뒤 |
| H-4 | 5분 시연 리허설(HUM-2) | H-3 통과 뒤 |

## H-1 agent 작업 환경 유지

- 방법: 맥북에서 Docker Desktop을 켜 두고 `gh auth status`가 로그인 상태이게 한다. 첫 의존 설치에 인터넷이 필요하다(pip, npm, Docker 이미지).
- 건너뛰면: server-docker·smoke 검증이 실패해 해당 task가 멈춘다(잘못 통과하지는 않는다, `10-verification.md` 1절).

## H-2 교차 Component 약속 반영

- 방법:
  1. `AGREEMENTS.md` 각 항목의 "바꿀 것"을 Shared 문서에 반영한다. agent에게 "AGREEMENTS를 Shared에 DOCUMENT_CHANGE로 제안해"라고 요청하면 `agent/core/process/90-shared.md` 5절 절차로 게시안을 만든다(게시는 명시적 요청이 있어야 한다). 승인·merge는 책임자가 한다.
  2. 이때 Shared main에 이미 있는 vision-inspection의 Issue(I-1 범위 축소 제안, I-4 명확화 질문)를 함께 검토한다. A-15(Vision 학습 이미지)와 겹칠 수 있다. 이 Component는 아직 읽지 않았다.
  3. 각 Component 저장소에 "맞출 Component" 열의 변경을 지시한다(각 저장소의 agent가 수행).
  4. 선택: Shared 반영이 merge되면 이 저장소의 `SHARED_CONFIG.json` `contract_ref`를 그 commit으로 채택하고, `AGREEMENTS.md` 머리말을 "Shared `<SHA>`에 반영됨"으로 바꾸는 task를 요청한다.
- 건너뛰면: 이 Component의 완료에는 영향이 없다. 다른 Component가 Shared 후보(센서 Payload의 `fault_level`, 샘플 단위 메시지 등)대로 구현하면 통합 때 형식이 맞지 않는다.

## H-3 브라우저 확인 (HUM-1)

- 방법: `10-verification.md` 5절 M-01~M-14를 순서대로 확인하고 task 결과에 항목별 통과/실패와 메모를 남긴다. 약 30분.
- 실패 항목이 있으면 그 내용만 적는다. 계획 작업이 수정 task를 만들고, 수정 뒤 그 항목만 다시 본다.
- 건너뛰면: 렌더링, 결함 모양, bbox 정확도, 탭 숨김 동작, 성능이 사람 눈으로 확인되지 않은 채 남는다. 완료 정의 C-11을 만족하지 못한다.

## H-4 5분 시연 리허설 (HUM-2)

- 방법: `00-overview.md` 3절 시나리오를 시계를 보며 진행하고 `10-verification.md` 5절 HUM-2 기준으로 판정한다.
- 건너뛰면: 완료 정의 C-12를 만족하지 못한다. 실제 시연에서 순서·시간 문제를 처음 만난다.
