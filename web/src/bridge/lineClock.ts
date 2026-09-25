// line_time 추정 (spec 07 3절, D-12).
// state를 받을 때 (L_srv, active, t_recv)를 저장하고,
// 현재 값 = active ? L_srv + min((now − t_recv)/1000, 1.5) : L_srv.

/** state가 끊겼을 때 칩이 계속 달아나지 않게 하는 상한(초) */
export const MAX_EXTRAPOLATION_S = 1.5;

export class LineClock {
  private lineTime = 0;
  private active = false;
  private receivedAt = 0;
  private known = false;

  /** `now`는 ms 단위 단조 시계. 기본은 performance.now(). */
  constructor(private readonly now: () => number = () => performance.now()) {}

  /** 새 state의 line_time과 production_active로 맞춘다. */
  update(lineTime: number, active: boolean, receivedAt: number = this.now()): void {
    this.lineTime = lineTime;
    this.active = active;
    this.receivedAt = receivedAt;
    this.known = true;
  }

  /** 새 hello(재연결) 뒤 첫 state 전까지는 값이 없다. */
  reset(): void {
    this.lineTime = 0;
    this.active = false;
    this.receivedAt = 0;
    this.known = false;
  }

  /** state를 한 번이라도 받았는가 */
  get hasValue(): boolean {
    return this.known;
  }

  get isActive(): boolean {
    return this.active;
  }

  /** 현재 line_time 추정값(초) */
  get(now: number = this.now()): number {
    if (!this.active) return this.lineTime;
    const elapsed = Math.max(0, (now - this.receivedAt) / 1000);
    return this.lineTime + Math.min(elapsed, MAX_EXTRAPOLATION_S);
  }
}
