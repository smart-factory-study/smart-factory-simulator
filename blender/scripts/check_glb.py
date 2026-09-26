#!/usr/bin/env python3
"""GLB 검사 (ASSET_PLAN 3.4절). Blender 없이 표준 라이브러리만으로 GLB 안의 glTF 데이터를 읽는다.

사용:
    python3 blender/scripts/check_glb.py <model> [--glb <경로>]
        3.4절 검사 1~8번을 하고 9번 요약을 JSON으로 낸다. --glb가 없으면 blender/exports/<model>.glb.
    python3 blender/scripts/check_glb.py --same <A.glb> <B.glb>
        재현성 판정(ASSET_PLAN 3.5절, D-32, D-43). sha256이 같으면 통과(rule "sha256").
        다르면 정규화 비교(rule "normalized"): glTF JSON을 인덱스 대신 이름·내용으로 풀고 키를 정렬해
        노드 계층·transform·재질을 비교하고, 메시 데이터는 accessor별 sha256으로 비교한다.
    python3 blender/scripts/check_glb.py --assembly
        exports의 conveyor와 inspection_camera를 web처럼 배치한다(카메라 루트 = mount_camera).
        capture_origin의 수평 위치가 inspect_point와 1 mm 안이고, 칩 윗면(벨트 윗면 + CHIP_SIZE 두께)
        위 높이가 0.20~0.45 m인지 본다(D-44). JSON에 capture_offset_xz_m, capture_height_above_chip_m.

stdout에는 JSON 하나만 쓴다. 사람이 읽는 로그는 stderr로 간다.
종료 코드: 0 통과, 1 실패, 2 사용법·파일 오류.
좌표는 glTF 기준(Y-up)이다. Blender (x, y, z)는 glTF (x, z, -y)다.
"""

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR / "_lib"))

import contract  # noqa: E402

EXPORTS_DIR = SCRIPTS_DIR.parent / "exports"

GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

COMPONENT_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
TRIANGLES_MODE = 4


class GlbError(Exception):
    pass


def log(msg):
    print(msg, file=sys.stderr)


# ---------------------------------------------------------------------------
# GLB 읽기
# ---------------------------------------------------------------------------

