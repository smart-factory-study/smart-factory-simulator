"""도구 확인용 시험 모델 (ASSET_PLAN 3절, ASSET-1).

build.py와 check_glb.py가 실제 모델에 쓰기 전에 제대로 동작하는지 확인한다.
결과는 `--out` 폴더(없으면 임시 폴더 아래 asset-selftest)에만 쓴다. exports/와 renders/에는 쓰지 않는다.

    blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out <폴더>

만드는 파일:
- selftest.glb, selftest.png: 시험 모델. `check_glb.py selftest --glb`가 통과해야 한다.
- selftest_missing_node.glb: 노드 `st_point`를 뺐다. `check_glb.py selftest --glb`가 실패해야 한다.
- selftest_moved_vertex.glb: `st_base`의 정점 하나를 -X로 1 mm 옮겼다(바운딩 박스·삼각형 수·노드 목록은 같다).
- selftest_changed_material.glb: `mat_accent`의 Roughness를 0.5에서 0.6으로 바꿨다.
  마지막 두 파일은 `check_glb.py --same selftest.glb <변형>`이 다르다고 판정해야 한다.

부품과 노드(contract.NODES["selftest"]):
- selftest: 루트(Empty), 원점
- st_base: 받침 0.6 × 0.4 × 0.1 m. 단위 상자에 object scale을 준 뒤 finalize가 적용한다
- st_body: 몸체 0.2 m 정육면체, 받침 위
- st_rotor: st_body의 자식. 반지름 0.08 m 원판, 회전축 Blender Z(glTF Y)가 원점을 지난다.
  Blender Y축 원기둥에 X축 -90° object 회전을 준 뒤 finalize가 적용한다
- st_roller_00: 반지름 0.05 m 롤러, 회전축 Blender Y(glTF -Z), 축 높이 0.3 m.
  Z축 원기둥에 X축 90° object 회전을 준 뒤 finalize가 적용한다
- st_point: Empty, (0.2, 0, 0.5)
"""

import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402

import build  # noqa: E402
import contract  # noqa: E402

NAME = "selftest"


def make_model():
    """빈 씬에 시험 모델을 만들고 finalize까지 한다. 루트를 돌려준다."""
    build.reset_scene()
    frame = build.material("mat_frame")
    accent = build.material("mat_accent")
    roller_mat = build.material("mat_roller")

    root = build.empty(NAME, (0.0, 0.0, 0.0))

    base = build.box("st_base", (1.0, 1.0, 1.0), (0.0, 0.0, 0.05), frame)
    base.scale = (0.6, 0.4, 0.1)

    body = build.box("st_body", (0.2, 0.2, 0.2), (0.0, 0.0, 0.2), frame)

    rotor = build.cylinder("st_rotor", 0.08, 0.04, (0.0, 0.0, 0.32), accent, axis="Y", parent=body)
    rotor.rotation_euler = (math.radians(-90), 0.0, 0.0)

    roller = build.cylinder("st_roller_00", 0.05, 0.3, (-0.2, 0.0, 0.3), roller_mat, axis="Z")
    roller.rotation_euler = (math.radians(90), 0.0, 0.0)

    anchor = contract.ANCHORS[NAME]["st_point"]
    build.empty("st_point", anchor)

    build.finalize(root)
    return root


def move_one_vertex(obj_name, dx):
    """객체의 (x, y, z)가 가장 큰 꼭짓점 하나를 X로 dx만큼 옮긴다."""
    mesh = bpy.data.objects[obj_name].data
    v = max(mesh.vertices, key=lambda v: (v.co.x, v.co.y, v.co.z))
    v.co.x += dx
    mesh.update()


def set_roughness(mat_name, value):
    mat = bpy.data.materials[mat_name]
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = value
    mat.roughness = value


def main():
    out = build.out_dir()
    if out is None:
        out = Path(tempfile.gettempdir()).resolve() / "asset-selftest"
    for forbidden in (build.EXPORTS_DIR, build.RENDERS_DIR):
        if out == forbidden.resolve() or forbidden.resolve() in out.parents:
            raise SystemExit(f"selftest는 {forbidden}에 쓰지 않는다: --out {out}")
    out.mkdir(parents=True, exist_ok=True)

    make_model()
    written = [build.export_glb(NAME, out), build.render_preview(NAME, out)]

    make_model()
    bpy.data.objects.remove(bpy.data.objects["st_point"], do_unlink=True)
    written.append(build.export_glb(f"{NAME}_missing_node", out))

    make_model()
    move_one_vertex("st_base", -0.001)
    written.append(build.export_glb(f"{NAME}_moved_vertex", out))

    make_model()
    set_roughness("mat_accent", 0.6)
    written.append(build.export_glb(f"{NAME}_changed_material", out))

    for path in written:
        print(f"selftest: wrote {path}")


if __name__ == "__main__":
    build.run(main)
