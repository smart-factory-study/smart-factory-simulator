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


CHIP_PROFILES = ("chip", "printed-chip", "bright-chip", "demo-chip")
BRIGHT_PROFILES = ("bright-chip", "demo-chip")
# bright-chip ranges, tuned so rendered surface and scratch luma match Three.js captures.
BRIGHT_LIFT = (0.52, 0.60)
BRIGHT_TONE = (0.92, 1.0)
BRIGHT_GLOW = (0.44, 0.54)
BRIGHT_LENGTH = (0.028, 0.052)
BRIGHT_WIDTH = (0.0008, 0.0019)
# Dent radius is 1.2x the demo range (the demo camera shows the chip about 1.2x larger in pixels); residue keeps it, tuned on box size.
BRIGHT_RESIDUE_RADIUS = (0.005, 0.012)
BRIGHT_DENT_RADIUS = (0.0048, 0.0108)
BRIGHT_RESIDUE_TONE = (0.85, 0.95)
BRIGHT_RESIDUE_GLOW = (0.40, 0.50)
BRIGHT_RIM_GLOW = (0.32, 0.44)
BRIGHT_RIM_DIRECTION = -math.pi/4
# demo-chip: the rim faces the image lower right as in the demo (bright-chip had it mirrored).
DEMO_RIM_DIRECTION = BRIGHT_RIM_DIRECTION + math.pi
# demo-chip: darker texture plus more emissive lift keeps the surface level but raises marking contrast.
DEMO_TEXTURE_DARKEN = 30
DEMO_LIFT_BOOST = 0.07
BRIGHT_PIT_TRANSPARENCY = 0.97


def printed_chip_surface(folder, rng, lift=0.0, mono=False):
    """Create a shared printed surface with a broad inspection-light gradient.

    lift adds a uniform emissive term that brightens the rendered surface.
    mono draws the demo layout: bold monospace lines 14% and 11% of the face width high,
    left aligned at -0.35 L, centered at +0.12 W and -0.10 W. It uses the same random draws.
    """
    from PIL import Image, ImageDraw, ImageFont

    width, height = 440, 320
    center_x = rng.uniform(0.42, 0.61)
    center_y = rng.uniform(0.38, 0.56)
    base = rng.uniform(94, 123) - (DEMO_TEXTURE_DARKEN if mono else 0)
    peak = rng.uniform(67, 112)
    image = Image.new("RGB", (width, height))
    pixels = []
    for y in range(height):
        for x in range(width):
            distance = ((x/width-center_x)/0.42)**2 + ((y/height-center_y)/0.48)**2
            level = round(base + peak*math.exp(-distance))
            pixels.append((level, level, min(255, level+3)))
    image.putdata(pixels)
    draw = ImageDraw.Draw(image)
    mark = rng.choice(("SF-D8G", "SF-D16G", "MX-08G", "SF-A8B"))
    speed = rng.choice(("DDR4-3200", "DDR4-2666", "DDR4-3600"))
    size = rng.randrange(25, 34)
    ink = rng.randrange(221, 251)
    x, y = rng.randrange(52, 75), rng.randrange(97, 116)
    if mono:
        # 1.2x: the demo camera shows the chip about 1.2x larger in pixels.
        scale, ink, dx, dy = 1.2*size/29.5, 235 + (ink-221)//2, x-63, y-106
        for text, h, line in ((mark, 0.14, 0.12), (speed, 0.11, -0.10)):
            font = ImageFont.truetype("DejaVuSansMono-Bold.ttf", round(h*height*scale))
            draw.text((66+dx, height/2 - line*height + dy), text, font=font, fill=(ink,)*3, anchor="lm")
    else:
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", size)
        except OSError:
            font = ImageFont.load_default()
        draw.text((x, y), mark, font=font, fill=(ink,)*3)
        draw.text((x, y+55), speed, font=font, fill=(ink,)*3)
    draw.ellipse((25, 23, 47, 45), fill=(200, 200, 204))
    image.save(folder / "chip-face.png")
    (folder / "aluminum.mtl").write_text(
        "newmtl aluminum\nKa 0.2 0.2 0.2\nKd 0.85 0.85 0.85\n"
        "Ks 0.15 0.15 0.15\nNs 30\nillum 2\nmap_Kd chip-face.png\n")
    mesh = folder / "chip-face.obj"
    write_surface(mesh, [(-.055,-.04,.02),(.055,-.04,.02),(.055,.04,.02),(-.055,.04,.02)],
                  [(1,2,3),(1,3,4)])
    # Rotate the UVs so both printed lines read correctly from the overhead camera.
    lines = []
    for line in mesh.read_text().splitlines():
        if line.startswith("vt "):
            _, u, v = line.split()
            line = f"vt {1-float(u)} {1-float(v)}"
        lines.append(line)
    mesh.write_text("\n".join(lines) + "\n")
    face = visual("surface", f"<mesh><uri>{mesh.as_uri()}</uri></mesh>", color="0.70 0.70 0.72")
    texture_uri = (folder / "chip-face.png").as_uri()
    material_pbr = (f"<pbr><metal><albedo_map>{texture_uri}</albedo_map>"
                    "<metalness>0.1</metalness><roughness>0.55</roughness></metal></pbr>")
    if lift:
        material_pbr = f"<emissive>{lift:.3f} {lift:.3f} {lift+0.01:.3f} 1</emissive>" + material_pbr
    return face.replace("</material>", material_pbr + "</material>")


