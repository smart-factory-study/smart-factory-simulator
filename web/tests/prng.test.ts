// spec 10 3.5절: mulberry32 알려진 값.
// 기대값은 공개된 mulberry32 정의를 Python으로 독립 계산한 값이다(seed 1의 첫 값 0.6270739405881613은 널리 쓰이는 참조값).
import { describe, expect, it } from "vitest";
import { mulberry32, mulberry32Uint32, uniform } from "../src/util/prng";

const KNOWN: [number, number[]][] = [
  [0, [1144304738, 1416247, 958946056, 627933444, 2007157716]],
  [1, [2693262067, 11749833, 2265367787, 4213581821, 4159151403]],
  [3735928559, [4043151706, 1147597007, 3315858022, 1538288752, 2042435954]],
];

describe("mulberry32", () => {
  for (const [seed, values] of KNOWN) {
    it(`seed ${seed}의 처음 5개 uint32`, () => {
      const next = mulberry32Uint32(seed);
      expect(values.map(() => next())).toEqual(values);
    });

    it(`seed ${seed}의 [0, 1) 값 = uint32 / 2^32`, () => {
      const rng = mulberry32(seed);
      for (const v of values) expect(rng()).toBe(v / 4294967296);
    });
  }

  it("seed 1의 첫 값", () => {
    expect(mulberry32(1)()).toBe(0.6270739405881613);
  });

  it("같은 seed는 같은 수열, 다른 seed는 다른 수열", () => {
    const a = mulberry32(12345);
    const b = mulberry32(12345);
    const c = mulberry32(12346);
    const xa = Array.from({ length: 100 }, a);
    expect(Array.from({ length: 100 }, b)).toEqual(xa);
    expect(Array.from({ length: 100 }, c)).not.toEqual(xa);
  });

  it("값이 [0, 1) 안", () => {
    const rng = mulberry32(3735928559);
    for (let i = 0; i < 10_000; i++) {
      const v = rng();
      expect(v >= 0 && v < 1).toBe(true);
    }
  });

  it("uniform(lo, hi)", () => {
    const rng = mulberry32(1);
    expect(uniform(rng, -2, 2)).toBeCloseTo(-2 + 4 * 0.6270739405881613, 12);
  });
});
