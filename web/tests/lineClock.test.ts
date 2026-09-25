// spec 10 3.5절: 활성 중 경과만큼 증가, 1.5초 상한, 비활성이면 고정, 새 state로 맞춤 (07 3절).
import { describe, expect, it } from "vitest";
import { LineClock, MAX_EXTRAPOLATION_S } from "../src/bridge/lineClock";

function fakeClock() {
  let t = 10_000; // ms
  const clock = new LineClock(() => t);
  return { clock, advance: (ms: number) => (t += ms) };
}

describe("LineClock", () => {
  it("state 전에는 값이 없고 0", () => {
    const { clock } = fakeClock();
    expect(clock.hasValue).toBe(false);
    expect(clock.get()).toBe(0);
  });

  it("활성 중에는 받은 뒤 경과만큼 증가한다", () => {
    const { clock, advance } = fakeClock();
    clock.update(100, true);
    expect(clock.hasValue).toBe(true);
    expect(clock.get()).toBeCloseTo(100, 9);
    advance(250);
    expect(clock.get()).toBeCloseTo(100.25, 9);
    advance(750);
    expect(clock.get()).toBeCloseTo(101.0, 9);
  });

  it("1.5초에서 멈춘다", () => {
    const { clock, advance } = fakeClock();
    expect(MAX_EXTRAPOLATION_S).toBe(1.5);
    clock.update(100, true);
    advance(1500);
    expect(clock.get()).toBeCloseTo(101.5, 9);
    advance(10_000);
    expect(clock.get()).toBeCloseTo(101.5, 9);
  });

  it("비활성이면 받은 값에 고정된다", () => {
    const { clock, advance } = fakeClock();
    clock.update(42.5, false);
    advance(5000);
    expect(clock.get()).toBe(42.5);
    expect(clock.isActive).toBe(false);
  });

  it("새 state가 오면 그 값으로 바로 맞춘다(앞서 있어도 되돌림)", () => {
    const { clock, advance } = fakeClock();
    clock.update(100, true);
    advance(1000);
    expect(clock.get()).toBeCloseTo(101.0, 9);
    clock.update(100.995, true);
    expect(clock.get()).toBeCloseTo(100.995, 9);
    advance(100);
    expect(clock.get()).toBeCloseTo(101.095, 9);
    // 활성 → 비활성
    clock.update(101.2, false);
    advance(3000);
    expect(clock.get()).toBeCloseTo(101.2, 9);
    // 비활성 → 활성: 다시 받은 시각부터 흐른다
    clock.update(101.2, true);
    advance(500);
    expect(clock.get()).toBeCloseTo(101.7, 9);
  });

  it("받은 시각을 직접 줄 수 있고, 그보다 이른 now는 경과 0으로 본다", () => {
    const clock = new LineClock(() => 0);
    clock.update(5, true, 2000);
    expect(clock.get(2400)).toBeCloseTo(5.4, 9);
    expect(clock.get(1000)).toBe(5);
  });

  it("reset 뒤에는 다시 값이 없다", () => {
    const { clock } = fakeClock();
    clock.update(7, true);
    clock.reset();
    expect(clock.hasValue).toBe(false);
    expect(clock.get()).toBe(0);
  });
});