def chip_scene(folder, kind, rng, printed=False, bright=False, mono=False):
    """Build a neutral chip and a separately labeled scratch for the Gazebo camera."""
    shade = rng.uniform(0.50, 0.72)
    face = f"{shade:.3f} {shade:.3f} {shade+0.016:.3f}"
    parts = [
        visual("package", "<box><size>0.113 0.083 0.016</size></box>", "0 0 0.008 0 0 0", "0.16 0.18 0.20"),
        visual("surface", "<box><size>0.110 0.080 0.004</size></box>", "0 0 0.018 0 0 0", face),
        visual("pin_one", "<cylinder><radius>0.0025</radius><length>0.0003</length></cylinder>",
               "-0.046 0.030 0.02015 0 0 0", "0.59 0.59 0.61"),
    ]
    if printed:
        # bright: light surface with a faint scratch, matching the Three.js demo captures.
        lift = (rng.uniform(*BRIGHT_LIFT) + (DEMO_LIFT_BOOST if mono else 0)) if bright else 0.0
        parts = [parts[0], printed_chip_surface(folder, rng, lift, mono)]
    if kind == "normal":
        return parts, ""
    if kind in ("dent", "contamination"):
        return parts, bright_mark(folder, kind, rng, DEMO_RIM_DIRECTION if mono else BRIGHT_RIM_DIRECTION)

    angle = rng.uniform(-math.pi, math.pi)
    width = rng.uniform(*(BRIGHT_WIDTH if bright else (0.00055, 0.00165)))
    length = rng.uniform(*(BRIGHT_LENGTH if bright else (0.020, 0.046)))
    cx, cy = rng.uniform(-0.022, 0.022), rng.uniform(-0.012, 0.012)
    bend = rng.uniform(-0.003, 0.003)
    vertices = []
    for i in range(13):
        t = i / 12
        x = length * (t - 0.5)
        y = bend * math.sin(math.pi*t) + (rng.uniform(-0.45*width, 0.45*width) if 0 < i < 12 else 0)
        thickness = width*rng.uniform(0.65, 1.25)
        for edge in (-1, 1):
            v = y + edge*thickness/2
            vertices.append((cx+x*math.cos(angle)-v*math.sin(angle),
                             cy+x*math.sin(angle)+v*math.cos(angle), 0.0203))
    mesh = folder / "scratch.obj"
    lines = [f"v {x} {y} {z}" for x,y,z in vertices]
    lines.append("vn 0 0 1")
    for i in range(1, 24, 2):
        lines.extend((f"f {i}//1 {i+2}//1 {i+1}//1", f"f {i+1}//1 {i+2}//1 {i+3}//1"))
    mesh.write_text("\n".join(lines) + "\n")
    tone = rng.uniform(*(BRIGHT_TONE if bright else (0.66, 0.95)))
    color = f"{tone:.3f} {tone:.3f} {tone:.3f}"
    scratch = visual("scratch", f"<mesh><uri>{mesh.as_uri()}</uri></mesh>", color=color)
    glow = rng.uniform(*(BRIGHT_GLOW if bright else (0.12, 0.32)))
    return parts, scratch.replace("</material>", f"<emissive>{glow} {glow} {glow} 1</emissive></material>")


def flat_mesh(path, triangles, z):
    """Write counter-clockwise (x, y) triangles as an upward-facing OBJ at height z."""
    lines, faces = ["vn 0 0 1"], []
    for i, triangle in enumerate(triangles):
        lines += [f"v {x:.6f} {y:.6f} {z}" for x, y in triangle]
        faces.append(f"f {3*i+1}//1 {3*i+2}//1 {3*i+3}//1")
    path.write_text("\n".join(lines + faces) + "\n")


def fan(cx, cy, radii):
    """Triangles of a star-shaped polygon around (cx, cy), one radius per evenly spaced angle."""
    n = len(radii)
    ring = [(cx + r*math.cos(2*math.pi*i/n), cy + r*math.sin(2*math.pi*i/n)) for i, r in enumerate(radii)]
    return [((cx, cy), ring[i], ring[(i+1) % n]) for i in range(n)]


def glowing(name, mesh, tone, glow, transparency=0.0):
    color = f"{tone:.3f} {tone:.3f} {tone:.3f}"
    out = visual(name, f"<mesh><uri>{mesh.as_uri()}</uri></mesh>", color=color)
    out = out.replace("</material>", f"<emissive>{glow:.3f} {glow:.3f} {glow:.3f} 1</emissive></material>")
    return out.replace("</visual>", f"<transparency>{transparency}</transparency></visual>") if transparency else out


