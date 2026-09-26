// 롤러·헤드 회전, body 흔들림, 센서 라벨 (spec 07 6절, 01 2절).
// 모터(rotor, body)는 conveyor를 따른다. 벨트(롤러)와 칩만 production_active를 함께 따른다.

import { Vector3, type Camera } from "three";
import type { Layout } from "./assets";

const TWO_PI = Math.PI * 2;

export interface MachineInputs {
  /** state.conveyor == RUNNING */
  readonly running: boolean;
  /** state.production_active */
  readonly productionActive: boolean;
  /** line.belt_speed_mps */
  readonly beltSpeed: number;
  /** state.severity (0~1) */
  readonly severity: number;
  /** render.rotor_rps */
  readonly rotorRps: number;
  /** render.shake_base_m */
  readonly shakeBase: number;
  /** render.shake_max_m */
  readonly shakeMax: number;
}

/** w(t) = 0.6·sin(2π·9.1t) + 0.4·sin(2π·13.7t + 1.0) */
export function shakeWave(t: number): number {
  return 0.6 * Math.sin(TWO_PI * 9.1 * t) + 0.4 * Math.sin(TWO_PI * 13.7 * t + 1.0);
}

/** body 오프셋 (A·w(t), 0, A·w(t + 0.37)), A = shake_base + shake_max × severity */
export function shakeOffset(t: number, inputs: MachineInputs, out = new Vector3()): Vector3 {
  const a = inputs.shakeBase + inputs.shakeMax * inputs.severity;
  return out.set(a * shakeWave(t), 0, a * shakeWave(t + 0.37));
}

function wrap(angle: number): number {
  return angle % TWO_PI;
}

export class Machines {
  private readonly offset = new Vector3();

  constructor(private readonly layout: Layout) {}

  /** dt: 프레임 경과(초, 0.1 상한), t: 흔들림 파형용 시각(초) */
  update(dt: number, t: number, inputs: MachineInputs): void {
    const { rollers, rotor, body, bodyRest } = this.layout;

    // 롤러: 로컬 z 각도 −= (v / r) × dt. 벨트 윗면이 +X로 움직이는 방향이다
    if (inputs.running && inputs.productionActive) {
      for (const r of rollers) {
        r.node.rotation.z = wrap(r.node.rotation.z - (inputs.beltSpeed / r.radius) * dt);
      }
    }

    if (inputs.running) {
      rotor.rotation.y = wrap(rotor.rotation.y + TWO_PI * inputs.rotorRps * dt);
      body.position.copy(bodyRest).add(shakeOffset(t, inputs, this.offset));
    } else {
      body.position.copy(bodyRest);
    }
  }
}

/** sensorPos를 시점 카메라로 투영해 DOM 라벨 "motor01 · 진동 센서"를 그 위치에 둔다 */
export class SensorLabel {
  private readonly ndc = new Vector3();

  constructor(
    private readonly el: HTMLElement,
    private readonly worldPos: Vector3,
  ) {}

  update(camera: Camera, width: number, height: number): void {
    const p = this.ndc.copy(this.worldPos).project(camera);
    const visible = p.z > -1 && p.z < 1 && Math.abs(p.x) <= 1 && Math.abs(p.y) <= 1;
    this.el.hidden = !visible;
    if (!visible) return;
    this.el.style.left = `${((p.x + 1) / 2) * width}px`;
    this.el.style.top = `${((1 - p.y) / 2) * height}px`;
  }
}
