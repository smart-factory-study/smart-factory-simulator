// 벨트 위 칩 목록: product.spawn → 칩 생성, 프레임마다 stepChip 판정 적용, 끝에서 제거 (spec 07 3절).

import type { Object3D } from "three";
import type { HelloMessage, ProductSpawnMessage } from "../bridge/protocol";
import type { Layout } from "./assets";
import { buildShapes, type Shapes } from "../defects/shapes";
import { mulberry32 } from "../util/prng";
import { Chip, type ChipLook } from "./chip";
import { newChip, stepChip, type ChipKinematics } from "./kinematics";
import { chipRandomization, type ChipRandomization } from "./randomization";

export interface FlowChip {
  readonly spawn: ProductSpawnMessage;
  readonly chip: Chip;
  /** Randomization(07 10절). 꺼져 있으면 0 */
  readonly random: ChipRandomization;
  /** 불량이면 결함 도형과 로컬 AABB (07 5절). 양품이면 null */
  readonly shapes: Shapes | null;
  kin: ChipKinematics;
}

export interface FlowHooks {
  /** 투입 때 한 번 (결함 텍스처는 spawn이 이미 만들었다) */
  onSpawn?(entry: FlowChip): void;
  /** d ≥ inspectDist가 된 step에서 한 번 (캡처 대기열에 넣는다). 같은 step에서 제거되기 전에 부른다 */
  onCapture?(entry: FlowChip): void;
  /**
   * d ≥ endDist가 된 step에서 한 번. true를 돌려주면 그 칩의 dispose를 hook이 맡는다
   * (아직 캡처하지 않은 칩: 벨트에서는 빼고 숨긴 채 캡처 뒤에 dispose한다).
   */
  onRemove?(entry: FlowChip): boolean;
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
    // 용도마다 새 mulberry32(render_seed): 양품 그림(chip.ts), 결함 도형, Randomization
    const shapes = msg.defect ? buildShapes(msg.defect, mulberry32(msg.render_seed)) : null;
    if (shapes) chip.setDefectShapes(shapes.items);
    const random = chipRandomization(hello.render.randomization, msg.render_seed);
    chip.object.rotation.y = random.yaw;
    const kin = newChip(msg.spawn_line_time, look.size[2] / 2, random.along, random.across);
    const entry: FlowChip = { spawn: msg, chip, random, shapes, kin };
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
        this.chips.delete(id);
        if (this.hooks.onRemove?.(entry)) entry.chip.object.visible = false;
        else entry.chip.dispose();
      }
    }
  }

  /** 새 hello(재연결): 벨트 위 칩을 모두 지운다 */
  clear(): void {
    for (const entry of this.chips.values()) entry.chip.dispose();
    this.chips.clear();
  }
}