def bright_mark(folder, kind, rng, rim_direction=BRIGHT_RIM_DIRECTION):
    """Faint bright-chip dent (light rim arc) or pale lobed contamination residue with satellite dots."""
    if kind == "contamination":
        r = rng.uniform(*BRIGHT_RESIDUE_RADIUS)
        lobes = rng.randint(5, 9)
        terms = [(m, rng.uniform(0, 0.1), rng.uniform(0, 2*math.pi)) for m in (lobes, lobes+2, 2*lobes+1)]
        # Keep the whole residue (blob plus dots, 1.6 r) on the 0.110 x 0.080 face.
        cx = rng.uniform(-0.051 + 1.6*r, 0.051 - 1.6*r)
        cy = rng.uniform(-0.036 + 1.6*r, 0.036 - 1.6*r)
        radii = []
        for i in range(64):
            phi = 2*math.pi*i/64
            k = 1 + sum(a*math.sin(m*phi + b) for m, a, b in terms)
            radii.append(min(1.3*r, max(0.7*r, r*k)))
        triangles = fan(cx, cy, radii)
        for _ in range(rng.randint(3, 6)):
            phi, dist, dot = rng.uniform(0, 2*math.pi), rng.uniform(1.1*r, 1.45*r), rng.uniform(0.05*r, 0.15*r)
            triangles += fan(cx + dist*math.cos(phi), cy + dist*math.sin(phi), [dot]*12)
        mesh, halo = folder / "contamination.obj", folder / "contamination-halo.obj"
        flat_mesh(mesh, triangles, 0.0204)
        # Nearly invisible halo so the labeled box spans 1.6 r (blob and dots), as in the demo ground truth.
        flat_mesh(halo, fan(cx, cy, [1.6*r]*32), 0.0203)
        return (glowing("contamination", mesh, rng.uniform(*BRIGHT_RESIDUE_TONE), rng.uniform(*BRIGHT_RESIDUE_GLOW))
                + glowing("contamination_halo", halo, 0.5, 0.0, BRIGHT_PIT_TRANSPARENCY))
    r = rng.uniform(*BRIGHT_DENT_RADIUS)
    depth = rng.uniform(0.3, 1.0)
    cx = rng.uniform(-0.051 + 1.2*r, 0.051 - 1.2*r)
    cy = rng.uniform(-0.036 + 1.2*r, 0.036 - 1.2*r)
    # Light rim: 120 degree band between 1.05 r and 1.2 r, facing away from the light.
    start = rim_direction - math.pi/3
    steps = [start + (2*math.pi/3)*i/16 for i in range(17)]
    rim = []
    for a0, a1 in zip(steps, steps[1:]):
        p = lambda radius, a: (cx + radius*math.cos(a), cy + radius*math.sin(a))
        rim += [(p(1.05*r, a0), p(1.2*r, a0), p(1.2*r, a1)), (p(1.05*r, a0), p(1.2*r, a1), p(1.05*r, a1))]
    rim_mesh, area_mesh = folder / "dent-rim.obj", folder / "dent-area.obj"
    flat_mesh(rim_mesh, rim, 0.0204)
    # Nearly invisible pit so the labeled box spans the whole dent (1.2 r), as in the demo ground truth.
    flat_mesh(area_mesh, fan(cx, cy, [1.2*r]*32), 0.0203)
    gain = rng.uniform(*BRIGHT_RIM_GLOW)
    return (glowing("dent_rim", rim_mesh, 0.9, gain*depth + BRIGHT_RIM_GLOW[0]*(1-depth))
            + glowing("dent_area", area_mesh, 0.5, 0.0, BRIGHT_PIT_TRANSPARENCY))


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
    if profile in CHIP_PROFILES:
        yaw = math.pi/2 + rng.uniform(-0.18, 0.18)
        height = rng.uniform(0.265, 0.30)
        intensity = rng.uniform(0.35, 0.62)
        if profile in ("printed-chip", *BRIGHT_PROFILES):
            intensity = min(1.0, intensity + 0.42)
    background = "0.68 0.70 0.72" if profile in CHIP_PROFILES else "0.02 0.025 0.03"
    # Four strips surround a recessed patch; a separate lower body closes the chip.
    parts = [box("body", 0, 0, 0.008, 0.11, 0.08, 0.016)]
    defect = ""
    if profile in CHIP_PROFILES:
        parts, defect = chip_scene(folder, kind, rng, printed=profile != "chip",
                                  bright=profile in BRIGHT_PROFILES, mono=profile == "demo-chip")
    elif kind in ("scratch", "dent"):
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
      <scene><ambient>0.26 0.26 0.26 1</ambient><background>{background} 1</background><shadows>true</shadows></scene>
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
    parser.add_argument("--profile", choices=("baseline", "challenge", "demo", "metal", "varied", *CHIP_PROFILES), default="baseline")
    parser.add_argument("--per-class", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()
    allowed = ("normal", *CLASSES) if args.profile in BRIGHT_PROFILES else ("normal", "scratch")
    if args.profile in CHIP_PROFILES and args.kind not in allowed:
        parser.error(f"{args.profile} profile requires --kind {' or '.join(allowed)}")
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
