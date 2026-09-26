// 조립: WS 연결 → hello → 에셋 로드 → 루프 시작 (spec 07 1·2·3·6·7·8절).

import "./ui/styles.css";
import { LineClock } from "./bridge/lineClock";
import type { HelloMessage, ProductSpawnMessage, ServerMessage, StateMessage } from "./bridge/protocol";
import { bindVisibility, WsClient, wsUrl, type ConnectionStatus } from "./bridge/ws";
import { Capturer } from "./capture/capture";
import { Uploader } from "./capture/upload";
import { assembleLine, loadModels, type Layout } from "./scene/assets";
import { ChipFlow } from "./scene/flow";
import { Machines, SensorLabel, type MachineInputs } from "./scene/machines";
import { Stage } from "./scene/stage";
import { BboxDebug, debugFlags, FpsMeter } from "./ui/debug";
import { byId } from "./ui/dom";
import { Overlays } from "./ui/overlays";
import { Panel } from "./ui/panel";
import { Thumbs } from "./ui/thumbs";

const clock = new LineClock();

const panel = new Panel(document, (value) => {
  client.sendFaultLevel(value);
});
const thumbs = new Thumbs(document, byId(document, "thumbs"));
const overlays = new Overlays(document, () => client.start());
const uploader = new Uploader(
  (url, init) => fetch(url, init),
  (count) => panel.setUploadFailures(count),
);

const stage = Stage.create(byId(document, "stage-canvas"));
if (!stage) overlays.setWebglError();

let hello: HelloMessage | null = null;
let state: StateMessage | null = null;
/** 씬이 준비되기 전에 받은 product.spawn. 위치는 line_time으로 정해지므로 늦게 만들어도 된다 */
let pending: ProductSpawnMessage[] = [];
let scene: {
  layout: Layout;
  flow: ChipFlow;
  machines: Machines;
  label: SensorLabel;
  capture: Capturer;
} | null = null;
let loading = false;

// debug (07 8절, D-30)
const debug = debugFlags(location.search);
const bboxDebug = debug.bbox
  ? new BboxDebug(
      document,
      thumbs,
      () => scene?.capture.bboxCache ?? null,
      () => ({ width: hello?.capture.width ?? 640, height: hello?.capture.height ?? 640 }),
    )
  : null;
const fps = debug.stats ? new FpsMeter(document, byId(document, "stage")) : null;

/** 첫 hello에서 한 번 에셋을 불러와 배치하고 루프를 시작한다 */
async function startScene(): Promise<void> {
  if (!stage || loading || scene) return;
  loading = true;
  let result;
  try {
    result = assembleLine(stage.line, await loadModels());
  } catch (e) {
    console.error(e);
    overlays.setAssetError(e instanceof Error ? e.message : String(e));
    return;
  }
  if (!result.ok) {
    console.error("3D 에셋 노드 없음", result.missing);
    overlays.setAssetError(`노드 없음 ${result.missing.join(", ")}`);
    return;
  }
  const layout = result.layout;
  const capture = Capturer.create(stage.scene, layout, uploader);
  if (!capture) {
    overlays.setWebglError();
    return;
  }
  // 캡처 높이가 범위 밖이면 시작 오류로 표시하고 시작하지 않는다(07 7절)
  const captureError = hello ? capture.configure(hello) : "hello 없음";
  if (captureError !== null) {
    console.error("캡처 설정 오류", captureError);
    overlays.setAssetError(captureError);
    return;
  }
  scene = {
    layout,
    flow: new ChipFlow(stage.line, layout, stage.renderer.capabilities.getMaxAnisotropy(), {
      onCapture: (entry) => capture.enqueue(entry),
      onRemove: (entry) => capture.holdForCapture(entry),
    }),
    machines: new Machines(layout),
    label: new SensorLabel(byId(document, "sensor-label"), layout.sensorPos),
    capture,
  };
  for (const msg of pending) spawnChip(msg);
  pending = [];
  requestAnimationFrame(frame);
}

function spawnChip(msg: ProductSpawnMessage): void {
  if (!hello) return;
  if (scene) scene.flow.spawn(msg, hello);
  else pending.push(msg);
}

function machineInputs(h: HelloMessage, s: StateMessage | null): MachineInputs {
  return {
    running: s?.conveyor === "RUNNING",
    productionActive: s?.production_active ?? false,
    beltSpeed: h.line.belt_speed_mps,
    severity: s?.severity ?? 0,
    rotorRps: h.render.rotor_rps,
    shakeBase: h.render.shake_base_m,
    shakeMax: h.render.shake_max_m,
  };
}

let lastFrame: number | null = null;

/** 프레임마다: dt = min(실제 경과, 0.1초) (07 6절) */
function frame(now: number): void {
  requestAnimationFrame(frame);
  fps?.frame(now);
  if (!stage || !scene) return;
  const dt = lastFrame === null ? 0 : Math.min((now - lastFrame) / 1000, 0.1);
  lastFrame = now;
  if (hello) {
    if (clock.hasValue) scene.flow.update(clock.get(now), hello.line.belt_speed_mps);
    scene.machines.update(dt, now / 1000, machineInputs(hello, state));
  }
  // 한 프레임에 캡처 하나 (07 7절). 칩을 옮겼다 되돌리므로 주 화면 렌더 전에 한다.
  scene.capture.tick();
  stage.render();
  const { width, height } = stage.size;
  scene.label.update(stage.camera, width, height);
}

function onStatus(status: ConnectionStatus): void {
  panel.setConnection(status);
  overlays.setConnection(status);
}

function onMessage(msg: ServerMessage): void {
  switch (msg.type) {
    case "hello":
      // 재연결: server가 in_flight를 비웠으므로 이 탭의 칩과 찍지 않은 캡처·보내지 않은 업로드를
      // 비운다(07 3절, D-38). 캡처 대기열이 맡은 칩은 capture가, 벨트 위 칩은 flow가 dispose한다.
      hello = msg;
      state = null;
      clock.reset();
      pending = [];
      if (scene) {
        scene.capture.clear();
        scene.flow.clear();
        const captureError = scene.capture.configure(msg);
        if (captureError !== null) console.error("캡처 설정 오류", captureError);
        overlays.setAssetError(captureError);
      }
      panel.setSpawnPeriod(msg.line.spawn_period_s);
      void startScene();
      break;
    case "state":
      state = msg;
      clock.update(msg.line_time, msg.production_active);
      panel.setState(msg);
      thumbs.update(msg.recent_products);
      bboxDebug?.update();
      overlays.setStopped(msg.conveyor === "STOPPED");
      break;
    case "product.spawn":
      spawnChip(msg);
      break;
    case "superseded":
      // 곧 4001로 닫힌다. overlay는 onclose에서 바꾼다.
      break;
    case "error":
      console.warn(`server 오류 ${msg.code}: ${msg.message}`);
      break;
  }
}

const client = new WsClient({
  url: wsUrl(location),
  onMessage,
  onStatus,
  visibility: () => (document.visibilityState === "hidden" ? "hidden" : "visible"),
});
bindVisibility(client, document);
client.start();
