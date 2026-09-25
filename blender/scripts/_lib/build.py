"""모델 스크립트의 공용 함수 (ASSET_PLAN 3.1·3.2절). Blender 안에서만 import한다.

모델 스크립트는 첫머리에서 자기 폴더(`blender/scripts`)와 `_lib`을 sys.path에 넣고 import한다:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent / "_lib"))
    import build, contract

출력 경로는 이 파일 위치 기준이다(현재 작업 폴더에 의존하지 않는다).
`blender ... --python <script> -- --out <폴더>`로 실행하면 GLB와 PNG를 그 폴더에 쓴다.
"""

import argparse
import math
import sys
import traceback
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

import contract

LIB_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = LIB_DIR.parent
BLENDER_DIR = SCRIPTS_DIR.parent
EXPORTS_DIR = BLENDER_DIR / "exports"
RENDERS_DIR = BLENDER_DIR / "renders"

# 미리보기 카메라의 고정 방향(모델 중심에서 카메라 쪽, Blender 좌표): 앞(-Y)·오른쪽(+X)·위에서 본 3/4 시점
PREVIEW_DIRECTION = (1.0, -1.6, 1.1)
PREVIEW_LENS_MM = 50.0
PREVIEW_MARGIN = 1.08


# ---------------------------------------------------------------------------
# 인자와 경로
# ---------------------------------------------------------------------------

def parse_args(argv=None):
    """`--` 뒤의 인자를 읽는다. 현재는 `--out <폴더>` 하나."""
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="blender ... --python <script> --")
    parser.add_argument("--out", type=Path, default=None,
                        help="GLB와 PNG를 쓸 폴더. 없으면 blender/exports와 blender/renders")
    return parser.parse_args(argv)


def out_dir():
    """`--out` 인자의 폴더(절대 경로) 또는 None."""
    out = parse_args().out
    return out.resolve() if out is not None else None


def glb_path(name, out=None):
    out = out if out is not None else out_dir()
    return (out if out is not None else EXPORTS_DIR) / f"{name}.glb"


def png_path(name, out=None):
    out = out if out is not None else out_dir()
    return (out if out is not None else RENDERS_DIR) / f"{name}.png"


def run(main):
    """모델 스크립트의 main을 실행한다. 예외가 나면 traceback을 찍고 종료 코드 1로 끝낸다.

    `blender --background --python`은 스크립트 예외에도 종료 코드 0으로 끝나므로,
    명령줄 검사가 실패를 알 수 있게 직접 종료 코드를 정한다.
    """
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        sys.exit(1)


# ---------------------------------------------------------------------------
# 3.2 공용 함수
# ---------------------------------------------------------------------------

