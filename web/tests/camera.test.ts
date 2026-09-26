// WEB-3 A2: 캡처 카메라 화각·방향·높이 검사 (spec 07 7절, 10 3.5절).
import { describe, expect, it } from "vitest";
import { Vector3, type PerspectiveCamera } from "three";
import { captureFovDeg, createCaptureCamera, type CaptureCameraInput } from "../src/capture/camera";

const T = 0.012;
const BELT_TOP = 0.8;
const TOP = BELT_TOP + T;

function input(h: number, x = 1.1, z = 0.02): CaptureCameraInput {
  return {
    origin: { x, y: TOP + h, z },
    beltTopY: BELT_TOP,
    chipThickness: T,
    fieldM: 0.16,
    width: 640,
    height: 640,
  };
}

/** 월드 점 → 이미지 픽셀 (07 7절 bbox와 같은 변환) */
function toImage(p: Vector3, cam: CaptureCameraInput, camera: PerspectiveCamera) {
  const ndc = p.clone().project(camera);
  return { x: ((ndc.x + 1) / 2) * cam.width, y: ((1 - ndc.y) / 2) * cam.height };
}

describe("capture camera", () => {
  it("h = 0.3, field 0.16에서 fov가 29.86° ± 0.05°", () => {
    expect(Math.abs(captureFovDeg(0.16, 0.3) - 29.86)).toBeLessThanOrEqual(0.05);
    const r = createCaptureCamera(input(0.3));
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.h).toBeCloseTo(0.3, 12);
    expect(Math.abs(r.camera.fov - 29.86)).toBeLessThanOrEqual(0.05);
    expect(r.camera.aspect).toBe(1);
    expect(r.camera.near).toBe(0.01);
    expect(r.camera.far).toBe(2);
  });

  it("칩 윗면의 +X 점은 이미지 중앙 오른쪽, −Z 점은 위쪽", () => {
    const cam = input(0.3);
    const r = createCaptureCamera(cam);
    if (!r.ok) throw new Error(r.error);
    const o = cam.origin;
    const center = toImage(new Vector3(o.x, TOP, o.z), cam, r.camera);
    expect(center.x).toBeCloseTo(320, 6);
    expect(center.y).toBeCloseTo(320, 6);

    const plusX = toImage(new Vector3(o.x + 0.04, TOP, o.z), cam, r.camera);
    expect(plusX.x).toBeGreaterThan(330);
    expect(plusX.y).toBeCloseTo(320, 6);

    const minusZ = toImage(new Vector3(o.x, TOP, o.z - 0.03), cam, r.camera);
    expect(minusZ.y).toBeLessThan(310);
    expect(minusZ.x).toBeCloseTo(320, 6);

    // 칩 윗면 높이에서 field_m(0.16 m)이 이미지 폭 전체다
    const edge = toImage(new Vector3(o.x + 0.08, TOP, o.z), cam, r.camera);
    expect(edge.x).toBeCloseTo(640, 6);
  });

  it("h가 0.20~0.45 밖이면 오류", () => {
    for (const h of [0.19, 0.1, 0.46, 0.8, -0.1]) {
      const r = createCaptureCamera(input(h));
      expect(r.ok).toBe(false);
      if (!r.ok) expect(r.error).toContain("캡처 높이");
    }
    for (const h of [0.2, 0.3, 0.45]) expect(createCaptureCamera(input(h)).ok).toBe(true);
  });
});
