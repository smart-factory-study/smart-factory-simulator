#!/usr/bin/env bash
# 시연 보조: Conveyor Control 명령(AGREEMENTS A-11)을 로컬 compose의 Mosquitto로 발행한다 (spec 09 7절).
# 사용: scripts/conveyor.sh START|STOP [reason]
# compose 프로젝트는 COMPOSE_PROJECT_NAME(없으면 compose.yaml의 name)을 따른다. 결과는 retained Line Status의
# last_command로 확인한다: scripts/mqtt_watch.sh
set -euo pipefail

usage() { echo "usage: $0 START|STOP [reason]" >&2; exit 2; }

[ $# -ge 1 ] && [ $# -le 2 ] || usage
command=$1
case "$command" in START|STOP) ;; *) usage ;; esac
reason=${2-}
if [ ${#reason} -gt 200 ]; then echo "reason은 200자 이하다 (A-11)" >&2; exit 2; fi

# 저장소 루트의 compose.yaml을 쓴다.
cd "$(dirname "$0")/.."

# command_id: demo-<epoch ms>. BSD date에는 밀리초가 없어 python3을 쓰고, 없으면 초 × 1000.
ms=$(python3 -c 'import time; print(int(time.time() * 1000))' 2>/dev/null || echo "$(date +%s)000")
timestamp=$(date -u +%Y-%m-%dT%H:%M:%S.000Z)

json_escape() {
  local s=$1
  s=${s//\\/\\\\}
  s=${s//\"/\\\"}
  s=${s//$'\n'/\\n}
  s=${s//$'\r'/\\r}
  s=${s//$'\t'/\\t}
  printf '%s' "$s"
}

payload="{\"schema_version\":1,\"command\":\"$command\",\"command_id\":\"demo-$ms\",\"timestamp\":\"$timestamp\""
if [ -n "$reason" ]; then
  payload="$payload,\"reason\":\"$(json_escape "$reason")\""
fi
payload="$payload}"

docker compose exec -T mosquitto mosquitto_pub -q 1 -t factory/control/conveyor -m "$payload"
echo "$payload"
