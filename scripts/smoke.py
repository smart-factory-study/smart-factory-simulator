#!/usr/bin/env python3
"""compose 전체 자동 확인 (spec 10 3.6절, C-01·C-02·C-04). `make smoke`로 실행한다(server venv의 paho).

1. 프로젝트 `fsim-smoke`, 호스트 포트 18000(HTTP)·11883(MQTT)로 `docker compose up -d --build`.
2. `up`이 끝난 시각부터 `/healthz`를 0.5초 간격으로 불러 200까지 30초 이하(C-01). 빌드 시간은 출력만 한다.
3. `factory/#` 구독: Line Status `online: true`를 받은 뒤 3초간 센서 30 ± 3개, 새 구독자가 retained Line Status를 받는다.
4. `PUT /api/fault-level {"value": 10}`, `fake_renderer.py --count 3`.
5. 세 `product_id`의 Product Created, 컨테이너 안 `/data/products/<id>.jpg`, Ground Truth 세 줄.
6. 컨테이너 안 `mosquitto_pub`으로 STOP → 2초 안에 `STOPPED`·`APPLIED`, START → `RUNNING`·`APPLIED`.
7. 성공·실패와 무관하게 `down -v`. 실패하면 compose 로그 마지막 100줄과 종료 코드 1.

시작할 때도 같은 프로젝트를 `down -v`로 비워 이전 실행이 남긴 볼륨(product_id, Ground Truth)을 지운다.
이 프로젝트(`fsim-smoke`) 밖의 컨테이너·볼륨은 건드리지 않는다.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

import paho.mqtt.client as mqtt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = "fsim-smoke"
HTTP_PORT = 18000
MQTT_PORT = 11883
BASE_URL = f"http://127.0.0.1:{HTTP_PORT}"
COMPOSE = ["docker", "compose", "-p", PROJECT]
HEALTHZ_LIMIT_S = 30.0
SENSOR_WINDOW_S = 3.0
SENSOR_EXPECTED, SENSOR_TOLERANCE = 30, 3
PRODUCT_COUNT = 3
STOP_LIMIT_S = 2.0
START_LIMIT_S = 5.0  # spec은 START 시간 제한을 정하지 않는다. 상태 확인 대기의 상한
STATUS_TOPIC = "factory/line/status"
PRODUCT_TOPIC = "factory/product/created"
CONTROL_TOPIC = "factory/control/conveyor"
SENSOR_PREFIX = "factory/sensor/"


class SmokeFailure(Exception):
    pass


def log(message: str) -> None:
    print(f"smoke: {message}", flush=True)


def compose_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("COMPOSE_PROJECT_NAME", None)
    env["FSIM_HTTP_PORT"] = str(HTTP_PORT)
    env["FSIM_MQTT_PORT"] = str(MQTT_PORT)
    try:
        env["GIT_COMMIT"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                           text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        env.setdefault("GIT_COMMIT", "unknown")
    return env


def compose(*args: str, timeout: float | None = 60, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run([*COMPOSE, *args], cwd=ROOT, env=compose_env(), timeout=timeout,
                          capture_output=capture, text=True)


def http(method: str, path: str, body: object | None = None, timeout: float = 2.0) -> tuple[int, bytes]:
    data = None if body is None else json.dumps(body).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    request = urllib.request.Request(BASE_URL + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def now_ms_iso() -> str:
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t * 1000) % 1000:03d}Z"


class Collector:
    """paho 구독자. (수신 monotonic 시각, topic, payload, retain)을 잠금 아래 모은다."""

    def __init__(self, topic: str) -> None:
        self.messages: list[tuple[float, str, bytes, bool]] = []
        self.cv = threading.Condition()
        self.subscribed = threading.Event()
        self.client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=f"fsim-smoke-{uuid.uuid4().hex[:12]}")

        def on_connect(client, userdata, flags, reason_code, properties):
            if not reason_code.is_failure:
                client.subscribe(topic, qos=1)

        def on_subscribe(client, userdata, mid, reason_codes, properties):
            self.subscribed.set()

        def on_message(client, userdata, msg):
            with self.cv:
                self.messages.append((time.monotonic(), msg.topic, bytes(msg.payload), bool(msg.retain)))
                self.cv.notify_all()

        self.client.on_connect = on_connect
        self.client.on_subscribe = on_subscribe
        self.client.on_message = on_message
        self.client.connect("127.0.0.1", MQTT_PORT, keepalive=10)
        self.client.loop_start()
        if not self.subscribed.wait(5):
            self.close()
            raise SmokeFailure(f"MQTT 127.0.0.1:{MQTT_PORT} 구독 확인 시간 초과 ({topic})")

    def wait_for(self, predicate, timeout: float, what: str):
        """조건을 만족하는 첫 메시지를 돌려준다. 이미 받은 메시지도 본다."""
        deadline = time.monotonic() + timeout
        with self.cv:
            while True:
                for message in self.messages:
                    if predicate(message):
                        return message
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SmokeFailure(f"{timeout:g}초 안에 받지 못함: {what}")
                self.cv.wait(remaining)

    def snapshot(self) -> list[tuple[float, str, bytes, bool]]:
        with self.cv:
            return list(self.messages)

    def close(self) -> None:
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()


def payload(message) -> dict:
    try:
        value = json.loads(message[2])
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def is_status(message, **fields) -> bool:
    if message[1] != STATUS_TOPIC:
        return False
    body = payload(message)
    last = body.get("last_command") or {}
    for key, expected in fields.items():
        actual = last.get(key[5:]) if key.startswith("last_") else body.get(key)
        if actual != expected:
            return False
    return True


def step_up() -> None:
    log(f"1. docker compose -p {PROJECT} up -d --build (HTTP {HTTP_PORT}, MQTT {MQTT_PORT})")
    compose("down", "-v", "--remove-orphans", timeout=120)
    started = time.monotonic()
    result = compose("up", "-d", "--build", timeout=None, capture=False)
    log(f"   up 종료 코드 {result.returncode}, 빌드·기동 {time.monotonic() - started:.1f}초 (C-01 시간에 넣지 않음)")
    if result.returncode != 0:
        raise SmokeFailure("docker compose up 실패")


def step_healthz() -> None:
    started = time.monotonic()
    while True:
        elapsed = time.monotonic() - started
        try:
            status, body = http("GET", "/healthz", timeout=1.0)
        except OSError:
            status, body = 0, b""
        if status == 200:
            log(f"2. /healthz 200까지 {elapsed:.1f}초 (한도 {HEALTHZ_LIMIT_S:g}초): {body.decode(errors='replace')}")
            return
        if elapsed > HEALTHZ_LIMIT_S:
            raise SmokeFailure(f"/healthz가 {HEALTHZ_LIMIT_S:g}초 안에 200이 아님 (마지막 상태 {status})")
        time.sleep(0.5)


def step_sensor_and_status(collector: Collector) -> None:
    collector.wait_for(lambda m: is_status(m, online=True), 30, "Line Status online: true")
    window_start = time.monotonic()
    time.sleep(SENSOR_WINDOW_S)
    window_end = window_start + SENSOR_WINDOW_S
    sensors = [m for m in collector.snapshot()
               if m[1].startswith(SENSOR_PREFIX) and window_start <= m[0] < window_end]
    log(f"3. {SENSOR_WINDOW_S:g}초간 센서 {len(sensors)}개 (기대 {SENSOR_EXPECTED} ± {SENSOR_TOLERANCE})")
    if abs(len(sensors) - SENSOR_EXPECTED) > SENSOR_TOLERANCE:
        raise SmokeFailure(f"센서 메시지 수 {len(sensors)}가 {SENSOR_EXPECTED} ± {SENSOR_TOLERANCE} 밖")
    late = Collector(STATUS_TOPIC)
    try:
        message = late.wait_for(lambda m: m[1] == STATUS_TOPIC, 3, "새 구독자의 Line Status")
    finally:
        late.close()
    body = payload(message)
    log(f"   새 구독자 Line Status retain={message[3]} online={body.get('online')} conveyor={body.get('conveyor')}")
    if not message[3] or body.get("online") is not True:
        raise SmokeFailure("새 구독자가 받은 첫 Line Status가 retained online: true가 아님")


def step_products(collector: Collector) -> None:
    status, body = http("PUT", "/api/fault-level", {"value": 10})
    if status != 200:
        raise SmokeFailure(f"PUT /api/fault-level → {status}: {body.decode(errors='replace')}")
    log("4. Fault Level 10, fake_renderer.py --count 3")
    result = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "fake_renderer.py"),
                             "--url", BASE_URL, "--count", str(PRODUCT_COUNT)],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    sys.stdout.write(result.stderr)
    if result.returncode != 0:
        raise SmokeFailure(f"fake_renderer.py 종료 코드 {result.returncode}: {result.stdout.strip()}")
    ids = json.loads(result.stdout)["product_ids"]
    if len(ids) != PRODUCT_COUNT:
        raise SmokeFailure(f"fake_renderer.py product_ids 수 {len(ids)}")
    for product_id in ids:
        collector.wait_for(lambda m, p=product_id: m[1] == PRODUCT_TOPIC and payload(m).get("product_id") == p,
                           5, f"Product Created {product_id}")
        found = compose("exec", "-T", "factory-simulator", "test", "-f", f"/data/products/{product_id}.jpg")
        if found.returncode != 0:
            raise SmokeFailure(f"컨테이너에 /data/products/{product_id}.jpg 없음")
    gt = compose("exec", "-T", "factory-simulator", "cat", "/data/ground_truth/products.jsonl")
    if gt.returncode != 0:
        raise SmokeFailure(f"Ground Truth 읽기 실패: {gt.stderr.strip()}")
    lines = gt.stdout.splitlines()
    gt_ids = [json.loads(line).get("product_id") for line in lines]
    log(f"5. Product Created {ids}, 이미지 파일 {len(ids)}개, Ground Truth {len(lines)}줄 {gt_ids}")
    if gt_ids != ids:
        raise SmokeFailure(f"Ground Truth 줄의 product_id {gt_ids}가 {ids}와 다름")


def publish_control(command: str) -> str:
    """컨테이너 안 mosquitto_pub으로 A-11 명령을 발행하고 command_id를 돌려준다."""
    command_id = f"smoke-{command.lower()}-{uuid.uuid4().hex[:8]}"
    body = json.dumps({"schema_version": 1, "command": command, "command_id": command_id,
                       "timestamp": now_ms_iso(), "reason": "smoke"})
    result = compose("exec", "-T", "mosquitto", "mosquitto_pub", "-q", "1", "-t", CONTROL_TOPIC, "-m", body)
    if result.returncode != 0:
        raise SmokeFailure(f"mosquitto_pub {command} 실패: {result.stderr.strip()}")
    return command_id


def step_stop_start(collector: Collector) -> None:
    for command, conveyor, limit in (("STOP", "STOPPED", STOP_LIMIT_S), ("START", "RUNNING", START_LIMIT_S)):
        started = time.monotonic()  # mosquitto_pub(docker exec) 호출 전부터 잰다
        command_id = publish_control(command)
        message = collector.wait_for(
            lambda m, c=command_id, v=conveyor, k=command: is_status(
                m, online=True, conveyor=v, last_command=k, last_command_id=c, last_result="APPLIED"),
            max(0.0, started + limit - time.monotonic()), f"Line Status {conveyor}·APPLIED ({command_id})")
        log(f"6. {command} → {conveyor}·APPLIED {message[0] - started:.2f}초 (한도 {limit:g}초)")


def print_logs() -> None:
    try:
        result = compose("logs", "--no-color", "--tail", "100", timeout=60)
        log("compose 로그 마지막 100줄:")
        sys.stdout.write(result.stdout + result.stderr)
    except (OSError, subprocess.SubprocessError) as e:
        log(f"compose 로그를 읽지 못함: {e}")


def teardown() -> None:
    log(f"7. docker compose -p {PROJECT} down -v")
    try:
        result = compose("down", "-v", "--remove-orphans", timeout=120)
        if result.returncode != 0:
            log(f"down -v 실패: {result.stderr.strip()}")
    except (OSError, subprocess.SubprocessError) as e:
        log(f"down -v 실패: {e}")


def terminate(signum, frame):
    raise KeyboardInterrupt(f"signal {signum}")


def main() -> int:
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, terminate)
    started = time.monotonic()
    collector: Collector | None = None
    ok = False
    try:
        step_up()
        step_healthz()
        collector = Collector("factory/#")
        step_sensor_and_status(collector)
        step_products(collector)
        step_stop_start(collector)
        ok = True
    except SmokeFailure as e:
        log(f"실패: {e}")
    except KeyboardInterrupt as e:
        log(f"중단: {e}")
    except Exception as e:  # 예상하지 못한 오류도 로그와 down -v 뒤 실패로 끝낸다
        log(f"실패: {type(e).__name__}: {e}")
    finally:
        if collector is not None:
            try:
                collector.close()
            except Exception as e:
                log(f"MQTT 구독 종료 오류: {e}")
        if not ok:
            print_logs()
        teardown()
    log(f"{'통과' if ok else '실패'} ({time.monotonic() - started:.1f}초)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
