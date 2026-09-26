// .glb 로드, 노드 찾기, 배치, 기준값(Layout) 계산 (spec 07 2절, 01 2절, ASSET_PLAN 2.2·2.3절).
//
// web은 ASSET_PLAN 2.3절 표의 노드만 이름으로 찾는다. 하나라도 없으면 없는 이름을 돌려주고
// 시작하지 않는다(대체 위치를 추측하지 않는다). 배치 좌표는 코드에 적지 않고 conveyor의
// mount_* 월드 위치를 쓴다. Empty는 위치만 의미가 있다(방향은 쓰지 않는다).

import { Mesh, Vector3, type Object3D } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { LinePath } from "./kinematics";

export const MODELS = ["conveyor", "polisher", "inspection_camera"] as const;
export type ModelName = (typeof MODELS)[number];

/** server가 제공하는 경로 (D-23) */
export function modelUrl(model: ModelName): string {
  return `/models/${model}.glb`;
}

/** 롤러 노드 이름 (ASSET_PLAN 2.3절). 하나 이상 있어야 한다 */
export const ROLLER_PATTERN = /^roller_\d{2}$/;
/** 누락 표시에 쓰는 롤러 이름 */
export const ROLLER_LABEL = "roller_NN";

/**
 * web이 이름으로 찾는 노드 (ASSET_PLAN 2.3절 중 web이 쓰는 것, 01 2절 표).
 * 각 목록의 첫 이름이 모델의 루트다. 롤러는 ROLLER_PATTERN으로 따로 찾는다.
 * feeder·outlet은 움직이지 않고 web이 찾지 않으므로 넣지 않는다.
 */
export const REQUIRED_NODES: Readonly<Record<ModelName, readonly string[]>> = {
  conveyor: ["conveyor", "belt_start", "belt_end", "inspect_point", "mount_polisher", "mount_camera"],
  polisher: ["polisher", "body", "rotor", "sensor_motor01"],
  inspection_camera: ["inspection_camera", "capture_origin"],
};

export interface Roller {
  readonly node: Object3D;
  /** belt_start.y − roller.y (ASSET_PLAN 3.4절 6번) */
  readonly radius: number;
}

/** 기준값 (spec 07 2절). 위치는 모두 월드 좌표다 */
export interface Layout extends LinePath {
  readonly beltStart: Vector3;
  readonly rollers: readonly Roller[];
  /** 흔드는 노드. position = bodyRest + 오프셋 */
  readonly body: Object3D;
  /** body의 원래 로컬 position */
  readonly bodyRest: Vector3;
  /** 로컬 y 축으로 도는 헤드 */
  readonly rotor: Object3D;
  readonly sensorPos: Vector3;
  readonly captureOrigin: Vector3;
}

export type AssembleResult =
  | { readonly ok: true; readonly layout: Layout }
  | { readonly ok: false; readonly missing: readonly string[] };

function findRollers(root: Object3D): Object3D[] {
  const out: Object3D[] = [];
  root.traverse((o) => {
    if (ROLLER_PATTERN.test(o.name)) out.push(o);
  });
  return out.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
}

/** 모델 하나에서 없는 노드 이름 목록. 모델 이름을 앞에 붙인다(예: "polisher/rotor") */
export function missingNodes(model: ModelName, scene: Object3D): string[] {
  const missing = REQUIRED_NODES[model]
    .filter((name) => scene.getObjectByName(name) === undefined)
    .map((name) => `${model}/${name}`);
  if (model === "conveyor" && findRollers(scene).length === 0) {
    missing.push(`${model}/${ROLLER_LABEL}`);
  }
  return missing;
}

function node(scene: Object3D, name: string): Object3D {
  const o = scene.getObjectByName(name);
  if (!o) throw new Error(`노드 없음: ${name}`); // missingNodes를 먼저 확인하므로 오지 않는다
  return o;
}

function worldPos(o: Object3D): Vector3 {
  return o.getWorldPosition(new Vector3());
}

/** parent를 포함한 트리 전체의 월드 행렬을 갱신한다 (ASSET_PLAN 2.2절) */
function updateWorld(parent: Object3D): void {
  let top = parent;
  while (top.parent) top = top.parent;
  top.updateMatrixWorld(true);
}

/**
 * 세 모델(GLTF scene)을 parent 아래에 배치하고 Layout을 계산한다 (spec 07 2절 순서).
 * conveyor 루트를 원점에 → updateMatrixWorld(true) → mount_* 월드 위치에 장비 루트
 * → 다시 updateMatrixWorld(true) → 기준값. 모든 메시는 그림자를 주고받는다.
 * 노드가 하나라도 없으면 아무것도 붙이지 않고 없는 이름을 돌려준다.
 */
export function assembleLine(
  parent: Object3D,
  scenes: Readonly<Record<ModelName, Object3D>>,
): AssembleResult {
  const missing = MODELS.flatMap((m) => missingNodes(m, scenes[m]));
  if (missing.length > 0) return { ok: false, missing };

  const conveyor = node(scenes.conveyor, "conveyor");
  const polisher = node(scenes.polisher, "polisher");
  const camera = node(scenes.inspection_camera, "inspection_camera");

  parent.add(conveyor);
  updateWorld(parent);
  conveyor.position.copy(parent.worldToLocal(new Vector3(0, 0, 0)));
  updateWorld(parent);

  const mountPolisher = worldPos(node(conveyor, "mount_polisher"));
  const mountCamera = worldPos(node(conveyor, "mount_camera"));
  parent.add(polisher);
  parent.add(camera);
  polisher.position.copy(parent.worldToLocal(mountPolisher.clone()));
  camera.position.copy(parent.worldToLocal(mountCamera.clone()));
  updateWorld(parent);

  const beltStart = worldPos(node(conveyor, "belt_start"));
  const beltEnd = worldPos(node(conveyor, "belt_end"));
  const inspect = worldPos(node(conveyor, "inspect_point"));
  const body = node(polisher, "body");

  for (const root of [conveyor, polisher, camera]) {
    root.traverse((o) => {
      if (o instanceof Mesh) {
        o.castShadow = true;
        o.receiveShadow = true;
      }
    });
  }

  return {
    ok: true,
    layout: {
      beltStart,
      beltTopY: beltStart.y,
      inspectDist: inspect.x - beltStart.x,
      defectDist: mountPolisher.x - beltStart.x,
      endDist: beltEnd.x - beltStart.x,
      rollers: findRollers(conveyor).map((r) => ({ node: r, radius: beltStart.y - worldPos(r).y })),
      body,
      bodyRest: body.position.clone(),
      rotor: node(polisher, "rotor"),
      sensorPos: worldPos(node(polisher, "sensor_motor01")),
      captureOrigin: worldPos(node(camera, "capture_origin")),
    },
  };
}

/** 세 모델을 병렬로 불러온다. 하나라도 실패하면 그 URL을 담은 오류로 거부된다 */
export async function loadModels(
  loader: GLTFLoader = new GLTFLoader(),
): Promise<Record<ModelName, Object3D>> {
  const scenes = await Promise.all(
    MODELS.map(async (m) => {
      const url = modelUrl(m);
      try {
        return (await loader.loadAsync(url)).scene;
      } catch (e) {
        throw new Error(`${url} 로드 실패 (${e instanceof Error ? e.message : String(e)})`);
      }
    }),
  );
  return { conveyor: scenes[0]!, polisher: scenes[1]!, inspection_camera: scenes[2]! };
}
