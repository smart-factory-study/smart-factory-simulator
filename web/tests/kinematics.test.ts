// spec 10 3.5절: d가 defectDist, inspectDist, endDist를 지날 때 각 판정이 한 번만 참.
// 큰 dt로 여러 지점을 한 번에 지나도 결함 표시와 캡처가 모두 일어난다 (07 3절).
import { describe, expect, it } from "vitest";
import {
  captureAt,
  newChip,
  stepChip,
  type ChipKinematics,
  type ChipStep,
  type LinePath,
} from "../src/scene/kinematics";

// ASSET_PLAN 2.1절 값: belt_start x = −1.5, 장비 1.0 m, 검사 2.0 m, 벨트 3.0 m
const PATH: LinePath = {
  beltStart: { x: -1.5, y: 0.8, z: 0 },
  beltTopY: 0.8,
  defectDist: 1.0,
  inspectDist: 2.0,
  endDist: 3.0,
};
const SPEED = 0.15;
const SPAWN = 124.0;
const HALF_T = 0.006;

/** lineTimes를 차례로 넣고 각 step 결과를 모은다 */
function run(
  lineTimes: number[],
  chip: ChipKinematics = newChip(SPAWN, HALF_T),
  speed = SPEED,
): ChipStep[] {
  const steps: ChipStep[] = [];
  let c = chip;
  for (const L of lineTimes) {
    const s = stepChip(c, L, PATH, speed);
    steps.push(s);
    c = s.next;
  }
  return steps;
}

function count(steps: ChipStep[], key: "showDefect" | "captureNow" | "remove"): number {
  return steps.filter((s) => s[key]).length;
}

/** 60 fps로 from부터 to까지 */
function frames(from: number, to: number, dt = 1 / 60): number[] {
  const out: number[] = [];
  for (let L = from; L <= to + 1e-9; L += dt) out.push(L);
  return out;
}

describe("stepChip", () => {
  it("위치는 belt_start + (d, 0, 0), 칩 바닥이 벨트 윗면", () => {
    const [s] = run([SPAWN + 2]);
    expect(s!.d).toBeCloseTo(0.3, 9);
    expect(s!.pos.x).toBeCloseTo(-1.2, 9);
    expect(s!.pos.y).toBeCloseTo(0.8 + HALF_T, 9);
    expect(s!.pos.z).toBeCloseTo(0, 9);
  });

  it("투입 직후(L < spawn_line_time)는 d = 0이고 아무 판정도 없다", () => {
    const [s] = run([SPAWN - 0.02]);
    expect(s!.d).toBe(0);
    expect(s!.showDefect || s!.captureNow || s!.remove).toBe(false);
  });

  it("작은 dt: 각 판정이 해당 지점을 지나는 step에서 한 번만 참", () => {
    const steps = run(frames(SPAWN, SPAWN + 25));
    expect(count(steps, "showDefect")).toBe(1);
    expect(count(steps, "captureNow")).toBe(1);
    expect(count(steps, "remove")).toBe(1);

    const defect = steps.find((s) => s.showDefect)!;
    const capture = steps.find((s) => s.captureNow)!;
    const remove = steps.find((s) => s.remove)!;
    // 지점을 지난 첫 step이다(바로 앞 step은 지점 전)
    for (const [s, dist] of [
      [defect, PATH.defectDist],
      [capture, PATH.inspectDist],
      [remove, PATH.endDist],
    ] as const) {
      const i = steps.indexOf(s);
      expect(s.d).toBeGreaterThanOrEqual(dist);
      expect(steps[i - 1]!.d).toBeLessThan(dist);
    }
    expect(steps.indexOf(defect)).toBeLessThan(steps.indexOf(capture));
    expect(steps.indexOf(capture)).toBeLessThan(steps.indexOf(remove));
  });

  it("지점에 정확히 도착해도 한 번만 참", () => {
    // d = 1.0, 2.0, 3.0이 되는 line_time을 두 번씩 넣는다. 속도 0.5는 부동소수 오차 없이 정확하다
    const t = (d: number) => SPAWN + d / 0.5;
    const steps = run([t(1), t(1), t(2), t(2), t(3), t(3)], newChip(SPAWN, HALF_T), 0.5);
    expect(steps.map((s) => s.d)).toEqual([1, 1, 2, 2, 3, 3]);
    expect(steps.map((s) => s.showDefect)).toEqual([true, false, false, false, false, false]);
    expect(steps.map((s) => s.captureNow)).toEqual([false, false, true, false, false, false]);
    expect(steps.map((s) => s.remove)).toEqual([false, false, false, false, true, false]);
  });

  it("큰 dt로 세 지점을 한 번에 지나도 결함 표시·캡처·제거가 모두 참", () => {
    const steps = run([SPAWN + 0.5, SPAWN + 30, SPAWN + 31]);
    expect(steps[0]!.showDefect || steps[0]!.captureNow || steps[0]!.remove).toBe(false);
    expect(steps[1]!.showDefect).toBe(true);
    expect(steps[1]!.captureNow).toBe(true);
    expect(steps[1]!.remove).toBe(true);
    expect(count(steps, "showDefect")).toBe(1);
    expect(count(steps, "captureNow")).toBe(1);
    expect(count(steps, "remove")).toBe(1);
  });

  it("큰 dt로 두 지점(결함, 캡처)을 한 번에 지나면 둘 다 참이고 제거는 아직", () => {
    const steps = run([SPAWN + 1, SPAWN + 14, SPAWN + 15]);
    expect(steps[1]!.showDefect).toBe(true);
    expect(steps[1]!.captureNow).toBe(true);
    expect(steps[1]!.remove).toBe(false);
    expect(count(steps, "remove")).toBe(0);
  });

  it("탭 숨김 뒤처럼 line_time이 크게 뛰어도 위치는 d로만 정해진다", () => {
    const steps = run([SPAWN + 3, SPAWN + 10]);
    expect(steps[1]!.pos.x).toBeCloseTo(PATH.beltStart.x + SPEED * 10, 9);
  });

  it("line_time이 멈추면(STOP) 위치와 판정이 그대로다", () => {
    const steps = run([SPAWN + 5, SPAWN + 5, SPAWN + 5]);
    expect(steps[0]!.pos).toEqual(steps[2]!.pos);
    expect(steps.some((s) => s.showDefect || s.captureNow || s.remove)).toBe(false);
  });

  it("stepChip은 입력 상태를 바꾸지 않는다", () => {
    const chip = newChip(SPAWN, HALF_T);
    const before = { ...chip };
    const s = stepChip(chip, SPAWN + 30, PATH, SPEED);
    expect(chip).toEqual(before);
    expect(s.next).toMatchObject({ defectShown: true, captured: true, removed: true });
  });

  it("캡처 위치는 검사 지점이고 Randomization 오프셋을 유지한다", () => {
    const chip = newChip(SPAWN, HALF_T, 0.01, -0.02);
    const p = captureAt(chip, PATH);
    expect(p.x).toBeCloseTo(PATH.beltStart.x + PATH.inspectDist + 0.01, 9);
    expect(p.z).toBeCloseTo(-0.02, 9);
    expect(p.y).toBeCloseTo(0.8 + HALF_T, 9);
  });
});
