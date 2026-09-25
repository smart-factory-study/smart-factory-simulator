# 09 실행 환경

> 목적: 설정 파일 구조, 환경 변수, 로컬 실행, Dockerfile, 로컬 compose, 포트, 시연 보조 스크립트를 정한다.
> 읽어야 할 때: 설정 키를 추가할 때, 실행·패키징 task(SRV-1, RUN-1), 시연 준비.

## 1. 설정 파일 구조

`config/default.yaml`(commit)이 모든 키의 기본값을 가진다. 절마다 기본값과 의미의 원본 문서가 다르다. 키를 추가하면 원본 문서의 표와 `default.yaml`을 같은 PR에서 고친다.

| 절 | 원본 |
|---|---|
| `seed` (정수, 기본 20260925) | 이 표 |
| `http`, `mqtt`의 연결 값, `paths`, `logging` | 2절 |
| `mqtt`의 나머지 | `05-mqtt.md` 1절 |
| `line` | `02-server-core.md` 5절 |
| `motor`, `bearing`, `vibration`, `temperature` | `03-vibration.md` 3·4절 |
| `defects`, `chip` | `04-products.md` 3·4절 |
| `render`, `capture` | `07-web.md` 10절 |
| `dataset_pdm` | `08-dataset-pdm.md` 1절 |

## 2. 실행 관련 키

| 설정 키 | 기본값 | 환경 변수 |
|---|---|---|
| `http.host` | `0.0.0.0` | `HTTP_HOST` |
| `http.port` | 8000 | `HTTP_PORT` |
| `mqtt.url` | `mqtt://localhost:1883` | `MQTT_URL` |
| `paths.image_root` | `./data` (저장소 루트 기준) | `IMAGE_ROOT` |
| `paths.web_dist` | `./web/dist` | `WEB_DIST` |
| `paths.models_dir` | `./blender/exports` | `MODELS_DIR` |
| `logging.level` | `INFO` | `LOG_LEVEL` |
| `seed` | 20260925 | `FSIM_SEED` |

- 상대 경로는 기본 설정 파일이 있는 폴더(`config/`)의 상위 폴더, 즉 저장소 루트 기준이다. 컨테이너는 환경 변수로 절대 경로를 준다.

## 3. 환경 변수

| 변수 | 용도 |
|---|---|
| `FSIM_DEFAULT_CONFIG` | 기본 설정 파일 경로(없으면 저장소 `config/default.yaml`) |
| `FSIM_CONFIG` | 기본값 위에 병합할 overlay YAML 경로(선택) |
| 2절 표의 변수 | 해당 키를 덮어쓴다. 설정 파일보다 우선한다 |
| `GIT_COMMIT` | dataset manifest의 commit(`08-dataset-pdm.md` 2절) |

`.env.example`에 2절 변수를 기본값과 함께 주석으로 적는다. 실제 `.env`는 commit하지 않는다.

## 4. 로컬 실행 (Docker 없이, 개발용)

```sh
make venv                                   # server/.venv 생성과 의존 설치 (처음 한 번, 요구사항이 바뀌면 다시)
make web-build                              # web/dist 생성
docker compose up -d mosquitto              # broker만 (127.0.0.1:1883)
server/.venv/bin/python -m factory_simulator serve     # http://localhost:8000
# web을 고치면서 볼 때: (cd web && npm run dev) → http://localhost:5173 (API는 8000으로 프록시)
```

- `make venv`는 venv의 site-packages에 `server/` 절대 경로를 담은 `.pth`(`factory_simulator_server.pth`)를 둔다. 그래서 저장소 루트에서 `server/.venv/bin/python -m factory_simulator`가 동작한다(`DECISIONS.md` D-47). 저장소를 옮기면 `rm -rf server/.venv && make venv`.

`Makefile` 대상은 `10-verification.md` 2절이다.

## 5. Dockerfile

저장소 루트 `Dockerfile`, 두 단계:

