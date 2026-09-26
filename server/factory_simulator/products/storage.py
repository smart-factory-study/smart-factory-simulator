"""제품 이미지 저장 (docs/spec/04-products.md 7절, AGREEMENTS A-07)."""

from __future__ import annotations

import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)


class StorageError(Exception):
    """이미지 저장 실패."""


class ImageStore:
    """같은 디렉터리의 임시 파일을 최종 경로로 옮긴다(A-07)."""

    def __init__(self, products_dir: Path) -> None:
        self.products_dir = products_dir

    def final_path(self, product_id: str) -> Path:
        return self.products_dir / f"{product_id}.jpg"

    def temp_path(self, product_id: str) -> Path:
        return self.products_dir / f".{product_id}.jpg.tmp"

    def image_path(self, product_id: str) -> str:
        return f"products/{product_id}.jpg"

    def exists(self, product_id: str) -> bool:
        return self.final_path(product_id).exists()

    def save(self, product_id: str, data: bytes) -> Path:
        """임시 파일을 닫은 뒤 rename한다. 중복 검사는 호출자가 한다(04 7절)."""
        temp = self.temp_path(product_id)
        final = self.final_path(product_id)
        try:
            with temp.open("wb") as output:
                output.write(data)
            os.rename(temp, final)
        except OSError as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            log.error("이미지 저장 실패: product_id=%s path=%s", product_id, final)
            raise StorageError(f"이미지 저장 실패: {product_id}") from exc
        return final

    def remove(self, product_id: str) -> None:
        """발행 전 실패한 이미지의 최종 파일을 지운다(D-37)."""
        final = self.final_path(product_id)
        try:
            final.unlink(missing_ok=True)
        except OSError:
            log.error("이미지 삭제 실패: product_id=%s path=%s", product_id, final)
