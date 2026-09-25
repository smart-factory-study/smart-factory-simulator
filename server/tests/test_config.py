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
        "mqtt": {"url": "mqtt://localhost:1883"},
        "paths": {"image_root": "data", "web_dist": "web/dist", "models_dir": "blender/exports"},
        "logging": {"level": "INFO"},
    }
    text = json.dumps(expected, sort_keys=True, separators=(",", ":"))
    assert config.config_sha256 == hashlib.sha256(text.encode()).hexdigest()
    assert config_sha256(expected) == config.config_sha256
    assert len(config.config_sha256) == 64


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
