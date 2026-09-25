// spec 10 3.5절: 06의 예시 메시지가 파싱되고, 필드가 빠지거나 타입이 틀리면 null.
import { describe, expect, it } from "vitest";
import {
  faultLevelSetMessage,
  parseServerMessage,
  parseServerValue,
  visibilityMessage,
} from "../src/bridge/protocol";

// docs/spec/06-internal-api.md 2.2절 예시 그대로
const HELLO = {
  type: "hello",
  session_id: "3f9a1c0b7d2e",
  mode: "interactive",
  server_time: "2026-09-25T05:20:00.000Z",
  line: { belt_speed_mps: 0.15, spawn_period_s: 2.0 },
  chip: { size_m: [0.11, 0.08, 0.012] },
  capture: { width: 640, height: 640, jpeg_quality: 0.92, field_m: 0.16 },
  render: {
    chip_color: "#1E2124",
    chip_marking: ["SF-D8G", "DDR4-3200"],
    rotor_rps: 1.5,
    shake_base_m: 0.0005,
    shake_max_m: 0.006,
    capture_light_intensity: 1.5,
    randomization: { enabled: false, offset_along_m: 0.01, offset_across_m: 0.02, yaw_deg: 10, light_jitter: 0.15 },
  },
};

const STATE = {
  type: "state",
  line_time: 123.45,
  conveyor: "RUNNING",
  fault_level: 3,
  severity: 0.2091,
  defect_probability: 0.0453,
  motor_rpm: 1800.0,
  production_active: true,
  renderer_visible: true,
  mqtt_connected: true,
  counters: { spawned: 62, created: 55, expired: 0, in_flight: 7 },
  recent_products: [
    { product_id: "P-00000055", timestamp: "2026-09-25T05:22:03.120Z", image_url: "/api/products/P-00000055/image" },
  ],
};

const SPAWN = {
  type: "product.spawn",
  product_id: "P-00000063",
  spawn_line_time: 124.0,
  render_seed: 3735928559,
  defect: { type: "scratch", center_m: [0.012, -0.008], length_m: 0.04, angle_deg: 35.0, width_m: 0.0009 },
};

// docs/spec/04-products.md 4절 예시와 범위 안의 값
const DENT = { type: "dent", center_m: [-0.021, 0.013], radius_m: 0.0062, depth: 0.71 };
const CONTAMINATION = {
  type: "contamination",
  center_m: [0.01, 0.0],
  radius_m: 0.008,
  color: "#C8B89A",
  opacity: 0.7,
  lobes: 6,
};

const SUPERSEDED = { type: "superseded" };
const ERROR = { type: "error", code: "invalid_fault_level", message: "0~10 정수여야 합니다" };

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;
const parse = (v: unknown) => parseServerMessage(JSON.stringify(v));

type Json = Record<string, unknown>;

/** 객체 트리의 모든 필드 경로(배열 원소 안 포함) */
function paths(v: unknown, prefix: (string | number)[] = []): (string | number)[][] {
  if (Array.isArray(v)) return v.flatMap((x, i) => (typeof x === "object" && x !== null ? paths(x, [...prefix, i]) : []));
  if (typeof v !== "object" || v === null) return [];
  return Object.entries(v as Json).flatMap(([k, x]) => [[...prefix, k], ...paths(x, [...prefix, k])]);
}

function without(v: unknown, path: (string | number)[]): unknown {
  const c = clone(v) as Json;
  let o: any = c;
  for (const k of path.slice(0, -1)) o = o[k];
  delete o[path[path.length - 1]!];
  return c;
}

function withValue(v: unknown, path: (string | number)[], value: unknown): unknown {
  const c = clone(v) as Json;
  let o: any = c;
  for (const k of path.slice(0, -1)) o = o[k];
  o[path[path.length - 1]!] = value;
  return c;
}

