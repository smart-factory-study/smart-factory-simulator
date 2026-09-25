"""연마·세정 장비 모델 (ASSET_PLAN 4절, ASSET-3). 벨트를 가로지르는 문형 장비다.

    blender --background --factory-startup --python blender/scripts/polisher.py [-- --out <폴더>]

결과: exports/polisher.glb, renders/polisher.png (`--out`이 있으면 그 폴더).

좌표 (Blender, Z-up, m): 원점 = 바닥 중심. web은 루트를 컨베이어의 `mount_polisher`(벨트 시작에서
POLISHER_OFFSET 1.0 m, 벨트 폭 중앙, 바닥)에 놓는다. 그래서 x는 벨트 진행 방향, y = 0이 벨트 폭 중앙이다.
벨트와 그 부품은 |y| <= 0.255 m 안에 있으므로 장비의 바닥 부품은 그 밖에 선다(바닥 연결대만 벨트 아래 바닥을 지난다).

부품과 치수:
- 고정부(`base`, mat_frame + mat_dark, 움직이지 않는다. body 밖, 루트의 직접 자식. D3):
  받침판 두 개(y = ±0.34, x -0.20~0.20, 두께 0.02), 바닥 연결대(벨트 아래 바닥, x ±0.03, 높이 0.04),
  다리 두 개(0.06 m 각재, z 0.02~0.55), 다리 윗판(z 0.55~0.57), 방진 패드(mat_dark, z 0.57~0.59).
- `body`(mat_frame + mat_dark + mat_roller, 진동으로 흔들린다. D3): 방진 패드 위(z 0.59부터)만.
  기둥 두 개(y = ±0.34, z 0.59~1.08), 가로보(x ±0.05, y ±0.38, z 1.08~1.16),
  모터 하우징(가로보 위 0.16 × 0.16 × 0.14 m, z 1.16~1.30)과 모터(mat_dark 원기둥 r 0.06, z 1.30~1.42),
  하우징 앞면(-Y)의 진동 센서 블록(mat_dark), 세정 노즐(하류 x = 0.16: 가로보에서 나온 팔 두 개,
  내림 봉, 벨트 폭 방향 배관 r 0.015 z 0.95, 아래를 향한 노즐 4개 z 0.905~0.935, mat_dark).
  body의 원점은 가로보 중심 (0, 0, 1.12)이다. body의 가장 낮은 점은 z 0.59 > 0이다(바닥에 닿지 않는다).
- `rotor`(회전 연마 헤드, mat_accent + mat_dark + mat_roller, body의 자식): 축은 Blender Z(수직, glTF Y),
  원점은 축 위 (0, 0, 0.85)이고 메시는 축에 대해 대칭이다(ASSET_PLAN 3.4절 6번).
  연마 패드(mat_dark, r 0.10, z 0.83~0.84), 헤드 원판(mat_accent, r 0.11, z 0.84~0.885),
  테두리 표시 돌기 두 개(mat_dark, x = ±0.12), 윗면 지름 방향 표시 막대(mat_dark),
  스핀들(mat_roller, r 0.018, z 0.885~1.08). 표시는 무늬 없는 원판이 돌아도 보이지 않기 때문에 둔다.
  패드 바닥 0.83은 칩 윗면(BELT_TOP_HEIGHT 0.80 + 칩 두께 0.012)보다 1.8 cm 위다.

web이 찾는 노드 (ASSET_PLAN 2.3절, contract.NODES["polisher"]):
- `polisher`: 루트(Empty), 원점. `mount_polisher`에 배치하고 움직이지 않는다
- `body`: Mesh. 루트의 자식. position에 흔들림 오프셋을 더한다(07-web 6절)
- `rotor`: Mesh. `body`의 자식. 로컬 Y(glTF) 축으로 회전
- `sensor_motor01` (0, -0.095, 1.23): Empty. `body`의 자식. 하우징 앞면 센서 블록의 바깥 면 중심.
  화면 라벨 "motor01 · 진동 센서" 위치
그 밖의 노드(`base`)의 이름은 약속이 아니다.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "_lib"))

from mathutils import Matrix  # noqa: E402

import build  # noqa: E402
import contract as c  # noqa: E402

NAME = "polisher"

# 고정부
SIDE_Y = 0.34  # 다리·기둥 중심의 |y|
FOOT_X = (-0.20, 0.20)
FOOT_HALF_Y = 0.07
FOOT_HEIGHT = 0.02
TIE_HALF_X = 0.03
TIE_HEIGHT = 0.04
LEG_SIZE = 0.06
LEG_TOP = 0.55
CAP_HALF = 0.05
CAP_Z = (0.55, 0.57)
PAD_HALF = 0.04
PAD_Z = (0.57, 0.59)

# body
BODY_BOTTOM = PAD_Z[1]
BEAM_HALF_X = 0.05
BEAM_HALF_Y = 0.38
BEAM_Z = (1.08, 1.16)
POST_HALF = 0.035
HOUSING_HALF = 0.08
HOUSING_Z = (1.16, 1.30)
MOTOR_RADIUS = 0.06
MOTOR_Z = (1.30, 1.42)
SENSOR_SIZE = (0.03, 0.015, 0.03)
SENSOR_Z = 1.23
NOZZLE_X = 0.16
PIPE_RADIUS = 0.015
PIPE_Z = 0.95
PIPE_LENGTH = 0.30
ARM_Y = 0.12
ARM_Z = (1.09, 1.11)
ROD_RADIUS = 0.008
NOZZLE_RADIUS = 0.008
NOZZLE_Z = (0.905, 0.935)
NOZZLE_YS = (-0.105, -0.035, 0.035, 0.105)

# rotor
ROTOR_AXIS_Z = 0.85
PAD_RADIUS = 0.10
PAD_DISC_Z = (0.83, 0.84)
HEAD_RADIUS = 0.11
HEAD_Z = (0.84, 0.885)
LUG_SIZE = (0.02, 0.04, 0.035)
BAR_SIZE = (0.20, 0.025, 0.006)
SPINDLE_RADIUS = 0.018
SPINDLE_Z = (HEAD_Z[1], BEAM_Z[0])


def span_box(name, x, y, z, mat, parent=None):
    """두 점 범위 (x0, x1), (y0, y1), (z0, z1)로 정한 상자."""
    size = (x[1] - x[0], y[1] - y[0], z[1] - z[0])
    center = ((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2)
    return build.box(name, size, center, mat, parent)


def z_cylinder(name, radius, z, mat, x=0.0, y=0.0, vertices=c.CURVE_VERTICES):
    """축이 Blender Z인 원기둥. z = (아래, 위)."""
    return build.cylinder(name, radius, z[1] - z[0], (x, y, (z[0] + z[1]) / 2), mat, axis="Z", vertices=vertices)


def base(frame_mat, dark_mat):
    """바닥 고정부. body 밖에 둔다(D3)."""
    parts = []
    for sign in (-1, 1):
        y = sign * SIDE_Y
        parts.append(span_box("foot", FOOT_X, (y - FOOT_HALF_Y, y + FOOT_HALF_Y), (0.0, FOOT_HEIGHT), frame_mat))
        parts.append(span_box("leg", (-LEG_SIZE / 2, LEG_SIZE / 2), (y - LEG_SIZE / 2, y + LEG_SIZE / 2),
                              (FOOT_HEIGHT, LEG_TOP), frame_mat))
        parts.append(span_box("cap", (-CAP_HALF, CAP_HALF), (y - CAP_HALF, y + CAP_HALF), CAP_Z, frame_mat))
        parts.append(span_box("damper", (-PAD_HALF, PAD_HALF), (y - PAD_HALF, y + PAD_HALF), PAD_Z, dark_mat))
    parts.append(span_box("tie", (-TIE_HALF_X, TIE_HALF_X), (-SIDE_Y, SIDE_Y), (0.0, TIE_HEIGHT), frame_mat))
    return build.join("base", parts)


def body(frame_mat, dark_mat, roller_mat):
    """흔들리는 부분: 문형 프레임, 모터 하우징, 세정 노즐. 첫 부품(가로보)의 원점이 body의 원점이다."""
    parts = [span_box("beam", (-BEAM_HALF_X, BEAM_HALF_X), (-BEAM_HALF_Y, BEAM_HALF_Y), BEAM_Z, frame_mat)]
    for sign in (-1, 1):
        y = sign * SIDE_Y
        parts.append(span_box("post", (-POST_HALF, POST_HALF), (y - POST_HALF, y + POST_HALF),
                              (BODY_BOTTOM, BEAM_Z[0]), frame_mat))
    parts.append(span_box("housing", (-HOUSING_HALF, HOUSING_HALF), (-HOUSING_HALF, HOUSING_HALF),
                          HOUSING_Z, frame_mat))
    parts.append(z_cylinder("motor", MOTOR_RADIUS, MOTOR_Z, dark_mat))
    parts.append(z_cylinder("motor_cap", MOTOR_RADIUS * 0.5, (MOTOR_Z[1], MOTOR_Z[1] + 0.02), roller_mat))
    sy = -HOUSING_HALF - SENSOR_SIZE[1] / 2
    parts.append(build.box("sensor", SENSOR_SIZE, (0.0, sy, SENSOR_Z), dark_mat))
    # 세정 노즐: 가로보 하류 면에서 나온 팔 → 내림 봉 → 벨트 폭 방향 배관 → 아래를 향한 노즐
    for sign in (-1, 1):
        y = sign * ARM_Y
        parts.append(span_box("nozzle_arm", (BEAM_HALF_X, NOZZLE_X + ROD_RADIUS), (y - 0.01, y + 0.01),
                              ARM_Z, frame_mat))
        parts.append(z_cylinder("nozzle_rod", ROD_RADIUS, (PIPE_Z, ARM_Z[0]), roller_mat, x=NOZZLE_X, y=y,
                                vertices=12))
    parts.append(build.cylinder("nozzle_pipe", PIPE_RADIUS, PIPE_LENGTH, (NOZZLE_X, 0.0, PIPE_Z), roller_mat,
                                axis="Y", vertices=16))
    for y in NOZZLE_YS:
        parts.append(z_cylinder("nozzle", NOZZLE_RADIUS, NOZZLE_Z, dark_mat, x=NOZZLE_X, y=y, vertices=12))
    return build.join("body", parts)


def rotor(parent, accent_mat, dark_mat, roller_mat):
    """회전 연마 헤드. 첫 부품(헤드 원판)의 원점이 회전축 위(0, 0, ROTOR_AXIS_Z)에 있다."""
    axis = (0.0, 0.0, ROTOR_AXIS_Z)
    head = build.cylinder("head", HEAD_RADIUS, HEAD_Z[1] - HEAD_Z[0], axis, accent_mat, axis="Z")
    # 원판을 축 원점에 만든 뒤 제자리(z 범위)로 올린다. 원점은 축 위에 남는다.
    head.data.transform(Matrix.Translation((0.0, 0.0, (HEAD_Z[0] + HEAD_Z[1]) / 2 - ROTOR_AXIS_Z)))
    parts = [head]
    parts.append(z_cylinder("pad", PAD_RADIUS, PAD_DISC_Z, dark_mat))
    for sign in (-1, 1):
        x = sign * (HEAD_RADIUS + LUG_SIZE[0] / 2 - 0.002)
        parts.append(build.box("lug", LUG_SIZE, (x, 0.0, (HEAD_Z[0] + HEAD_Z[1]) / 2), dark_mat))
    parts.append(build.box("mark", BAR_SIZE, (0.0, 0.0, HEAD_Z[1] + BAR_SIZE[2] / 2), dark_mat))
    parts.append(z_cylinder("spindle", SPINDLE_RADIUS, SPINDLE_Z, roller_mat, vertices=16))
    obj = build.join("rotor", parts)
    build._attach(obj, axis, parent)
    return obj


def make_model():
    build.reset_scene()
    frame_mat = build.material("mat_frame")
    roller_mat = build.material("mat_roller")
    accent_mat = build.material("mat_accent")
    dark_mat = build.material("mat_dark")

    root = build.empty(NAME, (0.0, 0.0, 0.0))
    base(frame_mat, dark_mat)
    body_obj = body(frame_mat, dark_mat, roller_mat)
    rotor(body_obj, accent_mat, dark_mat, roller_mat)
    sensor_y = -HOUSING_HALF - SENSOR_SIZE[1]
    build.empty("sensor_motor01", (0.0, sensor_y, SENSOR_Z), parent=body_obj)

    build.finalize(root)
    return root


def main():
    if PAD_DISC_Z[0] <= c.BELT_TOP_HEIGHT + c.CHIP_SIZE[2]:
        raise ValueError("연마 패드가 칩 윗면보다 낮다")
    if SIDE_Y - LEG_SIZE / 2 <= c.BELT_WIDTH / 2 + 0.105:
        raise ValueError("다리가 컨베이어 폭 안에 들어온다")
    make_model()
    for path in (build.export_glb(NAME), build.render_preview(NAME)):
        print(f"polisher: wrote {path}")


if __name__ == "__main__":
    build.run(main)
