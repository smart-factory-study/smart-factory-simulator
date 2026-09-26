"""Ground Truth JSONL 기록 (docs/spec/04-products.md 8절, AGREEMENTS A-08)."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

if TYPE_CHECKING:
    from factory_simulator.state import InFlight

log = logging.getLogger(__name__)


class GroundTruthError(Exception):
    """Ground Truth 기록 실패."""


def repair_tail(path: Path) -> bool:
    """마지막 개행 뒤의 불완전한 줄을 잘라 낸다(04 8절, D-37)."""
    if not path.exists():
        return False
    with path.open("r+b") as output:
        size = output.seek(0, os.SEEK_END)
        if size == 0:
            return False
        output.seek(size - 1)
        if output.read(1) == b"\n":
            return False
        end = size
        while end:
            start = max(0, end - 4096)
            output.seek(start)
            chunk = output.read(end - start)
            last_newline = chunk.rfind(b"\n")
            if last_newline >= 0:
                keep = start + last_newline + 1
                break
            end = start
        else:
            keep = 0
        output.truncate(keep)
    log.warning("Ground Truth 불완전한 꼬리 제거: path=%s bytes=%d", path, size - keep)
    return True


class GroundTruthWriter:
    """프로세스 동안 열린 비버퍼링 JSONL 기록기(A-08)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._file: BinaryIO | None = None

    def open(self) -> None:
        """기동 시 꼬리를 복구하고 append 바이너리 모드로 연다(02 9절)."""
        repair_tail(self.path)
        self._file = open(self.path, "ab", buffering=0)

    def _write(self, data: bytes) -> None:
        """짧은 쓰기도 끝까지 기록한다(04 8절)."""
        assert self._file is not None
        view = memoryview(data)
        while view:
            written = self._file.write(view)
            if written is None or written <= 0:
                raise OSError("Ground Truth 쓰기 진행 없음")
            view = view[written:]

    def append(self, record: dict) -> None:
        """한 줄 쓰기 실패 시 이전 크기로 되돌린다(D-37)."""
        if self._file is None:
            raise GroundTruthError("Ground Truth 파일이 열리지 않았다")
        fd = self._file.fileno()
        previous_size: int | None = None
        try:
            data = (json.dumps(record, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
            previous_size = os.fstat(fd).st_size
            self._write(data)
            self._file.flush()
        except (OSError, ValueError) as exc:
            if previous_size is not None:
                try:
                    os.ftruncate(fd, previous_size)
                except OSError:
                    log.error("Ground Truth rollback 실패: path=%s", self.path)
            log.error("Ground Truth 기록 실패: path=%s", self.path)
            raise GroundTruthError("Ground Truth 기록 실패") from exc

    def size(self) -> int:
        """현재 파일 크기."""
        if self._file is None:
            raise ValueError("Ground Truth 파일이 열리지 않았다")
        return os.fstat(self._file.fileno()).st_size

    def close(self) -> None:
        """열린 파일을 닫는다. 여러 번 호출할 수 있다."""
        if self._file is not None:
            self._file.close()
            self._file = None


def ground_truth_record(
    item: InFlight,
    *,
    timestamp: str,
    image_path: str,
    image_size: tuple[int, int] | list[int],
    bbox: list[int] | None,
) -> dict[str, Any]:
    """투입 시점 값과 업로드 값을 A-08 필드 순서로 묶는다."""
    return {
        "schema_version": 1,
        "product_id": item.product_id,
        "timestamp": timestamp,
        "image_path": image_path,
        "image_size": [int(image_size[0]), int(image_size[1])],
        "spawned_at": item.spawned_at,
        "fault_level": item.fault_level,
        "severity": round(item.severity, 4),
        "defect_probability": round(item.defect_probability, 4),
        "defect": item.defect is not None,
        "defect_type": item.defect["type"] if item.defect is not None else None,
        "bbox": [int(value) for value in bbox] if bbox is not None else None,
        "defect_params": item.defect,
        "render_seed": int(item.render_seed),
    }
