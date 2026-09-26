"""앱 조립과 수명 주기 (docs/spec/02-server-core.md 9절)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from factory_simulator.api.http import router as http_router
from factory_simulator.clock import Clock
from factory_simulator.config import Config
from factory_simulator.products.ids import startup_product_seq
from factory_simulator.products.scheduler import Scheduler
from factory_simulator.publisher import Publisher
from factory_simulator.state import LineState
from factory_simulator.vibration.loop import VibrationLoop

log = logging.getLogger(__name__)


def prepare_image_root(config: Config) -> None:
    """9절 기동 2번: IMAGE_ROOT/products/, IMAGE_ROOT/ground_truth/를 만든다(있으면 그대로)."""
    root = config.paths.image_root
    (root / "products").mkdir(parents=True, exist_ok=True)
    (root / "ground_truth").mkdir(parents=True, exist_ok=True)


def create_app(config: Config, publisher: Publisher, clock: Clock, *, periodic: bool = True) -> FastAPI:
    """설정·발행기·시계를 주입받아 앱을 만든다. 설정 로드와 로그 설정(9절 1번)은 호출자가 한다.

    `periodic=False`면 주기 작업을 띄우지 않는다(테스트가 `app.state.scheduler.tick`을 직접 부를 때).
    기동하면 `app.state.line_state`, `app.state.scheduler`, `app.state.vibration`이 생긴다.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_image_root(config)
        # 9절 3·4번: 이전 실행의 임시 파일을 지우고 product_seq를 탐색한다.
        product_seq = startup_product_seq(config.paths.image_root / "products")
        # 9절 6번: LineState 생성. listener는 WebSocket·MQTT task가 등록한다.
        state = LineState(config, product_seq=product_seq)
        scheduler = Scheduler(config, state, clock)
        vibration = VibrationLoop(config, state, publisher, clock)
        app.state.line_state = state
        app.state.scheduler = scheduler
        app.state.vibration = vibration
        tasks: list[asyncio.Task[None]] = []
        if periodic:
            # 9절 8번: 주기 작업(tick, vibration. status는 SRV-4)
            tasks.append(asyncio.create_task(scheduler.run(), name="tick"))
            tasks.append(asyncio.create_task(vibration.run(), name="vibration"))
        app.state.tasks = tasks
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
            await asyncio.gather(*tasks, return_exceptions=True)
            log.info("종료")

    app = FastAPI(title="factory-simulator", lifespan=lifespan)
    app.state.config = config
    app.state.publisher = publisher
    app.state.clock = clock
    app.include_router(http_router)
    return app
