"""설정 모델과 로딩 (docs/spec/02-server-core.md 8절, 09-runtime.md 1~3절).

순서: 기본 YAML → `FSIM_CONFIG` overlay 깊은 병합 → 환경 변수 → pydantic 검증.
모든 모델은 `extra="forbid"`이고, 오류는 키 경로와 함께 `ConfigError`로 올린다.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator

# server/factory_simulator/config.py 에서 두 단계 위가 저장소 루트다.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "default.yaml"

# 09-runtime.md 2절: 환경 변수 → 설정 키 경로
ENV_OVERRIDES: dict[str, tuple[str, ...]] = {
    "HTTP_HOST": ("http", "host"),
    "HTTP_PORT": ("http", "port"),
    "MQTT_URL": ("mqtt", "url"),
    "IMAGE_ROOT": ("paths", "image_root"),
    "WEB_DIST": ("paths", "web_dist"),
    "MODELS_DIR": ("paths", "models_dir"),
    "LOG_LEVEL": ("logging", "level"),
    "FSIM_SEED": ("seed",),
}


class ConfigError(Exception):
    """설정을 읽거나 검증하지 못했다. 메시지 줄마다 키 경로가 앞에 온다."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HttpConfig(_Model):
    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)


class MqttConfig(_Model):
    url: str

    @field_validator("url")
    @classmethod
    def _mqtt_url(cls, value: str) -> str:
        # 05-mqtt.md 1절: mqtt://host:port 만 받는다(포트 생략 시 1883).
        parts = urlsplit(value)
        if parts.scheme != "mqtt" or not parts.hostname or parts.path not in ("", "/") or parts.query:
            raise ValueError("mqtt://host:port 형식이어야 한다")
        try:
            parts.port
        except ValueError as exc:
            raise ValueError(f"포트가 잘못되었다: {exc}") from None
        return value

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @property
    def port(self) -> int:
        return urlsplit(self.url).port or 1883


class PathsConfig(_Model):
    image_root: Path
    web_dist: Path
    models_dir: Path


class LoggingConfig(_Model):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Config(_Model):
    seed: int = Field(ge=0, le=2**64 - 1)
    http: HttpConfig
    mqtt: MqttConfig
    paths: PathsConfig
    logging: LoggingConfig

    _sha256: str = PrivateAttr(default="")

    @property
    def config_sha256(self) -> str:
        """병합·검증된 설정(상대 경로 해석 전)의 키 정렬 JSON sha256."""
        return self._sha256


def deep_merge(base: Mapping[str, Any], overlay: Mapping[str, Any]) -> dict[str, Any]:
    """딕셔너리는 재귀 병합하고, 리스트와 값은 overlay 쪽으로 교체한다. 입력은 바꾸지 않는다."""
    merged: dict[str, Any] = dict(base)
    for key, value in overlay.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def config_sha256(data: Mapping[str, Any]) -> str:
    """키 정렬, 공백 없는 JSON의 sha256 16진 문자열."""
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_yaml(path: Path, what: str) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError as exc:
        raise ConfigError(f"{what} {path}: 읽을 수 없다: {exc.strerror or exc}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{what} {path}: YAML 오류: {exc}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{what} {path}: 최상위가 매핑이 아니다")
    return data


def _format_errors(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors():
        path = ".".join(str(p) for p in err["loc"]) or "<root>"
        lines.append(f"{path}: {err['msg']}")
    return "\n".join(lines)


def load_config(environ: Mapping[str, str] | None = None) -> Config:
    """설정을 읽어 검증한다. `environ`을 주지 않으면 `os.environ`을 쓴다."""
    env = os.environ if environ is None else environ

    default_path = Path(env["FSIM_DEFAULT_CONFIG"]) if env.get("FSIM_DEFAULT_CONFIG") else DEFAULT_CONFIG_PATH
    data = _read_yaml(default_path, "기본 설정")
    if env.get("FSIM_CONFIG"):
        data = deep_merge(data, _read_yaml(Path(env["FSIM_CONFIG"]), "overlay 설정(FSIM_CONFIG)"))

    for var, key_path in ENV_OVERRIDES.items():
        if var in env:
            node = data
            for key in key_path[:-1]:
                child = node.get(key)
                if not isinstance(child, dict):
                    child = {}
                    node[key] = child
                node = child
            node[key_path[-1]] = env[var]

    try:
        config = Config.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_errors(exc)) from None

    sha = config_sha256(config.model_dump(mode="json"))

    # 상대 경로는 기본 설정 파일 폴더(config/)의 상위 폴더 기준이다(09-runtime.md 2절).
    base_dir = default_path.absolute().parent.parent
    resolved = {
        name: value if value.is_absolute() else Path(os.path.normpath(base_dir / value))
        for name, value in config.paths.model_dump().items()
    }
    config = config.model_copy(update={"paths": PathsConfig(**resolved)})
    config._sha256 = sha
    return config
