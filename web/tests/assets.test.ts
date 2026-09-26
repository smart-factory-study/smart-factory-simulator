// WEB-2 A2 (D-42): assets.ts가 찾는 노드(REQUIRED_NODES, ASSET_PLAN 2.3절)가 blender/exports의
// 세 GLB에 모두 있고 roller_NN이 하나 이상이다. 합성 노드 트리에서 Layout의
// inspectDist·defectDist·endDist·롤러 반지름이 ASSET_PLAN 2.1절 값이다.
import { readFileSync } from "node:fs";
import { BoxGeometry, Group, Mesh, Object3D, Scene } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { describe, expect, it } from "vitest";
import {
  assembleLine,
  missingNodes,
  MODELS,
  REQUIRED_NODES,
  ROLLER_PATTERN,
  type ModelName,
} from "../src/scene/assets";

// ---------- 실제 GLB ----------

function glbPath(model: ModelName): URL {
  return new URL(`../../blender/exports/${model}.glb`, import.meta.url);
}

/** GLB의 JSON chunk를 읽는다 (glTF 2.0 바이너리: 12바이트 머리 + chunk들) */
function readGlbJson(model: ModelName): { nodes?: { name?: string }[] } {
  const buf = readFileSync(glbPath(model));
  expect(buf.readUInt32LE(0)).toBe(0x46546c67); // "glTF"
  expect(buf.readUInt32LE(4)).toBe(2);
  const length = buf.readUInt32LE(12);
  expect(buf.readUInt32LE(16)).toBe(0x4e4f534a); // "JSON"
  return JSON.parse(buf.subarray(20, 20 + length).toString("utf8"));
}

function nodeNames(model: ModelName): string[] {
  return (readGlbJson(model).nodes ?? []).map((n) => n.name ?? "");
}

describe("blender/exports의 GLB", () => {
  for (const model of MODELS) {
    it(`${model}.glb에 REQUIRED_NODES가 모두 있다`, () => {
      const names = new Set(nodeNames(model));
      const missing = REQUIRED_NODES[model].filter((n) => !names.has(n));
      expect(missing).toEqual([]);
    });
  }

  it("conveyor.glb에 roller_NN이 하나 이상 있다", () => {
    const rollers = nodeNames("conveyor").filter((n) => ROLLER_PATTERN.test(n));
    expect(rollers.length).toBeGreaterThanOrEqual(1);
  });

  it("각 모델의 첫 REQUIRED_NODES 이름이 루트다", () => {
    for (const model of MODELS) {
      const gltf = readGlbJson(model) as { nodes: { name?: string }[]; scenes: { nodes: number[] }[] };
      const roots = gltf.scenes[0]!.nodes.map((i) => gltf.nodes[i]!.name);
      expect(roots).toEqual([REQUIRED_NODES[model][0]]);
    }
  });
});

// ---------- 합성 노드 트리 ----------
// ASSET_PLAN 2.1절 값을 glTF 좌표(Y-up, Blender (x, y, z) → (x, z, −y))로 옮긴 트리.
// belt_start x = −1.5, 장비 1.0 m, 검사 2.0 m, 벨트 3.0 m, 벨트 윗면 0.80 m, 롤러 반지름 0.04 m.

const BELT_TOP = 0.8;
const ROLLER_R = 0.04;
const CAPTURE_Y = 1.112;

function named<T extends Object3D>(o: T, name: string, x = 0, y = 0, z = 0): T {
  o.name = name;
  o.position.set(x, y, z);
  return o;
}

const mesh = () => new Mesh(new BoxGeometry(0.01, 0.01, 0.01));

function syntheticScenes(): Record<ModelName, Object3D> {
  const conveyor = named(new Group(), "conveyor");
  conveyor.add(
    named(new Object3D(), "belt_start", -1.5, BELT_TOP, 0),
    named(new Object3D(), "belt_end", 1.5, BELT_TOP, 0),
    named(new Object3D(), "inspect_point", 0.5, BELT_TOP, 0),
    named(new Object3D(), "mount_polisher", -0.5, 0, 0),
    named(new Object3D(), "mount_camera", 0.5, 0, 0),
    named(mesh(), "feeder", -1.6, 0.4, 0),
    named(mesh(), "outlet", 1.6, 0.4, 0),
  );
  for (let i = 0; i <= 10; i++) {
    const name = `roller_${String(i).padStart(2, "0")}`;
    conveyor.add(named(mesh(), name, -1.5 + 0.3 * i, BELT_TOP - ROLLER_R, 0));
  }
  const polisher = named(new Group(), "polisher");
  const body = named(new Group(), "body", 0, 0.9, 0);
  body.add(named(mesh(), "rotor", 0, 0.05, 0), named(new Object3D(), "sensor_motor01", 0.1, 0.3, 0.05));
  polisher.add(named(mesh(), "base", 0, 0.2, 0), body);
  const camera = named(new Group(), "inspection_camera");
  camera.add(named(new Object3D(), "capture_origin", 0, CAPTURE_Y, 0));

  // GLTFLoader처럼 각 루트를 이름 없는 scene 그룹 아래에 둔다
  const wrap = (root: Object3D) => new Group().add(root);
  return { conveyor: wrap(conveyor), polisher: wrap(polisher), inspection_camera: wrap(camera) };
}

