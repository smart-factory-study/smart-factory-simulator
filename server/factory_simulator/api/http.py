"""내부 HTTP API와 정적 파일 라우트 (docs/spec/06-internal-api.md 3·4절)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse

from factory_simulator.api.ws import state_message
from factory_simulator.control import handle_local_command
from factory_simulator.products.ids import is_product_id
from factory_simulator.products.service import MAX_IMAGE_BYTES, UploadError

router = APIRouter()
static_router = APIRouter()
_MODEL_NAME = re.compile(r"^[A-Za-z0-9_-]+$")


class ApiError(Exception):
    """HTTP 상태와 공개 오류 코드를 함께 전달한다."""

    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message


def state_body(request: Request) -> dict[str, Any]:
    """WebSocket 상태에서 메시지 유형만 제외한다."""
    message = state_message(request.app.state.line_state)
    message.pop("type")
    return message


async def json_body(request: Request) -> Any:
    """JSON 구문 오류를 공통 요청 오류로 바꾼다."""
    try:
        return json.loads(await request.body())
    except (ValueError, UnicodeDecodeError):
        raise ApiError(422, "invalid_request", "올바른 JSON 요청이어야 합니다") from None


@router.get("/healthz")
def healthz(request: Request) -> dict[str, Any]:
    """프로세스가 떠 있으면 항상 200."""
    publisher = request.app.state.publisher
    return {"status": "ok", "mode": "interactive", "mqtt_connected": bool(publisher.connected)}


@router.get("/api/state")
async def get_state(request: Request) -> dict[str, Any]:
    """현재 라인 상태를 반환한다."""
    return state_body(request)


@router.put("/api/fault-level")
async def put_fault_level(request: Request) -> dict[str, Any]:
    """이벤트 루프에서 Fault Level을 검증하고 변경한다."""
    body = await json_body(request)
    if not isinstance(body, dict) or "value" not in body:
        raise ApiError(422, "invalid_request", "value가 있는 JSON 객체여야 합니다")
    value = body["value"]
    if type(value) is not int or not 0 <= value <= 10:
        raise ApiError(422, "invalid_fault_level", "0~10 정수여야 합니다")
    request.app.state.line_state.set_fault_level(value)
    return state_body(request)


@router.post("/api/conveyor")
async def post_conveyor(request: Request) -> dict[str, Any]:
    """로컬 제어 명령을 공통 처리기에 전달한다."""
    body = await json_body(request)
    result = handle_local_command(request.app.state.line_state, request.app.state.clock, body)
    if not result.ok:
        raise ApiError(422, result.error or "invalid_command", result.message)
    return {"last_command": result.last_command, "state": state_body(request)}


@router.post("/api/products/{product_id}/image")
async def post_product_image(product_id: str, request: Request, bbox: str | None = None) -> JSONResponse:
    """본문을 2 MiB + 1 바이트까지만 읽고 업로드한다(04 7절)."""
    body = bytearray()
    async for chunk in request.stream():
        remaining = MAX_IMAGE_BYTES + 1 - len(body)
        body.extend(chunk[:remaining])
        if len(body) > MAX_IMAGE_BYTES:
            break
    try:
        result = request.app.state.products.upload(product_id, request.headers.get("content-type"), bytes(body), bbox)
    except UploadError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    return JSONResponse(result, status_code=201)


@router.get("/api/products/{product_id}/image")
async def get_product_image(product_id: str, request: Request) -> FileResponse:
    """완성된 JPEG만 장기 캐시 헤더와 함께 제공한다(06 3절)."""
    if not product_id.isascii() or not is_product_id(product_id):
        raise ApiError(400, "invalid_product_id", "제품 ID 형식이 올바르지 않습니다")
    path = request.app.state.image_store.final_path(product_id)
    if not path.is_file():
        raise ApiError(404, "not_found", "제품 이미지를 찾을 수 없습니다")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/models/{name}.glb")
async def get_model(name: str, request: Request) -> FileResponse:
    """설정된 모델 폴더의 안전한 이름만 제공한다."""
    if not _MODEL_NAME.fullmatch(name):
        raise ApiError(404, "not_found", "모델을 찾을 수 없습니다")
    root = request.app.state.config.paths.models_dir.resolve()
    path = (root / f"{name}.glb").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ApiError(404, "not_found", "모델을 찾을 수 없습니다")
    return FileResponse(path, media_type="model/gltf-binary")


def _static_file(request: Request, path: str) -> FileResponse:
    """정적 파일을 찾고, 없는 화면 경로는 SPA 진입점으로 보낸다."""
    if path == "api" or path.startswith("api/") or path == "models" or path.startswith("models/"):
        raise ApiError(404, "not_found", "경로를 찾을 수 없습니다")
    root: Path = request.app.state.config.paths.web_dist.resolve()
    index = root / "index.html"
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root):
        raise ApiError(404, "not_found", "경로를 찾을 수 없습니다")
    if not index.is_file() or not index.resolve().is_relative_to(root):
        raise ApiError(503, "web_build_missing", "web build가 없습니다: make web-build")
    return FileResponse(candidate if candidate.is_file() else index)


@static_router.get("/")
async def static_root(request: Request) -> FileResponse:
    return _static_file(request, "")


@static_router.get("/{path:path}")
async def static_path(path: str, request: Request) -> FileResponse:
    return _static_file(request, path)
