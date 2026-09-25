// mulberry32: 32비트 seed 하나로 만드는 결정적 난수열 (spec 07 4·5·10절).
// render_seed가 같으면 칩 텍스처·결함 도형·Randomization이 같다.

/** [0, 1) 균등 난수를 돌려주는 함수 */
export type Rng = () => number;

/** 다음 32비트 부호 없는 정수를 내는 생성기. `mulberry32`는 이 값을 2^32로 나눈다. */
export function mulberry32Uint32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return (t ^ (t >>> 14)) >>> 0;
  };
}

export function mulberry32(seed: number): Rng {
  const next = mulberry32Uint32(seed);
  return () => next() / 4294967296;
}

/** U(lo, hi) */
export function uniform(rng: Rng, lo: number, hi: number): number {
  return lo + (hi - lo) * rng();
}
