#!/usr/bin/env python3
"""브라우저 렌더러를 흉내 내는 WebSocket client (spec 10 3.6절, 06 2·3절).

    python scripts/fake_renderer.py --url http://127.0.0.1:8000 --count 3 [--timeout 60] [--image PATH]

- `/ws`에 연결해 `visibility visible`을 보내고, `product.spawn`마다 즉시 이미지를 업로드한다
  (`POST /api/products/<id>/image`, 불량이면 `?bbox=300,300,340,340`). 이동 시간을 흉내 내지 않는다.
- 업로드 N건이 201이면 `{"product_ids": [...]}` 한 줄을 stdout에 쓰고 종료 코드 0(D-40).
  제한 시간 안에 못 채우거나 연결이 끊기면 종료 코드 1. 진행 기록은 stderr.
- 의존은 표준 라이브러리와 `websockets`(server 런타임 의존)뿐이라 server venv와 컨테이너 안에서 모두 돈다.
  컨테이너 안: `docker compose exec -T factory-simulator python scripts/fake_renderer.py --url http://127.0.0.1:8000 --count 3`.

기본 이미지 `fixtures/gray_640.jpg`는 이 파일 옆 폴더 기준이다. 만드는 방법은 `fixtures/make_gray_640.py`
(zlib·struct로 640 × 640 #808080 PNG를 쓰고 `sips -s format jpeg -s formatOptions 90 in.png --out gray_640.jpg`).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import urllib.error
import urllib.request

from websockets.asyncio.client import connect

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_IMAGE = os.path.join(HERE, "fixtures", "gray_640.jpg")
DEFECT_BBOX = "300,300,340,340"


def log(message: str) -> None:
    print(f"fake_renderer: {message}", file=sys.stderr, flush=True)


def ws_url(http_url: str) -> str:
    base = http_url.rstrip("/")
    if base.startswith("https://"):
        return "wss://" + base[len("https://"):] + "/ws"
    if base.startswith("http://"):
        return "ws://" + base[len("http://"):] + "/ws"
    raise ValueError(f"--url은 http:// 또는 https://로 시작해야 한다: {http_url}")


def upload(http_url: str, product_id: str, image: bytes, defect: bool) -> tuple[int, str]:
    """이미지를 올리고 (HTTP 상태, 본문)을 돌려준다. 연결 실패는 상태 0."""
    url = f"{http_url.rstrip('/')}/api/products/{product_id}/image"
    if defect:
        url += f"?bbox={DEFECT_BBOX}"
    request = urllib.request.Request(url, data=image, method="POST", headers={"Content-Type": "image/jpeg"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except OSError as e:
        return 0, str(e)


async def run(http_url: str, count: int, image: bytes) -> list[str]:
    """N건이 201이 될 때까지 spawn마다 업로드한다. 끊기거나 교체되면 RuntimeError."""
    created: list[str] = []
    async with connect(ws_url(http_url), max_size=None) as ws:
        await ws.send(json.dumps({"type": "visibility", "state": "visible"}))
        async for raw in ws:
            message = json.loads(raw)
            kind = message.get("type")
            if kind == "superseded":
                raise RuntimeError("다른 연결이 렌더러가 되었다(superseded)")
            if kind == "error":
                log(f"server error: {message}")
                continue
            if kind != "product.spawn":
                continue
            product_id = message["product_id"]
            defect = message.get("defect") is not None
            status, body = await asyncio.to_thread(upload, http_url, product_id, image, defect)
            if status == 201:
                created.append(product_id)
                log(f"{product_id} 201 ({'불량' if defect else '양품'}) {len(created)}/{count}")
                if len(created) >= count:
                    return created
            else:
                log(f"{product_id} 업로드 실패 {status}: {body}")
    raise RuntimeError("WebSocket 연결이 닫혔다")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="server HTTP 주소, 예: http://127.0.0.1:8000")
    parser.add_argument("--count", type=int, required=True, help="201을 받을 업로드 수")
    parser.add_argument("--timeout", type=float, default=60.0, help="전체 제한 시간(초, 기본 60)")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="업로드할 JPEG (기본 fixtures/gray_640.jpg)")
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count는 1 이상이어야 한다")
    with open(args.image, "rb") as f:
        image = f.read()
    try:
        ids = asyncio.run(asyncio.wait_for(run(args.url, args.count, image), args.timeout))
    except asyncio.TimeoutError:
        log(f"{args.timeout:g}초 안에 {args.count}건을 채우지 못했다")
        return 1
    except Exception as e:  # 연결 실패·끊김·교체 모두 실패로 끝낸다
        log(f"실패: {type(e).__name__}: {e}")
        return 1
    print(json.dumps({"product_ids": ids}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
