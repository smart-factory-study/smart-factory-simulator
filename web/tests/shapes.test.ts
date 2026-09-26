// WEB-3 A1: buildShapes 결정성과 bounds가 04 4절 반폭 안 (spec 10 3.5절).
import { describe, expect, it } from "vitest";
import type { Defect } from "../src/bridge/protocol";
import { buildShapes, halfExtent, itemsBounds, type Shapes } from "../src/defects/shapes";
import { mulberry32 } from "../src/util/prng";

const SEEDS = [0, 1, 42, 123456789, 4294967295];
const CENTERS: [number, number][] = [
  [0, 0],
  [0.021, -0.013],
];
const EPS = 1e-12;

/** 파라미터 범위 양 끝의 조합 (04 4절 표) */
function cases(): Defect[] {
  const out: Defect[] = [];
  for (const center_m of CENTERS) {
    for (const length_m of [0.025, 0.06])
      for (const angle_deg of [0, 45, 90, 135, 180])
        for (const width_m of [0.0006, 0.0012])
          out.push({ type: "scratch", center_m, length_m, angle_deg, width_m });
    for (const radius_m of [0.004, 0.009])
      for (const depth of [0.3, 1.0]) out.push({ type: "dent", center_m, radius_m, depth });
    for (const radius_m of [0.005, 0.012])
      for (const opacity of [0.55, 0.9])
        for (const lobes of [5, 9])
          for (const color of ["#C8B89A", "#9C8A6E", "#D9D4C7"])
            out.push({ type: "contamination", center_m, radius_m, color, opacity, lobes });
  }
  return out;
}

function expectInside(defect: Defect, shapes: Shapes): void {
  const { eu, ev } = halfExtent(defect);
  const [cu, cv] = defect.center_m;
  const b = shapes.bounds;
  expect(b.uMin).toBeGreaterThanOrEqual(cu - eu - EPS);
  expect(b.uMax).toBeLessThanOrEqual(cu + eu + EPS);
  expect(b.vMin).toBeGreaterThanOrEqual(cv - ev - EPS);
  expect(b.vMax).toBeLessThanOrEqual(cv + ev + EPS);
  expect(b.uMin).toBeLessThan(b.uMax);
  expect(b.vMin).toBeLessThan(b.vMax);
}

describe("buildShapes", () => {
  it("같은 입력이면 같은 출력", () => {
    for (const defect of cases()) {
      for (const seed of SEEDS) {
        const a = buildShapes(defect, mulberry32(seed));
        const b = buildShapes(defect, mulberry32(seed));
        expect(a).toEqual(b);
      }
    }
  });

  it("난수가 다르면 흔들림·얼룩 모양이 달라진다", () => {
    const scratch: Defect = { type: "scratch", center_m: [0, 0], length_m: 0.04, angle_deg: 30, width_m: 0.001 };
    expect(buildShapes(scratch, mulberry32(1))).not.toEqual(buildShapes(scratch, mulberry32(2)));
  });

  it("세 유형 × 파라미터 범위 양 끝에서 bounds가 04 4절 반폭 안", () => {
    let n = 0;
    for (const defect of cases()) {
      for (const seed of SEEDS) {
        expectInside(defect, buildShapes(defect, mulberry32(seed)));
        n++;
      }
    }
    expect(n).toBeGreaterThan(300);
  });

  it("bounds가 items 전체의 AABB다", () => {
    for (const defect of cases()) {
      const shapes = buildShapes(defect, mulberry32(7));
      expect(itemsBounds(shapes.items)).toEqual(shapes.bounds);
    }
  });

  it("유형별 도형 구성 (07 5절 표)", () => {
    const rng = mulberry32(3);
    const s = buildShapes({ type: "scratch", center_m: [0, 0], length_m: 0.03, angle_deg: 10, width_m: 0.001 }, rng);
    expect(s.items.map((i) => i.kind)).toEqual(["polyline", "polyline"]);
    for (const item of s.items) if (item.kind === "polyline") expect(item.points).toHaveLength(13);
    const d = buildShapes({ type: "dent", center_m: [0, 0], radius_m: 0.005, depth: 0.5 }, rng);
    expect(d.items.map((i) => i.kind)).toEqual(["radial", "arc"]);
    const c = buildShapes(
      { type: "contamination", center_m: [0, 0], radius_m: 0.008, color: "#C8B89A", opacity: 0.7, lobes: 6 },
      rng,
    );
    expect(c.items[0]?.kind).toBe("polygon");
    const dots = c.items.filter((i) => i.kind === "disc").length;
    expect(dots).toBeGreaterThanOrEqual(3);
    expect(dots).toBeLessThanOrEqual(6);
  });

  it("dent 테두리 호 bounds가 u 증가·v 감소 쪽으로 1.2r까지 간다", () => {
    const r = 0.005;
    const s = buildShapes({ type: "dent", center_m: [0, 0], radius_m: r, depth: 1 }, mulberry32(0));
    // 호 가운데 방향은 −45°이고 ±60°를 덮으므로 0°(u+)와 −90°(v−)가 들어 있다
    expect(s.bounds.uMax).toBeCloseTo(1.2 * r, 12);
    expect(s.bounds.vMin).toBeCloseTo(-1.2 * r, 12);
    expect(s.bounds.uMin).toBeCloseTo(-r, 12);
    expect(s.bounds.vMax).toBeCloseTo(r, 12);
  });
});
