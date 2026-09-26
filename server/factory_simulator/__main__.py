"""CLI 진입점 (docs/spec/02-server-core.md 1절, 08-dataset-pdm.md 1절)."""

from __future__ import annotations

import argparse
import logging
import math
import sys
from pathlib import Path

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


def dataset_pdm(args: argparse.Namespace) -> int:
    """인자와 출력을 검증한 뒤 PdM 학습 데이터를 생성한다."""
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"설정 오류:\n{exc}", file=sys.stderr)
        return EXIT_CONFIG_ERROR
    setup_logging(config.logging.level)

    if args.levels is None:
        levels = config.dataset_pdm.levels
    else:
        try:
            levels = [int(part) for part in args.levels.split(",")]
        except ValueError:
            levels = []
        if not levels or any(level < 0 or level > 10 for level in levels) or len(levels) != len(set(levels)):
            print("--levels: 중복 없는 0~10의 쉼표 구분 정수가 필요하다", file=sys.stderr)
            return EXIT_CONFIG_ERROR

    try:
        seconds = config.dataset_pdm.seconds_per_level if args.seconds_per_level is None else float(args.seconds_per_level)
    except ValueError:
        seconds = float("nan")
    chunk_samples = config.vibration.chunk_samples
    chunks = seconds * config.vibration.sample_rate_hz / chunk_samples
    if not math.isfinite(chunks) or chunks <= 0 or round(chunks) < 1 or abs(chunks - round(chunks)) > 1e-9:
        print("--seconds-per-level: 0보다 크고 vibration.chunk_s의 정수배여야 한다", file=sys.stderr)
        return EXIT_CONFIG_ERROR

    try:
        seed = config.seed if args.seed is None else int(args.seed)
    except ValueError:
        seed = -1
    if seed < 0 or seed > 2**64 - 1:
        print("--seed: 0부터 2^64-1까지의 정수여야 한다", file=sys.stderr)
        return EXIT_CONFIG_ERROR

    out_dir = Path(args.out)
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        print("--out: 기존 출력 폴더는 비어 있어야 한다", file=sys.stderr)
        return EXIT_CONFIG_ERROR

    from factory_simulator.datasets.pdm import write_dataset

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        write_dataset(config, out_dir, levels, seconds, seed)
    except Exception:
        logging.getLogger(__name__).exception("dataset-pdm 생성 실패")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m factory_simulator")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="interactive 모드로 HTTP·WebSocket server를 실행한다")
    pdm = sub.add_parser("dataset-pdm", help="PdM 학습 진동 데이터셋을 생성한다")
    pdm.add_argument("--out", required=True, help="출력 폴더")
    pdm.add_argument("--levels", help="쉼표로 구분한 Fault Level(0~10)")
    pdm.add_argument("--seconds-per-level", help="수준별 길이(초)")
    pdm.add_argument("--seed", help="부호 없는 64비트 난수 seed")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return serve()
    if args.command == "dataset-pdm":
        return dataset_pdm(args)
    parser.error(f"알 수 없는 명령: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
