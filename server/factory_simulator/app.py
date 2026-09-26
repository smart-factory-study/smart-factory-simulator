"""앱 조립과 수명 주기 (docs/spec/02-server-core.md 9절)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from factory_simulator.api.http import ApiError, router as http_router, static_router
from factory_simulator.api.ws import RendererHub, router as ws_router
from factory_simulator.clock import Clock
from factory_simulator.config import Config
from factory_simulator.line_status import LineLink
from factory_simulator.products.ids import startup_product_seq
from factory_simulator.products.ground_truth import GroundTruthWriter
from factory_simulator.products.scheduler import Scheduler
from factory_simulator.products.service import ProductService
from factory_simulator.products.storage import ImageStore
from factory_simulator.publisher import Publisher
from factory_simulator.state import LineState
from factory_simulator.vibration.loop import VibrationLoop

log = logging.getLogger(__name__)
_NS = 1_000_000_000


class StatusTask:
    """절대 목표 시각마다 등록된 상태 발행 콜백을 실행한다."""

    def __init__(self, clock: Clock, period_s: float) -> None:
        self.clock = clock
        self.period_ns = round(period_s * _NS)
        self.callbacks: list[Callable[[], None]] = []

    def add(self, callback: Callable[[], None]) -> None:
        """WebSocket heartbeat나 MQTT Line Status 발행기를 등록한다."""
        self.callbacks.append(callback)

    async def run(self) -> None:
        """늦은 경우 즉시 실행하고, 콜백 예외가 나도 다음 주기를 계속한다."""
        start_ns = round(self.clock.mono() * _NS)
        k = 0
        while True:
            k += 1
            target_ns = start_ns + k * self.period_ns
            delay_ns = target_ns - round(self.clock.mono() * _NS)
            await self.clock.sleep(max(0, delay_ns) / _NS)
            for callback in list(self.callbacks):
                try:
                    callback()
                except Exception:
                    log.exception("status 주기 콜백 실패")
            # 여러 주기가 밀렸으면(호스트 잠자기 등) 밀린 주기를 몰아서 실행하지 않고 다음 목표로 넘어간다.
            now_ns = round(self.clock.mono() * _NS)
            if now_ns >= start_ns + (k + 1) * self.period_ns:
                k = (now_ns - start_ns) // self.period_ns


def prepare_image_root(config: Config) -> None:
    """9절 기동 2번: IMAGE_ROOT/products/, IMAGE_ROOT/ground_truth/를 만든다(있으면 그대로)."""
    root = config.paths.image_root
    (root / "products").mkdir(parents=True, exist_ok=True)
    (root / "ground_truth").mkdir(parents=True, exist_ok=True)


def create_app(config: Config, publisher: Publisher, clock: Clock, *, periodic: bool = True) -> FastAPI:
    """설정·발행기·시계를 주입받아 앱을 만든다. 설정 로드와 로그 설정(9절 1번)은 호출자가 한다.

    `periodic=False`면 주기 작업을 띄우지 않는다(테스트가 `app.state.scheduler.tick`을 직접 부를 때).
    기동하면 `app.state.line_state`, `app.state.scheduler`, `app.state.vibration`,
    `app.state.ws_hub`, `app.state.status_beats`, `app.state.image_store`,
    `app.state.ground_truth`, `app.state.products`, `app.state.line_link`가 생긴다.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_image_root(config)
        # 9절 3·4번: 이전 실행의 임시 파일을 지우고 product_seq를 탐색한다.
        product_seq = startup_product_seq(config.paths.image_root / "products")
        # 9절 5번: JSONL 꼬리를 복구하고 기록기를 연다.
        image_store = ImageStore(config.paths.image_root / "products")
        ground_truth = GroundTruthWriter(config.paths.image_root / "ground_truth" / "products.jsonl")
        ground_truth.open()
        # 9절 6번: LineState 생성. listener는 WebSocket·MQTT task가 등록한다.
        state = LineState(config, product_seq=product_seq)
        products = ProductService(config, state, image_store, ground_truth, publisher, clock)
        scheduler = Scheduler(config, state, clock)
        vibration = VibrationLoop(config, state, publisher, clock)
        hub = RendererHub(config, state, scheduler, clock)
        status_beats = StatusTask(clock, config.line.status_period_s)
        status_beats.add(hub.heartbeat)
        link = LineLink(config, state, publisher, clock, asyncio.get_running_loop())
        status_beats.add(link.publish_now)
        app.state.line_state = state
        app.state.scheduler = scheduler
        app.state.vibration = vibration
        app.state.ws_hub = hub
        app.state.status_beats = status_beats
        app.state.image_store = image_store
        app.state.ground_truth = ground_truth
        app.state.products = products
        app.state.line_link = link
        publisher.start(asyncio.get_running_loop(), link.hooks)
        tasks: list[asyncio.Task[None]] = []
        status_task: asyncio.Task[None] | None = None
        if periodic:
            # 9절 8번: tick·vibration·status 주기 작업을 시작한다.
            tasks.append(asyncio.create_task(scheduler.run(), name="tick"))
            tasks.append(asyncio.create_task(vibration.run(), name="vibration"))
            status_task = asyncio.create_task(status_beats.run(), name="status")
        app.state.tasks = tasks
        app.state.status_task = status_task
        log.info(
            "기동: mode=interactive port=%d broker=%s image_root=%s seed=%d config_sha256=%s product_seq=%d",
            config.http.port,
            config.mqtt.url,
            config.paths.image_root,
            config.seed,
            config.config_sha256,
            product_seq,
        )
        try:
            yield
        finally:
            # 종료 1번: 주기 작업 취소
            for task in tasks:
                task.cancel()
            if status_task is not None:
                status_task.cancel()
            await asyncio.gather(*tasks, *([status_task] if status_task is not None else []), return_exceptions=True)
            # 종료 2번: 렌더러 WebSocket을 코드 1001로 닫는다.
            await hub.close_all(1001)
            link.close()
            await asyncio.to_thread(publisher.close)
            ground_truth.close()
            log.info("종료")

    app = FastAPI(title="factory-simulator", lifespan=lifespan)
    app.state.config = config
    app.state.publisher = publisher
    app.state.clock = clock

    @app.exception_handler(ApiError)
    async def api_error_handler(request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": "invalid_request", "message": "요청 형식이 올바르지 않습니다"}}, status_code=422
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request, exc: HTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "method_not_allowed" if exc.status_code == 405 else "http_error"
        message = "경로를 찾을 수 없습니다" if exc.status_code == 404 else "허용되지 않는 메서드입니다" if exc.status_code == 405 else "HTTP 요청을 처리할 수 없습니다"
        return JSONResponse({"error": {"code": code, "message": message}}, status_code=exc.status_code)

    app.include_router(http_router)
    app.include_router(ws_router)
    app.include_router(static_router)
    return app
