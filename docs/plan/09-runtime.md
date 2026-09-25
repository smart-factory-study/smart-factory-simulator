# 09 실행 환경 계획 (M5)

> 목적: RUN-1(컨테이너·compose·시연 스크립트)과 RUN-2(가짜 렌더러·smoke)의 PLAN 정의와 단계 개요.
> 읽어야 할 때: RUN task를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/09-runtime.md`, `docs/spec/10-verification.md` 3.6절.

## 1. 요약

spec 00 6절의 RUN-1을 둘로 나눴다(D-40). smoke는 가짜 렌더러와 fixture가 있어야 돌므로 그것들과 같이 RUN-2에 둔다.

| task | 선행 | size | 내용 |
|---|---|---|---|
| RUN-1 | SRV-6, SRV-7, WEB-3, ASSET-5 | M | `Dockerfile`, `.dockerignore`, `compose.yaml`, `docker/mosquitto.conf`, `.env.example`, `scripts/conveyor.sh`·`mqtt_watch.sh`, `docs/COMPONENT.md` 실행 절 |
| RUN-2 | RUN-1 | M | `scripts/fake_renderer.py`, `scripts/fixtures/gray_640.jpg`, `scripts/smoke.py`, Makefile `smoke`, verify `smoke` |

- 둘 다 Docker Desktop이 켜져 있어야 한다(H-1). 꺼져 있으면 멈춘다.
- 첫 이미지 빌드는 수 분(pip, npm, 베이스 이미지)이다. 이후 캐시로 30초 안팎(추정).
- RUN-2 뒤 모든 task의 verify는 `smoke`(약 2분, 추정)까지 돌린다.
- server나 web 코드를 고쳐야 컨테이너가 동작하면 scope 밖이다. 멈추고(`80-escalate.md` scope) 조율 agent가 해당 영역의 fix task를 만든다.
- 고정 포트: RUN-1은 18001·11884와 프로젝트 이름 `fsim-run1`, RUN-2 A3·A4는 18081·18082, smoke는 18000·11883과 `fsim-smoke`(spec 09 6절).

## 2. task

### RUN-1 컨테이너와 로컬 compose

```yaml
  - id: RUN-1
    milestone: M5
    type: feature
    title: Docker 이미지, 로컬 compose, 시연 스크립트
    why: docker compose up 한 번으로 Mosquitto와 이 Component가 떠서 브라우저 시연과 MQTT 제어를 할 수 있어야 한다 (C-01, D-33, D-34, spec 09 5~7절)
    depends_on: [SRV-6, SRV-7, WEB-3, ASSET-5]
    scope: [Dockerfile, .dockerignore, compose.yaml, docker/**, .env.example, scripts/conveyor.sh, scripts/mqtt_watch.sh, docs/COMPONENT.md, docs/spec/09-runtime.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 저장소 루트 Dockerfile로 이미지가 빌드된다
        check: {type: command, run: "docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t factory-simulator:local ."}
      - id: A2
        text: compose up -d --build가 끝난 시각부터 30초 안에 /healthz가 200이다 (C-01 사전 확인, 포트·프로젝트는 개발 compose와 겹치지 않게. 기본 포트는 A7)
        check:
          type: command
          run: |
            export COMPOSE_PROJECT_NAME=fsim-run1 FSIM_HTTP_PORT=18001 FSIM_MQTT_PORT=11884 GIT_COMMIT=$(git rev-parse HEAD)
            docker compose up -d --build || { docker compose down -v; exit 1; }
            start=$(date +%s); ok=1
            while [ $(( $(date +%s) - start )) -le 30 ]; do
              if curl -fsS --max-time 1 http://127.0.0.1:18001/healthz >/dev/null 2>&1; then ok=0; echo "healthz ok after $(( $(date +%s) - start ))s"; break; fi
              sleep 0.5
            done
            [ "$ok" -eq 0 ] || docker compose logs --tail 100
            docker compose down -v
            exit "$ok"
      - id: A3
        text: MQTT 연결(retained Line Status online true)을 확인한 뒤 scripts/conveyor.sh STOP과 START가 MQTT로 적용되어, 제한 시간(각 약 10초) 안에 retained Line Status가 각각 STOPPED·RUNNING, last_command.result APPLIED, source mqtt가 된다
        check:
          type: command
          run: |
            export COMPOSE_PROJECT_NAME=fsim-run1 FSIM_HTTP_PORT=18001 FSIM_MQTT_PORT=11884 GIT_COMMIT=$(git rev-parse HEAD)
            docker compose up -d --build || { docker compose down -v; exit 1; }
            for i in $(seq 60); do curl -fsS --max-time 1 http://127.0.0.1:18001/healthz >/dev/null 2>&1 && break; sleep 0.5; done
            status() { docker compose exec -T mosquitto mosquitto_sub -t factory/line/status -C 1 -W 2 2>/dev/null; }
            check() { python3 -c "import json, sys; d = json.loads(sys.stdin.read() or '{}'); c = d.get('last_command') or {}; print(d.get('conveyor'), c); sys.exit(0 if d.get('online') is True and (sys.argv[1] == 'online' or d.get('conveyor') == sys.argv[1] and c.get('command') == sys.argv[2] and c.get('result') == 'APPLIED' and c.get('source') == 'mqtt') else 1)" "$1" "$2"; }
            wait_status() { for i in $(seq 20); do status | check "$1" "$2" && return 0; sleep 0.5; done; return 1; }
            ok=1
            wait_status online - && scripts/conveyor.sh STOP plan-check && wait_status STOPPED STOP && scripts/conveyor.sh START && wait_status RUNNING START && ok=0
            [ "$ok" -eq 0 ] || docker compose logs --tail 100
            docker compose down -v
            exit "$ok"
      - id: A4
        text: 이미지로 dataset-pdm을 실행하면 manifest의 generator.commit이 빌드한 commit이다 (08 4절)
        check: {type: command, run: "tmp=$(mktemp -d) && docker build -q --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t factory-simulator:local . >/dev/null && docker run --rm -v \"$tmp:/out\" factory-simulator:local dataset-pdm --out /out/v1 --levels 0 --seconds-per-level 1 && grep -q \"$(git rev-parse HEAD)\" \"$tmp/v1/manifest.json\""}
      - id: A5
        text: 시연 스크립트가 실행 권한과 올바른 문법을 갖고, .dockerignore와 .env.example에 spec 09 3·5절 항목이 있다
        check: {type: command, run: "test -x scripts/conveyor.sh && test -x scripts/mqtt_watch.sh && bash -n scripts/conveyor.sh && bash -n scripts/mqtt_watch.sh && for p in '**/.venv' '**/node_modules' 'web/dist' 'data' 'pdm-data' '.git' 'blender/renders' 'blender/sources'; do grep -qxF \"$p\" .dockerignore || { echo \"missing $p\"; exit 1; }; done && for v in HTTP_HOST HTTP_PORT MQTT_URL IMAGE_ROOT WEB_DIST MODELS_DIR LOG_LEVEL FSIM_SEED; do grep -q \"$v\" .env.example || { echo \"missing $v\"; exit 1; }; done"}
      - id: A6
        text: docs/COMPONENT.md 실행·검증 환경 절이 실제 실행 방법(compose, 스크립트, 로컬 실행)으로 바뀌었다
        check: {type: command, run: "! grep -qF 'server·web·Docker 구성은 아직 없다' docs/COMPONENT.md && grep -qF 'docker compose up -d --build' docs/COMPONENT.md && grep -qF 'scripts/conveyor.sh' docs/COMPONENT.md"}
      - id: A7
        text: 환경 변수와 .env 없이 해석한 compose 구성이 프로젝트 factory-simulator, 127.0.0.1:8000(화면·HTTP)과 127.0.0.1:1883(Mosquitto)을 연다 (C-01의 기본 명령·주소, spec 09 6절)
        check: {type: command, run: "env -u FSIM_HTTP_PORT -u FSIM_MQTT_PORT -u COMPOSE_PROJECT_NAME docker compose --env-file /dev/null config --format json | python3 -c \"import json, sys; d = json.load(sys.stdin); p = {k: [(x.get('host_ip'), str(x.get('published')), x.get('target')) for x in v.get('ports', [])] for k, v in d['services'].items()}; print(d['name'], p); ok = d['name'] == 'factory-simulator' and ('127.0.0.1', '8000', 8000) in p.get('factory-simulator', []) and ('127.0.0.1', '1883', 1883) in p.get('mosquitto', []); sys.exit(0 if ok else 1)\""}
    size: M
```

단계 개요:
1. `Dockerfile`(09 5절 그대로), `.dockerignore`. → A1, A4
2. `compose.yaml`, `docker/mosquitto.conf`(09 6절), `.env.example`(09 3절). → A2, A5, A7
3. `scripts/conveyor.sh`(A-11 JSON, `command_id` `demo-<epoch ms>`), `scripts/mqtt_watch.sh`(`--sensor` 포함). 둘 다 `docker compose exec`만 쓰므로 `COMPOSE_PROJECT_NAME`을 따른다. → A3, A5
4. `docs/COMPONENT.md` 실행·검증 환경 절. → A6
5. A1~A4를 직접 실행해 시간을 PR 본문에 적는다.

읽을 spec: 09 2~7절, 08 4절, 00 3절(시연 준비), AGREEMENTS A-11·A-17, D-33·D-34.

### RUN-2 가짜 렌더러와 smoke

```yaml
  - id: RUN-2
    milestone: M5
    type: feature
    title: 가짜 렌더러와 compose smoke 테스트
    why: 브라우저 없이 compose 전체(기동, 센서, 제품 저장·발행, STOP/START)를 자동으로 확인해 이후 모든 task가 회귀를 잡게 한다 (C-01, C-02, C-04, spec 10 3.6절, D-40)
    depends_on: [RUN-1]
    scope: [scripts/**, Makefile, agent/config.yaml, docs/spec/09-runtime.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: make smoke가 통과한다. compose 기동 뒤 30초 안 healthz, 3초간 센서 30 ± 3개와 retained Line Status, Fault Level 10에서 가짜 렌더러 3건의 Product Created·이미지 파일·Ground Truth 세 줄, STOP 2초 안 STOPPED·APPLIED, START RUNNING, 끝나면 down -v (C-01, C-02, C-04)
        check: {type: command, run: "make smoke"}
      - id: A2
        text: scripts/fixtures/gray_640.jpg가 640 × 640 JPEG다
        check: {type: command, run: "sips -g pixelWidth -g pixelHeight -g format scripts/fixtures/gray_640.jpg > \"${TMPDIR:-/tmp}/gray.txt\" && grep -q 'pixelWidth: 640' \"${TMPDIR:-/tmp}/gray.txt\" && grep -q 'pixelHeight: 640' \"${TMPDIR:-/tmp}/gray.txt\" && grep -q 'format: jpeg' \"${TMPDIR:-/tmp}/gray.txt\""}
      - id: A3
        text: 로컬 serve에 가짜 렌더러를 붙이면 --count 2로 종료 코드 0, stdout JSON의 product_ids가 두 개(D-40), 각 이미지 파일과 Ground Truth 두 줄이 있다
        check:
          type: command
          run: |
            make venv >/dev/null || exit 1
            root=$(mktemp -d)
            HTTP_PORT=18081 IMAGE_ROOT="$root" MQTT_URL=mqtt://127.0.0.1:1 server/.venv/bin/python -m factory_simulator serve >"$root/serve.log" 2>&1 &
            pid=$!
            for i in $(seq 40); do curl -fsS http://127.0.0.1:18081/healthz >/dev/null 2>&1 && break; sleep 0.25; done
            server/.venv/bin/python scripts/fake_renderer.py --url http://127.0.0.1:18081 --count 2 --timeout 30 > "$root/out.json"; rc=$?
            kill "$pid"; wait "$pid"
            [ "$rc" -eq 0 ] || { cat "$root/serve.log"; exit 1; }
            python3 -c "import json, os, sys; r = sys.argv[1]; ids = json.load(open(os.path.join(r, 'out.json')))['product_ids']; lines = open(os.path.join(r, 'ground_truth', 'products.jsonl')).read().splitlines(); ok = len(ids) == 2 and all(os.path.isfile(os.path.join(r, 'products', i + '.jpg')) for i in ids) and len(lines) == 2; print(ids, len(lines)); sys.exit(0 if ok else 1)" "$root"
      - id: A4
        text: 제한 시간 안에 --count를 채우지 못하면 가짜 렌더러가 종료 코드 1로 끝난다
        check:
          type: command
          run: |
            make venv >/dev/null || exit 1
            root=$(mktemp -d)
            HTTP_PORT=18082 IMAGE_ROOT="$root" MQTT_URL=mqtt://127.0.0.1:1 server/.venv/bin/python -m factory_simulator serve >"$root/serve.log" 2>&1 &
            pid=$!
            for i in $(seq 40); do curl -fsS http://127.0.0.1:18082/healthz >/dev/null 2>&1 && break; sleep 0.25; done
            server/.venv/bin/python scripts/fake_renderer.py --url http://127.0.0.1:18082 --count 1000 --timeout 3 >/dev/null; rc=$?
            kill "$pid"; wait "$pid"
            test "$rc" -eq 1
      - id: A5
        text: agent/config.yaml verify에 spec 10 4절의 smoke 명령이 그대로 있다
        check: {type: command, run: "python3 -c \"import sys, yaml; v = yaml.safe_load(open('agent/config.yaml'))['verify']; sys.exit(0 if {'name': 'smoke', 'run': 'make smoke'} in v else 1)\""}
    size: M
```

단계 개요:
1. `scripts/fixtures/gray_640.jpg`: 10 3.6절 방법(zlib·struct PNG → `sips`), 만드는 방법을 스크립트 주석에. → A2
2. `scripts/fake_renderer.py`(10 3.6절): `visibility visible`, spawn마다 업로드, 불량이면 `bbox=300,300,340,340`, 결과 `{"product_ids": [...]}`(D-40), 기본 `--image`는 스크립트 폴더 기준 경로(컨테이너에서도 동작). → A3, A4
3. `scripts/smoke.py`(10 3.6절 1~7번 그대로, 실패 시 로그 100줄과 종료 코드 1, 항상 `down -v`).
4. `Makefile` `smoke`. → A1
5. `agent/config.yaml`에 `smoke` 추가 → `validate.py --remote`. → A5

읽을 spec: 10 3.6·4절, 09 6·7절, 06 2·3절, D-40.
