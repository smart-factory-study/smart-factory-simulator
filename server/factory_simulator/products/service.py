"""제품 이미지 업로드 처리 (docs/spec/04-products.md 7절)."""

from __future__ import annotations

import logging
import re
from typing import NoReturn

from factory_simulator.clock import Clock, iso_ms
from factory_simulator.config import Config
from factory_simulator.mqtt import payloads
from factory_simulator.products.ground_truth import GroundTruthError, GroundTruthWriter, ground_truth_record
from factory_simulator.products.ids import is_product_id
from factory_simulator.products.storage import ImageStore, StorageError
from factory_simulator.publisher import Publisher
from factory_simulator.state import RECENT_PRODUCTS_MAX, LineState

log = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 2 * 1024 * 1024
_INTEGER = re.compile(r"^[+-]?[0-9]+$")


class UploadError(Exception):
    """공개 업로드 오류 코드와 한국어 설명."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ProductService:
    """검증, 저장, 발행, 상태 변경을 순서대로 수행한다(04 7절)."""

    def __init__(
        self,
        config: Config,
        state: LineState,
        image_store: ImageStore,
        ground_truth: GroundTruthWriter,
        publisher: Publisher,
        clock: Clock,
    ) -> None:
        self.config = config
        self.state = state
        self.image_store = image_store
        self.ground_truth = ground_truth
        self.publisher = publisher
        self.clock = clock

    def upload(self, product_id: str, content_type: str | None, body: bytes, bbox: str | None) -> dict:
        """요청 시각부터 201 응답까지 04 7절의 순서를 지킨다."""
        now = self.clock.wall_ns()
        timestamp = iso_ms(now)

        def reject(status: int, code: str, message: str) -> NoReturn:
            log.warning("업로드 거부: product_id=%s code=%s", product_id, code)
            raise UploadError(status, code, message)

        if not product_id.isascii() or not is_product_id(product_id):
            reject(400, "invalid_product_id", "제품 ID 형식이 올바르지 않습니다")
        item = self.state.in_flight.get(product_id)
        if item is None:
            reject(409, "not_in_flight", "처리 중인 제품이 아닙니다")
        if content_type is None or content_type.split(";", 1)[0].strip().lower() != "image/jpeg":
            reject(415, "unsupported_media_type", "JPEG 이미지가 필요합니다")
        if len(body) > MAX_IMAGE_BYTES:
            reject(413, "too_large", "이미지가 2 MiB를 초과합니다")
        if not body.startswith(b"\xff\xd8\xff") or not body.endswith(b"\xff\xd9"):
            reject(422, "invalid_jpeg", "JPEG 형식이 올바르지 않습니다")

        parsed_bbox: list[int] | None = None
        if item.defect is not None:
            if bbox is None:
                reject(400, "bbox_required", "불량 제품에는 bbox가 필요합니다")
            parts = [part.strip() for part in bbox.split(",")]
            if len(parts) != 4 or any(_INTEGER.fullmatch(part) is None for part in parts):
                reject(400, "invalid_bbox", "bbox는 정수 네 개여야 합니다")
            parsed_bbox = [int(part) for part in parts]
            x1, y1, x2, y2 = parsed_bbox
            if not (0 <= x1 < x2 <= self.config.capture.width and 0 <= y1 < y2 <= self.config.capture.height):
                reject(400, "invalid_bbox", "bbox가 이미지 범위를 벗어났습니다")
        elif bbox is not None:
            reject(400, "bbox_unexpected", "양품에는 bbox를 보낼 수 없습니다")

        if self.image_store.exists(product_id):
            reject(409, "already_exists", "제품 이미지가 이미 있습니다")
        image_path = self.image_store.image_path(product_id)
        try:
            self.image_store.save(product_id, body)
        except StorageError as exc:
            with self.state.transaction():
                self.state.in_flight.pop(product_id, None)
            log.error("업로드 저장 실패: product_id=%s code=storage_error", product_id)
            raise UploadError(500, "storage_error", "이미지 저장에 실패했습니다") from exc

        record = ground_truth_record(
            item,
            timestamp=timestamp,
            image_path=image_path,
            image_size=[self.config.capture.width, self.config.capture.height],
            bbox=parsed_bbox,
        )
        try:
            self.ground_truth.append(record)
        except GroundTruthError as exc:
            self.image_store.remove(product_id)
            with self.state.transaction():
                self.state.in_flight.pop(product_id, None)
            log.error("Ground Truth 저장 실패: product_id=%s code=storage_error", product_id)
            raise UploadError(500, "storage_error", "제품 기록에 실패했습니다") from exc

        try:
            self.publisher.publish_product(payloads.product(product_id, timestamp, image_path))
        except Exception:
            log.exception("제품 발행 실패: product_id=%s", product_id)

        with self.state.transaction():
            self.state.in_flight.pop(product_id, None)
            self.state.counters.created += 1
            self.state.recent_products.insert(0, {
                "product_id": product_id,
                "timestamp": timestamp,
                "image_url": f"/api/products/{product_id}/image",
            })
            del self.state.recent_products[RECENT_PRODUCTS_MAX:]
        log.info("제품 저장: product_id=%s image_path=%s", product_id, image_path)
        return {"product_id": product_id, "timestamp": timestamp, "image_path": image_path}