def reset_scene():
    """모든 객체·메시·재질·Empty를 지우고 단위를 미터로 둔다."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for datablocks in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras,
                       bpy.data.lights, bpy.data.curves, bpy.data.images, bpy.data.textures):
        for block in list(datablocks):
            datablocks.remove(block)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    units = bpy.context.scene.unit_settings
    units.system = "METRIC"
    units.scale_length = 1.0
    units.length_unit = "METERS"


def material(name):
    """contract.PALETTE의 재질을 Principled BSDF로 만든다. 이미 있으면 재사용한다.

    Workbench 미리보기가 같은 색을 쓰도록 Viewport Display 값도 같게 둔다.
    """
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    rgba, metallic, roughness = contract.palette_linear(name)
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:  # 이전 버전 호환
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = rgba
    mat.metallic = metallic
    mat.roughness = roughness
    return mat


def finalize(root):
    """모든 객체의 rotation·scale을 메시에 적용하고, 부모가 없는 객체를 root 아래로 묶는다.

    적용은 객체 원점(월드 위치)을 그대로 두고 회전·크기만 메시 데이터에 굽는다.
    그래서 회전 노드(rotor, roller_*)의 원점은 모델 스크립트가 둔 회전축 위에 남는다.
    결과: 모든 노드는 translation만 가지고, 월드 위치는 조상 translation의 합이다.
    root는 원점에 있어야 한다.
    """
    if root.matrix_world.to_translation().length > 1e-9:
        raise ValueError(f"root '{root.name}'가 원점에 있지 않다")
    bpy.context.view_layer.update()
    objs = sorted(bpy.data.objects, key=lambda o: o.name)
    world = {o.name: o.matrix_world.copy() for o in objs}
    parents = {o.name: (o.parent if o.parent is not None or o is root else root) for o in objs}

    for o in objs:
        rs = world[o.name].to_3x3().to_4x4()
        if o.type == "MESH" and rs != Matrix.Identity(4):
            if o.data.users > 1:
                o.data = o.data.copy()
            o.data.transform(rs)
            if rs.determinant() < 0:
                o.data.flip_normals()
            o.data.update()

    for o in objs:
        parent = parents[o.name]
        loc = world[o.name].to_translation()
        o.parent = parent
        o.matrix_parent_inverse = Matrix.Identity(4)
        base = world[parent.name].to_translation() if parent is not None else Vector()
        o.matrix_basis = Matrix.Translation(loc - base)
    bpy.context.view_layer.update()


def export_glb(name, out=None):
    """씬 전체를 `<name>.glb`로 내보낸다(`--out`이 없으면 exports/). 쓴 경로를 돌려준다."""
    path = glb_path(name, out)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        check_existing=False,
        export_format="GLB",
        export_yup=True,
        use_selection=False,
        use_visible=False,
        use_renderable=False,
        use_active_collection=False,
        use_active_scene=False,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=False,
        export_draco_mesh_compression_enable=False,
        export_meshopt_compression_enable=False,
        export_apply=False,
        export_texcoords=False,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_morph=False,
        export_skins=False,
        will_save_settings=False,
    )
    return path


def render_preview(name, out=None):
    """고정된 3/4 시점 카메라와 조명을 임시로 두고 `<name>.png`를 렌더한다(`--out`이 없으면 renders/).

    내보내기 뒤에 호출한다. 추가한 카메라·조명은 렌더 뒤 지운다. 쓴 경로를 돌려준다.
    """
    path = png_path(name, out)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    bpy.context.view_layer.update()

    lo, hi = _world_bounds()
    center = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 0.05)

    cam_data = bpy.data.cameras.new("_preview_camera")
    cam_data.lens = PREVIEW_LENS_MM
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 0.01
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new("_preview_camera", cam_data)
    scene.collection.objects.link(cam)

    width, height = contract.PREVIEW_SIZE
    half_w = math.atan(cam_data.sensor_width / 2 / cam_data.lens)
    half_h = math.atan(math.tan(half_w) * height / width)
    distance = radius / math.sin(min(half_w, half_h)) * PREVIEW_MARGIN
    direction = Vector(PREVIEW_DIRECTION).normalized()
    cam.location = center + direction * distance
    cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    cam_data.clip_end = distance + radius * 4

    light_data = bpy.data.lights.new("_preview_light", type="SUN")
    light = bpy.data.objects.new("_preview_light", light_data)
    light.rotation_euler = (math.radians(40), 0.0, math.radians(30))
    scene.collection.objects.link(light)

    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 90
    # PNG 메타데이터(날짜, 렌더 시간 등)를 넣지 않는다. 넣으면 같은 모델도 실행마다 파일이 달라진다.
    for attr in dir(scene.render):
        if attr.startswith("use_stamp"):
            setattr(scene.render, attr, False)
    scene.render.filepath = str(path)
    try:
        bpy.ops.render.render(write_still=True)
    finally:
        scene.camera = None
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cam_data)
        bpy.data.objects.remove(light, do_unlink=True)
        bpy.data.lights.remove(light_data)
    return path


# ---------------------------------------------------------------------------
# 형상 도우미 (모델 스크립트가 같은 코드를 복사하지 않도록)
# ---------------------------------------------------------------------------

def empty(name, location, parent=None):
    """메시 없는 이름 붙은 노드(glTF에서 메시 없는 노드). 위치만 의미를 가진다."""
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.05
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    _attach(obj, location, parent)
    return obj


def box(name, size, location, mat, parent=None):
    """원점이 상자 중심인 직육면체. size = (x, y, z), location은 월드 위치."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    return _mesh_object(name, bm, location, mat, parent)


def cylinder(name, radius, depth, location, mat, axis="Z", vertices=contract.CURVE_VERTICES, parent=None):
    """원점이 축 중심인 원기둥. axis는 Blender 축 "X", "Y", "Z"."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=vertices,
                          radius1=radius, radius2=radius, depth=depth)
    if axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
    elif axis == "Y":
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
    elif axis != "Z":
        raise ValueError(f"axis는 X, Y, Z 중 하나: {axis}")
    return _mesh_object(name, bm, location, mat, parent)


def join(name, objs):
    """메시 객체들을 첫 객체 하나로 합친다. 원점과 부모는 첫 객체의 것을 유지하고, 재질은 모두 옮긴다.

    회전 노드(roller_*, rotor)는 원점이 축 위인 부품을 첫 객체로 넘긴다. 합친 객체를 돌려준다.
    """
    first, rest = objs[0], list(objs[1:])
    for o in objs:
        if o.type != "MESH":
            raise ValueError(f"join은 메시만 합친다: {o.name}")
    if rest:
        bpy.context.view_layer.update()
        with bpy.context.temp_override(active_object=first, object=first,
                                       selected_objects=list(objs), selected_editable_objects=list(objs)):
            bpy.ops.object.join()
    first.name = name
    first.data.name = name
    return first


def _mesh_object(name, bm, location, mat, parent):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    _attach(obj, location, parent)
    return obj


def _attach(obj, location, parent):
    """parent가 있으면 월드 위치 location을 유지한 채 그 아래에 둔다."""
    if parent is None:
        return
    bpy.context.view_layer.update()
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = Vector(location) - parent.matrix_world.to_translation()


def _world_bounds():
    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    found = False
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        for v in obj.data.vertices:
            p = obj.matrix_world @ v.co
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
            found = True
    if not found:
        return Vector((-0.5, -0.5, 0.0)), Vector((0.5, 0.5, 1.0))
    return lo, hi