class Glb:
    def __init__(self, path):
        self.path = Path(path)
        try:
            self.raw = self.path.read_bytes()
        except OSError as e:
            raise GlbError(f"파일을 읽을 수 없다: {path}: {e}") from e
        self.sha256 = hashlib.sha256(self.raw).hexdigest()
        self.json, self.bin = self._parse(self.raw)
        self.nodes = self.json.get("nodes", [])
        self.parent = {}
        for i, node in enumerate(self.nodes):
            for c in node.get("children", []):
                self.parent[c] = i

    @staticmethod
    def _parse(raw):
        if len(raw) < 20 or raw[:4] != GLB_MAGIC:
            raise GlbError("GLB 머리글(glTF magic)이 없다")
        _, version, length = struct.unpack_from("<III", raw, 0)
        if version != 2:
            raise GlbError(f"GLB 버전이 2가 아니다: {version}")
        if length != len(raw):
            raise GlbError(f"GLB 길이 불일치: 머리글 {length}, 파일 {len(raw)}")
        offset = 12
        gltf = None
        binary = b""
        while offset < length:
            chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
            data = raw[offset + 8: offset + 8 + chunk_len]
            if chunk_type == CHUNK_JSON and gltf is None:
                gltf = json.loads(data.decode("utf-8"))
            elif chunk_type == CHUNK_BIN and not binary:
                binary = data
            offset += 8 + chunk_len
        if gltf is None:
            raise GlbError("JSON chunk가 없다")
        return gltf, binary

    # accessor --------------------------------------------------------------

    def accessor_bytes(self, index):
        """accessor의 요소를 stride 없이 이어 붙인 바이트. sparse면 그 인덱스·값도 붙인다."""
        acc = self.json["accessors"][index]
        elem = TYPE_COUNT[acc["type"]] * COMPONENT_SIZE[acc["componentType"]]
        count = acc["count"]
        if "bufferView" in acc:
            view = self.json["bufferViews"][acc["bufferView"]]
            if view.get("buffer", 0) != 0:
                raise GlbError("GLB 밖의 buffer를 가리키는 bufferView가 있다")
            stride = view.get("byteStride") or elem
            start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
            data = b"".join(self.bin[start + i * stride: start + i * stride + elem] for i in range(count))
        else:
            data = bytes(elem * count)
        if "sparse" in acc:
            sp = acc["sparse"]
            sizes = {"indices": COMPONENT_SIZE[sp["indices"]["componentType"]], "values": elem}
            for part in ("indices", "values"):
                view = self.json["bufferViews"][sp[part]["bufferView"]]
                start = view.get("byteOffset", 0) + sp[part].get("byteOffset", 0)
                data += self.bin[start: start + sp["count"] * sizes[part]]
        return data

    def accessor_signature(self, index):
        acc = self.json["accessors"][index]
        sig = {k: acc[k] for k in ("componentType", "type", "count", "normalized", "min", "max") if k in acc}
        sig["sha256"] = hashlib.sha256(self.accessor_bytes(index)).hexdigest()
        return sig

    # 노드 --------------------------------------------------------------------

    def scene_roots(self):
        scenes = self.json.get("scenes", [])
        if not scenes:
            return []
        return scenes[self.json.get("scene", 0)].get("nodes", [])

    def world_translation(self, index):
        """조상 translation의 합. 3번 검사(회전 없음, scale 1)가 통과해야 월드 위치와 같다."""
        x = y = z = 0.0
        i = index
        while i is not None:
            t = self.nodes[i].get("translation", [0.0, 0.0, 0.0])
            x, y, z = x + t[0], y + t[1], z + t[2]
            i = self.parent.get(i)
        return (x, y, z)

    def path_of(self, index):
        names = []
        i = index
        while i is not None:
            names.append(self.nodes[i].get("name", f"#{i}"))
            i = self.parent.get(i)
        return "/".join(reversed(names))

    def depth_first(self):
        order = []

        def visit(i):
            order.append(i)
            for c in self.nodes[i].get("children", []):
                visit(c)

        for r in self.scene_roots():
            visit(r)
        return order

    def mesh_local_bounds(self, mesh_index):
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        for prim in self.json["meshes"][mesh_index].get("primitives", []):
            pos = prim.get("attributes", {}).get("POSITION")
            if pos is None:
                continue
            acc = self.json["accessors"][pos]
            if "min" not in acc or "max" not in acc:
                raise GlbError(f"POSITION accessor {pos}에 min/max가 없다")
            lo = [min(a, b) for a, b in zip(lo, acc["min"])]
            hi = [max(a, b) for a, b in zip(hi, acc["max"])]
        if lo[0] == math.inf:
            return None
        return lo, hi

    def mesh_triangles(self, mesh_index):
        total = 0
        for prim in self.json["meshes"][mesh_index].get("primitives", []):
            mode = prim.get("mode", TRIANGLES_MODE)
            if "indices" in prim:
                n = self.json["accessors"][prim["indices"]]["count"]
            else:
                n = self.json["accessors"][prim["attributes"]["POSITION"]]["count"]
            if mode == TRIANGLES_MODE:
                total += n // 3
            elif mode in (5, 6):
                total += max(n - 2, 0)
        return total


# ---------------------------------------------------------------------------
# 모델 검사 (3.4절 1~9번)
# ---------------------------------------------------------------------------

def rounded(v, nd=6):
    if isinstance(v, float):
        r = round(v, nd)
        return 0.0 if r == 0 else r
    if isinstance(v, (list, tuple)):
        return [rounded(x, nd) for x in v]
    return v


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


class Report:
    def __init__(self):
        self.checks = []

    def add(self, number, name, errors):
        self.checks.append({"id": number, "name": name, "ok": not errors, "errors": errors})

    @property
    def ok(self):
        return all(c["ok"] for c in self.checks)


def find_nodes(glb, spec):
    if "pattern" in spec:
        rx = re.compile(spec["pattern"])
        return [i for i, n in enumerate(glb.nodes) if rx.match(n.get("name", ""))]
    return [i for i, n in enumerate(glb.nodes) if n.get("name") == spec["name"]]


def check_size(glb):
    size = len(glb.raw)
    if size > contract.GLB_MAX_BYTES:
        return [f"파일 크기 {size} B > 예산 {contract.GLB_MAX_BYTES} B"]
    return []


