"""dataset-pdm (docs/spec/08-dataset-pdm.md, AGREEMENTS A-13)."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from factory_simulator.config import REPO_ROOT, Config
from factory_simulator.seeds import splitmix64
from factory_simulator.vibration.model import ModelParams, ThermalModel, VibrationModel, severity

logger = logging.getLogger(__name__)


def generator_commit() -> str:
    """환경 변수 또는 저장소 HEAD에서 생성기 commit을 읽는다."""
    commit = os.environ.get("GIT_COMMIT", "").strip()
    if commit:
        return commit if re.fullmatch(r"[0-9a-fA-F]{40}", commit) else "unknown"
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=5, check=True
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return "unknown"
    commit = result.stdout.strip()
    return commit if re.fullmatch(r"[0-9a-fA-F]{40}", commit) else "unknown"


def segment_arrays(config: Config, seed: int, fault_level: int, seconds_per_level: float) -> tuple[np.ndarray, np.ndarray]:
    """독립 구간을 runtime과 같은 chunk 경계로 생성한다(08-dataset-pdm.md 2절)."""
    vib_config = config.vibration
    n_chunk = vib_config.chunk_samples
    chunks = round(seconds_per_level * vib_config.sample_rate_hz) // n_chunk
    model_seed = splitmix64(seed ^ (1000 + fault_level))
    s = severity(fault_level, vib_config.severity_exponent)
    rpm = float(config.motor.rpm)
    params = ModelParams.from_config(config)
    vibration = VibrationModel(params, model_seed)
    thermal = ThermalModel(params, model_seed, rpm, s)
    vib = np.empty((chunks * n_chunk, 3), dtype=np.float32)
    temp = np.empty(chunks, dtype=np.float32)
    for k in range(chunks):
        xyz = vibration.generate(k * n_chunk, n_chunk, rpm, s)
        vib[k * n_chunk : (k + 1) * n_chunk] = np.round(
            np.asarray(xyz, dtype=np.float64), vib_config.round_decimals
        ).astype(np.float32)
        temp[k] = thermal.step(rpm, s)
    return vib, temp


def _file_sha256(path: Path) -> str:
    """저장된 파일 바이트의 sha256을 계산한다."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_dataset(
    config: Config,
    out_dir: Path,
    levels: list[int],
    seconds_per_level: float,
    seed: int,
    *,
    commit: str | None = None,
) -> dict:
    """구간 파일과 해시를 모두 쓴 후 manifest를 원자적으로 공개한다."""
    segments_dir = out_dir / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    files: list[tuple[Path, Path]] = []
    for fault_level in levels:
        name = f"L{fault_level:02d}"
        vibration_file = segments_dir / f"{name}.vib.npy"
        temperature_file = segments_dir / f"{name}.temp.npy"
        vib, temp = segment_arrays(config, seed, fault_level, seconds_per_level)
        np.save(vibration_file, vib, allow_pickle=False)
        np.save(temperature_file, temp, allow_pickle=False)
        entries.append({
            "name": name,
            "fault_level": fault_level,
            "severity": float(severity(fault_level, config.vibration.severity_exponent)),
            "rpm": float(config.motor.rpm),
            "n_samples": int(vib.shape[0]),
            "vibration_file": f"segments/{name}.vib.npy",
            "temperature_file": f"segments/{name}.temp.npy",
        })
        files.append((vibration_file, temperature_file))
        logger.info("구간 %s 생성 완료: %d samples", name, vib.shape[0])

    for entry, (vibration_file, temperature_file) in zip(entries, files, strict=True):
        entry["sha256"] = {
            "vibration": _file_sha256(vibration_file),
            "temperature": _file_sha256(temperature_file),
        }

    manifest = {
        "schema_version": 1,
        "kind": "factory-simulator/pdm-dataset",
        "generator": {
            "component": "factory-simulator",
            "commit": generator_commit() if commit is None else commit,
            "config_sha256": config.config_sha256,
        },
        "seed": seed,
        "sensor_id": config.motor.sensor_id,
        "sample_rate_hz": config.vibration.sample_rate_hz,
        "chunk_samples": config.vibration.chunk_samples,
        "units": {"vibration": "g", "temperature": "degC", "rpm": "rev/min"},
        "start_timestamp": config.dataset_pdm.start_timestamp,
        "segments": entries,
    }
    manifest_path = out_dir / "manifest.json"
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=out_dir, prefix=".manifest-", delete=False) as stream:
            temp_path = Path(stream.name)
            stream.write(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        os.replace(temp_path, manifest_path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    total_bytes = manifest_path.stat().st_size + sum(path.stat().st_size for pair in files for path in pair)
    logger.info("출력 완료: %s (%d bytes, %.2f MB)", out_dir, total_bytes, total_bytes / 1_000_000)
    return manifest
