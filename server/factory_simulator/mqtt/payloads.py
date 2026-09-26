"""상태·chunk → Payload dict (docs/spec/05-mqtt.md 3·6절, AGREEMENTS A-02·A-03).

순수 함수다(I/O·시계·전역 상태 없음). SRV-5는 product를, SRV-6은 status·offline·parse_control을 추가한다.
"""

from __future__ import annotations

from typing import Any

import numpy as np

SCHEMA_VERSION = 1


def product(product_id: str, ts: str, image_path: str) -> dict[str, Any]:
    """Product Created Payload (AGREEMENTS A-06)."""
    return {
        "schema_version": SCHEMA_VERSION,
        "product_id": product_id,
        "timestamp": ts,
        "image_path": image_path,
    }


def sensor(
    sensor_id: str,
    ts: str,
    seq: int,
    fs: int,
    rpm: float,
    temp: float,
    xyz: np.ndarray,
    decimals: int = 4,
) -> dict[str, Any]:
    """Sensor Vibration(A-03). `ts`는 첫 샘플의 ISO 시각, `xyz`는 `(n, 3)` 가속도(g, 반올림 전)."""
    values = np.round(np.asarray(xyz, dtype=np.float64), decimals)
    if values.ndim != 2 or values.shape[1] != 3:
        raise ValueError(f"xyz는 (n, 3)이어야 한다: {values.shape}")
    return {
        "schema_version": SCHEMA_VERSION,
        "sensor_id": sensor_id,
        "timestamp": ts,
        "seq": int(seq),
        "sample_rate_hz": int(fs),
        "rpm": float(rpm),
        "temperature": float(temp),
        "vibration_x": values[:, 0].tolist(),
        "vibration_y": values[:, 1].tolist(),
        "vibration_z": values[:, 2].tolist(),
    }