def check_nodes(glb, model):
    errors = []
    specs = contract.NODES[model]
    root_name = specs[0]["name"]
    roots = glb.scene_roots()
    if len(roots) != 1:
        errors.append(f"씬의 최상위 노드가 {len(roots)}개다. 루트 '{root_name}' 하나여야 한다")
    root = roots[0] if roots else None
    if root is not None:
        rnode = glb.nodes[root]
        if rnode.get("name") != root_name:
            errors.append(f"최상위 노드 이름이 '{rnode.get('name')}'다. '{root_name}'이어야 한다")
        if "mesh" in rnode:
            errors.append(f"루트 '{root_name}'에 메시가 있다")
        if distance(rnode.get("translation", [0, 0, 0]), (0, 0, 0)) > contract.ANCHOR_TOLERANCE:
            errors.append(f"루트 '{root_name}'가 원점에 있지 않다: {rounded(rnode.get('translation'))}")
    reachable = set(glb.depth_first())
    for i, n in enumerate(glb.nodes):
        if i not in reachable:
            errors.append(f"노드 '{n.get('name', i)}'가 루트 아래에 없다")
    names = [n.get("name") for n in glb.nodes]
    for name in sorted({x for x in names if x is not None and names.count(x) > 1}):
        errors.append(f"노드 이름 '{name}'이 {names.count(name)}번 나온다")

    for spec in specs[1:]:
        label = spec.get("name") or spec["pattern"]
        found = find_nodes(glb, spec)
        need = spec.get("min_count", 1)
        if len(found) < need:
            errors.append(f"노드 '{label}'가 {len(found)}개다(필요 {need}개 이상)")
            continue
        for i in found:
            node = glb.nodes[i]
            name = node.get("name")
            kind = spec["kind"]
            if kind == "mesh" and "mesh" not in node:
                errors.append(f"'{name}'는 메시가 있어야 한다")
            if kind == "empty" and "mesh" in node:
                errors.append(f"'{name}'는 메시가 없어야 한다(Empty)")
            parent = glb.parent.get(i)
            parent_name = glb.nodes[parent].get("name") if parent is not None else None
            if spec.get("parent") is not None and parent_name != spec["parent"]:
                errors.append(f"'{name}'의 부모가 '{parent_name}'다. '{spec['parent']}'여야 한다")
            if root is not None and i not in reachable:
                errors.append(f"'{name}'가 루트 '{root_name}' 아래에 없다")
    errors += check_shaking(glb, model)
    return errors


def subtree(glb, index):
    out = [index]
    for c in glb.nodes[index].get("children", []):
        out += subtree(glb, c)
    return out


def mesh_floor(glb, index):
    """노드 메시의 월드 최저 높이(glTF y). 메시가 없으면 None."""
    node = glb.nodes[index]
    if "mesh" not in node:
        return None
    b = glb.mesh_local_bounds(node["mesh"])
    if b is None:
        return None
    return b[0][1] + glb.world_translation(index)[1]


def check_shaking(glb, model):
    """흔드는 노드(contract.SHAKING)의 자손 메시는 바닥에 닿지 않고, 바닥 고정부는 그 밖에 있다(D3)."""
    errors = []
    tol = contract.FLOOR_TOLERANCE
    for name in contract.SHAKING.get(model, []):
        found = [i for i, n in enumerate(glb.nodes) if n.get("name") == name]
        if not found:
            continue  # 노드가 없다는 오류는 위에서 낸다
        inside = set(subtree(glb, found[0]))
        floors = {i: mesh_floor(glb, i) for i in range(len(glb.nodes))}
        touching = sorted(glb.nodes[i].get("name", f"#{i}") for i in inside
                          if floors[i] is not None and floors[i] <= tol)
        if touching:
            errors.append(f"흔드는 노드 '{name}' 아래 메시가 바닥에 닿는다: {touching}. 바닥 고정부는 '{name}' 밖에 둔다(D3)")
        fixed = [i for i, f in floors.items() if f is not None and i not in inside and abs(f) <= tol]
        if not fixed:
            errors.append(f"'{name}' 밖에 바닥에 닿는 고정부 메시가 없다(D3)")
    return errors


