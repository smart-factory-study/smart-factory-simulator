"""제품 업로드 수락 검사 (docs/spec/10-verification.md 3.3절)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from factory_simulator.app import create_app
from factory_simulator.clock import iso_ms
from factory_simulator.state import InFlight

JPEG = b"\xff\xd8\xff" + b"\x00" * 64 + b"\xff\xd9"
DEFECT = {"type": "scratch", "center_m": [0.012, -0.008], "length_m": 0.04, "angle_deg": 35.0, "width_m": 0.0009}


def _add(client: TestClient, product_id: str, *, defective: bool = False) -> InFlight:
    item = InFlight(product_id, 1.25, "2026-09-25T00:00:00.100Z", 8, 0.7482, 0.3447, DEFECT if defective else None, 123456789)

    def insert() -> None:
        state = client.app.state.line_state
        with state.transaction():
            state.in_flight[product_id] = item

    client.portal.call(insert)
    return item


def _post(client: TestClient, product_id: str, *, body: bytes = JPEG, content_type: str | None = "image/jpeg", bbox: str | None = None):
    headers = {"content-type": content_type} if content_type is not None else {}
    path = f"/api/products/{product_id}/image"
    if bbox is not None:
        path += f"?bbox={bbox}"
    return client.post(path, content=body, headers=headers)


def _error(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def _lines(root: Path) -> list[dict]:
    return [json.loads(line) for line in (root / "ground_truth" / "products.jsonl").read_text().splitlines()]


def test_publish_after_file_and_ground_truth(app_config, tmp_image_root, fake_publisher, fake_clock):
    checks = []

    def inspect(payload):
        product_id = payload["product_id"]
        checks.append((
            (tmp_image_root / payload["image_path"]).is_file(),
            _lines(tmp_image_root)[-1]["product_id"] == product_id,
            list((tmp_image_root / "products").glob(".P-*.jpg.tmp")) == [],
        ))
        fake_publisher.calls.append(("product", payload))

    fake_publisher.publish_product = inspect
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        _add(client, "P-00000001")
        assert _post(client, "P-00000001").status_code == 201
    assert checks == [(True, True, True)]


_OVERSIZE = b"x" * (2 * 1024 * 1024 + 1)

# (본문, Content-Type, bbox, 불량 여부, 상태, 코드). 마지막 줄은 두 오류가 겹칠 때 검사 순서(Content-Type → 크기)다.
_INPUT_ERRORS = [
    (JPEG, "text/plain", None, False, 415, "unsupported_media_type"),
    (JPEG, None, None, False, 415, "unsupported_media_type"),
    (_OVERSIZE, "image/jpeg", None, False, 413, "too_large"),
    (b"", "image/jpeg", None, False, 422, "invalid_jpeg"),
    (b"bad" + JPEG[3:], "image/jpeg", None, False, 422, "invalid_jpeg"),
    (JPEG[:-2] + b"xx", "image/jpeg", None, False, 422, "invalid_jpeg"),
    (JPEG, "image/jpeg", None, True, 400, "bbox_required"),
    (JPEG, "image/jpeg", "1,2,3,4", False, 400, "bbox_unexpected"),
    (JPEG, "image/jpeg", "a,2,3,4", True, 400, "invalid_bbox"),
    (JPEG, "image/jpeg", "1,2,3", True, 400, "invalid_bbox"),
    (JPEG, "image/jpeg", "1,2,641,4", True, 400, "invalid_bbox"),
    (JPEG, "image/jpeg", "3,2,3,4", True, 400, "invalid_bbox"),
    (_OVERSIZE, "text/plain", None, False, 415, "unsupported_media_type"),
]


def test_error_codes(app_config, tmp_image_root, fake_publisher, fake_clock, monkeypatch):
    """06 3절 업로드 표의 각 코드. storage_error 말고는 실패 뒤 in_flight가 남는다(04 7절 2·3번)."""
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        in_flight = client.app.state.line_state.in_flight
        good, defective = "P-00000001", "P-00000002"
        _add(client, good)
        _add(client, defective, defective=True)

        for body, content_type, bbox, is_defective, status, code in _INPUT_ERRORS:
            product_id = defective if is_defective else good
            _error(_post(client, product_id, body=body, content_type=content_type, bbox=bbox), status, code)
            assert product_id in in_flight, code

        _error(_post(client, "P-1"), 400, "invalid_product_id")
        _error(_post(client, "P-00000009"), 409, "not_in_flight")
        # 두 오류가 겹치면 in_flight 검사가 Content-Type보다 먼저다.
        _error(_post(client, "P-00000009", content_type="text/plain"), 409, "not_in_flight")

        existing = tmp_image_root / "products" / f"{good}.jpg"
        existing.write_bytes(b"existing")
        _error(_post(client, good), 409, "already_exists")
        assert existing.read_bytes() == b"existing"
        assert good in in_flight
        existing.unlink()

        assert fake_publisher.of("product") == []
        assert {good, defective} <= set(in_flight)

        def fail_rename(source, target):
            raise OSError("test rename failure")

        monkeypatch.setattr(os, "rename", fail_rename)
        _error(_post(client, good), 500, "storage_error")
        assert good not in in_flight
        assert defective in in_flight
        assert not existing.exists()
        assert list((tmp_image_root / "products").glob(".P-*.jpg.tmp")) == []
        assert fake_publisher.of("product") == []
        assert _lines(tmp_image_root) == []


def test_already_exists_not_overwritten(app_config, tmp_image_root, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        product_id = "P-00000001"
        _add(client, product_id)
        path = tmp_image_root / "products" / f"{product_id}.jpg"
        path.write_bytes(b"existing")
        _error(_post(client, product_id), 409, "already_exists")
        assert path.read_bytes() == b"existing"
        assert product_id in client.app.state.line_state.in_flight
        assert fake_publisher.of("product") == []
        assert _lines(tmp_image_root) == []


def test_ground_truth_failure_rolls_back(app_config, tmp_image_root, fake_publisher, fake_clock, monkeypatch):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        product_id = "P-00000001"
        _add(client, product_id)
        writer = client.app.state.ground_truth
        before = writer.size()

        def partial(data):
            writer._file.write(data[:10])
            raise OSError("test partial write")

        monkeypatch.setattr(writer, "_write", partial)
        _error(_post(client, product_id), 500, "storage_error")
        assert not (tmp_image_root / "products" / f"{product_id}.jpg").exists()
        assert fake_publisher.of("product") == []
        assert writer.size() == before
        assert product_id not in client.app.state.line_state.in_flight
        assert client.app.state.line_state.counters.created == 0


def test_truncated_ground_truth_is_repaired(app_config, tmp_image_root, fake_publisher, fake_clock):
    path = tmp_image_root / "ground_truth" / "products.jsonl"
    path.parent.mkdir(parents=True)
    path.write_bytes(b'{"product_id":"P-00000090"}\n{"broken":')
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        _add(client, "P-00000001")
        assert _post(client, "P-00000001").status_code == 201
    lines = _lines(tmp_image_root)
    assert len(lines) == 2
    assert lines[-1]["product_id"] == "P-00000001"


def test_product_payload_has_no_ground_truth_fields(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        _add(client, "P-00000001", defective=True)
        response = _post(client, "P-00000001", bbox="250,301,330,352")
        assert response.status_code == 201
        payload = fake_publisher.of("product")[0]
        assert set(payload) == {"schema_version", "product_id", "timestamp", "image_path"}
        assert not set(payload) & {"image_size", "spawned_at", "fault_level", "severity", "defect_probability", "defect", "defect_type", "bbox", "defect_params", "render_seed"}
        assert re.fullmatch(r"P-[0-9]{8}", payload["product_id"])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", payload["timestamp"])
        assert payload["timestamp"] == response.json()["timestamp"] == iso_ms(fake_clock.wall_ns())


def test_ground_truth_fields(app_config, tmp_image_root, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        defective = _add(client, "P-00000001", defective=True)
        assert _post(client, defective.product_id, bbox="250,301,330,352").status_code == 201
        good = _add(client, "P-00000002")
        assert _post(client, good.product_id).status_code == 201
        for record, item, bbox, payload in zip(_lines(tmp_image_root), (defective, good), ([250, 301, 330, 352], None), fake_publisher.of("product")):
            assert set(record) == {"schema_version", "product_id", "timestamp", "image_path", "image_size", "spawned_at", "fault_level", "severity", "defect_probability", "defect", "defect_type", "bbox", "defect_params", "render_seed"}
            assert record["schema_version"] == 1
            assert record["product_id"] == item.product_id
            assert record["timestamp"] == payload["timestamp"]
            assert record["image_path"] == payload["image_path"]
            assert record["image_size"] == [640, 640]
            assert record["spawned_at"] == item.spawned_at
            assert record["fault_level"] == item.fault_level
            assert record["severity"] == item.severity
            assert record["defect_probability"] == item.defect_probability
            assert record["defect"] is (item.defect is not None)
            assert record["defect_type"] == (item.defect["type"] if item.defect else None)
            assert record["bbox"] == bbox
            assert record["defect_params"] == item.defect
            assert record["render_seed"] == item.render_seed


def test_recent_products_and_created(app_config, fake_publisher, fake_clock):
    with TestClient(create_app(app_config, fake_publisher, fake_clock, periodic=False)) as client:
        responses = []
        for number in range(1, 8):
            product_id = f"P-{number:08d}"
            _add(client, product_id)
            response = _post(client, product_id)
            assert response.status_code == 201
            responses.append(response.json())
        state = client.get("/api/state").json()
        assert state["counters"]["created"] == 7
        assert state["recent_products"] == [
            {"product_id": row["product_id"], "timestamp": row["timestamp"], "image_url": f"/api/products/{row['product_id']}/image"}
            for row in reversed(responses[1:])
        ]
