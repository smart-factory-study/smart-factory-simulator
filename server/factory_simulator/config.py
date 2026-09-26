"""설정 모델과 로딩 (docs/spec/02-server-core.md 8절, 09-runtime.md 1~3절).

순서: 기본 YAML → `FSIM_CONFIG` overlay 깊은 병합 → 환경 변수 → pydantic 검증.
모든 모델은 `extra="forbid"`이고, 오류는 키 경로와 함께 `ConfigError`로 올린다.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator, model_validator

from factory_simulator.products.draw import MAX_HALF_EXTENT_M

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
    client_id: str = Field(min_length=1)
    topic_prefix: str = Field(min_length=1)
    keepalive_s: int = Field(gt=0)
    reconnect_min_s: int = Field(gt=0)
    reconnect_max_s: int = Field(gt=0)
    max_queued: int = Field(gt=0)

    @field_validator("client_id", "topic_prefix")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("비어 있을 수 없다")
        return value

    @field_validator("topic_prefix")
    @classmethod
    def _topic_prefix(cls, value: str) -> str:
        if "#" in value or "+" in value or value.startswith("/") or value.endswith("/"):
            raise ValueError("와일드카드나 앞뒤 '/'를 포함할 수 없다")
        return value

    @field_validator("reconnect_max_s")
    @classmethod
    def _reconnect_range(cls, value: int, info: Any) -> int:
        minimum = info.data.get("reconnect_min_s")
        if minimum is not None and value < minimum:
            raise ValueError("reconnect_min_s 이상이어야 한다")
        return value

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


# 03-vibration.md 3·4절
NonNegative = Annotated[float, Field(ge=0)]
Triple = Annotated[list[float], Field(min_length=3, max_length=3)]


class MotorConfig(_Model):
    sensor_id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")  # AGREEMENTS A-10
    rpm: float = Field(gt=0)


class BearingConfig(_Model):
    balls: int = Field(ge=1)
    ball_diameter_mm: float = Field(gt=0)
    pitch_diameter_mm: float = Field(gt=0)
    contact_angle_deg: float = Field(ge=0, lt=90)


class AxisValues(_Model):
    x: float
    y: float
    z: float


class VibrationConfig(_Model):
    sample_rate_hz: int = Field(gt=0)
    chunk_s: float = Field(gt=0)
    severity_exponent: float = Field(gt=0)
    harmonics_g: Annotated[list[NonNegative], Field(min_length=3, max_length=3)]
    harmonic_growth: Annotated[list[NonNegative], Field(min_length=3, max_length=3)]
    harmonic_phases_rad: Triple
    unbalance_max_g: NonNegative
    impulse_max_g: NonNegative
    impulse_outer_weight: NonNegative
    impulse_inner_weight: NonNegative
    impulse_jitter: float = Field(ge=0, lt=0.5)  # 통과 주기 대비. 0.5 미만이라 임펄스 순서가 바뀌지 않는다
    resonance_hz: float = Field(gt=0)
    resonance_decay_s: float = Field(gt=0)
    noise_g: NonNegative
    axis_gain_rot: AxisValues
    axis_gain_imp: AxisValues
    axis_phase_rad: AxisValues
    round_decimals: int = Field(ge=0, le=10)
    max_gap_s: float = Field(gt=0)

    @property
    def chunk_samples(self) -> int:
        """chunk 하나의 샘플 수 `N = fs × chunk_s`(설정 검증이 정수임을 보장한다)."""
        return round(self.sample_rate_hz * self.chunk_s)


class TemperatureConfig(_Model):
    ambient_c: float
    run_rise_c: NonNegative
    fault_rise_c: NonNegative
    tau_s: float = Field(gt=0)
    noise_c: NonNegative


# 02-server-core.md 5절
class LineConfig(_Model):
    initial_conveyor: Literal["RUNNING", "STOPPED"]
    initial_fault_level: int = Field(ge=0, le=10)
    spawn_period_s: float = Field(gt=0)
    belt_speed_mps: float = Field(gt=0)
    inflight_timeout_s: float = Field(gt=0)
    status_period_s: float = Field(gt=0)
    tick_s: float = Field(gt=0)


# 04-products.md 3절
class DefectTypeWeights(_Model):
    """유형 순서(scratch, dent, contamination)가 추첨 순서다."""

    scratch: NonNegative
    dent: NonNegative
    contamination: NonNegative


class DefectsConfig(_Model):
    p_min: float = Field(ge=0, le=1)
    p_max: float = Field(ge=0, le=1)
    type_weights: DefectTypeWeights
    margin_m: NonNegative


# 04-products.md 4절
class ChipConfig(_Model):
    size_m: Annotated[list[Annotated[float, Field(gt=0)]], Field(min_length=3, max_length=3)]


# 07-web.md 10절
class RenderRandomizationConfig(_Model):
    enabled: bool
    offset_along_m: NonNegative
    offset_across_m: NonNegative
    yaw_deg: int | NonNegative = Field(ge=0)
    light_jitter: float = Field(ge=0, lt=1)


class RenderConfig(_Model):
    chip_color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    chip_marking: Annotated[list[str], Field(min_length=2, max_length=2)]
    rotor_rps: NonNegative
    shake_base_m: NonNegative
    shake_max_m: NonNegative
    capture_light_intensity: NonNegative
    randomization: RenderRandomizationConfig


class CaptureConfig(_Model):
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    jpeg_quality: float = Field(gt=0, le=1)
    field_m: float = Field(gt=0)


class DatasetPdmConfig(_Model):
    """PdM 학습 데이터 설정(08-dataset-pdm.md 1절, AGREEMENTS A-02)."""

    levels: Annotated[list[Annotated[int, Field(ge=0, le=10)]], Field(min_length=1)]
    seconds_per_level: float = Field(gt=0)
    start_timestamp: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

    @field_validator("levels")
    @classmethod
    def _unique_levels(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError("중복된 수준을 포함할 수 없다")
        return value

    @field_validator("seconds_per_level")
    @classmethod
    def _finite_seconds(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("유한한 값이어야 한다")
        return value


class Config(_Model):
    seed: int = Field(ge=0, le=2**64 - 1)
    http: HttpConfig
    mqtt: MqttConfig
    paths: PathsConfig
    logging: LoggingConfig
    motor: MotorConfig
    bearing: BearingConfig
    vibration: VibrationConfig
    temperature: TemperatureConfig
    line: LineConfig
    defects: DefectsConfig
    chip: ChipConfig
    render: RenderConfig
    capture: CaptureConfig
    dataset_pdm: DatasetPdmConfig

    _sha256: str = PrivateAttr(default="")

    @property
    def config_sha256(self) -> str:
        """병합·검증된 설정(상대 경로 해석 전)의 키 정렬 JSON sha256."""
        return self._sha256

    @model_validator(mode="after")
    def _cross_check(self) -> Config:
        # 03-vibration.md 3절 끝: 여러 키에 걸친 검증. 필드 검증과 같은 "키 경로: 메시지" 줄로 낸다.
        # ValueError가 아니라 ConfigError라서 pydantic이 감싸지 않고 그대로 올라간다.
        errors = cross_check_errors(self)
        if errors:
            raise ConfigError("\n".join(errors))
        return self


def cross_check_errors(config: Config) -> list[str]:
    """필드 하나로는 검사할 수 없는 제약. 위반마다 `키 경로: 메시지` 한 줄."""
    errors: list[str] = []
    vib, bearing = config.vibration, config.bearing
    if vib.sample_rate_hz < 2.5 * vib.resonance_hz:
        errors.append(
            f"vibration.sample_rate_hz: {vib.sample_rate_hz}는 2.5 × vibration.resonance_hz"
            f"({vib.resonance_hz}) = {2.5 * vib.resonance_hz} 이상이어야 한다"
        )
    samples = vib.sample_rate_hz * vib.chunk_s
    if abs(samples - round(samples)) > 1e-9 or round(samples) < 1:
        errors.append(
            f"vibration.chunk_s: {vib.chunk_s} × vibration.sample_rate_hz({vib.sample_rate_hz}) = {samples}가"
            " 1 이상의 정수가 아니다"
        )
    if abs(samples - round(samples)) <= 1e-9 and round(samples) >= 1:
        dataset_chunks = config.dataset_pdm.seconds_per_level * vib.sample_rate_hz / round(samples)
        if round(dataset_chunks) < 1 or abs(dataset_chunks - round(dataset_chunks)) > 1e-9:
            errors.append("dataset_pdm.seconds_per_level: vibration.chunk_s의 양의 정수배여야 한다")
    if bearing.ball_diameter_mm >= bearing.pitch_diameter_mm:
        errors.append(
            f"bearing.ball_diameter_mm: {bearing.ball_diameter_mm}는 bearing.pitch_diameter_mm"
            f"({bearing.pitch_diameter_mm})보다 작아야 한다"
        )
    defects = config.defects
    if defects.p_min > defects.p_max:
        errors.append(f"defects.p_min: {defects.p_min}는 defects.p_max({defects.p_max}) 이하여야 한다")
    weights = defects.type_weights
    if weights.scratch + weights.dent + weights.contamination <= 0:
        errors.append("defects.type_weights: 합이 0보다 커야 한다")
    # 04-products.md 4절: 가장 큰 결함도 margin 안쪽 윗면에 들어가야 중심을 뽑을 수 있다.
    length, width = config.chip.size_m[0], config.chip.size_m[1]
    for axis, size, extent in (("길이", length, MAX_HALF_EXTENT_M[0]), ("폭", width, MAX_HALF_EXTENT_M[1])):
        if size / 2 - defects.margin_m - extent < 0:
            errors.append(
                f"chip.size_m: {axis} {size}가 가장 큰 결함(반폭 {extent})과 defects.margin_m({defects.margin_m})을"
                " 담기에 작다"
            )
    return errors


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
