"""이미지 저장과 Ground Truth 계약 검사 (04 7·8절, AGREEMENTS A-06~A-08)."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.clock import iso_ms
from factory_simulator.mqtt import payloads
from factory_simulator.products.ground_truth import (
    GroundTruthError,
    GroundTruthWriter,
    ground_truth_record,
    repair_tail,
)
from factory_simulator.products.storage import ImageStore, StorageError
from factory_simulator.state import InFlight


def test_image_store_save_and_remove(tmp_path: Path) -> None:
    products = tmp_path / "products"
    products.mkdir()
    store = ImageStore(products)
    product_id = "P-00000001"
    assert not store.exists(product_id)
    assert store.image_path(product_id) == "products/P-00000001.jpg"
    assert store.save(product_id, b"\xff\xd8\xffbytes\xff\xd9") == products / "P-00000001.jpg"
    assert store.exists(product_id)
    assert store.final_path(product_id).read_bytes() == b"\xff\xd8\xffbytes\xff\xd9"
    assert list(products.glob(".P-*.jpg.tmp")) == []
    store.remove(product_id)
    store.remove(product_id)
    assert not store.exists(product_id)


def test_image_store_rename_failure_cleans_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = ImageStore(tmp_path)

    def fail_rename(source: Path, target: Path) -> None:
        raise OSError("rename failed")

    monkeypatch.setattr(os, "rename", fail_rename)
    with pytest.raises(StorageError) as error:
        store.save("P-00000002", b"image")
    assert isinstance(error.value.__cause__, OSError)
    assert not store.temp_path("P-00000002").exists()
    assert not store.final_path("P-00000002").exists()


def test_repair_tail_cases(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "products.jsonl"
    assert repair_tail(path) is False
    path.write_bytes(b"")
    assert repair_tail(path) is False
    good = b'{"one":1}\n{"two":2}\n'
    path.write_bytes(good)
    assert repair_tail(path) is False
    with caplog.at_level(logging.WARNING):
        path.write_bytes(good + b'{"third":')
        assert repair_tail(path) is True
    assert path.read_bytes() == good
    assert str(path) in caplog.text
    assert "9" in caplog.text
    path.write_bytes(b'{"only":')
    assert repair_tail(path) is True
    assert path.read_bytes() == b""


def test_ground_truth_writer_repair_and_append(tmp_path: Path) -> None:
    path = tmp_path / "products.jsonl"
    path.write_bytes(b'{"first":1}\n{"partial":')
    writer = GroundTruthWriter(path)
    writer.open()
    try:
        assert writer.size() == len(b'{"first":1}\n')
        writer.append({"product_id": "P-00000001", "name": "검사"})
        writer.append({"product_id": "P-00000002"})
        data = path.read_bytes()
        assert data.endswith(b"\n")
        assert b'"name":"\xea\xb2\x80\xec\x82\xac"' in data
        assert b"\\u" not in data
        assert [json.loads(line) for line in data.splitlines()] == [
            {"first": 1},
            {"product_id": "P-00000001", "name": "검사"},
            {"product_id": "P-00000002"},
        ]
    finally:
        writer.close()
        writer.close()


def test_ground_truth_writer_rolls_back_partial_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "products.jsonl"
    writer = GroundTruthWriter(path)
    writer.open()
    try:
        writer.append({"first": 1})
        before = path.read_bytes()
        size = writer.size()

        def partial_then_fail(data: bytes) -> None:
            assert writer._file is not None
            writer._file.write(data[:5])
            raise OSError("disk failed")

        monkeypatch.setattr(writer, "_write", partial_then_fail)
        with pytest.raises(GroundTruthError) as error:
            writer.append({"second": 2})
        assert isinstance(error.value.__cause__, OSError)
        assert writer.size() == size
        assert path.read_bytes() == before
    finally:
        writer.close()


_GROUND_TRUTH_KEYS = (
    "schema_version", "product_id", "timestamp", "image_path", "image_size", "spawned_at",
    "fault_level", "severity", "defect_probability", "defect", "defect_type", "bbox",
    "defect_params", "render_seed",
)


@pytest.mark.parametrize("defect,bbox", [
    ({"type": "scratch", "center_m": [0.012, -0.008], "length_m": 0.04}, [1, 2, 30, 40]),
    (None, None),
])
def test_ground_truth_record(defect: dict | None, bbox: list[int] | None) -> None:
    item = InFlight(
        product_id="P-00000003", spawn_line_time=0.0, spawned_at="2026-09-25T00:00:00.000Z",
        fault_level=8, severity=0.748234, defect_probability=0.344678,
        defect=defect, render_seed=123,
    )
    record = ground_truth_record(
        item, timestamp="2026-09-25T00:00:13.300Z", image_path="products/P-00000003.jpg",
        image_size=(640, 640), bbox=bbox,
    )
    assert tuple(record) == _GROUND_TRUTH_KEYS
    assert set(record) == set(_GROUND_TRUTH_KEYS)
    assert record["image_size"] == [640, 640]
    assert record["severity"] == 0.7482
    assert record["defect_probability"] == 0.3447
    assert record["defect"] is (defect is not None)
    assert record["defect_type"] == (defect["type"] if defect else None)
    assert record["bbox"] == bbox
    assert record["defect_params"] == defect
    assert record["render_seed"] == 123


def test_product_payload_contract() -> None:
    product_id = "P-00000042"
    timestamp = iso_ms(1_790_294_400_123_456_789)
    payload = payloads.product(product_id, timestamp, "products/P-00000042.jpg")
    assert payload == {
        "schema_version": 1, "product_id": product_id, "timestamp": timestamp,
        "image_path": "products/P-00000042.jpg",
    }
    assert re.fullmatch(r"^P-[0-9]{8}$", payload["product_id"])
    assert re.fullmatch(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$", payload["timestamp"])


def test_lifespan_repairs_ground_truth(tmp_image_root: Path, app_config, fake_publisher, fake_clock) -> None:
    ground_truth_dir = tmp_image_root / "ground_truth"
    ground_truth_dir.mkdir(parents=True)
    path = ground_truth_dir / "products.jsonl"
    path.write_bytes(b'{"first":1}\n{"partial":')
    app = create_app(app_config, fake_publisher, fake_clock, periodic=False)
    with TestClient(app):
        assert isinstance(app.state.image_store, ImageStore)
        assert isinstance(app.state.ground_truth, GroundTruthWriter)
        assert app.state.ground_truth.size() == len(b'{"first":1}\n')
        data = path.read_bytes()
        assert data.endswith(b"\n")
        assert [json.loads(line) for line in data.splitlines()] == [{"first": 1}]
