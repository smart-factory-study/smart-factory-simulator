# 02 server 코어 계획 (M2)

> 목적: SRV-1(골격)과 SRV-3(상태·라인 시계·투입)의 PLAN 정의와 단계 개요. server task 공통 규칙.
> 읽어야 할 때: server task를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/02-server-core.md`.

## 1. server task 전체

spec 00 6절의 후보(SRV-1~6)를 7개로 다시 나눴다(D-39). 투입·불량 추첨·ID 발급을 상태 task(SRV-3)로 당기고, WebSocket·HTTP를 따로 뺐다.

| task | 파일 | 선행 | size | 내용 |
|---|---|---|---|---|
| SRV-1 | 이 파일 | BOOT-1 | M | 패키지, 설정 로딩, 시계, seeds, `/healthz`, `serve`, Makefile, `.gitignore`, verify `server-unit` |
| SRV-2 | `03-vibration.md` | SRV-1 | M | 진동·온도 모델, chunk 루프(가짜 상태·publisher) |
| SRV-3 | 이 파일 | SRV-2 | M | `LineState`, 상태 전이, 라인 시계, 투입·만료, 불량 추첨, `product_id` 발급, 주기 작업 연결 |
| SRV-4 | `06-internal-api.md` | SRV-3 | M | WebSocket, HTTP(이미지 제외), 로컬 제어, status 주기 작업, `hello` 설정 |
| SRV-5 | `04-products.md` | SRV-4 | M | 업로드 처리, 이미지 저장, Ground Truth, 이미지 GET, Product Payload |
| SRV-6 | `05-mqtt.md` | SRV-5 | M | Payload, paho adapter, 제어 수신, 종료 순서, Docker 연동 테스트, verify `server-docker` |
| SRV-7 | `08-dataset-pdm.md` | SRV-2 | S | dataset-pdm CLI |

설정 절은 처음 쓰는 task가 `config/default.yaml`과 pydantic 모델에 추가한다(D-39): SRV-1 `seed`·`http`·`mqtt.url`·`paths`·`logging`, SRV-2 `motor`·`bearing`·`vibration`·`temperature`, SRV-3 `line`·`defects`·`chip`, SRV-4 `render`·`capture`, SRV-6 `mqtt` 나머지, SRV-7 `dataset_pdm`. 값은 spec 09 1절 표가 가리키는 원본 표 그대로다.

## 2. server task 공통

- 테스트 명령 형식: `make venv >/dev/null && server/.venv/bin/python -m pytest -q <파일 또는 node id>`. node id가 없으면 pytest가 실패하므로 acceptance가 가리키는 테스트 이름은 바꾸지 않는다(D-42). 테스트는 더 추가해도 된다.
- 테스트 파일과 내용은 spec 10 3.1~3.4·3.7절이 원본이다. acceptance의 문장은 그 요약이다. 기대값을 바꾸거나 skip으로 통과시키지 않는다.
- `server/.venv/bin/python -m factory_simulator`는 저장소 루트에서 실행한다. `make venv`가 venv에 `server/` 경로 `.pth`를 둔다(D-47).
- 고정 포트: SRV-1 A4는 18080을 쓴다. 다른 acceptance 포트는 `10-verification.md` 3절.
- 모든 server task의 verify 비용: `server-unit` 1~2분(첫 실행은 pip 설치 약 1분 추가, 추정). SRV-6 뒤로는 `server-docker` 1~1.5분이 더해진다.

## 3. task

### SRV-1 server 골격, 설정, 시계

```yaml
  - id: SRV-1
    milestone: M2
    type: feature
    title: server 골격, 설정, 시계, Makefile
    why: 모든 server task가 쓰는 패키지 구조·설정 로딩·시계 주입·테스트 fixture·검증 진입점을 먼저 만든다 (spec 02 1·2·6·8·9절, 09 1~4·8절, 10 2절)
    depends_on: [BOOT-1]
    scope: [server/**, config/**, Makefile, .gitignore, agent/config.yaml, docs/spec/02-server-core.md, docs/spec/09-runtime.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
      - id: A2
        text: 설정이 기본값 로드, overlay 깊은 병합(딕셔너리 재귀, 리스트·값 교체), 환경 변수 우선, 모르는 키·범위 밖 값의 키 경로 오류, 저장소 루트 기준 상대 경로, 키 정렬 JSON의 config_sha256을 만족한다 (10 3.1절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_config.py"}
      - id: A3
        text: iso_ms가 밀리초 3자리·버림(…999.9 ms가 다음 초로 올라가지 않음)·Z 접미사로 A-02 정규식에 맞고, splitmix64(0)이 0xE220A8397B1DCDAF다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_clock.py server/tests/test_seeds.py"}
      - id: A4
        text: 저장소 루트에서 serve가 Broker 없이 기동해 /healthz에 200 status ok로 답하고 IMAGE_ROOT 아래 products/와 ground_truth/를 만든다 (02 9절)
        check:
          type: command
          run: |
            make venv >/dev/null || exit 1
            root=$(mktemp -d)
            HTTP_PORT=18080 IMAGE_ROOT="$root" MQTT_URL=mqtt://127.0.0.1:1 server/.venv/bin/python -m factory_simulator serve >"$root/serve.log" 2>&1 &
            pid=$!
            ok=1
            for i in $(seq 40); do
              if curl -fsS http://127.0.0.1:18080/healthz | grep -Eq '"status" *: *"ok"'; then ok=0; break; fi
              sleep 0.25
            done
            kill "$pid"; wait "$pid"
            test -d "$root/products" && test -d "$root/ground_truth" || ok=1
            [ "$ok" -eq 0 ] || cat "$root/serve.log"
            exit "$ok"
      - id: A5
        text: 모르는 설정 키가 있으면 serve가 기동하지 않고 종료 코드 2로 끝나며 오류에 키 경로(http.bogus_key)가 나온다 (02 8절)
        check:
          type: command
          run: |
            make venv >/dev/null || exit 1
            f=$(mktemp)
            printf 'http:\n  bogus_key: 1\n' > "$f"
            FSIM_CONFIG="$f" server/.venv/bin/python -c "import subprocess, sys; r = subprocess.run([sys.executable, '-m', 'factory_simulator', 'serve'], capture_output=True, text=True, timeout=20); out = r.stdout + r.stderr; print(r.returncode, out[-500:]); sys.exit(0 if r.returncode == 2 and 'http.bogus_key' in out else 1)"
      - id: A6
        text: .gitignore에 spec 09 8절 항목이 모두 있다
        check: {type: command, run: "for p in 'server/.venv/' '**/__pycache__/' '.pytest_cache/' 'web/node_modules/' 'web/dist/' 'data/' 'pdm-data/' '.env'; do grep -qxF \"$p\" .gitignore || { echo \"missing $p\"; exit 1; }; done"}
      - id: A7
        text: agent/config.yaml verify에 spec 10 4절의 server-unit 명령이 그대로 있다
        check: {type: command, run: "python3 -c \"import sys, yaml; v = yaml.safe_load(open('agent/config.yaml'))['verify']; sys.exit(0 if {'name': 'server-unit', 'run': 'make server-test'} in v else 1)\""}
      - id: A8
        text: server/requirements.txt와 requirements-dev.txt의 직접 의존이 모두 == 로 고정되어 있다 (D-06, D-11)
        check: {type: command, run: "test -f server/requirements.txt && test -f server/requirements-dev.txt && ! grep -hvE '^(#.*|-r requirements\\.txt|[A-Za-z0-9_.-]+(\\[[A-Za-z0-9_,-]+\\])?==[0-9][^ ;]*)?$' server/requirements.txt server/requirements-dev.txt"}
    size: M
```

단계 개요:
1. `.gitignore`(09 8절)를 먼저 만든다. venv·캐시가 untracked로 잡히면 `agent.py verify`가 거부한다. → A6
2. `server/pyproject.toml`(pytest 설정, 10 2절), requirements(D-11 버전, `==`), `Makefile`의 `venv`(D-47 `.pth` 포함)·`server-test`. → A8
3. `config.py`와 `config/default.yaml`(1절의 SRV-1 절), 병합·환경 변수·`extra="forbid"`·종료 코드 2·`config_sha256`. → A2, A5
4. `clock.py`(`Clock`, `iso_ms`), `seeds.py`(`splitmix64`). → A3
5. `app.py` `create_app(config, publisher, clock)`와 lifespan(9절 1·2·8번), `/healthz`, `__main__.py serve`. → A4
6. `tests/conftest.py`(`FakeClock`, `FakePublisher`, `tmp_image_root`, `app_client`)와 테스트. → A1
7. `agent/config.yaml`에 `server-unit` 추가 → `validate.py --remote`. → A7

읽을 spec: 02 1·2·6·8·9·10절, 09 1~4·8절, 10 1·2·3.1절, D-06·D-07·D-11·D-16·D-39·D-47.

### SRV-3 상태, 라인 시계, 투입

```yaml
  - id: SRV-3
    milestone: M2
    type: feature
    title: LineState, 라인 시계, 투입과 불량 추첨
    why: 칩 위치·투입·만료가 한 시간축(line_time)을 쓰고, 불량이 투입 시점 severity로 정해져야 web과 Ground Truth가 어긋나지 않는다 (D-12, D-13, D-15, C-03, C-06)
    depends_on: [SRV-2]
    scope: [server/**, config/**, docs/spec/02-server-core.md, docs/spec/04-products.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 상태 전이가 production_active 파생, 렌더러 교체 시 in_flight 비움, 이전 세션의 늦은 끊김 무시, 현재 렌더러가 아닌 visibility 무시, fault level 검증, 명령 결과 APPLIED/NO_CHANGE, listener에 바뀐 필드 집합 전달을 만족한다 (02 3·4절, 10 3.1절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_state.py server/tests/test_state.py::test_late_disconnect_keeps_new_renderer"}
      - id: A2
        text: 가짜 시계(tick 0.05초)로 활성 300초에 투입 150건, spawn_line_time 간격이 정확히 2.0 (C-03)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_line_clock.py::test_active_300s_spawns_150 server/tests/test_line_clock.py::test_spawn_interval_exact"}
      - id: A3
        text: STOP·숨김 동안 line_time과 투입이 멈추고 재개 후 이어지며, tick이 1초 늦어도 예정 시각이 밀리지 않고, 만료가 line_time 60초 기준이다(STOP 중 벽시계 120초에도 만료 없음) (10 3.1절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_line_clock.py server/tests/test_line_clock.py::test_expiry_uses_line_time"}
      - id: A4
        text: s = 0.7482에서 200,000개의 불량 비율이 p ± 4σ, 유형 비율이 각 1/3 ± 4σ (C-06)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_products_draw.py::test_defect_ratio_matches_p server/tests/test_products_draw.py::test_defect_type_ratio"}
      - id: A5
        text: p(s) 표 일치, 파라미터가 범위 안이고 반폭이 margin을 포함해 칩 윗면 안, (seed, product_seq)가 같으면 같은 defect와 render_seed (04 3·4절, 10 3.3절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_products_draw.py server/tests/test_products_draw.py::test_defect_within_chip_top"}
      - id: A6
        text: products/에 P-00000007.jpg, .P-00000009.jpg.tmp, readme.txt가 있으면 기동 뒤 다음 발급이 P-00000008이고 tmp가 지워진다 (04 6절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_products_ids.py::test_next_id_after_scan"}
      - id: A7
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: M
```

단계 개요:
1. 설정 `line`·`defects`·`chip` 추가.
2. `state.py`: `LineState`, `InFlight`, 전이(4절), 변경 알림. → A1
3. `products/draw.py`: `p(s)`, 추첨 순서, 유형별 파라미터·반폭. → A4, A5
4. `products/ids.py`: 형식, 기동 탐색, tmp 삭제(02 9절 3·4번). → A6
5. `products/scheduler.py`: 투입(04 2절)·만료(04 5절). `tick` 작업(02 5·7절). → A2, A3
6. lifespan에 tick 작업과 SRV-2의 vibration 루프를 `LineState`에 연결(상태 스냅숏은 `motor_rpm`, `severity`).
7. `make server-test`. → A7

읽을 spec: 02 3·4·5·7·9절, 04 2~6절, 03 1절(`s(f)`), 10 3.1·3.3절(추첨·ID 부분), D-12·D-13·D-14·D-15·D-21.
