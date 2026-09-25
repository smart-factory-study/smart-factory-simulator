"""컨베이어 모델 (ASSET_PLAN 4절, ASSET-2). 라인 전체의 좌표 기준이다.

    blender --background --factory-startup --python blender/scripts/conveyor.py [-- --out <폴더>]

결과: exports/conveyor.glb, renders/conveyor.png (`--out`이 있으면 그 폴더).

좌표 (Blender, Z-up, m): 원점 = 바닥 중심 = 벨트 길이의 가운데. 벨트 진행 +X, 벨트 폭 Y.
라인 치수와 기준점은 모두 `_lib/contract.py`(ASSET_PLAN 2.1절)에서 온다.

부품과 치수:
- 벨트(`belt`, mat_belt): 끝 롤러 두 개를 감싸는 고리. 폭 BELT_WIDTH 0.30 m, 두께 0.006 m.
  윗면(칩이 지나는 면)은 z = BELT_TOP_HEIGHT 0.80 m이고, 평평한 구간이 x = -1.5 ~ +1.5다.
  벨트 표면에는 무늬를 두지 않는다(D4).
- 롤러(`roller_00` … `roller_10`, mat_roller): 11개, x = -1.5부터 0.30 m 간격. 양 끝(00, 10)이 드럼이다.
  반지름 0.034 m + 벨트 두께 0.006 m = ROLLER_RADIUS 0.04 m. 축은 Blender Y, 축 높이 0.76 m.
  길이 0.32 m(벨트보다 양쪽 1 cm 길다), 축(샤프트) 반지름 0.008 m가 옆 레일까지 나온다.
  양 끝면에 지름 방향 표시 막대(mat_dark)를 둔다. 무늬 없는 원기둥은 돌아도 보이지 않기 때문이다(D4).
  원점은 회전축 위이고, 메시는 축에 대해 대칭이다(ASSET_PLAN 3.4절 6번).
- 프레임(`frame`, mat_frame): 옆 레일 두 개(y = ±0.215, z 0.66~0.75, x -1.5~1.5),
  다리 6개(x = -1.35, 0, 1.35 × 양쪽, 0.04 m 각재), 받침 발(0.08 m, 두께 0.01 m, 바닥 z = 0),
  다리 사이 가로대와 아래 세로대(z 0.15~0.18).
- 투입부(`feeder`, mat_frame + mat_dark): 벨트 시작을 덮는 터널(x -1.62 ~ -1.40, 윗판 z 0.90)과
  그 위 호퍼(mat_dark). 칩은 belt_start에서 이 터널 안에 나타난다.
- 배출부(`outlet`, mat_frame + mat_dark): 벨트 끝을 덮는 터널(x 1.40 ~ 1.62)과
  그 아래 바닥의 수거함(mat_dark, x 1.40 ~ 1.62, 높이 0.30 m). 칩은 belt_end에서 이 터널 안에서 사라진다.
  투입부와 배출부의 x 범위가 대칭이라 모델의 수평 중심이 원점이다(3.4절 5번).

web이 찾는 노드 (ASSET_PLAN 2.3절, contract.NODES["conveyor"]):
- `conveyor`: 루트(Empty), 원점
- `roller_00` … `roller_10`: Mesh. 자기 축(Blender Y → glTF -Z)으로 회전. 반지름 = belt_start.y - roller.y
- `belt_start` (-1.5, 0, 0.80), `belt_end` (1.5, 0, 0.80): Empty. 칩 경로의 시작·끝, 벨트 윗면, 폭 중앙
- `inspect_point` (0.5, 0, 0.80): Empty. 벨트 시작에서 INSPECT_OFFSET 2.0 m
- `mount_polisher` (-0.5, 0, 0), `mount_camera` (0.5, 0, 0): Empty. 장비 배치 위치(바닥)
- `feeder`, `outlet`: Mesh. 움직이지 않는다(D2)
그 밖의 노드(`belt`, `frame`)의 이름은 약속이 아니다.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "_lib"))

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import build  # noqa: E402
import contract as c  # noqa: E402

NAME = "conveyor"

# 벨트와 롤러
BELT_THICKNESS = 0.006
ROLLER_BODY_RADIUS = c.ROLLER_RADIUS - BELT_THICKNESS  # 0.034
ROLLER_AXIS_Z = c.BELT_TOP_HEIGHT - c.ROLLER_RADIUS  # 0.76
ROLLER_PITCH = 0.30
ROLLER_COUNT = round(c.BELT_LENGTH / ROLLER_PITCH) + 1  # 11
ROLLER_LENGTH = c.BELT_WIDTH + 0.02
SHAFT_RADIUS = 0.008
MARK_SIZE = (ROLLER_BODY_RADIUS * 2 - 0.006, 0.003, 0.014)  # 끝면 표시 막대 (x, y, z)
ARC_SEGMENTS = c.CURVE_VERTICES // 2  # 벨트가 드럼을 감는 반원의 분할

# 프레임
RAIL_Y = 0.215  # 옆 레일 중심
RAIL_THICKNESS = 0.02
RAIL_Z = (0.66, 0.75)
SHAFT_LENGTH = (RAIL_Y - RAIL_THICKNESS / 2) * 2  # 레일 안쪽 면까지
LEG_XS = (-1.35, 0.0, 1.35)
LEG_SIZE = 0.04
FOOT_SIZE = 0.08
FOOT_HEIGHT = 0.01
BRACE_Z = (0.15, 0.18)

# 투입부·배출부 터널 (x는 벨트 끝에서 바깥쪽으로 대칭)
TUNNEL_X = (1.40, 1.62)  # |x| 범위
TUNNEL_WALL_Y = (0.235, 0.255)  # |y| 범위
TUNNEL_Z = (0.66, 0.90)
TUNNEL_TOP_THICKNESS = 0.02
HOPPER_HEIGHT = 0.14
HOPPER_HALF = (0.06, 0.10)  # 호퍼 아래·위 반폭 (정사각). 위 폭이 터널 x 범위 안에 든다
BIN_HALF_Y = 0.18
BIN_HEIGHT = 0.30
BIN_WALL = 0.015


def span_box(name, x, y, z, mat):
    """두 점 범위 (x0, x1), (y0, y1), (z0, z1)로 정한 상자."""
    size = (x[1] - x[0], y[1] - y[0], z[1] - z[0])
    center = ((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2)
    return build.box(name, size, center, mat)


def belt_loop(mat):
    """끝 롤러 두 개를 감싸는 벨트 고리. 옆에서 본 단면(XZ)이 트랙 모양인 판을 Y로 두께(폭)만큼 늘린다."""
    x0, x1 = c.BELT_START_X, c.BELT_END_X
    r_in, r_out = ROLLER_BODY_RADIUS, c.ROLLER_RADIUS

    def ring(r):
        pts = []
        for k in range(ARC_SEGMENTS + 1):  # 오른쪽 드럼: 위(+90°)에서 아래(-90°)로
            a = math.pi / 2 - math.pi * k / ARC_SEGMENTS
            pts.append((x1 + r * math.cos(a), ROLLER_AXIS_Z + r * math.sin(a)))
        for k in range(ARC_SEGMENTS + 1):  # 왼쪽 드럼: 아래(-90°)에서 위(-270°)로
            a = -math.pi / 2 - math.pi * k / ARC_SEGMENTS
            pts.append((x0 + r * math.cos(a), ROLLER_AXIS_Z + r * math.sin(a)))
        return pts

    half = c.BELT_WIDTH / 2
    bm = bmesh.new()
    rings = {}
    for key, r in (("out", r_out), ("in", r_in)):
        for side, y in (("f", -half), ("b", half)):
            rings[key, side] = [bm.verts.new((x, y, z)) for x, z in ring(r)]
    n = len(rings["out", "f"])
    for i in range(n):
        j = (i + 1) % n
        for key in ("out", "in"):
            f, b = rings[key, "f"], rings[key, "b"]
            bm.faces.new((f[i], f[j], b[j], b[i]))
        for side in ("f", "b"):
            o, inner = rings["out", side], rings["in", side]
            bm.faces.new((o[i], o[j], inner[j], inner[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return build._mesh_object("belt", bm, (0.0, 0.0, 0.0), mat, None)


def frustum(name, half_bottom, half_top, height, location, mat):
    """정사각 단면의 각뿔대(호퍼). location은 아랫면 중심."""
    bm = bmesh.new()
    s = math.sqrt(2)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=4,
                          radius1=half_bottom * s, radius2=half_top * s, depth=height)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 4, 3, "Z"))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((0, 0, height / 2)))
    return build._mesh_object(name, bm, location, mat, None)


def roller(index, x, roller_mat, mark_mat):
    name = f"roller_{index:02d}"
    loc = (x, 0.0, ROLLER_AXIS_Z)
    body = build.cylinder(f"{name}_body", ROLLER_BODY_RADIUS, ROLLER_LENGTH, loc, roller_mat, axis="Y")
    shaft = build.cylinder(f"{name}_shaft", SHAFT_RADIUS, SHAFT_LENGTH, loc, roller_mat, axis="Y", vertices=12)
    marks = []
    for sign in (-1, 1):
        y = sign * (ROLLER_LENGTH / 2 + MARK_SIZE[1] / 2)
        marks.append(build.box(f"{name}_mark{sign:+d}", MARK_SIZE, (x, y, ROLLER_AXIS_Z), mark_mat))
    return build.join(name, [body, shaft] + marks)


def frame(mat):
    parts = []
    z_rail = RAIL_Z
    for sign in (-1, 1):
        y = (sign * RAIL_Y - RAIL_THICKNESS / 2, sign * RAIL_Y + RAIL_THICKNESS / 2)
        parts.append(span_box("rail", (c.BELT_START_X, c.BELT_END_X), y, z_rail, mat))
        yl = (sign * RAIL_Y - LEG_SIZE / 2, sign * RAIL_Y + LEG_SIZE / 2)
        parts.append(span_box("brace_x", (LEG_XS[0], LEG_XS[-1]), yl, BRACE_Z, mat))
        for x in LEG_XS:
            xl = (x - LEG_SIZE / 2, x + LEG_SIZE / 2)
            parts.append(span_box("leg", xl, yl, (FOOT_HEIGHT, z_rail[0]), mat))
            parts.append(span_box("foot", (x - FOOT_SIZE / 2, x + FOOT_SIZE / 2),
                                  (sign * RAIL_Y - FOOT_SIZE / 2, sign * RAIL_Y + FOOT_SIZE / 2),
                                  (0.0, FOOT_HEIGHT), mat))
    for x in LEG_XS:
        parts.append(span_box("brace_y", (x - LEG_SIZE / 2, x + LEG_SIZE / 2),
                              (-RAIL_Y + LEG_SIZE / 2, RAIL_Y - LEG_SIZE / 2), BRACE_Z, mat))
    return build.join("frame", parts)


def tunnel(sign, mat):
    """벨트 끝(sign -1: 시작, +1: 끝)을 덮는 터널: 옆벽 두 개와 윗판."""
    x = sorted((sign * TUNNEL_X[0], sign * TUNNEL_X[1]))
    parts = []
    for side in (-1, 1):
        y = sorted((side * TUNNEL_WALL_Y[0], side * TUNNEL_WALL_Y[1]))
        parts.append(span_box("tunnel_wall", x, y, TUNNEL_Z, mat))
    parts.append(span_box("tunnel_top", x, (-TUNNEL_WALL_Y[1], TUNNEL_WALL_Y[1]),
                          (TUNNEL_Z[1] - TUNNEL_TOP_THICKNESS, TUNNEL_Z[1]), mat))
    return parts


def feeder(frame_mat, dark_mat):
    parts = tunnel(-1, frame_mat)
    cx = -(TUNNEL_X[0] + TUNNEL_X[1]) / 2
    parts.append(frustum("hopper", HOPPER_HALF[0], HOPPER_HALF[1], HOPPER_HEIGHT,
                         (cx, 0.0, TUNNEL_Z[1]), dark_mat))
    return build.join("feeder", parts)


def outlet(frame_mat, dark_mat):
    parts = tunnel(1, frame_mat)
    x = TUNNEL_X
    y = (-BIN_HALF_Y, BIN_HALF_Y)
    parts.append(span_box("bin_floor", x, y, (0.0, BIN_WALL), dark_mat))
    for side in (-1, 1):
        wy = sorted((side * BIN_HALF_Y, side * (BIN_HALF_Y - BIN_WALL)))
        parts.append(span_box("bin_side", x, wy, (0.0, BIN_HEIGHT), dark_mat))
    parts.append(span_box("bin_end_in", (x[0], x[0] + BIN_WALL), y, (0.0, BIN_HEIGHT), dark_mat))
    parts.append(span_box("bin_end_out", (x[1] - BIN_WALL, x[1]), y, (0.0, BIN_HEIGHT), dark_mat))
    return build.join("outlet", parts)


def make_model():
    build.reset_scene()
    frame_mat = build.material("mat_frame")
    belt_mat = build.material("mat_belt")
    roller_mat = build.material("mat_roller")
    dark_mat = build.material("mat_dark")

    root = build.empty(NAME, (0.0, 0.0, 0.0))

    belt_loop(belt_mat)
    for i in range(ROLLER_COUNT):
        roller(i, c.BELT_START_X + i * ROLLER_PITCH, roller_mat, dark_mat)
    frame(frame_mat)
    feeder(frame_mat, dark_mat)
    outlet(frame_mat, dark_mat)

    for name, pos in c.ANCHORS[NAME].items():
        build.empty(name, pos)

    build.finalize(root)
    return root


def main():
    if abs(c.BELT_START_X + (ROLLER_COUNT - 1) * ROLLER_PITCH - c.BELT_END_X) > 1e-9:
        raise ValueError("롤러 간격이 벨트 길이를 나누지 않는다")
    make_model()
    for path in (build.export_glb(NAME), build.render_preview(NAME)):
        print(f"conveyor: wrote {path}")


if __name__ == "__main__":
    build.run(main)
