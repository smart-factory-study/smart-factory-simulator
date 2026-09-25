// 상단 표시, 2. Fault Level, 3. 라인 상태 (spec 07 8절).

import type { ConnectionStatus } from "../bridge/ws";
import type { StateMessage } from "../bridge/protocol";
import { byId, formatCount } from "./dom";

/** 슬라이더 input을 모아 fault_level.set을 보내기까지의 지연(ms) */
export const FAULT_DEBOUNCE_MS = 150;
/** 보낸 값이 state로 돌아오기를 기다리는 최대 시간(ms). 그동안 이전 값으로 되돌리지 않는다. */
const FAULT_ECHO_WAIT_MS = 1000;

export class Panel {
  private readonly conveyorPill: HTMLElement;
  private readonly conveyorText: HTMLElement;
  private readonly serverPill: HTMLElement;
  private readonly serverText: HTMLElement;
  private readonly mqttPill: HTMLElement;
  private readonly mqttText: HTMLElement;
  private readonly slider: HTMLInputElement;
  private readonly faultValue: HTMLElement;
  private readonly severity: HTMLElement;
  private readonly probability: HTMLElement;
  private readonly motorRpm: HTMLElement;
  private readonly spawned: HTMLElement;
  private readonly created: HTMLElement;
  private readonly inFlight: HTMLElement;
  private readonly expired: HTMLElement;
  private readonly uploadFailed: HTMLElement;
  private readonly uploadFailedRow: HTMLElement[];
  private readonly spawnCaption: HTMLElement;

  private dragging = false;
  private debounce: ReturnType<typeof setTimeout> | null = null;
  private pending: { value: number; until: number } | null = null;

  constructor(
    private readonly doc: Document,
    private readonly onFaultLevel: (value: number) => void,
  ) {
    this.conveyorPill = byId(doc, "pill-conveyor");
    this.conveyorText = byId(doc, "conveyor-text");
    this.serverPill = byId(doc, "pill-server");
    this.serverText = byId(doc, "server-text");
    this.mqttPill = byId(doc, "pill-mqtt");
    this.mqttText = byId(doc, "mqtt-text");
    this.slider = byId<HTMLInputElement>(doc, "fault");
    this.faultValue = byId(doc, "fault-val");
    this.severity = byId(doc, "severity");
    this.probability = byId(doc, "probability");
    this.motorRpm = byId(doc, "motor-rpm");
    this.spawned = byId(doc, "n-spawned");
    this.created = byId(doc, "n-created");
    this.inFlight = byId(doc, "n-in-flight");
    this.expired = byId(doc, "n-expired");
    this.uploadFailed = byId(doc, "n-upload-failed");
    this.uploadFailedRow = Array.from(doc.querySelectorAll<HTMLElement>(".upload-failed"));
    this.spawnCaption = byId(doc, "spawn-caption");

    this.slider.disabled = true;
    this.slider.addEventListener("input", () => this.onInput());
    this.slider.addEventListener("pointerdown", () => {
      this.dragging = true;
    });
    const release = () => {
      this.dragging = false;
    };
    doc.defaultView?.addEventListener("pointerup", release);
    doc.defaultView?.addEventListener("pointercancel", release);
  }

  setConnection(status: ConnectionStatus): void {
    const open = status === "open";
    this.serverText.textContent = open ? "연결됨" : "끊김";
    this.serverPill.classList.toggle("stopped", !open);
    this.slider.disabled = !open;
  }

  setSpawnPeriod(seconds: number): void {
    this.spawnCaption.textContent = `칩 1개 / ${formatSeconds(seconds)}초`;
  }

  setUploadFailures(count: number): void {
    this.uploadFailed.textContent = formatCount(count);
    for (const el of this.uploadFailedRow) el.hidden = count === 0;
  }

  setState(state: StateMessage): void {
    const running = state.conveyor === "RUNNING";
    this.conveyorText.textContent = state.conveyor;
    this.conveyorPill.classList.remove("unknown");
    this.conveyorPill.classList.toggle("stopped", !running);

    this.mqttText.textContent = state.mqtt_connected ? "연결됨" : "끊김";
    this.mqttPill.classList.toggle("stopped", !state.mqtt_connected);

    this.syncFaultLevel(state.fault_level);
    this.severity.textContent = state.severity.toFixed(2);
    this.probability.textContent = (state.defect_probability * 100).toFixed(1) + "%";

    this.motorRpm.textContent = `${formatCount(Math.round(state.motor_rpm))} RPM`;
    this.spawned.textContent = formatCount(state.counters.spawned);
    this.created.textContent = formatCount(state.counters.created);
    this.inFlight.textContent = formatCount(state.counters.in_flight);
    this.expired.textContent = formatCount(state.counters.expired);
  }

  private onInput(): void {
    const value = Number(this.slider.value);
    this.faultValue.textContent = String(value);
    if (this.debounce !== null) clearTimeout(this.debounce);
    this.debounce = setTimeout(() => {
      this.debounce = null;
      this.pending = { value, until: this.now() + FAULT_ECHO_WAIT_MS };
      this.onFaultLevel(value);
    }, FAULT_DEBOUNCE_MS);
  }

  /** 끌고 있지 않을 때는 state.fault_level로 맞춘다. */
  private syncFaultLevel(level: number): void {
    if (this.pending && (level === this.pending.value || this.now() > this.pending.until)) {
      this.pending = null;
    }
    if (this.dragging || this.debounce !== null || this.pending !== null) return;
    this.slider.value = String(level);
    this.faultValue.textContent = String(level);
  }

  private now(): number {
    return this.doc.defaultView?.performance.now() ?? Date.now();
  }
}

function formatSeconds(s: number): string {
  return Number.isInteger(s) ? String(s) : s.toFixed(1);
}
