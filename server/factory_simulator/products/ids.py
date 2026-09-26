"""`product_id` 형식과 기동 시 순번 탐색 (docs/spec/04-products.md 6절, 02-server-core.md 9절 3·4번, AGREEMENTS A-09)."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

log = logging.getLogger(__name__)

MAX_PRODUCT_SEQ = 99_999_999
PRODUCT_ID_RE = re.compile(r"^P-\d{8}$")
_IMAGE_NAME_RE = re.compile(r"^P-(\d{8})\.jpg$")
_TEMP_NAME_RE = re.compile(r"^\.P-.*\.jpg\.tmp$")


def format_product_id(seq: int) -> str:
    """`P-%08d`. 1~99,999,999만 받는다."""
    if not 1 <= seq <= MAX_PRODUCT_SEQ:
        raise ValueError(f"product_seq 범위 밖: {seq}")
    return "P-%08d" % seq


def is_product_id(value: str) -> bool:
    return bool(PRODUCT_ID_RE.fullmatch(value))


def remove_temp_files(products_dir: Path) -> int:
    """이전 실행이 남긴 `.P-*.jpg.tmp`를 지운다. 지운 개수를 돌려준다."""
    removed = 0
    with os.scandir(products_dir) as entries:
        for entry in entries:
            if _TEMP_NAME_RE.fullmatch(entry.name) and entry.is_file(follow_symlinks=False):
                os.unlink(entry.path)
                removed += 1
    if removed:
        log.info("임시 파일 %d개를 지웠다: %s", removed, products_dir)
    return removed


def scan_product_seq(products_dir: Path) -> int:
    """`^P-(\\d{8})\\.jpg$` 파일 이름의 최댓값. 없으면 0. `os.scandir` 한 번."""
    best = 0
    with os.scandir(products_dir) as entries:
        for entry in entries:
            match = _IMAGE_NAME_RE.fullmatch(entry.name)
            if match and entry.is_file():
                best = max(best, int(match.group(1)))
    return best


def startup_product_seq(products_dir: Path) -> int:
    """기동 3·4번: 임시 파일을 지운 뒤 순번을 탐색한다. 다음 발급은 이 값 + 1."""
    remove_temp_files(products_dir)
    return scan_product_seq(products_dir)
