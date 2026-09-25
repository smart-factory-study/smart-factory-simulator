"""HTTP 라우트 (docs/spec/06-internal-api.md 3절). SRV-1은 `/healthz`만 둔다."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/healthz")
def healthz(request: Request) -> dict[str, Any]:
    """프로세스가 떠 있으면 항상 200."""
    publisher = request.app.state.publisher
    return {"status": "ok", "mode": "interactive", "mqtt_connected": bool(publisher.connected)}