def check_transforms(glb):
    errors = []
    tol = contract.TRANSFORM_TOLERANCE
    for i, node in enumerate(glb.nodes):
        name = node.get("name", f"#{i}")
        if "matrix" in node:
            errors.append(f"'{name}'가 matrix를 쓴다(translation만 있어야 한다)")
        r = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
        if not (distance(r, (0, 0, 0, 1)) <= tol or distance(r, (0, 0, 0, -1)) <= tol):
            errors.append(f"'{name}'의 rotation이 단위 쿼터니언이 아니다: {rounded(r)}")
        s = node.get("scale", [1.0, 1.0, 1.0])
        if distance(s, (1, 1, 1)) > tol:
            errors.append(f"'{name}'의 scale이 1이 아니다: {rounded(s)}")
    return errors


def check_anchors(glb, model):
    errors = []
    for name, blender_pos in contract.ANCHORS[model].items():
        found = [i for i, n in enumerate(glb.nodes) if n.get("name") == name]
        if not found:
            errors.append(f"기준점 '{name}'가 없다")
            continue
        want = contract.to_gltf(blender_pos)
        got = glb.world_translation(found[0])
        d = distance(got, want)
        if d > contract.ANCHOR_TOLERANCE:
            errors.append(f"기준점 '{name}' 월드 위치 {rounded(got)} ≠ 기대 {rounded(want)} (차이 {d * 1000:.2f} mm)")
    return errors


def world_bounds(glb):
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    for i, node in enumerate(glb.nodes):
        if "mesh" not in node:
            continue
        b = glb.mesh_local_bounds(node["mesh"])
        if b is None:
            continue
        w = glb.world_translation(i)
        lo = [min(a, m + t) for a, m, t in zip(lo, b[0], w)]
        hi = [max(a, m + t) for a, m, t in zip(hi, b[1], w)]
    if lo[0] == math.inf:
        return None
    return lo, hi


def check_floor_center(glb):
    b = world_bounds(glb)
    if b is None:
        return ["메시가 없다"]
    lo, hi = b
    errors = []
    if abs(lo[1]) > contract.FLOOR_TOLERANCE:
        errors.append(f"바닥(최저 y)이 0이 아니다: {lo[1]:.6f} m")
    cx, cz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
    off = math.hypot(cx, cz)
    if off > contract.CENTER_TOLERANCE:
        errors.append(f"수평 중심 ({cx:.4f}, {cz:.4f})이 원점에서 {off * 100:.2f} cm 떨어져 있다")
    return errors


def check_rotating(glb, model):
    errors = []
    axes = {"x": 0, "y": 1, "z": 2}
    for spec in contract.ROTATING[model]:
        rx = re.compile(spec["pattern"])
        found = [i for i, n in enumerate(glb.nodes) if rx.match(n.get("name", ""))]
        if not found:
            errors.append(f"회전 노드 '{spec['pattern']}'가 없다")
            continue
        for i in found:
            node = glb.nodes[i]
            name = node.get("name")
            if "mesh" not in node:
                errors.append(f"회전 노드 '{name}'에 메시가 없다")
                continue
            b = glb.mesh_local_bounds(node["mesh"])
            if b is None:
                errors.append(f"회전 노드 '{name}'에 POSITION이 없다")
                continue
            axis = axes[spec["axis"]]
            for k in (0, 1, 2):
                if k == axis:
                    continue
                c = (b[0][k] + b[1][k]) / 2
                if abs(c) > contract.AXIS_TOLERANCE:
                    errors.append(f"'{name}' 메시 중심의 {'xyz'[k]}가 회전축({spec['axis']})에서 {c * 1000:.3f} mm 떨어져 있다")
            if spec.get("height") is not None:
                y = glb.world_translation(i)[1]
                if abs(y - spec["height"]) > contract.HEIGHT_TOLERANCE:
                    errors.append(f"'{name}' 축 높이 {y:.4f} m ≠ 기대 {spec['height']:.4f} m")
    return errors


def check_triangles(glb):
    total = sum(glb.mesh_triangles(n["mesh"]) for n in glb.nodes if "mesh" in n)
    if total > contract.TRIANGLES_PER_MODEL:
        return [f"삼각형 {total}개 > 예산 {contract.TRIANGLES_PER_MODEL}개"]
    return []


def material_values(mat):
    pbr = mat.get("pbrMetallicRoughness", {})
    return (pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]),
            pbr.get("metallicFactor", 1.0),
            pbr.get("roughnessFactor", 1.0))