```dockerfile
FROM node:22-bookworm-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT} PYTHONUNBUFFERED=1 \
    FSIM_DEFAULT_CONFIG=/app/config/default.yaml \
    IMAGE_ROOT=/data WEB_DIST=/app/web MODELS_DIR=/app/models
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server/factory_simulator server/factory_simulator
COPY config config
COPY scripts scripts
COPY blender/exports/*.glb models/
COPY --from=web /src/web/dist web
ENV PYTHONPATH=/app/server
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz').status==200 else 1)"
ENTRYPOINT ["python", "-m", "factory_simulator"]
CMD ["serve"]
```

- `.dockerignore`: `**/.venv`, `**/node_modules`, `web/dist`, `data`, `pdm-data`, `.git`, `blender/renders`, `blender/sources`.
- node는 LTS 22를 쓴다(이 맥의 node 23과 달라도 빌드 결과는 같다. `package-lock.json`이 버전을 고정한다).
- root로 실행한다(`DECISIONS.md` D-34).
- 이미지 이름: 로컬 빌드는 `factory-simulator:local`.

## 6. 로컬 compose

저장소 루트 `compose.yaml`(개발과 단독 시연용. 시스템 구성은 integration 소유, `AGREEMENTS.md` A-17):

```yaml
name: factory-simulator
services:
  mosquitto:
    image: eclipse-mosquitto:2.1.2-alpine
    volumes: ["./docker/mosquitto.conf:/mosquitto/config/mosquitto.conf:ro"]
    ports: ["127.0.0.1:${FSIM_MQTT_PORT:-1883}:1883"]
  factory-simulator:
    build:
      context: .
      args: {GIT_COMMIT: "${GIT_COMMIT:-unknown}"}
    image: factory-simulator:local
    environment:
      MQTT_URL: mqtt://mosquitto:1883
      IMAGE_ROOT: /data
    ports: ["127.0.0.1:${FSIM_HTTP_PORT:-8000}:8000"]
    volumes: ["image-storage:/data"]
    depends_on: [mosquitto]
volumes:
  image-storage: {}
```

- 호스트 포트는 `FSIM_HTTP_PORT`, `FSIM_MQTT_PORT`로 바꿀 수 있다(smoke 테스트가 개발 중인 compose와 겹치지 않게 18000·11883과 프로젝트 이름 `fsim-smoke`를 쓴다).

`docker/mosquitto.conf`:

```text
listener 1883
allow_anonymous true
persistence false
log_dest stdout
```

- 볼륨을 비우려면 `docker compose down -v`(product_id가 1부터 다시 시작한다, A-09).
- 저장된 이미지 확인: `docker compose exec factory-simulator ls /data/products | tail`.

## 7. 포트와 시연 보조 스크립트

| 포트(호스트 127.0.0.1) | 용도 |
|---|---|
| 8000 | 화면과 HTTP API |
| 1883 | 로컬 Mosquitto(개발용) |
| 5173 | Vite 개발 서버(개발 중에만) |

`scripts/`(실행 권한, bash):

| 스크립트 | 하는 일 |
|---|---|
| `scripts/conveyor.sh START\|STOP [reason]` | `docker compose exec -T mosquitto mosquitto_pub -q 1 -t factory/control/conveyor -m '<A-11 JSON>'`. `command_id`는 `demo-<epoch ms>`, timestamp는 `date -u +%Y-%m-%dT%H:%M:%S.000Z` |
| `scripts/mqtt_watch.sh [--sensor]` | 기본: `docker compose exec -T mosquitto mosquitto_sub -v -t factory/line/status -t factory/product/created -t factory/control/conveyor`. `--sensor`: 센서 메시지는 크므로 내용 대신 `mosquitto_sub -t 'factory/sensor/#' -F '%t' -W 1`의 줄 수를 1초마다 "sensor msgs/s: N"으로 출력 |
| `scripts/fake_renderer.py` | 브라우저를 흉내 내는 WebSocket client(`10-verification.md` 3.6절). server venv 또는 컨테이너 안에서 실행 |
| `scripts/smoke.py` | compose 전체 자동 확인(`10-verification.md` 3.6절) |

## 8. `.gitignore`

저장소 루트에 추가한다: `server/.venv/`, `**/__pycache__/`, `.pytest_cache/`, `web/node_modules/`, `web/dist/`, `data/`, `pdm-data/`, `.env`.
