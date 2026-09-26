// WEB-3 A3: projectBounds (spec 07 7절, 10 3.5절).
import { describe, expect, it } from "vitest";
import { Object3D } from "three";
import { projectBounds, type Bbox } from "../src/capture/bbox";
import { createCaptureCamera } from "../src/capture/camera";
import { TOP_LIFT } from "../src/scene/chip";
import type { Bounds } from "../src/defects/shapes";

const [L, W, T] = [0.11, 0.08, 0.012];
const BELT_TOP = 0.8;
const INSPECT = { x: 1.1, z: 0.02 };
const TOP_Y = T / 2 + TOP_LIFT;

function knownCamera() {
  const r = createCaptureCamera({
    origin: { x: INSPECT.x, y: BELT_TOP + T + 0.3, z: INSPECT.z },
    beltTopY: BELT_TOP,
    chipThickness: T,
    fieldM: 0.16,
    width: 640,
    height: 640,
  });
  if (!r.ok) throw new Error(r.error);
  return r.camera;
}

/** 검사 지점에 놓인 칩(몸체 중심이 원점)의 matrixWorld */
function chipMatrix(dx = 0, dz = 0, yaw = 0) {
  const o = new Object3D();
  o.position.set(INSPECT.x + dx, BELT_TOP + T / 2, INSPECT.z + dz);
  o.rotation.y = yaw;
  o.updateMatrixWorld(true);
  return o.matrixWorld;
}

const FULL: Bounds = { uMin: -L / 2, uMax: L / 2, vMin: -W / 2, vMax: W / 2 };

function expectValid(b: Bbox): void {
  const [x1, y1, x2, y2] = b;
  for (const n of b) expect(Number.isInteger(n)).toBe(true);
  expect(x1).toBeGreaterThanOrEqual(0);
  expect(y1).toBeGreaterThanOrEqual(0);
  expect(x2).toBeLessThanOrEqual(640);
  expect(y2).toBeLessThanOrEqual(640);
  expect(x1).toBeLessThan(x2);
  expect(y1).toBeLessThan(y2);
}

describe("projectBounds", () => {
  it("칩 윗면 전체 AABB가 이미지 중앙에 대칭이고 폭이 640 × 0.11 / 0.16 ± 2 px", () => {
    const b = projectBounds(FULL, chipMatrix(), knownCamera(), 640, 640, TOP_Y);
    expectValid(b);
    const [x1, y1, x2, y2] = b;
    expect(Math.abs(x1 + x2 - 640)).toBeLessThanOrEqual(1);
    expect(Math.abs(y1 + y2 - 640)).toBeLessThanOrEqual(1);
    expect(Math.abs(x2 - x1 - (640 * 0.11) / 0.16)).toBeLessThanOrEqual(2);
    expect(Math.abs(y2 - y1 - (640 * 0.08) / 0.16)).toBeLessThanOrEqual(2);
  });

  it("v > 0(월드 −Z)은 이미지 위쪽, u > 0(+X)은 오른쪽", () => {
    const cam = knownCamera();
    const up = projectBounds({ uMin: -0.01, uMax: 0.01, vMin: 0.01, vMax: 0.03 }, chipMatrix(), cam, 640, 640, TOP_Y);
    expectValid(up);
    expect(up[3]).toBeLessThan(320);
    const right = projectBounds({ uMin: 0.01, uMax: 0.03, vMin: -0.01, vMax: 0.01 }, chipMatrix(), cam, 640, 640, TOP_Y);
    expectValid(right);
    expect(right[0]).toBeGreaterThan(320);
  });

  it("칩 오프셋·yaw를 matrixWorld로 반영한다", () => {
    const cam = knownCamera();
    const moved = projectBounds(FULL, chipMatrix(0.01, 0.02), cam, 640, 640, TOP_Y);
    const base = projectBounds(FULL, chipMatrix(), cam, 640, 640, TOP_Y);
    expect(moved[0] - base[0]).toBeGreaterThanOrEqual(38); // 0.01 m ≈ 40 px 오른쪽
    expect(moved[1] - base[1]).toBeGreaterThanOrEqual(78); // +Z 0.02 m ≈ 80 px 아래
    const turned = projectBounds(FULL, chipMatrix(0, 0, (10 * Math.PI) / 180), cam, 640, 640, TOP_Y);
    expectValid(turned);
    expect(turned[2] - turned[0]).toBeGreaterThan(base[2] - base[0]);
  });

  it("범위 밖 점은 잘린다", () => {
    const big: Bounds = { uMin: -0.2, uMax: 0.2, vMin: -0.2, vMax: 0.2 };
    expect(projectBounds(big, chipMatrix(), knownCamera(), 640, 640, TOP_Y)).toEqual([0, 0, 640, 640]);
    const half: Bounds = { uMin: 0, uMax: 0.3, vMin: -0.01, vMax: 0.01 };
    const b = projectBounds(half, chipMatrix(), knownCamera(), 640, 640, TOP_Y);
    expectValid(b);
    expect(b[2]).toBe(640);
    const outside: Bounds = { uMin: 0.2, uMax: 0.3, vMin: 0.2, vMax: 0.3 };
    expectValid(projectBounds(outside, chipMatrix(), knownCamera(), 640, 640, TOP_Y));
  });

  it("결과가 정수이고 크기가 0이면 1 px 넓힌다", () => {
    const point: Bounds = { uMin: 0.001, uMax: 0.001, vMin: 0, vMax: 0 };
    const b = projectBounds(point, chipMatrix(), knownCamera(), 640, 640, TOP_Y);
    expectValid(b);
    expect(b[2] - b[0]).toBeLessThanOrEqual(1);
  });
});
