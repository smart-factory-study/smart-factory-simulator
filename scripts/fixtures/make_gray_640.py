#!/usr/bin/env python3
"""가짜 렌더러의 업로드 이미지 scripts/fixtures/gray_640.jpg를 만든다 (spec 10 3.6절).

640 × 640 단색(#808080) JPEG. 표준 라이브러리 zlib·struct로 PNG를 쓰고 macOS sips로 JPEG로 바꾼다:

    python3 scripts/fixtures/make_gray_640.py
    # = sips -s format jpeg -s formatOptions 90 gray_640.png --out gray_640.jpg

결과 파일(gray_640.jpg)을 commit한다. 중간 PNG는 임시 폴더에 쓰고 지운다.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
import zlib

SIZE = 640
GRAY = (0x80, 0x80, 0x80)
HERE = os.path.dirname(os.path.abspath(__file__))


def png_bytes(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    row = b"\x00" + bytes(rgb) * width  # 필터 0(None) + RGB 픽셀
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8 bit, 색 형식 2(RGB)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(row * height, 9)) + chunk(b"IEND", b""))


def main() -> int:
    out = os.path.join(HERE, "gray_640.jpg")
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, "gray_640.png")
        with open(png, "wb") as f:
            f.write(png_bytes(SIZE, SIZE, GRAY))
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "90", png, "--out", out],
                       check=True, stdout=subprocess.DEVNULL)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
