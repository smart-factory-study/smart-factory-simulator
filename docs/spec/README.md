# Factory Simulator 구현 spec

> 상태: **확정** (2026-09-25). 책임자가 남은 설계 결정을 위임했고 이 spec이 그 결정이다.
> 읽어야 할 때: 구현·계획 task를 시작할 때 항상 이 파일부터. 여기서 가리키는 파일(절)만 읽는다.

## 1. 읽는 규칙

1. 이 README의 2절 표에서 작업 영역을 찾는다.
2. 표가 가리키는 파일·절만 읽는다. 다른 파일은 링크를 따라갈 때만 연다.
3. 한 주제는 한 파일에만 있다. 다른 파일은 그 파일을 가리킨다. 두 곳에 같은 내용이 보이면 원본(가리킴을 받는 쪽)을 따르고 중복을 고친다.
4. spec에 없는 설계 결정이 필요하면 추측으로 진행하지 않는다. `DECISIONS.md`에 새 항목을 추가하는 PR로 정한 뒤 구현한다(책임자가 결정을 위임했으므로 agent가 정할 수 있다).

## 2. 작업 영역 → 읽을 문서

| 작업 영역·질문 | 읽을 문서(절) |
|---|---|
| 무엇을 만드나, 언제 끝나나, 시연 순서 | `00-overview.md` |
| PLAN에 milestone·task 추가 | `00-overview.md` 6절, `10-verification.md` 4·6절, `DECISIONS.md` 1절 |
| task 실행 순서, task별 acceptance·scope, 실행 절차 | `docs/plan/README.md`(영역 NN은 `docs/plan/NN-*.md`) |
| 3D 에셋(`blender/`) | `01-assets.md`, 그다음 `blender/README.md`, `blender/docs/ASSET_PLAN.md` |
| server 골격, 상태, 설정, 시계 | `02-server-core.md` |
| 진동·온도 생성 | `03-vibration.md` |
| 제품 투입, 불량 추첨, 이미지 저장, Ground Truth | `04-products.md` |
| MQTT 연결·발행·제어 명령 | `05-mqtt.md`, `AGREEMENTS.md` A-01~A-06·A-11·A-12 |
| web ↔ server 메시지와 HTTP | `06-internal-api.md` |
| 브라우저 앱(씬, 칩, 결함, 캡처, 화면) | `07-web.md`, `06-internal-api.md` |
| PdM 학습 데이터셋 | `08-dataset-pdm.md`, `AGREEMENTS.md` A-13 |
| 설정 키, 환경 변수, Docker, 로컬 실행, 시연 스크립트 | `09-runtime.md` |
| 테스트, verify 명령, 사람 확인 목록 | `10-verification.md` |
| 다른 Component·Shared와의 형식·약속 | `AGREEMENTS.md` |
| 왜 이렇게 정했나 | `DECISIONS.md` |
| 사람이 해야 하는 일 | `HUMAN.md` |

## 3. 문서 목록

| 파일 | 내용 |
|---|---|
| `00-overview.md` | 목표, 완료 정의(C-01~C-12), 5분 시연, 범위, 구현 순서 |
| `01-assets.md` | web이 에셋에서 쓰는 값, ASSET_PLAN 미결 사항의 결정 |
| `02-server-core.md` | 프로세스·모듈 구조, `LineState`, 라인 시계, 시계, 설정 로딩, 수명 주기 |
| `03-vibration.md` | severity, 진동 신호 식과 기본값, 온도, chunk 루프 |
| `04-products.md` | 투입, 불량 추첨, 결함 파라미터, 만료, `product_id`, 업로드 처리, Ground Truth 기록 |
| `05-mqtt.md` | paho client, 발행 규칙, 제어 명령 처리, 재연결 |
| `06-internal-api.md` | WebSocket 메시지, HTTP endpoint, 오류 형식 |
| `07-web.md` | web 구조, 씬, 칩·결함, 애니메이션, 캡처·bbox, 화면, 렌더링 설정 |
| `08-dataset-pdm.md` | dataset-pdm CLI, 생성, 결정성 |
| `09-runtime.md` | 설정 파일 구조, 환경 변수, Dockerfile, compose, 포트, 스크립트 |
| `10-verification.md` | 테스트 전략, verify 명령, 수동 확인 목록 |
| `DECISIONS.md` | 결정 기록 D-01~D-50 (D-39~D-49 계획, D-50 교차 Component) |
| `AGREEMENTS.md` | 교차 Component 약속 A-01~A-18 |
| `HUMAN.md` | 사람이 할 일 H-1~H-4 |

## 4. 기준 문서의 순서

충돌하면 앞의 것을 따른다.

1. 책임자의 현재 지시(채팅)
2. `AGENTS.md`의 불변 규칙. 단, `DECISIONS.md` 1절의 절차 예외 중 D-01~D-04는 책임자가 2026-09-25 대화에서 지시·승인했고, D-05는 책임자가 위임한 범위에서 Agent가 정했다
3. 이 spec(`docs/spec/`). 교차 Component 항목은 `AGREEMENTS.md`가 `contract_ref`를 대신한다(D-04)
4. `docs/COMPONENT.md`
5. `blender/README.md`, `blender/docs/ASSET_PLAN.md`(에셋 세부. `01-assets.md` 3절이 미결 사항을 정했다)
6. `docs/ARCHITECTURE.md`(초안, 배경과 근거), `docs/WIREFRAME.html`(화면 모양)
7. Shared 문서(`contract_ref` null. 참고만)

## 5. `docs/ARCHITECTURE.md`와의 관계

ARCHITECTURE.md는 이 spec의 배경과 근거다. 그 2절 결정은 그대로 전제로 쓴다. 두 문서가 다르면 이 spec을 따른다. 주로 다른 곳:

| ARCHITECTURE | 이 spec |
|---|---|
| 6.2·5절 업로드 제한 시간(벽시계 60초) | `line_time` 60초(D-13) |
| 6.4절 "고치기 전까지 센서 Payload에 `fault_level` 포함" | 넣지 않는다(A-04) |
| 7절 칩 이동(web 로컬), 메시지 목록 | 라인 시계(D-12), `06-internal-api.md` |
| 10절 uv·aiomqtt/paho 미정 | venv+pip(D-06), paho-mqtt(D-08) |
| 11절 "사람 없이 제품 이미지까지 만드는 자동 E2E는 범위 밖" | 가짜 렌더러로 server E2E 자동화(`10-verification.md` 3.6절). 실제 렌더링만 수동 |
| 12절 미결 사항 O1~O13 | `AGREEMENTS.md` 끝 표 |

## 6. 바꾸는 방법

- spec 변경은 해당 파일과 그것을 가리키는 파일을 같은 PR에서 고친다. 결정이 바뀌면 `DECISIONS.md`에 새 항목을 추가한다.
- `AGREEMENTS.md`를 바꾸면 "맞출 Component"가 달라질 수 있다. PR 본문에 적고 `HUMAN.md` H-2 대상으로 남긴다.
- spec 리뷰 기록은 `docs/reviews/`에 있다. 구현에는 필요 없다.
- 참고한 Shared commit: `c5f9def6cbcf59c6e0a61a24861d84204b14d590`(2026-09-25 main, 원격 Contents API로 읽음).
