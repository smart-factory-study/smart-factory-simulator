"""앱 조립과 수명 주기 (docs/spec/02-server-core.md 9절)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from factory_simulator.api.http import router as http_router
from factory_simulator.clock import Clock
from factory_simulator.config import Config
from factory_simulator.publisher import Publisher

log = logging.getLogger(__name__)


def prepare_image_root(config: Config) -> None:
    """9절 기동 2번: IMAGE_ROOT/products/, IMAGE_ROOT/ground_truth/를 만든다(있으면 그대로)."""
    root = config.paths.image_root
    (root / "products").mkdir(parents=True, exist_ok=True)
    (root / "ground_truth").mkdir(parents=True, exist_ok=True)


def create_app(config: Config, publisher: Publisher, clock: Clock) -> FastAPI:
    """설정·발행기·시계를 주입받아 앱을 만든다. 설정 로드와 로그 설정(9절 1번)은 호출자가 한다."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_image_root(config)
        log.info(
            "기동: mode=interactive port=%d broker=%s image_root=%s seed=%d config_sha256=%s",
            config.http.port,
            config.mqtt.url,
            config.paths.image_root,
            config.seed,
            config.config_sha256,
        )
        try:
            yield
        finally:
            log.info("종료")

    app = FastAPI(title="factory-simulator", lifespan=lifespan)
    app.state.config = config
    app.state.publisher = publisher
    app.state.clock = clock
    app.include_router(http_router)
    return app
