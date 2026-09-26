#!/usr/bin/env bash
# 시연 보조: 로컬 compose의 Mosquitto에서 이벤트를 본다 (spec 09 7절).
# 사용: scripts/mqtt_watch.sh            Line Status, Product Created, Conveyor Control을 Topic과 함께 출력
#       scripts/mqtt_watch.sh --sensor   센서 메시지 수를 1초마다 "sensor msgs/s: N"으로 출력(내용은 크므로 생략)
# compose 프로젝트는 COMPOSE_PROJECT_NAME(없으면 compose.yaml의 name)을 따른다. 끝내려면 Ctrl-C.
set -euo pipefail

# 저장소 루트의 compose.yaml을 쓴다.
cd "$(dirname "$0")/.."

case "${1-}" in
  "")
    exec docker compose exec -T mosquitto mosquitto_sub -v \
      -t factory/line/status -t factory/product/created -t factory/control/conveyor
    ;;
  --sensor)
    while true; do
      # -W 1: 1초 동안 받고 끝낸다(시간 초과 종료 코드는 무시한다).
      n=$(docker compose exec -T mosquitto mosquitto_sub -t 'factory/sensor/#' -F '%t' -W 1 2>/dev/null | wc -l | tr -d ' ' || true)
      echo "sensor msgs/s: ${n:-0}"
    done
    ;;
  *)
    echo "usage: $0 [--sensor]" >&2
    exit 2
    ;;
esac
