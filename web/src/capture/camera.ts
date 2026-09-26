// 검사 카메라: 화각·방향·높이 검사 (spec 07 7절, 01 3절, D-44). DOM·WebGL 없이 쓴다.
//
// 위치 captureOrigin에서 아래(−Y)를 본다. up = (0, 0, −1)이라 이미지 오른쪽이 +X(벨트 진행),
// 위쪽이 −Z다. 수직 화각 fov = 2·atan((field_m / 2) / h), h = captureOrigin.y − 칩 윗면 높이.

import { MathUtils, PerspectiveCamera, Vector3 } from "three";
import type { Vec3Like } from "../scene/kinematics";

/** 칩 윗면에서 캡처 원점까지 허용 높이(m) (01 3절, D-44) */
export const MIN_HEIGHT = 0.2;
export const MAX_HEIGHT = 0.45;
/** 경계값(0.20, 0.45)을 부동소수 오차로 거부하지 않게 하는 여유(m) */
const HEIGHT_EPS = 1e-9;
export const NEAR = 0.01;
export const FAR = 2;

export interface CaptureCameraInput {
  /** capture_origin 월드 위치 */
  readonly origin: Vec3Like;
  /** 벨트 윗면 높이 */
  readonly beltTopY: number;
  /** 칩 두께 T */
  readonly chipThickness: number;
  /** capture.field_m: 칩 윗면 높이에서 담는 폭 */
  readonly fieldM: number;
  readonly width: number;
  readonly height: number;
}

export type CaptureCameraResult =
  | { readonly ok: true; readonly camera: PerspectiveCamera; readonly h: number; readonly fovDeg: number }
  | { readonly ok: false; readonly h: number; readonly error: string };

/** 칩 윗면(벨트 윗면 + 두께)에서 캡처 원점까지 높이 */
export function captureHeight(input: Pick<CaptureCameraInput, "origin" | "beltTopY" | "chipThickness">): number {
  return input.origin.y - (input.beltTopY + input.chipThickness);
}

/** 수직 화각(도) */
export function captureFovDeg(fieldM: number, h: number): number {
  return MathUtils.radToDeg(2 * Math.atan(fieldM / 2 / h));
}

/** 캡처 카메라를 만든다. h가 0.20~0.45 m 밖이면 오류(시작 오류로 표시한다) */
export function createCaptureCamera(input: CaptureCameraInput): CaptureCameraResult {
  const h = captureHeight(input);
  if (!(h >= MIN_HEIGHT - HEIGHT_EPS && h <= MAX_HEIGHT + HEIGHT_EPS)) {
    return {
      ok: false,
      h,
      error: `캡처 높이 ${h.toFixed(3)} m가 ${MIN_HEIGHT.toFixed(2)}~${MAX_HEIGHT.toFixed(2)} m 밖입니다`,
    };
  }
  const fovDeg = captureFovDeg(input.fieldM, h);
  const camera = new PerspectiveCamera(fovDeg, input.width / input.height, NEAR, FAR);
  camera.name = "capture_camera";
  camera.position.set(input.origin.x, input.origin.y, input.origin.z);
  camera.up.set(0, 0, -1);
  camera.lookAt(new Vector3(input.origin.x, input.origin.y - 1, input.origin.z));
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld(true);
  return { ok: true, camera, h, fovDeg };
}