def check_materials(glb):
    errors = []
    tol = contract.MATERIAL_TOLERANCE
    materials = glb.json.get("materials", [])
    for mat in materials:
        name = mat.get("name")
        if name not in contract.PALETTE:
            errors.append(f"재질 '{name}'가 팔레트에 없다")
            continue
        color, metallic, roughness = material_values(mat)
        want_color, want_metallic, want_roughness = contract.palette_linear(name)
        if any(abs(a - b) > tol for a, b in zip(color, want_color)) or len(color) != 4:
            errors.append(f"'{name}' baseColorFactor {rounded(color, 4)} ≠ {rounded(list(want_color), 4)}")
        if abs(metallic - want_metallic) > tol:
            errors.append(f"'{name}' metallicFactor {metallic:.4f} ≠ {want_metallic}")
        if abs(roughness - want_roughness) > tol:
            errors.append(f"'{name}' roughnessFactor {roughness:.4f} ≠ {want_roughness}")
        for key in ("baseColorTexture", "metallicRoughnessTexture"):
            if key in mat.get("pbrMetallicRoughness", {}):
                errors.append(f"'{name}'가 {key}를 쓴다")
        for key in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            if key in mat:
                errors.append(f"'{name}'가 {key}를 쓴다")
    for key in ("images", "textures"):
        if glb.json.get(key):
            errors.append(f"GLB에 {key}가 있다({len(glb.json[key])}개)")
    for mi, mesh in enumerate(glb.json.get("meshes", [])):
        for prim in mesh.get("primitives", []):
            if "material" not in prim:
                errors.append(f"메시 '{mesh.get('name', mi)}'에 재질 없는 primitive가 있다")
    return errors


def summary(glb):
    nodes = []
    for i in glb.depth_first():
        node = glb.nodes[i]
        entry = {
            "name": node.get("name"),
            "path": glb.path_of(i),
            "kind": "mesh" if "mesh" in node else "empty",
            "translation": rounded(node.get("translation", [0.0, 0.0, 0.0])),
            "world": rounded(list(glb.world_translation(i))),
        }
        if "mesh" in node:
            b = glb.mesh_local_bounds(node["mesh"])
            entry["triangles"] = glb.mesh_triangles(node["mesh"])
            if b is not None:
                entry["bbox_local"] = {"min": rounded(b[0]), "max": rounded(b[1])}
        nodes.append(entry)
    b = world_bounds(glb)
    materials = []
    for mat in glb.json.get("materials", []):
        color, metallic, roughness = material_values(mat)
        materials.append({"name": mat.get("name"), "baseColorFactor": rounded(color),
                          "metallicFactor": rounded(metallic), "roughnessFactor": rounded(roughness)})
    return {
        "file_size": len(glb.raw),
        "sha256": glb.sha256,
        "triangles": sum(n.get("triangles", 0) for n in nodes),
        "bbox": {"min": rounded(b[0]), "max": rounded(b[1])} if b else None,
        "nodes": nodes,
        "materials": materials,
    }


def check_model(model, path):
    glb = Glb(path)
    report = Report()
    report.add(1, "size", check_size(glb))
    report.add(2, "nodes", check_nodes(glb, model))
    report.add(3, "transforms", check_transforms(glb))
    report.add(4, "anchors", check_anchors(glb, model))
    report.add(5, "floor_center", check_floor_center(glb))
    report.add(6, "rotation_axes", check_rotating(glb, model))
    report.add(7, "triangles", check_triangles(glb))
    report.add(8, "materials", check_materials(glb))
    result = {"model": model, "glb": str(path), "ok": report.ok, "checks": report.checks}
    result.update(summary(glb))
    return result


# ---------------------------------------------------------------------------
# 재현성 비교 (--same)
# ---------------------------------------------------------------------------

