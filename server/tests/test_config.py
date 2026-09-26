"""설정 로딩 (docs/spec/10-verification.md 3.1절, 02-server-core.md 8절, 09-runtime.md 1~3절)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from factory_simulator.config import (
    DEFAULT_CONFIG_PATH,
    REPO_ROOT,
    ConfigError,
    config_sha256,
    deep_merge,
    load_config,
)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_load():
    config = load_config({})
    assert config.seed == 20260925
    assert config.http.host == "0.0.0.0"
    assert config.http.port == 8000
    assert config.mqtt.url == "mqtt://localhost:1883"
    assert (config.mqtt.host, config.mqtt.port) == ("localhost", 1883)
    assert config.logging.level == "INFO"
    assert config.paths.image_root == REPO_ROOT / "data"
    assert config.paths.web_dist == REPO_ROOT / "web" / "dist"
    assert config.paths.models_dir == REPO_ROOT / "blender" / "exports"


def test_default_config_is_repo_config_folder():
    assert DEFAULT_CONFIG_PATH == REPO_ROOT / "config" / "default.yaml"
    assert DEFAULT_CONFIG_PATH.is_file()


def test_deep_merge_dicts_recursive_lists_and_values_replaced():
    base = {"a": {"b": 1, "c": [1, 2, 3], "d": {"e": 1, "f": 2}}, "g": 1, "h": {"x": 1}}
    overlay = {"a": {"c": [9], "d": {"f": 5}}, "g": {"now": "dict"}, "h": 7}
    assert deep_merge(base, overlay) == {
        "a": {"b": 1, "c": [9], "d": {"e": 1, "f": 5}},
        "g": {"now": "dict"},
        "h": 7,
    }
    # 입력은 바뀌지 않는다
    assert base["a"]["c"] == [1, 2, 3] and base["a"]["d"] == {"e": 1, "f": 2}


def test_overlay_deep_merge(tmp_path):
    overlay = write(tmp_path / "overlay.yaml", "http:\n  port: 9000\nlogging:\n  level: DEBUG\n")
    config = load_config({"FSIM_CONFIG": str(overlay)})
    assert config.http.port == 9000
    assert config.http.host == "0.0.0.0"  # 같은 절의 다른 키는 기본값 유지
    assert config.logging.level == "DEBUG"
    assert config.seed == 20260925


def test_env_overrides_file(tmp_path):
    overlay = write(
        tmp_path / "overlay.yaml",
        "seed: 5\nhttp:\n  port: 9000\n  host: 127.0.0.1\nmqtt:\n  url: mqtt://file:1883\nlogging:\n  level: DEBUG\n",
    )
    env = {
        "FSIM_CONFIG": str(overlay),
        "HTTP_HOST": "localhost",
        "HTTP_PORT": "9100",
        "MQTT_URL": "mqtt://broker:11883",
        "IMAGE_ROOT": str(tmp_path / "img"),
        "WEB_DIST": str(tmp_path / "web"),
        "MODELS_DIR": str(tmp_path / "models"),
        "LOG_LEVEL": "WARNING",
        "FSIM_SEED": "42",
    }
    config = load_config(env)
    assert config.http.host == "localhost"
    assert config.http.port == 9100
    assert config.mqtt.url == "mqtt://broker:11883"
    assert (config.mqtt.host, config.mqtt.port) == ("broker", 11883)
    assert config.paths.image_root == tmp_path / "img"
    assert config.paths.web_dist == tmp_path / "web"
    assert config.paths.models_dir == tmp_path / "models"
    assert config.logging.level == "WARNING"
    assert config.seed == 42


def test_unknown_key_reports_key_path(tmp_path):
    overlay = write(tmp_path / "overlay.yaml", "http:\n  bogus_key: 1\n")
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(overlay)})
    assert "http.bogus_key" in str(err.value)


def test_unknown_top_level_key_reports_key_path(tmp_path):
    overlay = write(tmp_path / "overlay.yaml", "bogus_section:\n  a: 1\n")
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(overlay)})
    assert "bogus_section" in str(err.value)


@pytest.mark.parametrize(
    ("env", "key_path"),
    [
        ({"HTTP_PORT": "70000"}, "http.port"),
        ({"HTTP_PORT": "0"}, "http.port"),
        ({"HTTP_PORT": "abc"}, "http.port"),
        ({"FSIM_SEED": "-1"}, "seed"),
        ({"FSIM_SEED": str(2**64)}, "seed"),
        ({"LOG_LEVEL": "LOUD"}, "logging.level"),
        ({"MQTT_URL": "tcp://localhost:1883"}, "mqtt.url"),
        ({"MQTT_URL": "mqtt://localhost:99999"}, "mqtt.url"),
    ],
)
def test_out_of_range_reports_key_path(env, key_path):
    with pytest.raises(ConfigError) as err:
        load_config(env)
    assert str(err.value).startswith(key_path + ":") or f"\n{key_path}:" in str(err.value)


def test_mqtt_url_port_defaults_to_1883():
    config = load_config({"MQTT_URL": "mqtt://127.0.0.1"})
    assert (config.mqtt.host, config.mqtt.port) == ("127.0.0.1", 1883)


@pytest.mark.parametrize(
    ("overlay", "key_path"),
    [
        ("mqtt:\n  client_id: ''\n", "mqtt.client_id"),
        ("mqtt:\n  topic_prefix: /factory\n", "mqtt.topic_prefix"),
        ("mqtt:\n  topic_prefix: factory/+\n", "mqtt.topic_prefix"),
        ("mqtt:\n  keepalive_s: 0\n", "mqtt.keepalive_s"),
        ("mqtt:\n  reconnect_min_s: 0\n", "mqtt.reconnect_min_s"),
        ("mqtt:\n  reconnect_max_s: 0\n", "mqtt.reconnect_max_s"),
        ("mqtt:\n  reconnect_min_s: 11\n  reconnect_max_s: 10\n", "mqtt.reconnect_max_s"),
        ("mqtt:\n  max_queued: -1\n", "mqtt.max_queued"),
    ],
)
def test_mqtt_constraints(tmp_path, overlay, key_path):
    path = write(tmp_path / "overlay.yaml", overlay)
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    message = str(err.value)
    assert message.startswith(key_path + ":") or f"\n{key_path}:" in message, message


@pytest.mark.parametrize(
    ("overlay", "key_path"),
    [
        ("render:\n  chip_color: blue\n", "render.chip_color"),
        ("render:\n  chip_marking: [one]\n", "render.chip_marking"),
        ("render:\n  randomization:\n    light_jitter: 1\n", "render.randomization.light_jitter"),
        ("capture:\n  jpeg_quality: 0\n", "capture.jpeg_quality"),
    ],
)
def test_render_capture_constraints(tmp_path, overlay, key_path):
    path = write(tmp_path / "overlay.yaml", overlay)
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    message = str(err.value)
    assert message.startswith(key_path + ":") or f"\n{key_path}:" in message, message


def test_missing_overlay_file_is_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load_config({"FSIM_CONFIG": str(tmp_path / "none.yaml")})


def test_relative_paths_resolve_from_repo_root(tmp_path):
    # 기본 설정 파일 폴더(config/)의 상위 폴더가 기준이다.
    root = tmp_path / "checkout"
    default = write(root / "config" / "default.yaml", DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    overlay = write(tmp_path / "elsewhere" / "overlay.yaml", "paths:\n  web_dist: ../site\n")
    config = load_config(
        {"FSIM_DEFAULT_CONFIG": str(default), "FSIM_CONFIG": str(overlay), "MODELS_DIR": "models"}
    )
    assert config.paths.image_root == root / "data"
    assert config.paths.web_dist == tmp_path / "site"
    assert config.paths.models_dir == root / "models"
    # 절대 경로는 그대로
    config = load_config({"FSIM_DEFAULT_CONFIG": str(default), "IMAGE_ROOT": "/abs/images"})
    assert config.paths.image_root == Path("/abs/images")


def test_config_sha256_is_sorted_json_of_merged_config(tmp_path):
    config = load_config({})
    expected = {
        "seed": 20260925,
        "http": {"host": "0.0.0.0", "port": 8000},
        "mqtt": {
            "url": "mqtt://localhost:1883",
            "client_id": "factory-simulator",
            "topic_prefix": "factory",
            "keepalive_s": 30,
            "reconnect_min_s": 1,
            "reconnect_max_s": 10,
            "max_queued": 1000,
        },
        "paths": {"image_root": "data", "web_dist": "web/dist", "models_dir": "blender/exports"},
        "logging": {"level": "INFO"},
        "motor": {"sensor_id": "motor01", "rpm": 1800.0},
        "bearing": {"balls": 9, "ball_diameter_mm": 7.94, "pitch_diameter_mm": 39.04, "contact_angle_deg": 0.0},
        "vibration": {
            "sample_rate_hz": 10000,
            "chunk_s": 0.1,
            "severity_exponent": 1.3,
            "harmonics_g": [0.05, 0.02, 0.01],
            "harmonic_growth": [0.0, 1.0, 2.0],
            "harmonic_phases_rad": [0.0, 0.3, 1.1],
            "unbalance_max_g": 0.4,
            "impulse_max_g": 3.0,
            "impulse_outer_weight": 1.0,
            "impulse_inner_weight": 0.5,
            "impulse_jitter": 0.01,
            "resonance_hz": 3200.0,
            "resonance_decay_s": 0.0006,
            "noise_g": 0.01,
            "axis_gain_rot": {"x": 1.0, "y": 0.8, "z": 0.3},
            "axis_gain_imp": {"x": 0.6, "y": 1.0, "z": 0.2},
            "axis_phase_rad": {"x": 0.0, "y": 1.5708, "z": 0.7854},
            "round_decimals": 4,
            "max_gap_s": 1.0,
        },
        "temperature": {"ambient_c": 25.0, "run_rise_c": 12.0, "fault_rise_c": 18.0, "tau_s": 60.0, "noise_c": 0.05},
        "line": {
            "initial_conveyor": "RUNNING",
            "initial_fault_level": 0,
            "spawn_period_s": 2.0,
            "belt_speed_mps": 0.15,
            "inflight_timeout_s": 60.0,
            "status_period_s": 1.0,
            "tick_s": 0.05,
        },
        "defects": {
            "p_min": 0.02,
            "p_max": 0.6,
            "type_weights": {"scratch": 1.0, "dent": 1.0, "contamination": 1.0},
            "margin_m": 0.004,
        },
        "chip": {"size_m": [0.11, 0.08, 0.012]},
        "render": {
            "chip_color": "#1E2124",
            "chip_marking": ["SF-D8G", "DDR4-3200"],
            "rotor_rps": 1.5,
            "shake_base_m": 0.0005,
            "shake_max_m": 0.006,
            "capture_light_intensity": 1.5,
            "randomization": {
                "enabled": False,
                "offset_along_m": 0.01,
                "offset_across_m": 0.02,
                "yaw_deg": 10,
                "light_jitter": 0.15,
            },
        },
        "capture": {"width": 640, "height": 640, "jpeg_quality": 0.92, "field_m": 0.16},
        "dataset_pdm": {
            "levels": list(range(11)),
            "seconds_per_level": 120.0,
            "start_timestamp": "2026-01-01T00:00:00.000Z",
        },
    }
    text = json.dumps(expected, sort_keys=True, separators=(",", ":"))
    assert config.config_sha256 == hashlib.sha256(text.encode()).hexdigest()
    assert config_sha256(expected) == config.config_sha256
    assert len(config.config_sha256) == 64


@pytest.mark.parametrize(
    "overlay",
    [
        "dataset_pdm:\n  levels: [0, 0]\n",
        "dataset_pdm:\n  levels: [11]\n",
        "dataset_pdm:\n  seconds_per_level: 0.15\n",
    ],
)
def test_dataset_pdm_constraints(tmp_path, overlay):
    path = write(tmp_path / "overlay.yaml", overlay)
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    expected = "dataset_pdm.seconds_per_level" if "seconds_per_level" in overlay else "dataset_pdm.levels"
    assert expected in str(err.value)


def test_config_sha256_independent_of_key_order_and_value_source(tmp_path):
    base = load_config({}).config_sha256
    # 같은 값을 다른 순서·다른 출처(overlay, 문자열 환경 변수)로 주어도 같다
    overlay = write(tmp_path / "overlay.yaml", "logging:\n  level: INFO\nhttp:\n  port: 8000\n  host: 0.0.0.0\n")
    assert load_config({"FSIM_CONFIG": str(overlay)}).config_sha256 == base
    assert load_config({"HTTP_PORT": "8000", "FSIM_SEED": "20260925"}).config_sha256 == base
    # 값이 바뀌면 달라진다
    assert load_config({"HTTP_PORT": "8001"}).config_sha256 != base
    assert load_config({"FSIM_SEED": "1"}).config_sha256 != base


def test_default_config_location_env(tmp_path):
    default = write(tmp_path / "config" / "default.yaml", DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    write(default, default.read_text(encoding="utf-8").replace("seed: 20260925", "seed: 7"))
    assert load_config({"FSIM_DEFAULT_CONFIG": str(default)}).seed == 7


def test_serve_exits_2_with_key_path_on_unknown_key(tmp_path):
    overlay = write(tmp_path / "overlay.yaml", "http:\n  bogus_key: 1\n")
    result = subprocess.run(
        [sys.executable, "-m", "factory_simulator", "serve"],
        capture_output=True,
        text=True,
        timeout=20,
        env={"FSIM_CONFIG": str(overlay), "PATH": "/usr/bin:/bin", "PYTHONPATH": str(REPO_ROOT / "server")},
    )
    assert result.returncode == 2
    assert "http.bogus_key" in result.stdout + result.stderr


def test_vibration_defaults_load():
    config = load_config({})
    assert config.motor.sensor_id == "motor01"
    assert config.motor.rpm == 1800.0
    assert (config.bearing.balls, config.bearing.ball_diameter_mm, config.bearing.pitch_diameter_mm) == (9, 7.94, 39.04)
    assert config.vibration.sample_rate_hz == 10000
    assert config.vibration.chunk_samples == 1000
    assert config.vibration.axis_gain_imp.y == 1.0
    assert config.temperature.tau_s == 60.0


@pytest.mark.parametrize(
    ("overlay", "key_path"),
    [
        # fs < 2.5·f_res (2.5 × 3200 = 8000)
        ("vibration:\n  sample_rate_hz: 7999\n  chunk_s: 1.0\n", "vibration.sample_rate_hz"),
        ("vibration:\n  resonance_hz: 4001\n", "vibration.sample_rate_hz"),
        # chunk_s × fs가 정수가 아님
        ("vibration:\n  chunk_s: 0.10005\n", "vibration.chunk_s"),
        ("vibration:\n  chunk_s: 0.00005\n", "vibration.chunk_s"),
        # d ≥ D
        ("bearing:\n  ball_diameter_mm: 39.04\n", "bearing.ball_diameter_mm"),
        ("bearing:\n  ball_diameter_mm: 40\n", "bearing.ball_diameter_mm"),
        # 필드 하나의 범위
        ("motor:\n  sensor_id: Motor-1\n", "motor.sensor_id"),
        ("vibration:\n  harmonics_g: [0.05, 0.02]\n", "vibration.harmonics_g"),
        ("vibration:\n  bogus: 1\n", "vibration.bogus"),
        ("vibration:\n  axis_gain_rot: {w: 1.0}\n", "vibration.axis_gain_rot.w"),
        ("vibration:\n  axis_gain_rot: {z: null}\n", "vibration.axis_gain_rot.z"),
        ("temperature:\n  tau_s: 0\n", "temperature.tau_s"),
    ],
)
def test_vibration_constraints(tmp_path, overlay, key_path):
    path = write(tmp_path / "overlay.yaml", overlay)
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    message = str(err.value)
    assert message.startswith(key_path + ":") or f"\n{key_path}:" in message, message


@pytest.mark.parametrize(
    "overlay",
    [
        "vibration:\n  sample_rate_hz: 8000\n",  # 경계: fs = 2.5·f_res
        "vibration:\n  chunk_s: 0.05\n",
        "vibration:\n  sample_rate_hz: 12800\n  chunk_s: 0.125\n",
        "bearing:\n  ball_diameter_mm: 39.03\n",
    ],
)
def test_vibration_constraints_accept_valid(tmp_path, overlay):
    load_config({"FSIM_CONFIG": str(write(tmp_path / "overlay.yaml", overlay))})


def test_vibration_constraint_errors_are_all_reported(tmp_path):
    path = write(tmp_path / "overlay.yaml", "vibration:\n  sample_rate_hz: 7001\nbearing:\n  ball_diameter_mm: 50\n")
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    lines = str(err.value).splitlines()
    assert [line.split(":")[0] for line in lines] == [
        "vibration.sample_rate_hz",
        "vibration.chunk_s",
        "bearing.ball_diameter_mm",
    ]


def test_line_products_defaults_load():
    config = load_config({})
    line = config.line
    assert (line.initial_conveyor, line.initial_fault_level) == ("RUNNING", 0)
    assert (line.spawn_period_s, line.belt_speed_mps, line.inflight_timeout_s) == (2.0, 0.15, 60.0)
    assert (line.status_period_s, line.tick_s) == (1.0, 0.05)
    assert (config.defects.p_min, config.defects.p_max, config.defects.margin_m) == (0.02, 0.60, 0.004)
    weights = config.defects.type_weights
    assert (weights.scratch, weights.dent, weights.contamination) == (1.0, 1.0, 1.0)
    assert config.chip.size_m == [0.11, 0.08, 0.012]


@pytest.mark.parametrize(
    ("overlay", "key_path"),
    [
        ("line:\n  initial_conveyor: PAUSED\n", "line.initial_conveyor"),
        ("line:\n  initial_fault_level: 11\n", "line.initial_fault_level"),
        ("line:\n  initial_fault_level: 2.5\n", "line.initial_fault_level"),
        ("line:\n  spawn_period_s: 0\n", "line.spawn_period_s"),
        ("line:\n  tick_s: -0.05\n", "line.tick_s"),
        ("line:\n  bogus: 1\n", "line.bogus"),
        ("defects:\n  p_max: 1.5\n", "defects.p_max"),
        ("defects:\n  p_min: 0.7\n", "defects.p_min"),
        ("defects:\n  type_weights: {scratch: 0, dent: 0, contamination: 0}\n", "defects.type_weights"),
        ("defects:\n  type_weights: {scratch: -1}\n", "defects.type_weights.scratch"),
        ("defects:\n  type_weights: {crack: 1}\n", "defects.type_weights.crack"),
        ("chip:\n  size_m: [0.11, 0.08]\n", "chip.size_m"),
        ("chip:\n  size_m: [0.11, 0.0, 0.012]\n", "chip.size_m.1"),
    ],
)
def test_line_products_constraints(tmp_path, overlay, key_path):
    path = write(tmp_path / "overlay.yaml", overlay)
    with pytest.raises(ConfigError) as err:
        load_config({"FSIM_CONFIG": str(path)})
    message = str(err.value)
    assert message.startswith(key_path + ":") or f"\n{key_path}:" in message, message
