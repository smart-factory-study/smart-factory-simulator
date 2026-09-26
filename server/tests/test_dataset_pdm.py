"""dataset-pdm 검증(docs/spec/10-verification.md 3.7절, AGREEMENTS A-13)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

from factory_simulator.__main__ import main
from factory_simulator.config import load_config
from factory_simulator.datasets import pdm
from factory_simulator.seeds import splitmix64
from factory_simulator.vibration.model import ModelParams, VibrationModel


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """외부 설정과 seed가 CLI 테스트에 섞이지 않게 한다."""
    for key in ("FSIM_CONFIG", "FSIM_DEFAULT_CONFIG", "FSIM_SEED"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_COMMIT", "a" * 40)


def build(out: Path, levels: str = "0,10", seconds: str = "2") -> int:
    return main(["dataset-pdm", "--out", str(out), "--levels", levels, "--seconds-per-level", seconds])


def test_same_seed_identical_bytes(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    assert build(first) == build(second) == 0
    first_files = {path.relative_to(first): path.read_bytes() for path in first.rglob("*") if path.is_file()}
    second_files = {path.relative_to(second): path.read_bytes() for path in second.rglob("*") if path.is_file()}
    assert first_files == second_files
    assert "manifest.json" in {str(path) for path in first_files}
    assert len(first_files) == 5


def test_matches_runtime_model(tmp_path):
    out = tmp_path / "dataset"
    assert build(out) == 0
    cfg = load_config({})
    expected = np.round(
        VibrationModel(ModelParams.from_config(cfg), splitmix64(cfg.seed ^ 1010)).generate(0, 1000, 1800.0, 1.0),
        4,
    ).astype(np.float32)
    actual = np.load(out / "segments" / "L10.vib.npy", allow_pickle=False)
    assert np.array_equal(actual[:1000], expected)


def test_nonempty_out_exit_2(tmp_path):
    out = tmp_path / "existing"
    out.mkdir()
    existing = out / "keep.txt"
    existing.write_bytes(b"untouched")
    assert build(out) == 2
    assert existing.read_bytes() == b"untouched"
    assert sorted(path.name for path in out.iterdir()) == ["keep.txt"]


def test_file_out_exit_2(tmp_path):
    out = tmp_path / "existing-file"
    out.write_bytes(b"untouched")
    assert build(out) == 2
    assert out.read_bytes() == b"untouched"


def test_manifest_layout_hashes_and_arrays(tmp_path):
    out = tmp_path / "dataset"
    assert build(out) == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert list(manifest) == [
        "schema_version", "kind", "generator", "seed", "sensor_id", "sample_rate_hz",
        "chunk_samples", "units", "start_timestamp", "segments",
    ]
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "factory-simulator/pdm-dataset"
    assert list(manifest["generator"]) == ["component", "commit", "config_sha256"]
    assert manifest["generator"]["component"] == "factory-simulator"
    assert re.fullmatch(r"[0-9a-fA-F]{40}|unknown", manifest["generator"]["commit"])
    assert manifest["generator"]["config_sha256"] == load_config({}).config_sha256
    assert manifest["seed"] == load_config({}).seed
    assert manifest["sensor_id"] == "motor01"
    assert (manifest["sample_rate_hz"], manifest["chunk_samples"]) == (10000, 1000)
    assert list(manifest["units"]) == ["vibration", "temperature", "rpm"]
    assert manifest["units"] == {"vibration": "g", "temperature": "degC", "rpm": "rev/min"}
    assert manifest["start_timestamp"] == "2026-01-01T00:00:00.000Z"
    assert [entry["name"] for entry in manifest["segments"]] == ["L00", "L10"]
    for entry in manifest["segments"]:
        assert list(entry) == [
            "name", "fault_level", "severity", "rpm", "n_samples",
            "vibration_file", "temperature_file", "sha256",
        ]
        assert list(entry["sha256"]) == ["vibration", "temperature"]
        assert entry["n_samples"] == 20000
        assert entry["rpm"] == 1800.0
        assert entry["severity"] == float(entry["fault_level"] / 10)
        vib_path = out / entry["vibration_file"]
        temp_path = out / entry["temperature_file"]
        assert entry["sha256"]["vibration"] == hashlib.sha256(vib_path.read_bytes()).hexdigest()
        assert entry["sha256"]["temperature"] == hashlib.sha256(temp_path.read_bytes()).hexdigest()
        vib = np.load(vib_path, allow_pickle=False)
        temp = np.load(temp_path, allow_pickle=False)
        assert vib.shape == (20000, 3) and vib.dtype == np.float32
        assert temp.shape == (20,) and temp.dtype == np.float32
        assert np.array_equal(vib, np.round(vib.astype(np.float64), 4).astype(np.float32))


@pytest.mark.parametrize(
    "arguments",
    [
        ["--levels", "0,0"],
        ["--levels", "11"],
        ["--levels", "a"],
        ["--levels", ""],
        ["--seconds-per-level", "0.15"],
        ["--seed", "-1"],
    ],
)
def test_invalid_args_leave_no_output(tmp_path, arguments):
    out = tmp_path / "invalid"
    assert main(["dataset-pdm", "--out", str(out), *arguments]) == 2
    assert not out.exists()


def test_generation_failure_has_no_manifest(tmp_path, monkeypatch):
    out = tmp_path / "partial"
    original = pdm.segment_arrays

    def fail_second(config, seed, fault_level, seconds_per_level):
        if fault_level == 10:
            raise RuntimeError("의도한 생성 실패")
        return original(config, seed, fault_level, seconds_per_level)

    monkeypatch.setattr(pdm, "segment_arrays", fail_second)
    assert build(out) == 1
    assert (out / "segments" / "L00.vib.npy").exists()
    assert not (out / "manifest.json").exists()


def test_generator_commit_uses_environment(monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "b" * 40)
    assert pdm.generator_commit() == "b" * 40


def test_segment_bytes_independent_of_levels(tmp_path):
    only, both = tmp_path / "only", tmp_path / "both"
    assert build(only, "10") == build(both, "0,10") == 0
    for suffix in ("vib", "temp"):
        assert (only / "segments" / f"L10.{suffix}.npy").read_bytes() == (
            both / "segments" / f"L10.{suffix}.npy"
        ).read_bytes()
