// web ↔ server 메시지 타입과 파서 (spec 06 2절). 검증에 실패하면 null을 돌려준다.
// 파서는 알려진 필드만 새 객체로 옮긴다. 모르는 필드는 버린다.

// ---------- server → web ----------

export type ConveyorState = "RUNNING" | "STOPPED";

export interface LineConfig {
  belt_speed_mps: number;
  spawn_period_s: number;
}

export interface ChipConfig {
  /** [길이(벨트 방향), 폭, 두께] m */
  size_m: [number, number, number];
}

export interface CaptureConfig {
  width: number;
  height: number;
  jpeg_quality: number;
  field_m: number;
}

export interface RandomizationConfig {
  enabled: boolean;
  offset_along_m: number;
  offset_across_m: number;
  yaw_deg: number;
  light_jitter: number;
}

export interface RenderConfig {
  chip_color: string;
  chip_marking: string[];
  rotor_rps: number;
  shake_base_m: number;
  shake_max_m: number;
  capture_light_intensity: number;
  randomization: RandomizationConfig;
}

export interface HelloMessage {
  type: "hello";
  session_id: string;
  mode: string;
  server_time: string;
  line: LineConfig;
  chip: ChipConfig;
  capture: CaptureConfig;
  render: RenderConfig;
}

export interface Counters {
  spawned: number;
  created: number;
  expired: number;
  in_flight: number;
}

export interface RecentProduct {
  product_id: string;
  timestamp: string;
  image_url: string;
}

export interface StateMessage {
  type: "state";
  line_time: number;
  conveyor: ConveyorState;
  fault_level: number;
  severity: number;
  defect_probability: number;
  motor_rpm: number;
  production_active: boolean;
  renderer_visible: boolean;
  mqtt_connected: boolean;
  counters: Counters;
  recent_products: RecentProduct[];
}

/** 칩 윗면 좌표계의 [u, v] m (spec 04 4절) */
export type UV = [number, number];

export interface ScratchDefect {
  type: "scratch";
  center_m: UV;
  length_m: number;
  angle_deg: number;
  width_m: number;
}

export interface DentDefect {
  type: "dent";
  center_m: UV;
  radius_m: number;
  depth: number;
}

export interface ContaminationDefect {
  type: "contamination";
  center_m: UV;
  radius_m: number;
  color: string;
  opacity: number;
  lobes: number;
}

export type Defect = ScratchDefect | DentDefect | ContaminationDefect;

export interface ProductSpawnMessage {
  type: "product.spawn";
  product_id: string;
  spawn_line_time: number;
  render_seed: number;
  defect: Defect | null;
}

export interface SupersededMessage {
  type: "superseded";
}

export interface ErrorMessage {
  type: "error";
  code: string;
  message: string;
}

export type ServerMessage =
  | HelloMessage
  | StateMessage
  | ProductSpawnMessage
  | SupersededMessage
  | ErrorMessage;

// ---------- web → server ----------

export type VisibilityState = "visible" | "hidden";

export interface VisibilityMessage {
  type: "visibility";
  state: VisibilityState;
}

export interface FaultLevelSetMessage {
  type: "fault_level.set";
  value: number;
}

export type ClientMessage = VisibilityMessage | FaultLevelSetMessage;

export function visibilityMessage(state: VisibilityState): VisibilityMessage {
  return { type: "visibility", state };
}

export function faultLevelSetMessage(value: number): FaultLevelSetMessage {
  return { type: "fault_level.set", value };
}

// ---------- 검증 도구 ----------

class Invalid extends Error {}

type Obj = Record<string, unknown>;

function fail(what: string): never {
  throw new Invalid(what);
}

