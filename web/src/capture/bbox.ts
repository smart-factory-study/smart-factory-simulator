// 결함 로컬 AABB → 캡처 이미지 bbox (spec 07 7절, D-26). 순수 함수.
//
// bounds의 네 모서리를 칩 윗면 높이(칩 로컬 y = T/2 + 0.0002)의 로컬 점으로 만든다.
// 결함 좌표 (u, v) → 칩 로컬 (x, z) = (u, −v) (04 4절: v는 월드 −Z 쪽이 양수, chip.ts와 같다).
// 캡처 자세의 칩 matrixWorld로 월드로 옮기고 캡처 카메라로 투영한다.

import { Vector3, type Camera, type Matrix4 } from "three";
import type { Bounds } from "../defects/shapes";

export type Bbox = [number, number, number, number];

function clamp(x: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, x));
}

/** 정수 [lo, hi]를 [0, size] 안에서 hi > lo가 되게 1 px 넓힌다 */
function widen(lo: number, hi: number, size: number): [number, number] {
  if (lo < hi) return [lo, hi];
  return hi < size ? [lo, hi + 1] : [lo - 1, hi];
}

/**
 * spec 07 7절 projectBounds(bounds, chipMatrixWorld, camera, width, height).
 * topY는 윗면의 칩 로컬 높이(T/2 + TOP_LIFT). camera의 matrixWorldInverse가 최신이어야 한다.
 * 결과 [x1, y1, x2, y2]는 정수, 0 ≤ x1 < x2 ≤ width, 0 ≤ y1 < y2 ≤ height.
 */
export function projectBounds(
  bounds: Bounds,
  chipMatrixWorld: Matrix4,
  camera: Camera,
  width: number,
  height: number,
  topY: number,
): Bbox {
  let xMin = Infinity;
  let xMax = -Infinity;
  let yMin = Infinity;
  let yMax = -Infinity;
  const p = new Vector3();
  for (const u of [bounds.uMin, bounds.uMax]) {
    for (const v of [bounds.vMin, bounds.vMax]) {
      p.set(u, topY, -v).applyMatrix4(chipMatrixWorld).project(camera);
      const x = ((p.x + 1) / 2) * width;
      const y = ((1 - p.y) / 2) * height;
      xMin = Math.min(xMin, x);
      xMax = Math.max(xMax, x);
      yMin = Math.min(yMin, y);
      yMax = Math.max(yMax, y);
    }
  }
  const [x1, x2] = widen(
    clamp(Math.floor(xMin), 0, width),
    clamp(Math.ceil(xMax), 0, width),
    width,
  );
  const [y1, y2] = widen(
    clamp(Math.floor(yMin), 0, height),
    clamp(Math.ceil(yMax), 0, height),
    height,
  );
  return [x1, y1, x2, y2];
}
