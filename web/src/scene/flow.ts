// 벨트 위 칩 목록: product.spawn → 칩 생성, 프레임마다 stepChip 판정 적용, 끝에서 제거 (spec 07 3절).

import type { Object3D } from "three";
import type { HelloMessage, ProductSpawnMessage } from "../bridge/protocol";
import type { Layout } from "./assets";
import { Chip, type ChipLook } from "./chip";
import { newChip, stepChip, type ChipKinematics } from "./kinematics";

export interface FlowChip {
  readonly spawn: ProductSpawnMessage;
  readonly chip: Chip;
  kin: ChipKinematics;
}

export interface FlowHooks {
  /** 투입 때 한 번. 결함 텍스처를 준비한다 (WEB-3) */
  onSpawn?(entry: FlowChip): void;
  /** d ≥ inspectDist가 된 step에서 한 번 (WEB-3 캡처). 같은 step에서 제거되기 전에 부른다 */
  onCapture?(entry: FlowChip): void;
}

export function chipLook(hello: HelloMessage): ChipLook {
  return { size: hello.chip.size_m, color: hello.render.chip_color, marking: hello.render.chip_marking };
}

export class ChipFlow {
  private readonly chips = new Map<string, FlowChip>();

  constructor(
    private readonly parent: Object3D,
    private readonly layout: Layout,
    private readonly anisotropy: number,
    private readonly hooks: FlowHooks = {},
  ) {}

  get size(): number {
    return this.chips.size;
  }

  /** product.spawn을 받으면 칩을 만든다. 같은 product_id가 이미 있으면 무시한다 */
  spawn(msg: ProductSpawnMessage, hello: HelloMessage): void {
    if (this.chips.has(msg.product_id)) return;
    const look = chipLook(hello);
    const chip = new Chip(look, msg.render_seed, this.anisotropy);
    chip.object.name = `chip_${msg.product_id}`;
    // Randomization(07 10절)은 WEB-3. 지금은 오프셋 0, yaw 0
    const entry: FlowChip = { spawn: msg, chip, kin: newChip(msg.spawn_line_time, look.size[2] / 2) };
    this.hooks.onSpawn?.(entry);
    this.chips.set(msg.product_id, entry);
    this.parent.add(chip.object);
  }

  /** 라인 시계 L에서 모든 칩을 옮기고 판정을 적용한다 */
  update(lineTime: number, beltSpeed: number): void {
    for (const [id, entry] of this.chips) {
      const step = stepChip(entry.kin, lineTime, this.layout, beltSpeed);
      entry.kin = step.next;
      entry.chip.object.position.set(step.pos.x, step.pos.y, step.pos.z);
      if (step.showDefect) entry.chip.showDefect();
      if (step.captureNow) this.hooks.onCapture?.(entry);
      if (step.remove) {
        entry.chip.dispose();
        this.chips.delete(id);
      }
    }
  }

  /** 새 hello(재연결): 벨트 위 칩을 모두 지운다 */
  clear(): void {
    for (const entry of this.chips.values()) entry.chip.dispose();
    this.chips.clear();
  }
}
