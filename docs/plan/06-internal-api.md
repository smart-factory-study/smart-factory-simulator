# 06 내부 API 계획 (M2)

> 목적: SRV-4(WebSocket, HTTP)의 PLAN 정의와 단계 개요. web 쪽 구현 위치.
> 읽어야 할 때: SRV-4를 실행하거나 등록할 때, 내부 API를 바꿀 때. 같이 읽을 spec: `docs/spec/06-internal-api.md`. server task 공통 규칙은 `02-server-core.md` 2절.

## 1. 요약

| 구현 | task | 파일 |
|---|---|---|
| WebSocket `/ws`, HTTP(이미지 제외), 오류 형식, 로컬 제어, status 주기 작업 | SRV-4 | 이 파일 |
| 업로드 POST, 이미지 GET | SRV-5 | `04-products.md` |
| web의 `protocol.ts`·`ws.ts` | WEB-1 | `07-web.md` |
| 업로드 호출 | WEB-3 | `07-web.md` |

변경 규칙: 06의 메시지·endpoint는 server와 web이 함께 쓴다. WEB-1이 merge된 뒤에는 06을 바꾸는 task의 scope에 `server/**`와 `web/**`가 함께 있어야 한다(spec 06 머리말, D-41). 그런 task가 아니면 멈추고(`80-escalate.md` scope) 조율 agent가 수정 task를 만든다.

## 2. task

### SRV-4 WebSocket과 HTTP

```yaml
  - id: SRV-4
    milestone: M2
    type: feature
    title: WebSocket 렌더러 세션과 HTTP API
    why: server가 상태의 원본이고 web은 요청과 표시만 하므로, 렌더러 연결·교체·가시성과 상태 전송, 로컬 조작 경로가 먼저 있어야 한다 (D-12, D-14, D-22, spec 06)
    depends_on: [SRV-3]
    scope: [server/**, config/**, docs/spec/06-internal-api.md, docs/spec/02-server-core.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 연결하면 hello(06 2.2절 필드, line 두 키, chip·capture·render 절 전체) 다음 state가 오고, visibility visible 직후 첫 product.spawn, 가짜 시계 2초 뒤 두 번째가 온다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_ws.py::test_hello_then_state server/tests/test_ws.py::test_first_spawn_after_visible"}
      - id: A2
        text: 두 번째 연결이 생기면 첫 연결이 superseded를 받고 코드 4001로 닫힌다. hidden이면 투입이 멈춘다. 잘못된 메시지에 error를 보내고 연결을 유지한다 (D-14, 06 2절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_ws.py server/tests/test_ws.py::test_second_connection_supersedes_first"}
      - id: A3
        text: /healthz, GET /api/state, PUT /api/fault-level(범위 밖 422 invalid_fault_level), POST /api/conveyor(source local, command_id local- + 16진수 12자리, 틀린 command 422 invalid_command와 REJECTED 기록), /models/{name}.glb(model/gltf-binary, 없으면 404), 정적 파일과 index.html fallback, web_dist 없으면 / 503, 오류 본문 형식(invalid_request 포함) (06 3·4절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_http.py server/tests/test_http.py::test_web_dist_missing_503"}
      - id: A4
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: M
```

단계 개요:
1. 설정 `render`·`capture` 추가(07 10절 값).
2. `api/ws.py`: pydantic 메시지 모델, 세션 ID, `renderer_connect/disconnect`, `hello`·`state`·`product.spawn` 전송 대기열(listener는 동기, I/O는 대기열). → A1, A2
3. status 주기 작업(1초 `state`, 02 7절)과 `production_active` 변화 즉시 전송(02 5절). → A1
4. 제어 처리기(로컬 source, `last_command` 기록, 05 4절의 공통 부분). MQTT 연결은 SRV-6.
5. `api/http.py`: 3절 표(이미지 제외), `/models/`, 정적 파일·503, 오류 형식 변환. → A3
6. 테스트(`app_client`, `FakeClock`). → A1~A3
7. `make server-test`. → A4

읽을 spec: 06 전체, 02 3·4·5·7절, 05 4절(처리기 공통 부분), 07 10절(설정 값만), 10 3.3절(WebSocket·HTTP), D-14·D-22·D-23.
