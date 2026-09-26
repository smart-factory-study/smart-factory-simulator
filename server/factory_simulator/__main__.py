"""CLI 진입점: `python -m factory_simulator serve` (docs/spec/02-server-core.md 1절)."""

from __future__ import annotations

import argparse
import logging
import sys

from factory_simulator.config import ConfigError, load_config

EXIT_CONFIG_ERROR = 2


def setup_logging(level: str) -> None:
    """D-35: stdout, 한 줄 텍스트(시각 레벨 모듈 메시지)."""
    logging.basicConfig(
        level=level,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )


def serve() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"설정 오류:\n{exc}", file=sys.stderr)
        return EXIT_CONFIG_ERROR
    setup_logging(config.logging.level)

    import uvicorn

    from factory_simulator.app import create_app
    from factory_simulator.clock import SystemClock
    from factory_simulator.mqtt.client import MqttClient

    app = create_app(config, MqttClient(config), SystemClock())
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=config.http.host,
            port=config.http.port,
            log_config=None,
            log_level=config.logging.level.lower(),
            lifespan="on",
        )
    )
    server.run()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m factory_simulator")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="interactive 모드로 HTTP·WebSocket server를 실행한다")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return serve()
    parser.error(f"알 수 없는 명령: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