def canonical(glb):
    """인덱스를 이름·내용으로 풀고 순서에 의존하지 않게 만든 glTF 표현."""
    js = glb.json
    materials = js.get("materials", [])

    def mat(index):
        return materials[index] if index is not None else None

    def accessor(index):
        return glb.accessor_signature(index) if index is not None else None

    def mesh(index):
        m = js["meshes"][index]
        prims = []
        for p in m.get("primitives", []):
            cp = {k: v for k, v in p.items() if k not in ("attributes", "indices", "material", "targets")}
            cp["mode"] = p.get("mode", TRIANGLES_MODE)
            cp["attributes"] = {k: accessor(v) for k, v in sorted(p.get("attributes", {}).items())}
            cp["indices"] = accessor(p.get("indices"))
            cp["material"] = mat(p.get("material"))
            cp["targets"] = [{k: accessor(v) for k, v in sorted(t.items())} for t in p.get("targets", [])]
            prims.append(cp)
        out = {k: v for k, v in m.items() if k != "primitives"}
        out["primitives"] = prims
        return out

    def node(index):
        n = js["nodes"][index]
        out = {k: v for k, v in n.items() if k not in ("children", "mesh")}
        out.setdefault("translation", [0.0, 0.0, 0.0])
        out.setdefault("rotation", [0.0, 0.0, 0.0, 1.0])
        out.setdefault("scale", [1.0, 1.0, 1.0])
        if "mesh" in n:
            out["mesh"] = mesh(n["mesh"])
        children = [node(c) for c in n.get("children", [])]
        out["children"] = sorted(children, key=lambda c: (str(c.get("name")), json.dumps(c, sort_keys=True)))
        return out

    scenes = []
    for s in js.get("scenes", []):
        cs = {k: v for k, v in s.items() if k != "nodes"}
        cs["nodes"] = sorted((node(i) for i in s.get("nodes", [])),
                             key=lambda c: (str(c.get("name")), json.dumps(c, sort_keys=True)))
        scenes.append(cs)

    handled = {"nodes", "meshes", "accessors", "bufferViews", "buffers", "scenes", "scene", "materials"}
    rest = {k: v for k, v in js.items() if k not in handled}
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in rest:
            rest[key] = sorted(rest[key])
    return {
        "scene": js.get("scene", 0),
        "scenes": scenes,
        "materials": sorted(materials, key=lambda m: (str(m.get("name")), json.dumps(m, sort_keys=True))),
        "rest": rest,
    }


