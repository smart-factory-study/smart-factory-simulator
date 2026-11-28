"""Capture review samples using Gazebo Harmonic's native bounding-box camera.

This is a renderer/label pipeline proof, not an approved training dataset.
No image is painted or composited after Gazebo rendering.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import time
import xml.etree.ElementTree as ET

CLASSES = ("scratch", "dent", "contamination")
SIZE = 640
VERSION = "gazebo-capture-v5"

def material(color):
    return f"<material><ambient>{color} 1</ambient><diffuse>{color} 1</diffuse><specular>0.2 0.2 0.2 1</specular></material>"

def visual(name, geometry, pose="0 0 0 0 0 0", color="0.18 0.19 0.21"):
    return f'<visual name="{name}"><pose>{pose}</pose><geometry>{geometry}</geometry>{material(color)}</visual>'

def box(name, x, y, z, sx, sy, sz):
    return visual(name, f"<box><size>{sx} {sy} {sz}</size></box>", f"{x} {y} {z} 0 0 0")

def patch_mesh(path, rx, ry, depth, center=(0, 0), variant=0):
    """Write a recessed surface patch. Its perimeter meets the product surface."""
    vertices = []
    n = 24
    for j in range(n + 1):
        row = []
        for i in range(n + 1):
            x, y = -rx + 2 * rx * i / n, -ry + 2 * ry * j / n
            depression = max(0.0, 1 - (x / rx) ** 2 - (y / ry) ** 2) ** 2
            if variant == 2:
                u, v = x/rx, y/ry
                bend = 0.34 * math.sin(math.pi*u) * (1-u*u)
                depression = max(0, 1-u*u-((v-bend)/0.76)**2) ** 2
            elif variant == 3:
                depression *= 0.3 + 0.7 * min(1, abs(x/rx) * 4)
            row.append((x, y, 0.02 - depth * depression))
        vertices.append(row)
    if path.suffix == ".obj":
        points = [point for row in vertices for point in row]
        faces = []
        for j in range(n):
            for i in range(n):
                a = j * (n+1) + i + 1
                faces.extend(((a, a+1, a+n+1), (a+1, a+n+2, a+n+1)))
        write_surface(path, points, faces, center)
        return
    lines = ["solid recessed_patch"]
    for j in range(n):
        for i in range(n):
            a, b = vertices[j][i], vertices[j][i + 1]
            c, d = vertices[j + 1][i], vertices[j + 1][i + 1]
            for tri in ((a, b, c), (b, d, c)):
                u = tuple(tri[1][k] - tri[0][k] for k in range(3))
                v = tuple(tri[2][k] - tri[0][k] for k in range(3))
                normal = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
                length = math.sqrt(sum(t*t for t in normal))
                lines.extend(["facet normal " + " ".join(str(t/length) for t in normal), "outer loop"])
                lines.extend("vertex " + " ".join(map(str, p)) for p in tri)
                lines.extend(["endloop", "endfacet"])
    path.write_text("\n".join(lines + ["endsolid recessed_patch"]), encoding="utf-8")

def write_surface(path, vertices, faces, center=(0, 0)):
    """Use a shared top-face UV space, including across defect mesh boundaries."""
    normals = [[0.0, 0.0, 0.0] for _ in vertices]
    for face in faces:
        a, b, c = (vertices[index-1] for index in face)
        ux, uy, uz = (b[i]-a[i] for i in range(3))
        vx, vy, vz = (c[i]-a[i] for i in range(3))
        cross = (uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx)
        for index in face:
            for i, component in enumerate(cross):
                normals[index-1][i] += component
    lines = ["mtllib aluminum.mtl", "usemtl aluminum"]
    lines.extend(f"v {x} {y} {z}" for x,y,z in vertices)
    lines.extend(f"vt {(x+center[0]+0.055)/0.11} {(y+center[1]+0.040)/0.08}"
                 for x,y,_ in vertices)
    for normal in normals:
        length = math.sqrt(sum(value*value for value in normal))
        lines.append("vn " + " ".join(str(value/length) for value in normal))
    lines.extend("f " + " ".join(f"{i}/{i}/{i}" for i in face) for face in faces)
    path.write_text("\n".join(lines) + "\n")


def varied_surface(rng):
    """Per-group machined-surface finish for the varied profile."""
    tint = rng.uniform(0.50, 0.74)
    warm = rng.uniform(-0.04, 0.04)
    return {
        "seed": rng.randrange(1 << 30), "base": rng.uniform(140, 200),
        "streak": rng.uniform(3, 16), "noise": rng.uniform(1.5, 6),
        "vertical": rng.random() < 0.4,
        "tint": tuple(round(min(0.9, max(0.3, tint + warm * k)), 3) for k in (1, 0, -1)),
        "metalness": round(rng.uniform(0.25, 0.65), 3), "roughness": round(rng.uniform(0.2, 0.55), 3),
    }


CONTAMINANT_COLORS = (
    "0.35 0.30 0.24", "0.22 0.31 0.38", "0.48 0.41 0.35", "0.10 0.09 0.08",
    "0.46 0.24 0.11", "0.58 0.55 0.49", "0.29 0.30 0.31", "0.06 0.06 0.06",
)


def varied_contamination(rng):
    """Particle, chip, flat residue or flattened lump resting on the top face (z = 0.02)."""
    size = rng.uniform(0.0035, 0.0075)
    color = rng.choice(CONTAMINANT_COLORS)
    shape = rng.randrange(4)
    if shape == 0:
        return f"<sphere><radius>{size}</radius></sphere>", 0.02 + 0.45 * size, color
    if shape == 1:
        h = rng.uniform(0.0015, 0.004)
        return f"<box><size>{2 * size} {size * rng.uniform(0.5, 1.0)} {h}</size></box>", 0.02 + 0.4 * h, color
    if shape == 2:
        length = rng.uniform(0.0008, 0.0016)
        return f"<cylinder><radius>{1.2 * size}</radius><length>{length}</length></cylinder>", 0.02 + 0.3 * length, color
    c = size * rng.uniform(0.25, 0.5)
    radii = f"{1.3 * size} {size * rng.uniform(0.5, 0.9)} {c}"
    return f"<ellipsoid><radii>{radii}</radii></ellipsoid>", 0.02 + 0.5 * c, color


def demo_scene(folder, parts, defect, surface=None):
    """Dress the inspection coupon and fixture before Gazebo renders the frame."""
    from PIL import Image, ImageFilter

    s = surface or {"seed": 741, "base": 174, "streak": 9, "noise": 3, "vertical": False}
    rng = random.Random(s["seed"])
    grain = Image.new("L", (64, 256))
    rows = [rng.gauss(0, s["streak"]) for _ in range(256)]
    grain.putdata([round(max(0, min(255, s["base"] + rows[y] + rng.gauss(0, s["noise"]))))
                   for y in range(256) for x in range(64)])
    if s["vertical"]:
        grain = grain.transpose(getattr(Image, "Transpose", Image).ROTATE_90)
    texture = folder / "brushed-aluminum.png"
    grain.resize((512, 256), getattr(Image, "Resampling", Image).BICUBIC).filter(
        ImageFilter.GaussianBlur(0.35)).convert("RGB").save(texture)
    if surface is None:
        ka, kd, ambient, pbr = "0.48 0.52 0.56", "0.62 0.66 0.70", "0.56 0.60 0.64", (0.42, 0.36)
    else:
        t = surface["tint"]
        ka = " ".join(f"{max(0.0, v - 0.14):.3f}" for v in t)
        kd = " ".join(f"{v:.3f}" for v in t)
        ambient = " ".join(f"{max(0.0, v - 0.06):.3f}" for v in t)
        pbr = (surface["metalness"], surface["roughness"])
    (folder / "aluminum.mtl").write_text(
        f"newmtl aluminum\nKa {ka}\nKd {kd}\n"
        "Ks 0.35 0.35 0.35\nNs 35\nillum 2\nmap_Kd brushed-aluminum.png\n")
    aluminum = (
        f'<material><ambient>{ambient} 1</ambient>'
        f'<diffuse>{kd} 1</diffuse><specular>0.7 0.7 0.7 1</specular>'
        f'<pbr><metal><metalness>{pbr[0]}</metalness><roughness>{pbr[1]}</roughness>'
        f'<albedo_map>{texture.as_uri()}</albedo_map></metal></pbr></material>'
    )

    # A closed lower body with a chamfer visible around the machined face.
    rim = folder / "chamfer.obj"
    rings = [(0.055, 0.040, 0.016), (0.058, 0.043, 0.013),
             (0.058, 0.043, 0.003), (0.055, 0.040, 0.0)]
    vertices = [(sx*x, sy*y, z) for x,y,z in rings
                for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces = []
    for j in range(3):
        for k in range(4):
            a, b = 4*j+k+1, 4*j+(k+1)%4+1
            faces.append(f"f {a} {a+4} {b+4} {b}")
    faces += ["f 1 2 3 4", "f 16 15 14 13"]
    rim.write_text("\n".join([f"v {x} {y} {z}" for x,y,z in vertices] + faces) + "\n")
    side = visual("chamfer", f"<mesh><uri>{rim.as_uri()}</uri></mesh>", color="0.20 0.25 0.30")
    surface = []
    for item in parts[1:]:
        el = ET.fromstring(item)
        name = el.attrib["name"]
        x, y, *_ = map(float, el.findtext("pose").split())
        sx, sy, _ = map(float, el.findtext("geometry/box/size").split())
        plane = folder / f"{name}.obj"
        points = [(x+u*sx/2, y+v*sy/2, 0.02)
                  for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))]
        write_surface(plane, points, [(1,2,3),(1,3,4)])
        surface.append(visual(name, f"<mesh><uri>{plane.as_uri()}</uri></mesh>").replace(
            material("0.18 0.19 0.21"), aluminum))
    parts = [side, *surface]
    if defect and "<mesh>" in defect:
        defect = defect.replace(material("0.18 0.19 0.21"), aluminum)

    # Dark inspection jig and repeatable machined circular seats on the part.
    parts.append(visual("jig", "<box><size>0.163 0.121 0.008</size></box>",
                        "0 0 -0.006 0 0 0", "0.045 0.065 0.08"))
    for i, x in enumerate((-0.047, 0.047)):
        for j, y in enumerate((-0.031, 0.031)):
            name = f"seat_{i}_{j}"
            parts.append(visual(name, "<cylinder><radius>0.0052</radius><length>0.0005</length></cylinder>",
                                f"{x} {y} 0.0202 0 0 0", "0.35 0.39 0.43"))
            parts.append(visual(name+"_rim", "<cylinder><radius>0.0036</radius><length>0.0006</length></cylinder>",
                                f"{x} {y} 0.0204 0 0 0", "0.085 0.11 0.13"))
    for i, y in enumerate((-0.048, 0.048)):
        parts.append(visual(f"jig_rail_{i}", "<box><size>0.145 0.004 0.003</size></box>",
                            f"0 {y} 0.001 0 0 0", "0.075 0.25 0.31"))
    return parts, defect


def make_world(folder, kind, seed, profile="baseline"):
    rng = random.Random(seed)
    # Draw shared scene parameters before any class-specific geometry.
    dx, dy = rng.uniform(-0.025, 0.025), rng.uniform(-0.018, 0.018)
    yaw = rng.uniform(-0.45, 0.45)
    height = rng.uniform(0.215, 0.25)
    intensity = rng.uniform(0.7, 0.95)
    light_x = rng.uniform(-0.55, 0.55)
    light_y = rng.choice((-1, 1)) * rng.uniform(0.75, 1.45)
    scale = rng.uniform(0.75, 1.25)
    if kind == "scratch":
        rx, ry, depth = 0.020 * scale, 0.0028 * scale, 0.0028 * scale
    else:
        rx, ry, depth = 0.011 * scale, 0.011 * scale, 0.003 * scale
    tilt = 0.0
    if profile == "challenge":
        # Shared camera and lighting changes apply to all four classes.
        tilt = rng.choice((-1, 1)) * rng.uniform(0.14, 0.25)
        height += 0.025
        intensity = rng.uniform(0.38, 0.64)
        light_x = rng.choice((-1, 1)) * rng.uniform(0.7, 1.2)
        light_y = rng.uniform(-0.55, 0.55)
        if kind == "scratch":
            rx, ry, depth = 0.015 * scale, 0.002 * scale, 0.0017 * scale
        elif kind == "dent":
            rx, ry, depth = 0.008 * scale, 0.0055 * scale, 0.0015 * scale
    metal = profile in ("demo", "metal")
    if profile == "demo":
        dx, dy, yaw, height, tilt = 0.005, -0.004, -0.31, 0.258, 0.32
        intensity, light_x, light_y = 0.92, -0.58, 0.95
        if kind == "scratch":
            variant = (seed - 20261128) % 4
            rx, ry, depth = ((0.024, 0.0019, 0.0016), (0.014, 0.0030, 0.0027),
                             (0.020, 0.0045, 0.0022), (0.021, 0.0026, 0.0020))[variant]
            dx, dy = ((0.004, -0.004), (-0.017, 0.008), (0.013, -0.013), (0.003, 0.012))[variant]
            yaw += (0.0, 0.13, -0.16, 0.24)[variant]
    elif profile == "metal":
        dx = rng.uniform(-0.018, 0.018)
        dy = rng.uniform(-0.016, 0.016)
        tilt = rng.uniform(0.19, 0.36)
        height = rng.uniform(0.253, 0.29)
        intensity = rng.uniform(0.63, 0.98)
        light_x, light_y = rng.uniform(-0.8, -0.2), rng.uniform(0.65, 1.15)
        if kind == "scratch":
            variant = (seed - 20261128) % 4
            length, width, depth = (
                (0.024, 0.0019, 0.0016), (0.014, 0.0030, 0.0027),
                (0.020, 0.0045, 0.0022), (0.021, 0.0026, 0.0020),
            )[variant]
            rx, ry, depth = length*scale, width*scale, depth*scale
        elif kind == "dent":
            rx, ry, depth = 0.011*scale, rng.uniform(0.006, 0.011)*scale, rng.uniform(0.0012, 0.0031)
    surface = None
    scratch_variant = (seed - 20261128) % 4 if metal and kind == "scratch" else 0
    if profile == "varied":
        # Shared camera, lighting and surface first; class geometry afterwards.
        dx, dy = rng.uniform(-0.022, 0.022), rng.uniform(-0.017, 0.017)
        tilt = rng.uniform(-0.22, 0.36)
        height = rng.uniform(0.235, 0.29)
        intensity = rng.uniform(0.45, 1.0)
        light_x, light_y = rng.uniform(-1.1, 1.1), rng.choice((-1, 1)) * rng.uniform(0.4, 1.3)
        surface = varied_surface(rng)
        if kind == "scratch":
            rx, ry, depth = rng.uniform(0.010, 0.026), rng.uniform(0.0016, 0.0048), rng.uniform(0.0012, 0.0030)
            scratch_variant = rng.randrange(4)
        elif kind == "dent":
            rx = rng.uniform(0.006, 0.013)
            ry, depth = rx * rng.uniform(0.55, 1.0), rng.uniform(0.0010, 0.0032)
        if kind in ("scratch", "dent") and rng.random() < 0.4:
            rx, ry = ry, rx
        if kind == "contamination":
            rx = ry = 0.010
        # Keep the defect on the machined face and clear of the corner seats.
        if kind in CLASSES:
            dx = max(rx - 0.041, min(0.041 - rx, dx))
            dy = max(ry - 0.034, min(0.034 - ry, dy))
        metal = True
    # Four strips surround a recessed patch; a separate lower body closes the chip.
    parts = [box("body", 0, 0, 0.008, 0.11, 0.08, 0.016)]
    defect = ""
    if kind in ("scratch", "dent"):
        x0, x1, y0, y1 = dx-rx, dx+rx, dy-ry, dy+ry
        parts += [
            box("left", (-0.055+x0)/2, 0, 0.018, x0+0.055, 0.08, 0.004),
            box("right", (x1+0.055)/2, 0, 0.018, 0.055-x1, 0.08, 0.004),
            box("bottom", dx, (-0.04+y0)/2, 0.018, 2*rx, y0+0.04, 0.004),
            box("top", dx, (y1+0.04)/2, 0.018, 2*rx, 0.04-y1, 0.004),
        ]
        mesh = folder / ("defect.obj" if metal else "defect.stl")
        patch_mesh(mesh, rx, ry, depth, (dx, dy), scratch_variant)
        defect = visual("defect", f"<mesh><uri>file://{mesh}</uri></mesh>", f"{dx} {dy} 0 0 0 0")
    else:
        parts.append(box("top", 0, 0, 0.018, 0.11, 0.08, 0.004))
        if kind == "contamination":
            geometry = f"<sphere><radius>{0.006 * scale}</radius></sphere>"
            color = "0.32 0.29 0.23"
            if profile == "challenge":
                geometry = f"<box><size>{0.012 * scale} {0.005 * scale} 0.004</size></box>"
                color = rng.choice(("0.35 0.31 0.24", "0.29 0.30 0.31", "0.23 0.25 0.23"))
            if profile == "metal":
                color = rng.choice(("0.35 0.30 0.24", "0.22 0.31 0.38", "0.48 0.41 0.35"))
                if seed % 2 == 0:
                    geometry = f"<box><size>{0.011*scale} {0.006*scale} 0.004</size></box>"
            pose = f"{dx} {dy} 0.022 0 0 {yaw}" if profile in ("challenge", "metal") else f"{dx} {dy} 0.021 0 0 0"
            if profile == "varied":
                geometry, z, color = varied_contamination(rng)
                pose = f"{dx} {dy} {z} 0 0 {rng.uniform(-math.pi, math.pi)}"
            defect = visual("defect", geometry, pose, color)
    if metal:
        parts, defect = demo_scene(folder, parts, defect, surface)
    label = CLASSES.index(kind) + 1 if kind in CLASSES else None
    defect_model = ""
    if defect:
        defect_model = f'<model name="defect"><static>true</static><link name="link">{defect}</link><plugin filename="gz-sim-label-system" name="gz::sim::systems::Label"><label>{label}</label></plugin></model>'
    fill = ""
    if metal:
        fill = ('<light name="fill" type="directional"><diffuse>0.26 0.38 0.5 1</diffuse>'
                '<specular>0.3 0.4 0.5 1</specular><direction>0.4 -0.55 -1</direction></light>')
    raw = folder / "raw"
    world = f"""<sdf version="1.9"><world name="inspection">
      <physics name="physics" type="ignored"><max_step_size>0.01</max_step_size><real_time_factor>1</real_time_factor></physics>
      <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
      <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors"><render_engine>ogre2</render_engine></plugin>
      <scene><ambient>0.26 0.26 0.26 1</ambient><background>0.02 0.025 0.03 1</background><shadows>true</shadows></scene>
      <light name="inspection_light" type="directional"><pose>0 0 1 0 0 0</pose><diffuse>{intensity} {intensity} {intensity} 1</diffuse><specular>0.3 0.3 0.3 1</specular><direction>{light_x} {light_y} -0.75</direction><cast_shadows>true</cast_shadows></light>
      {fill}
      <model name="product"><static>true</static><link name="link">{''.join(parts)}</link></model>
      {defect_model}
      <model name="camera"><static>true</static><pose>{-height * math.tan(tilt)} 0 {height} {yaw} {math.pi/2 - tilt} 0</pose><link name="link">
        <sensor name="inspection" type="boundingbox_camera"><always_on>true</always_on><update_rate>2</update_rate><topic>/inspection/boxes</topic>
          <camera><box_type>visible_2d</box_type><horizontal_fov>0.72</horizontal_fov>
            <image><width>{SIZE}</width><height>{SIZE}</height></image>
            <clip><near>0.01</near><far>2</far></clip>
            <save enabled="true"><path>{raw}</path></save>
          </camera>
        </sensor>
      </link></model>
    </world></sdf>"""
    ET.fromstring(world)
    path = folder / "scene.sdf"
    path.write_text(world, encoding="utf-8")
    return path, label

def convert_boxes(csv_path, expected):
    """Normalize Gazebo visible 2D boxes; reject missing or unexpected labels."""
    with csv_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows = [r for r in rows if int(r["label"]) != 0]
    if expected is None:
        if rows:
            raise ValueError("normal sample contains a labeled object")
        return []
    if len(rows) != 1 or int(rows[0]["label"]) != expected:
        raise ValueError(f"expected label {expected}, got {rows}")
    row = rows[0]
    x, y, w, h = (float(row[k]) for k in ("x_center", "y_center", "width", "height"))
    if not (w >= 2 and h >= 2 and 0 <= x-w/2 <= x+w/2 <= SIZE and 0 <= y-h/2 <= y+h/2 <= SIZE):
        raise ValueError(f"invalid or too small box: {row}")
    return [(expected-1, x/SIZE, y/SIZE, w/SIZE, h/SIZE)]

def capture(folder, kind, seed, timeout, profile="baseline"):
    scene, expected = make_world(folder, kind, seed, profile)
    log = folder / "gazebo.log"
    with log.open("w") as output:
        proc = subprocess.Popen(["gz", "sim", "-s", "-r", str(scene)], stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        subscriber = subprocess.Popen(["gz", "topic", "-e", "-t", "/inspection/boxes"], stdout=subprocess.DEVNULL, stderr=output, start_new_session=True)
        try:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Gazebo exited {proc.returncode}; see {log}")
                for image in sorted((folder/"raw"/"images").glob("image_*.png")):
                    suffix = image.stem.removeprefix("image_")
                    boxes = folder/"raw"/"boxes"/f"boxes_{suffix}.csv"
                    if not boxes.exists() or not boxes.stat().st_size:
                        continue
                    try:
                        labels = convert_boxes(boxes, expected)
                        from PIL import Image
                        with Image.open(image) as im:
                            im.load()
                            if im.size != (SIZE, SIZE):
                                raise ValueError("wrong image size")
                            extrema = im.convert("L").getextrema()
                            if extrema[1] - extrema[0] < 10:
                                raise ValueError("empty or blank camera frame")
                    except (ValueError, OSError, KeyError):
                        continue
                    return image, labels
                time.sleep(0.2)
            raise TimeoutError(f"no valid Gazebo image/label pair in {timeout}s; see {log}")
        finally:
            subscriber.terminate()
            try:
                subscriber.wait(timeout=5)
            except subprocess.TimeoutExpired:
                subscriber.kill()
                subscriber.wait()
            try:
                os.killpg(proc.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("/output/smoke"))
    parser.add_argument("--seed", type=int, default=20261128)
    parser.add_argument("--kind", choices=("normal", *CLASSES))
    parser.add_argument("--profile", choices=("baseline", "challenge", "demo", "metal", "varied"), default="baseline")
    parser.add_argument("--per-class", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    if args.per_class < 1:
        parser.error("--per-class must be positive")
    root = args.output.resolve()
    # Never merge separate runs or silently overwrite prior captures.
    root.mkdir(parents=True, exist_ok=False)
    for name in ("images", "labels", "preview", "scenes"):
        (root/name).mkdir()
    records = []
    gazebo_version = subprocess.check_output(["gz", "sim", "--versions"], text=True).strip()
    for index in range(args.per_class):
        seed = args.seed + index
        for kind in ((args.kind,) if args.kind else ("normal", *CLASSES)):
            sample_id = kind if args.per_class == 1 else f"{kind}-{index + 1:03d}"
            # Long runs: retry a stalled Gazebo start in a fresh folder instead of losing the run.
            for attempt in range(3):
                folder = root/"scenes"/(sample_id if attempt == 0 else f"{sample_id}-retry{attempt}")
                folder.mkdir()
                try:
                    image, labels = capture(folder, kind, seed, args.timeout, args.profile)
                    break
                except (TimeoutError, RuntimeError) as error:
                    print(f"retry {sample_id} ({attempt + 1}/3): {error}", flush=True)
                    if attempt == 2:
                        raise
            destination = root/"images"/f"{sample_id}.png"
            shutil.copyfile(image, destination)
            (root/"labels"/f"{sample_id}.txt").write_text("".join(" ".join(map(str, row))+"\n" for row in labels))
            from PIL import Image, ImageDraw
            with Image.open(destination) as im:
                draw = ImageDraw.Draw(im)
                for cls, x, y, w, h in labels:
                    draw.rectangle(((x-w/2)*SIZE, (y-h/2)*SIZE, (x+w/2)*SIZE, (y+h/2)*SIZE), outline="red", width=2)
                    draw.text(((x-w/2)*SIZE, max(0, (y-h/2)*SIZE-12)), CLASSES[cls], fill="red")
                im.save(root/"preview"/f"{sample_id}.png")
            records.append({"id": sample_id, "kind": kind, "seed": seed, "group_id": f"scene-{seed}", "generator": VERSION, "engine": "Gazebo Harmonic", "image": str(destination.relative_to(root)), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "labels": labels})
            (root/"manifest.json").write_text(json.dumps({"purpose": {"challenge": "challenge_evaluation", "demo": "presentation_capture", "metal": "metal_adaptation", "varied": "training_dataset"}.get(args.profile, "visual_review"), "profile": args.profile, "gazebo_version": gazebo_version, "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "samples": records}, indent=2))
            print(f"captured {sample_id}: {labels}", flush=True)
    (root/"data.yaml").write_text("path: .\n# Review samples: create independent grouped splits before training.\nnames:\n  0: scratch\n  1: dent\n  2: contamination\n")
    print(f"PASS: {len(records)} Gazebo camera samples saved in {root}", flush=True)

if __name__ == "__main__":
    main()
