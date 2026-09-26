"""product_id 형식과 기동 시 순번 탐색 (docs/spec/04-products.md 6절, 10-verification.md 3.3절)."""

from __future__ import annotations

import pytest

from factory_simulator.products.ids import (
    MAX_PRODUCT_SEQ,
    format_product_id,
    is_product_id,
    scan_product_seq,
    startup_product_seq,
)


@pytest.fixture
def products(tmp_path):
    path = tmp_path / "products"
    path.mkdir()
    return path


def test_next_id_after_scan(products):
    (products / "P-00000007.jpg").write_bytes(b"jpeg")
    (products / ".P-00000009.jpg.tmp").write_bytes(b"partial")
    (products / "readme.txt").write_text("x", encoding="utf-8")
    seq = startup_product_seq(products)
    assert format_product_id(seq + 1) == "P-00000008"
    assert not (products / ".P-00000009.jpg.tmp").exists()
    assert (products / "P-00000007.jpg").exists()
    assert (products / "readme.txt").exists()


def test_empty_folder_starts_at_one(products):
    assert format_product_id(startup_product_seq(products) + 1) == "P-00000001"


def test_scan_ignores_non_matching_names(products):
    for name in ("P-00000005.jpg", "P-0000009.jpg", "P-000000099.jpg", "P-00000050.jpeg", "p-00000070.jpg",
                 "P-00000060.jpg.bak", "xP-00000080.jpg", ".P-00000090.jpg.tmp"):
        (products / name).write_bytes(b"")
    (products / "P-00000040.jpg").mkdir()  # 폴더는 세지 않는다
    assert scan_product_seq(products) == 5


def test_format_and_pattern():
    assert format_product_id(1) == "P-00000001"
    assert format_product_id(MAX_PRODUCT_SEQ) == "P-99999999"
    for bad in (0, MAX_PRODUCT_SEQ + 1):
        with pytest.raises(ValueError):
            format_product_id(bad)
    assert is_product_id("P-00000063")
    for bad in ("P-0000063", "P-000000630", "p-00000063", "P-0000006a", "P-00000063.jpg", "P-00000063\n", ""):
        assert not is_product_id(bad)
