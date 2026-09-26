// 제품별 약한 Randomization (spec 07 10절, D-29). 순수 함수.
// render_seed의 mulberry32에서 순서대로 뽑는다: 벨트 방향, 폭 방향, yaw, 조명 변화. 모두 U(−a, a).
// 꺼져 있으면 모두 0이다. 칩은 투입부터 배출까지 같은 자세를 유지한다.

import type { RandomizationConfig } from "../bridge/protocol";
import { mulberry32, uniform } from "../util/prng";

export interface ChipRandomization {
  /** 벨트 방향(+X) 오프셋 m */
  readonly along: number;
  /** 폭 방향(+Z) 오프셋 m */
  readonly across: number;
  /** y축 회전 rad */
  readonly yaw: number;
  /** 캡처 조명 세기 변화 비율: 세기 × (1 + light) */
  readonly light: number;
}

export const NO_RANDOMIZATION: ChipRandomization = { along: 0, across: 0, yaw: 0, light: 0 };

export function chipRandomization(cfg: RandomizationConfig, renderSeed: number): ChipRandomization {
  if (!cfg.enabled) return NO_RANDOMIZATION;
  const rng = mulberry32(renderSeed);
  const sym = (a: number) => uniform(rng, -a, a);
  const along = sym(cfg.offset_along_m);
  const across = sym(cfg.offset_across_m);
  const yaw = (sym(cfg.yaw_deg) * Math.PI) / 180;
  const light = sym(cfg.light_jitter);
  return { along, across, yaw, light };
}
