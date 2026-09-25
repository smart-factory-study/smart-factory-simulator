# spec 리뷰 기록 1 (Codex)

- 날짜: 2026-09-25
- 리뷰어: Codex CLI `codex-cli 0.155.0-alpha.16.4`, `codex exec -s read-only`(파일 수정 금지를 지시했고, 실행 뒤 `git status`가 깨끗한 것을 확인했다)
- 대상: `docs/spec/**`, `docs/ARCHITECTURE.md`, `docs/COMPONENT.md`, `docs/WIREFRAME.html`, `blender/docs/ASSET_PLAN.md` (branch `docs/spec`, commit `51af5aa`)
- 요청 요지: 파일 사이의 모순, 구현자가 설계 결정을 스스로 내려야 하는 빈 곳, 틀린 식·수치(진동 모델, 베어링 주파수, 확률, 시간 계산, Payload 크기), 명시한 도구(Docker 28, Node 23, Python 3.12, Blender 5.2.2. uv·mosquitto·pytest 없음)로 실행하거나 확인할 수 없는 검증 명령, 더 나은 대안이 분명한 약한 결정, README 안내 누락, 같은 사실의 중복, 다른 Component가 받아들이기 어려운 약속, `HUMAN.md`가 정말 최소인지를 찾아 달라고 했다. D-01~D-03(책임자가 승인한 절차 예외)은 논쟁 대상에서 뺐다.
- 판정 방법: 지적마다 실제 파일을 읽고 확인했다. 수치는 다시 계산했다. BPFO 107.54 Hz, BPFI 162.46 Hz, FTF 11.95 Hz, 2×BSF 141.40 Hz, `s(f)`·`p(s)` 표, 화각 29.86°, bbox 폭 440 px, 캡처 여유 0.071·0.069 m, 데이터셋 158.4 MB가 모두 spec과 같았다.
- 결과: 지적 12개. 반영 5, 부분 반영 6, 미반영 1.

