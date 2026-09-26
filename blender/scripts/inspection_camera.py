"""검사 카메라 모델 (ASSET_PLAN 4절, ASSET-4). 벨트를 가로지르는 문형 기둥에 매단 아래 방향 카메라다.

    blender --background --factory-startup --python blender/scripts/inspection_camera.py [-- --out <폴더>]

결과: exports/inspection_camera.glb, renders/inspection_camera.png (`--out`이 있으면 그 폴더).

외형만 만든다. 촬영은 web의 캡처 카메라가 `capture_origin`에서 아래(월드 −Y, glTF)를 보고 한다(07-web 7절).

좌표 (Blender, Z-up, m): 원점 = 바닥 중심. web은 루트를 컨베이어의 `mount_camera`(벨트 시작에서
INSPECT_OFFSET 2.0 m, 벨트 폭 중앙, 바닥)에 놓는다. 그래서 x는 벨트 진행 방향, y = 0이 벨트 폭 중앙이고,
원점 바로 위가 검사 지점(`inspect_point`)이다. 벨트와 그 부품은 |y| <= 0.255 m 안에 있으므로 기둥과
받침판은 그 밖(|y| >= 0.27)에 선다. 양쪽 기둥을 대칭으로 두어 메시 전체의 수평 중심이 원점에 온다(3.4절 5번).

부품과 치수:
- 기둥(`stand`, mat_frame + mat_dark): 받침판 두 개(y = ±0.34, 0.12 × 0.12 m, 두께 0.02),
  기둥 두 개(0.04 m 각재, z 0.02~1.30), 가로 암(x ±0.02, y ±0.36, z 1.30~1.34),
  암 가운데의 고정 블록(mat_dark, 0.06 × 0.06 m, z 1.26~1.30).
- 카메라(`camera_head`, mat_frame + mat_dark + mat_accent): 고정 블록 아래에 매단다.
  하우징(mat_frame, x 0.10 × y 0.08 m, z 1.152~1.26), 링 조명(mat_accent 원판 r 0.055, z 1.14~1.152),
  렌즈 경통(mat_dark 원기둥 r 0.026, z 1.112~1.14). 렌즈 앞면(경통 아랫면)이 capture_origin 높이다.
  모든 부품이 렌즈 앞면보다 위에 있어 아래를 보는 캡처 카메라에 찍히지 않는다.
- capture_origin 높이: 칩 윗면(BELT_TOP_HEIGHT 0.80 + CHIP_SIZE 두께 0.012 = 0.812) 위 0.30 m
  = z 1.112 (contract.CAPTURE_ORIGIN_Z, D-44 범위 0.20~0.45 m, 10-verification 3.5절 fov 기준값 h = 0.3).

web이 찾는 노드 (ASSET_PLAN 2.3절, contract.NODES["inspection_camera"]):
- `inspection_camera`: 루트(Empty), 원점. `mount_camera`에 배치하고 움직이지 않는다
- `capture_origin` (0, 0, 1.112): Empty. 루트의 자식. 렌즈 앞면 중심. web의 캡처 카메라 위치
그 밖의 노드(`stand`, `camera_head`)의 이름은 약속이 아니다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "_lib"))

import build  # noqa: E402
import contract as c  # noqa: E402

NAME = "inspection_camera"

# 기둥
SIDE_Y = 0.34  # 받침판·기둥 중심의 |y|
FOOT_HALF = 0.06
FOOT_HEIGHT = 0.02
POST_SIZE = 0.04
ARM_HALF_X = 0.02
ARM_HALF_Y = 0.36
ARM_Z = (1.30, 1.34)
CLAMP_HALF = 0.03
CLAMP_Z = (1.26, ARM_Z[0])

# 카메라 (렌즈 앞면 = capture_origin 높이)
LENS_FACE_Z = c.CAPTURE_ORIGIN_Z  # 1.112
LENS_RADIUS = 0.026
RING_RADIUS = 0.055
RING_Z = (1.14, 1.152)
LENS_Z = (LENS_FACE_Z, RING_Z[0])
HOUSING_HALF = (0.05, 0.04)  # x, y
HOUSING_Z = (RING_Z[1], CLAMP_Z[0])


def span_box(name, x, y, z, mat, parent=None):
    """두 점 범위 (x0, x1), (y0, y1), (z0, z1)로 정한 상자."""
    size = (x[1] - x[0], y[1] - y[0], z[1] - z[0])
    center = ((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2)
    return build.box(name, size, center, mat, parent)


def z_cylinder(name, radius, z, mat, x=0.0, y=0.0, vertices=c.CURVE_VERTICES):
    """축이 Blender Z인 원기둥. z = (아래, 위)."""
    return build.cylinder(name, radius, z[1] - z[0], (x, y, (z[0] + z[1]) / 2), mat, axis="Z", vertices=vertices)


def stand(frame_mat, dark_mat):
    """받침판, 기둥 두 개, 가로 암, 고정 블록. 첫 부품(가로 암)의 원점이 stand의 원점이다."""
    parts = [span_box("arm", (-ARM_HALF_X, ARM_HALF_X), (-ARM_HALF_Y, ARM_HALF_Y), ARM_Z, frame_mat)]
    half = POST_SIZE / 2
    for sign in (-1, 1):
        y = sign * SIDE_Y
        parts.append(span_box("foot", (-FOOT_HALF, FOOT_HALF), (y - FOOT_HALF, y + FOOT_HALF),
                              (0.0, FOOT_HEIGHT), frame_mat))
        parts.append(span_box("post", (-half, half), (y - half, y + half), (FOOT_HEIGHT, ARM_Z[0]), frame_mat))
    parts.append(span_box("clamp", (-CLAMP_HALF, CLAMP_HALF), (-CLAMP_HALF, CLAMP_HALF), CLAMP_Z, dark_mat))
    return build.join("stand", parts)


def camera_head(frame_mat, dark_mat, accent_mat):
    """하우징, 링 조명, 렌즈 경통. 첫 부품(하우징)의 원점이 camera_head의 원점이다."""
    hx, hy = HOUSING_HALF
    parts = [span_box("housing", (-hx, hx), (-hy, hy), HOUSING_Z, frame_mat)]
    parts.append(z_cylinder("ring_light", RING_RADIUS, RING_Z, accent_mat))
    parts.append(z_cylinder("lens", LENS_RADIUS, LENS_Z, dark_mat))
    return build.join("camera_head", parts)


def make_model():
    build.reset_scene()
    frame_mat = build.material("mat_frame")
    accent_mat = build.material("mat_accent")
    dark_mat = build.material("mat_dark")

    root = build.empty(NAME, (0.0, 0.0, 0.0))
    stand(frame_mat, dark_mat)
    camera_head(frame_mat, dark_mat, accent_mat)
    build.empty("capture_origin", (0.0, 0.0, LENS_FACE_Z), parent=root)

    build.finalize(root)
    return root


def main():
    low, high = c.CAPTURE_HEIGHT_RANGE
    height = LENS_FACE_Z - (c.BELT_TOP_HEIGHT + c.CHIP_SIZE[2])
    if not low <= height <= high:
        raise ValueError(f"capture_origin이 칩 윗면 위 {height:.3f} m다 (범위 {low}~{high} m, D-44)")
    if SIDE_Y - FOOT_HALF <= 0.255:
        raise ValueError("받침판이 컨베이어 폭 안에 들어온다")
    make_model()
    for path in (build.export_glb(NAME), build.render_preview(NAME)):
        print(f"inspection_camera: wrote {path}")


if __name__ == "__main__":
    build.run(main)