function isObj(v: unknown): v is Obj {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function obj(o: Obj, key: string): Obj {
  const v = o[key];
  return isObj(v) ? v : fail(key);
}

function num(o: Obj, key: string): number {
  const v = o[key];
  return typeof v === "number" && Number.isFinite(v) ? v : fail(key);
}

function int(o: Obj, key: string): number {
  const v = num(o, key);
  return Number.isInteger(v) ? v : fail(key);
}

function str(o: Obj, key: string): string {
  const v = o[key];
  return typeof v === "string" ? v : fail(key);
}

function bool(o: Obj, key: string): boolean {
  const v = o[key];
  return typeof v === "boolean" ? v : fail(key);
}

function oneOf<T extends string>(o: Obj, key: string, values: readonly T[]): T {
  const v = str(o, key);
  return (values as readonly string[]).includes(v) ? (v as T) : fail(key);
}

function arr(o: Obj, key: string): unknown[] {
  const v = o[key];
  return Array.isArray(v) ? v : fail(key);
}

function numbers(o: Obj, key: string, length: number): number[] {
  const a = arr(o, key);
  if (a.length !== length) fail(key);
  return a.map((x) => (typeof x === "number" && Number.isFinite(x) ? x : fail(key)));
}

function strings(o: Obj, key: string): string[] {
  return arr(o, key).map((x) => (typeof x === "string" ? x : fail(key)));
}

// ---------- 메시지별 파서 ----------

function parseHello(o: Obj): HelloMessage {
  const line = obj(o, "line");
  const chip = obj(o, "chip");
  const capture = obj(o, "capture");
  const render = obj(o, "render");
  const rnd = obj(render, "randomization");
  const size = numbers(chip, "size_m", 3);
  return {
    type: "hello",
    session_id: str(o, "session_id"),
    mode: str(o, "mode"),
    server_time: str(o, "server_time"),
    line: {
      belt_speed_mps: num(line, "belt_speed_mps"),
      spawn_period_s: num(line, "spawn_period_s"),
    },
    chip: { size_m: [size[0]!, size[1]!, size[2]!] },
    capture: {
      width: int(capture, "width"),
      height: int(capture, "height"),
      jpeg_quality: num(capture, "jpeg_quality"),
      field_m: num(capture, "field_m"),
    },
    render: {
      chip_color: str(render, "chip_color"),
      chip_marking: strings(render, "chip_marking"),
      rotor_rps: num(render, "rotor_rps"),
      shake_base_m: num(render, "shake_base_m"),
      shake_max_m: num(render, "shake_max_m"),
      capture_light_intensity: num(render, "capture_light_intensity"),
      randomization: {
        enabled: bool(rnd, "enabled"),
        offset_along_m: num(rnd, "offset_along_m"),
        offset_across_m: num(rnd, "offset_across_m"),
        yaw_deg: num(rnd, "yaw_deg"),
        light_jitter: num(rnd, "light_jitter"),
      },
    },
  };
}

function parseRecentProduct(v: unknown): RecentProduct {
  if (!isObj(v)) fail("recent_products");
  return {
    product_id: str(v, "product_id"),
    timestamp: str(v, "timestamp"),
    image_url: str(v, "image_url"),
  };
}

function parseState(o: Obj): StateMessage {
  const counters = obj(o, "counters");
  return {
    type: "state",
    line_time: num(o, "line_time"),
    conveyor: oneOf(o, "conveyor", ["RUNNING", "STOPPED"] as const),
    fault_level: int(o, "fault_level"),
    severity: num(o, "severity"),
    defect_probability: num(o, "defect_probability"),
    motor_rpm: num(o, "motor_rpm"),
    production_active: bool(o, "production_active"),
    renderer_visible: bool(o, "renderer_visible"),
    mqtt_connected: bool(o, "mqtt_connected"),
    counters: {
      spawned: int(counters, "spawned"),
      created: int(counters, "created"),
      expired: int(counters, "expired"),
      in_flight: int(counters, "in_flight"),
    },
    recent_products: arr(o, "recent_products").map(parseRecentProduct),
  };
}

function parseDefect(v: unknown): Defect | null {
  if (v === null) return null;
  if (!isObj(v)) fail("defect");
  const c = numbers(v, "center_m", 2);
  const center_m: UV = [c[0]!, c[1]!];
  const type = oneOf(v, "type", ["scratch", "dent", "contamination"] as const);
  switch (type) {
    case "scratch":
      return {
        type,
        center_m,
        length_m: num(v, "length_m"),
        angle_deg: num(v, "angle_deg"),
        width_m: num(v, "width_m"),
      };
    case "dent":
      return { type, center_m, radius_m: num(v, "radius_m"), depth: num(v, "depth") };
    case "contamination":
      return {
        type,
        center_m,
        radius_m: num(v, "radius_m"),
        color: str(v, "color"),
        opacity: num(v, "opacity"),
        lobes: int(v, "lobes"),
      };
  }
}

function parseProductSpawn(o: Obj): ProductSpawnMessage {
  if (!("defect" in o)) fail("defect");
  const seed = int(o, "render_seed");
  if (seed < 0 || seed > 0xffffffff) fail("render_seed");
  return {
    type: "product.spawn",
    product_id: str(o, "product_id"),
    spawn_line_time: num(o, "spawn_line_time"),
    render_seed: seed,
    defect: parseDefect(o["defect"]),
  };
}

/** 이미 JSON으로 읽은 값을 검증한다. 모르는 type, 필드 누락, 타입 오류면 null. */
export function parseServerValue(value: unknown): ServerMessage | null {
  if (!isObj(value)) return null;
  try {
    switch (value["type"]) {
      case "hello":
        return parseHello(value);
      case "state":
        return parseState(value);
      case "product.spawn":
        return parseProductSpawn(value);
      case "superseded":
        return { type: "superseded" };
      case "error":
        return { type: "error", code: str(value, "code"), message: str(value, "message") };
      default:
        return null;
    }
  } catch (e) {
    if (e instanceof Invalid) return null;
    throw e;
  }
}

/** WebSocket 텍스트 프레임을 파싱한다. JSON 오류도 null. */
export function parseServerMessage(text: string): ServerMessage | null {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  return parseServerValue(value);
}