def differences(a, b, path="$", out=None, limit=30):
    if out is None:
        out = []
    if len(out) >= limit:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {'없음' if k not in a else '있음'} ≠ {'없음' if k not in b else '있음'}")
            else:
                differences(a[k], b[k], f"{path}.{k}", out, limit)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: 길이 {len(a)} ≠ {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            label = x.get("name") if isinstance(x, dict) and x.get("name") is not None else i
            differences(x, y, f"{path}[{label}]", out, limit)
    elif a != b or type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        out.append(f"{path}: {json.dumps(a)[:80]} ≠ {json.dumps(b)[:80]}")
    return out


def compare(path_a, path_b):
    a, b = Glb(path_a), Glb(path_b)
    info = {"a": {"glb": str(path_a), "sha256": a.sha256, "file_size": len(a.raw)},
            "b": {"glb": str(path_b), "sha256": b.sha256, "file_size": len(b.raw)}}
    if a.sha256 == b.sha256:
        return {"same": True, "rule": "sha256", **info, "differences": []}
    diffs = differences(canonical(a), canonical(b))
    return {"same": not diffs, "rule": "normalized" if not diffs else None, **info, "differences": diffs}


# ---------------------------------------------------------------------------
# 조립 검사 (--assembly, ASSET-4, D-44)
# ---------------------------------------------------------------------------

def named_world(glb, name, errors):
    """이름으로 찾은 노드의 월드 위치(glTF). 없으면 errors에 적고 None."""
    found = [i for i, n in enumerate(glb.nodes) if n.get("name") == name]
    if len(found) != 1:
        errors.append(f"{glb.path.name}: 노드 '{name}'가 {len(found)}개다(1개여야 한다)")
        return None
    return glb.world_translation(found[0])


def check_assembly(conveyor_path, camera_path):
    """web의 배치(07-web 7절)를 흉내 낸다: 컨베이어는 월드 원점, 카메라 루트는 mount_camera 위치.

    capture_offset_xz_m: 배치한 capture_origin과 inspect_point의 수평(glTF x·z) 거리. 1 mm 이하여야 한다.
    capture_height_above_chip_m: capture_origin.y − (beltTopY + CHIP_SIZE 두께). web의 h와 같은 식이다
    (D-44). beltTopY는 web과 같이 belt_start.y다. contract.CAPTURE_HEIGHT_RANGE(0.20~0.45 m) 안이어야 한다.
    """
    conveyor, camera = Glb(conveyor_path), Glb(camera_path)
    report = Report()
    errors = [f"{g.path.name}: {e}" for g in (conveyor, camera) for e in check_transforms(g)]
    report.add(1, "transforms", errors)

    errors = []
    mount = named_world(conveyor, "mount_camera", errors)
    inspect = named_world(conveyor, "inspect_point", errors)
    belt_start = named_world(conveyor, "belt_start", errors)
    root = named_world(camera, "inspection_camera", errors)
    capture = named_world(camera, "capture_origin", errors)
    if root is not None and distance(root, (0.0, 0.0, 0.0)) > contract.ANCHOR_TOLERANCE:
        errors.append(f"카메라 루트가 원점에 있지 않다: {rounded(root)}")
    report.add(2, "nodes", errors)
    result = {"assembly": True, "conveyor_glb": str(conveyor_path), "inspection_camera_glb": str(camera_path)}
    if errors:
        result.update({"ok": False, "checks": report.checks})
        return result

    world = tuple(m + p for m, p in zip(mount, capture))
    offset = math.hypot(world[0] - inspect[0], world[2] - inspect[2])
    chip_top = belt_start[1] + contract.CHIP_SIZE[2]
    height = world[1] - chip_top
    errors = []
    if offset > contract.ANCHOR_TOLERANCE:
        errors.append(f"capture_origin 수평 위치 {rounded([world[0], world[2]])}가 inspect_point "
                      f"{rounded([inspect[0], inspect[2]])}에서 {offset * 1000:.2f} mm 떨어져 있다(1 mm 이하)")
    report.add(3, "capture_offset_xz", errors)
    low, high = contract.CAPTURE_HEIGHT_RANGE
    errors = []
    if not low <= height <= high:
        errors.append(f"capture_origin이 칩 윗면 위 {height:.4f} m다({low}~{high} m, D-44)")
    report.add(4, "capture_height_above_chip", errors)

    result.update({
        "ok": report.ok,
        "checks": report.checks,
        "mount_camera": rounded(mount),
        "inspect_point": rounded(inspect),
        "belt_top_y": rounded(belt_start[1]),
        "chip_top_y": rounded(chip_top),
        "capture_origin_world": rounded(world),
        "capture_offset_xz_m": rounded(offset),
        "capture_height_above_chip_m": rounded(height),
        "capture_height_range_m": [low, high],
    })
    return result


# ---------------------------------------------------------------------------
# 명령줄
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(description="GLB 검사 (ASSET_PLAN 3.4·3.5절)")
    parser.add_argument("model", nargs="?", choices=sorted(contract.NODES), help="검사할 모델 이름")
    parser.add_argument("--glb", type=Path, help="검사할 GLB 경로. 없으면 blender/exports/<model>.glb")
    parser.add_argument("--same", nargs=2, type=Path, metavar=("A", "B"), help="두 GLB가 같은지 판정한다")
    parser.add_argument("--assembly", action="store_true",
                        help="exports의 conveyor와 inspection_camera를 배치해 capture_origin 위치를 검사한다")
    args = parser.parse_args(argv)

    try:
        if args.assembly:
            if args.model or args.glb or args.same:
                parser.error("--assembly는 다른 인자와 함께 쓰지 않는다")
            result = check_assembly(EXPORTS_DIR / "conveyor.glb", EXPORTS_DIR / "inspection_camera.glb")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            for c in result["checks"]:
                log(f"{'PASS' if c['ok'] else 'FAIL'} {c['id']}. {c['name']}")
                for e in c["errors"]:
                    log(f"    {e}")
            log(f"{'PASS' if result['ok'] else 'FAIL'}: assembly")
            return 0 if result["ok"] else 1
        if args.same:
            if args.model or args.glb:
                parser.error("--same은 model, --glb와 함께 쓰지 않는다")
            result = compare(*args.same)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if result["same"]:
                log(f"SAME ({result['rule']}): {args.same[0]} == {args.same[1]}")
                return 0
            log(f"DIFFERENT: {args.same[0]} != {args.same[1]}")
            for d in result["differences"]:
                log(f"  {d}")
            return 1
        if not args.model:
            parser.error("model 또는 --same이 필요하다")
        path = args.glb if args.glb else EXPORTS_DIR / f"{args.model}.glb"
        result = check_model(args.model, path)
    except GlbError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        log(f"ERROR: {e}")
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    for c in result["checks"]:
        log(f"{'PASS' if c['ok'] else 'FAIL'} {c['id']}. {c['name']}")
        for e in c["errors"]:
            log(f"    {e}")
    log(f"{'PASS' if result['ok'] else 'FAIL'}: {args.model} ({path})")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
