// Randomization (spec 07 10절, D-29): 꺼져 있으면 0, 켜면 범위 안이고 결정적.
import { describe, expect, it } from "vitest";
import type { RandomizationConfig } from "../src/bridge/protocol";
import { chipRandomization, NO_RANDOMIZATION } from "../src/scene/randomization";
import { mulberry32 } from "../src/util/prng";

const CFG: RandomizationConfig = {
  enabled: true,
  offset_along_m: 0.01,
  offset_across_m: 0.02,
  yaw_deg: 10,
  light_jitter: 0.15,
};

describe("chipRandomization", () => {
  it("꺼져 있으면 모두 0", () => {
    expect(chipRandomization({ ...CFG, enabled: false }, 123)).toEqual(NO_RANDOMIZATION);
  });

  it("켜면 render_seed의 mulberry32에서 순서대로 U(−a, a)", () => {
    const r = chipRandomization(CFG, 99);
    const rng = mulberry32(99);
    const u = (a: number) => -a + 2 * a * rng();
    expect(r.along).toBeCloseTo(u(0.01), 15);
    expect(r.across).toBeCloseTo(u(0.02), 15);
    expect(r.yaw).toBeCloseTo((u(10) * Math.PI) / 180, 15);
    expect(r.light).toBeCloseTo(u(0.15), 15);
  });

  it("범위 안이고 같은 seed면 같다", () => {
    for (let seed = 0; seed < 200; seed++) {
      const r = chipRandomization(CFG, seed * 7919);
      expect(Math.abs(r.along)).toBeLessThanOrEqual(0.01);
      expect(Math.abs(r.across)).toBeLessThanOrEqual(0.02);
      expect(Math.abs(r.yaw)).toBeLessThanOrEqual((10 * Math.PI) / 180);
      expect(Math.abs(r.light)).toBeLessThanOrEqual(0.15);
      expect(chipRandomization(CFG, seed * 7919)).toEqual(r);
    }
  });
});