describe("assembleLine (합성 노드 트리)", () => {
  it("Layout의 거리와 롤러 반지름이 기대값이다", () => {
    const scene = new Scene();
    const line = new Group();
    scene.add(line);
    const result = assembleLine(line, syntheticScenes());
    if (!result.ok) throw new Error(`missing: ${result.missing.join(", ")}`);
    const L = result.layout;
    expect(L.inspectDist).toBeCloseTo(2.0, 9);
    expect(L.defectDist).toBeCloseTo(1.0, 9);
    expect(L.endDist).toBeCloseTo(3.0, 9);
    expect(L.beltTopY).toBeCloseTo(BELT_TOP, 9);
    expect(L.beltStart.toArray()).toEqual([-1.5, BELT_TOP, 0]);
    expect(L.rollers).toHaveLength(11);
    for (const r of L.rollers) expect(r.radius).toBeCloseTo(ROLLER_R, 9);
  });

  it("장비 루트를 mount_* 월드 위치에 둔다", () => {
    const scene = new Scene();
    const line = new Group();
    scene.add(line);
    const result = assembleLine(line, syntheticScenes());
    if (!result.ok) throw new Error("missing");
    const L = result.layout;
    expect(L.captureOrigin.x).toBeCloseTo(0.5, 9);
    expect(L.captureOrigin.y).toBeCloseTo(CAPTURE_Y, 9);
    expect(L.captureOrigin.z).toBeCloseTo(0, 9);
    expect(L.sensorPos.toArray().map((v) => +v.toFixed(9))).toEqual([-0.4, 1.2, 0.05]);
    expect(L.body.name).toBe("body");
    expect(L.rotor.name).toBe("rotor");
    expect(L.bodyRest.toArray()).toEqual([0, 0.9, 0]);
    // 루트는 parent 바로 아래로 옮겨진다
    expect(line.children.map((c) => c.name).sort()).toEqual(["conveyor", "inspection_camera", "polisher"]);
  });

  it("노드가 없으면 없는 이름을 모두 돌려주고 아무것도 붙이지 않는다", () => {
    const scenes = syntheticScenes();
    for (const name of ["rotor", "capture_origin"]) {
      const o = (name === "rotor" ? scenes.polisher : scenes.inspection_camera).getObjectByName(name)!;
      o.removeFromParent();
    }
    scenes.conveyor.getObjectByName("conveyor")!.children
      .filter((c) => ROLLER_PATTERN.test(c.name))
      .forEach((c) => c.removeFromParent());
    const line = new Group();
    const result = assembleLine(line, scenes);
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.missing).toEqual(["conveyor/roller_NN", "polisher/rotor", "inspection_camera/capture_origin"]);
    expect(line.children).toHaveLength(0);
  });

  it("missingNodes: 모든 노드가 있으면 빈 목록", () => {
    const scenes = syntheticScenes();
    for (const m of MODELS) expect(missingNodes(m, scenes[m])).toEqual([]);
  });
});

// ---------- 실제 GLB를 GLTFLoader로 (브라우저와 같은 로더, node에서 parse) ----------

describe("assembleLine (실제 GLB)", () => {
  it("GLTFLoader로 읽은 세 GLB의 Layout이 ASSET_PLAN 2.1절 값이다", async () => {
    const loader = new GLTFLoader();
    const load = async (m: ModelName) => {
      const b = readFileSync(glbPath(m));
      const ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer;
      return (await loader.parseAsync(ab, "")).scene;
    };
    const scenes = {
      conveyor: await load("conveyor"),
      polisher: await load("polisher"),
      inspection_camera: await load("inspection_camera"),
    };
    const line = new Group();
    new Scene().add(line);
    const result = assembleLine(line, scenes);
    if (!result.ok) throw new Error(`missing: ${result.missing.join(", ")}`);
    const L = result.layout;
    const MM = 3; // 1 mm 안 (glTF float32)
    expect(L.inspectDist).toBeCloseTo(2.0, MM);
    expect(L.defectDist).toBeCloseTo(1.0, MM);
    expect(L.endDist).toBeCloseTo(3.0, MM);
    expect(L.beltTopY).toBeCloseTo(BELT_TOP, MM);
    expect(L.rollers.length).toBeGreaterThanOrEqual(1);
    for (const r of L.rollers) expect(r.radius).toBeCloseTo(ROLLER_R, MM);
    // capture_origin은 inspect_point 바로 위, 칩 윗면(0.812 m) 위 0.30 m (D-44)
    expect(L.captureOrigin.x - L.beltStart.x).toBeCloseTo(L.inspectDist, MM);
    expect(L.captureOrigin.y).toBeCloseTo(CAPTURE_Y, MM);
  });
});
