"""전체 라인 조립 미리보기 (ASSET_PLAN 3.3절, ASSET-5). 모델을 새로 만들지 않는다.

    blender --background --factory-startup --python blender/scripts/line_preview.py [-- --out <폴더>]

결과: renders/line.png (`--out`이 있으면 그 폴더). GLB는 내보내지 않는다.

web이 하게 될 배치(ASSET_PLAN 2.2절)를 Blender에서 먼저 흉내 낸다.
- exports/의 conveyor.glb, polisher.glb, inspection_camera.glb를 glTF importer로 불러온다.
- conveyor 루트는 원점에 두고, polisher·inspection_camera 루트를 conveyor의 `mount_polisher`,
  `mount_camera` 월드 위치로 옮긴다. 배치 좌표를 이 스크립트에 따로 적지 않는다.
- 칩 자리에 CHIP_SIZE(길이 × 폭 × 두께) 상자를 `belt_start`부터 벨트 진행(+X) 방향으로 0.30 m 간격
  (2초 간격 투입 × 0.15 m/s)으로 벨트 끝 전까지 놓는다. 크기 비례를 보는 임시 상자이며 내보내지 않는다.
  첫 상자(belt_start)는 투입부 터널 안이라 가려진다.

미리보기 카메라: 라인은 길고 가늘어서 모델 미리보기의 바운딩 구 맞춤으로는 화면의 일부만 찬다.
그래서 앞(-Y)·오른쪽(+X)·위에서 라인을 비스듬히 보고, 바운딩 박스가 화면에 꽉 차도록 맞춘다
(`build.render_preview(..., fit="box")`). 렌더 설정(Workbench, 1280 × 800, 메타데이터 없음)은 모델과 같다.

glTF importer는 재질을 Principled BSDF로만 만든다. Workbench는 Viewport Display 색을 쓰므로
불러온 재질의 Base Color·Metallic·Roughness를 표시 값으로 옮긴다(`build.material()`과 같은 방식).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "_lib"))

import bpy  # noqa: E402

import build  # noqa: E402
import contract as c  # noqa: E402

NAME = "line"
MODELS = ("conveyor", "polisher", "inspection_camera")
MOUNTS = {"polisher": "mount_polisher", "inspection_camera": "mount_camera"}
CHIP_PITCH = 0.30  # 2초 간격 투입 × BELT_SPEED_MPS 0.15 m/s (ASSET_PLAN 2.1절)
CHIP_MATERIAL = "mat_dark"  # web의 어두운 몰드 색에 가까운 팔레트 색. 미리보기 전용
# 앞(-Y)에서 조금 오른쪽(+X), 위에서 본다. 라인이 화면 가로로 길게 놓인다.
LINE_DIRECTION = (0.55, -1.6, 1.05)


def import_model(model):
    """exports/<model>.glb를 불러와 루트 객체를 돌려준다. 이름이 겹치면 실패한다."""
    path = build.EXPORTS_DIR / f"{model}.glb"
    if not path.is_file():
        raise FileNotFoundError(f"{path}가 없다. blender/scripts/{model}.py를 먼저 실행한다")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    added = [o for o in bpy.data.objects if o not in before]
    roots = [o for o in added if o.parent is None]
    if len(roots) != 1 or roots[0].name != model:
        raise ValueError(f"{model}.glb의 최상위 노드가 '{model}' 하나가 아니다: {sorted(o.name for o in roots)}")
    return roots[0]


def world_location(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise KeyError(f"노드 '{name}'가 없다")
    return obj.matrix_world.to_translation()


def show_material_colors():
    """불러온 재질의 Principled BSDF 값을 Workbench가 쓰는 Viewport Display 값으로 옮긴다."""
    for mat in bpy.data.materials:
        if mat.node_tree is None:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        mat.diffuse_color = tuple(bsdf.inputs["Base Color"].default_value)
        mat.metallic = bsdf.inputs["Metallic"].default_value
        mat.roughness = bsdf.inputs["Roughness"].default_value


def place_chips():
    """belt_start부터 CHIP_PITCH 간격으로 칩 자리 상자를 놓는다. 놓은 수를 돌려준다."""
    start = world_location("belt_start")
    end = world_location("belt_end")
    length, width, thickness = c.CHIP_SIZE
    mat = build.material(CHIP_MATERIAL)
    count = 0
    while start.x + count * CHIP_PITCH < end.x - 1e-9:
        x = start.x + count * CHIP_PITCH
        build.box(f"_chip_{count:02d}", (length, width, thickness),
                  (x, start.y, start.z + thickness / 2), mat)
        count += 1
    return count


def main():
    build.reset_scene()
    roots = {model: import_model(model) for model in MODELS}
    bpy.context.view_layer.update()
    for model, mount in MOUNTS.items():
        roots[model].location = world_location(mount)
    bpy.context.view_layer.update()
    show_material_colors()
    chips = place_chips()
    path = build.render_preview(NAME, direction=LINE_DIRECTION, fit="box")
    print(f"line_preview: {chips} chips, wrote {path}")


if __name__ == "__main__":
    build.run(main)