describe("06 예시 메시지 파싱", () => {
  it("hello", () => {
    expect(parse(HELLO)).toEqual(HELLO);
  });

  it("state", () => {
    expect(parse(STATE)).toEqual(STATE);
  });

  it("product.spawn: scratch, dent, contamination, 양품(null)", () => {
    expect(parse(SPAWN)).toEqual(SPAWN);
    for (const defect of [DENT, CONTAMINATION, null]) {
      const msg = { ...SPAWN, defect };
      expect(parse(msg)).toEqual(msg);
    }
  });

  it("superseded, error", () => {
    expect(parse(SUPERSEDED)).toEqual(SUPERSEDED);
    expect(parse(ERROR)).toEqual(ERROR);
  });

  it("STOPPED, 빈 recent_products", () => {
    const msg = { ...STATE, conveyor: "STOPPED", production_active: false, recent_products: [] };
    expect(parse(msg)).toEqual(msg);
  });

  it("모르는 필드는 버린다", () => {
    expect(parse({ ...STATE, extra: 1 })).toEqual(STATE);
  });

  it("이미 읽은 값도 같게 검증한다", () => {
    expect(parseServerValue(clone(HELLO))).toEqual(HELLO);
  });
});

describe("검증 실패는 null", () => {
  const samples: [string, unknown][] = [
    ["hello", HELLO],
    ["state", STATE],
    ["product.spawn scratch", SPAWN],
    ["product.spawn dent", { ...SPAWN, defect: DENT }],
    ["product.spawn contamination", { ...SPAWN, defect: CONTAMINATION }],
    ["error", ERROR],
  ];

  for (const [name, sample] of samples) {
    it(`${name}: 어느 필드든 빠지면 null`, () => {
      const all = paths(sample);
      expect(all.length).toBeGreaterThanOrEqual(3);
      for (const p of all) {
        expect(parse(without(sample, p)), p.join(".")).toBeNull();
      }
    });

    it(`${name}: 필드 타입이 틀리면 null`, () => {
      for (const p of paths(sample)) {
        if (p[p.length - 1] === "type" && p.length === 1) continue;
        // 모든 필드는 숫자·문자열·불리언·객체·배열 중 하나다. 다른 종류의 값으로 바꾼다.
        let original: any = sample;
        for (const k of p) original = original[k];
        const wrong = typeof original === "string" ? 1 : "x";
        expect(parse(withValue(sample, p, wrong)), p.join(".")).toBeNull();
      }
    });
  }

  it("null 값, 배열 길이 오류, 정수 아님, 범위 밖 enum", () => {
    expect(parse({ ...STATE, line_time: null })).toBeNull();
    expect(parse({ ...STATE, conveyor: "PAUSED" })).toBeNull();
    expect(parse({ ...STATE, fault_level: 3.5 })).toBeNull();
    expect(parse({ ...STATE, counters: { ...STATE.counters, spawned: 1.5 } })).toBeNull();
    expect(parse({ ...STATE, recent_products: [null] })).toBeNull();
    expect(parse({ ...HELLO, chip: { size_m: [0.11, 0.08] } })).toBeNull();
    expect(parse({ ...HELLO, render: { ...HELLO.render, chip_marking: ["SF-D8G", 3] } })).toBeNull();
    expect(parse({ ...SPAWN, defect: { ...SPAWN.defect, center_m: [0.01] } })).toBeNull();
    expect(parse({ ...SPAWN, defect: { ...SPAWN.defect, type: "crack" } })).toBeNull();
    expect(parse({ ...SPAWN, defect: { ...CONTAMINATION, lobes: 6.5 } })).toBeNull();
    expect(parse({ ...SPAWN, render_seed: -1 })).toBeNull();
    expect(parse({ ...SPAWN, render_seed: 2 ** 32 })).toBeNull();
    expect(parse({ ...SPAWN, render_seed: 1.5 })).toBeNull();
  });

  it("모르는 type, type 없음, 객체 아님, JSON 오류", () => {
    expect(parse({ type: "unknown" })).toBeNull();
    expect(parse({ ...STATE, type: undefined })).toBeNull();
    expect(parse([STATE])).toBeNull();
    expect(parse("state")).toBeNull();
    expect(parse(null)).toBeNull();
    expect(parseServerMessage("{not json")).toBeNull();
    expect(parseServerMessage("")).toBeNull();
  });
});

describe("web → server 메시지", () => {
  it("06 2.3절 형식", () => {
    expect(JSON.parse(JSON.stringify(visibilityMessage("hidden")))).toEqual({ type: "visibility", state: "hidden" });
    expect(JSON.parse(JSON.stringify(faultLevelSetMessage(5)))).toEqual({ type: "fault_level.set", value: 5 });
  });
});