| 번호 | 요지 | 판정 | 이유 / 반영 위치 |
|---|---|---|---|
| 1 | Ground Truth 기록이 실패해도 Product Created를 발행해, A-06 발행 전제·A-08 1:1 규칙과 모순 (high) | 반영 | 모순을 확인했다. 기록이 실패하면 rename한 최종 파일을 지우고 500 `storage_error`를 돌려주며 발행하지 않는다. 실패한 줄은 truncate로 되돌린다. `04-products.md` 7·8절, `DECISIONS.md` D-37, `10-verification.md` 3.3절 |
| 2 | chunk가 구간 시작 시각을 `timestamp`로 쓰는데 상태는 구간이 끝난 뒤 읽어, 구간 도중의 변경이 A-04 as-of join과 어긋남 (high) | 반영 | 코드 흐름으로 확인했다. 구간이 시작하는 순간(직전 chunk 목표 시각에 깨어난 직후)의 스냅숏을 쓴다. 반영 지연은 그대로 최대 0.1초다. `03-vibration.md` 5절, `05-mqtt.md` 4절, `AGREEMENTS.md` A-03, `DECISIONS.md` D-36(D-17에 보충 표시), `10-verification.md` 3.2절 |
| 3 | 재기동 때 저장된 JPEG로만 `product_seq`를 정해, 발급만 된 번호를 다시 발급함. A-09 "재기동 번호는 건너뛴다"와 모순 (medium) | 부분 반영 | 모순은 맞다. 다만 발급만 된 번호는 외부에 나간 적이 없어 카운터 파일을 두지 않는다. A-09의 약속을 "발행된 번호는 다시 쓰지 않는다"로 좁혔다(`AGREEMENTS.md` A-09, `04-products.md` 6절). 새로 찾은 위험(재기동 전 대기열의 업로드가 다시 발급된 같은 id로 들어감)은 web이 새 `hello`에서 업로드 대기열을 버리게 해서 막았다(`07-web.md` 3절, D-38) |
| 4 | 기동 뒤 Ground Truth에 이어 쓸 때, 이전 실행이 남긴 잘린 마지막 줄에 새 줄이 붙어 새 기록도 깨짐 (medium) | 반영 | 기동 때 `\n` 뒤의 잘린 부분을 잘라 내고 WARNING을 남긴다. `04-products.md` 8절, `02-server-core.md` 9절, `10-verification.md` 3.3절 |
| 5 | `R_a` 식에 rpm = 0 조건이 없어 구현자가 분기를 정해야 함 (medium) | 부분 반영 | 원문에 주석 `# rpm = 0이면 0`이 있어 정해지지 않은 것은 아니다. 오해를 막으려고 조건을 식에 넣었다. `03-vibration.md` 2절 |
| 6 | 설정 검증 `fs ≥ 2.5·f_res`로는 높은 RPM의 고조파·베어링 성분 aliasing을 막지 못함 (medium) | 미반영 | 기본값은 문제없다는 것을 Codex도 확인했다. 회전 성분의 최고 주파수는 3X(90 Hz)와 BPFI(162 Hz)라 aliasing이 생기려면 RPM이 수만이어야 한다. Nyquist 근처 성분은 검증 대상인 공진뿐이다. 검사를 늘릴 실익이 없다 |
| 7 | C-01은 30초인데 smoke는 60초까지 기다리고 경과 시간을 재지 않음 (medium) | 반영 | 30초를 "`up` 명령이 끝난 뒤(빌드 제외)"로 정의했다. smoke가 그 시간을 재서 30초 이하인지 검사한다. `00-overview.md` C-01, `10-verification.md` 3.6절 |
| 8 | C-06은 BPFO 포락 진폭의 단조 증가를 요구하는데 테스트는 f = 0과 10만 봄 (medium) | 반영 | y축 1초, 대역 2.8~3.6 kHz, BPFO ±1 Hz 최댓값으로 추정 방식을 고정하고, f = 0, 2, …, 10에서 순증가를 검사하게 했다. `10-verification.md` 3.2절 |
| 9 | server는 검증 실패 뒤 `in_flight`를 남기는데 web은 재시도하지 않아, 일시적 실패가 제품 유실이 됨. 제한된 재시도 제안 (medium) | 부분 반영 | 재시도는 넣지 않는다. 같은 호스트라 일시적 실패는 사실상 server 재기동뿐이고 그때는 `in_flight`가 비어 있다. 4xx와 `storage_error`는 다시 보내도 같다. Shared 12절도 재시도가 없다. 재시도를 암시하던 04 7절 문장은 고쳤다. `04-products.md` 7절, `07-web.md` 7절, D-38 |
| 10 | as-of join의 허용 오차, 늦은 도착, 없음 처리를 Operations에 맡겨 적재 값의 의미가 달라짐. 필요하면 chunk에 `fault_level`을 넣자는 제안 (medium) | 부분 반영 | A-04(센서 Payload에서 뺌)는 유지한다. join 규칙(chunk `timestamp` 이하의 가장 최근 Line Status, 없으면 null), 도착 순서, 오차 한계는 A-04에 적었다. 늦게 온 Line Status로 이미 적재한 행을 고칠지는 Operations의 적재 설계라 넘겼다. `AGREEMENTS.md` A-04 |
| 11 | 라인 치수가 `01-assets.md`, ASSET_PLAN, D-31, A-06에 반복되어 "한 사실 한 파일" 규칙을 어김 (low) | 부분 반영 | `01-assets.md` 3절과 D-28·D-31에서 값을 지우고 원본(ASSET_PLAN 2.1절, `chip.size_m`, `line.belt_speed_mps`)을 가리키게 했다. A-06의 시간 관계와 괄호 속 값은 다른 Component가 이 저장소의 내부 문서 없이 읽어야 하므로 남겼다(`01-assets.md` 4절이 함께 고치도록 이미 정한다). ASSET_PLAN은 원본이라 고치지 않았다 |
| 12 | `HUMAN.md` H-2가 게시안 작성·Issue 검토·다른 저장소 지시를 사람에게 맡김 (medium) | 부분 반영 | 원문도 게시안은 agent가 만들었지만, Issue 검토 주체가 모호했다. 분석·게시안·각 저장소의 변경은 agent가 하고, 사람은 요청과 승인·merge만 하도록 고쳤다. 요청 자체는 사람이 해야 한다. `AGENTS.md`상 agent가 요청 없이 Shared Issue를 검토·게시하거나 다른 저장소를 고칠 수 없기 때문이다. `HUMAN.md` H-2 |
