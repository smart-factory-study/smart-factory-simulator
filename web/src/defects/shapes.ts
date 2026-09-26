// 결함 파라미터 → 칩 윗면에 그릴 도형과 로컬 AABB (spec 07 5절, 04 4절, D-24). 순수 함수.
//
// 좌표는 칩 윗면 좌표계 (u, v) m: 윗면 중심이 원점, u는 벨트 진행(+X), v는 월드 −Z 쪽이 양수.
// 각도는 u축에서 반시계(v가 위쪽)다. 같은 defect와 같은 난수열이면 같은 결과다.
// bounds는 items가 실제로 칠하는 영역(선 두께, 둥근 끝, 블러 포함) 전체의 AABB다.

import type { Defect, DentDefect, ContaminationDefect, ScratchDefect } from "../bridge/protocol";
import { uniform, type Rng } from "../util/prng";

export type Point = readonly [number, number];

export interface Bounds {
  readonly uMin: number;
  readonly uMax: number;
  readonly vMin: number;
  readonly vMax: number;
}

/** 둥근 끝·둥근 이음의 선. width는 선 두께(m) */
export interface PolylineItem {
  readonly kind: "polyline";
  readonly points: readonly Point[];
  readonly width: number;
  readonly color: string;
  readonly alpha: number;
}

/** 중심에서 가장자리로 가는 방사형 그라디언트 원 (가장자리 투명) */
export interface RadialItem {
  readonly kind: "radial";
  readonly center: Point;
  readonly radius: number;
  /** 중심 색 (rgba) */
  readonly color: string;
}

/** 안쪽·바깥 반지름 사이의 호 띠. 각도는 rad, start에서 end로 반시계 */
export interface ArcItem {
  readonly kind: "arc";
  readonly center: Point;
  readonly inner: number;
  readonly outer: number;
  readonly start: number;
  readonly end: number;
  /** rgba */
  readonly color: string;
}

/** 채운 다각형. blur는 가장자리 블러 반경(m) */
export interface PolygonItem {
  readonly kind: "polygon";
  readonly points: readonly Point[];
  readonly color: string;
  readonly alpha: number;
  readonly blur: number;
}

export interface DiscItem {
  readonly kind: "disc";
  readonly center: Point;
  readonly radius: number;
  readonly color: string;
  readonly alpha: number;
}

export type ShapeItem = PolylineItem | RadialItem | ArcItem | PolygonItem | DiscItem;

export interface Shapes {
  readonly items: readonly ShapeItem[];
  readonly bounds: Bounds;
}

/** scratch 폴리라인 구간 수 */
export const SCRATCH_SEGMENTS = 12;
/** contamination 얼룩 다각형 꼭짓점 수 */
export const BLOB_VERTICES = 64;
/**
 * contamination 얼룩 가장자리 블러(m). 기본 canvas(1024 px / 0.11 m)에서 약 1 px.
 * canvas blur(σ)는 약 3σ까지 번지므로 bounds는 3배로 넓힌다.
 */
export const BLOB_BLUR_M = 0.0001;

const SCRATCH_COLOR = "#C9CFD2";
const SCRATCH_SHADOW = "#0E1012";

/** 결함 전체의 반폭 (e_u, e_v) (spec 04 4절). 테스트와 문서의 기준 */
export function halfExtent(defect: Defect): { eu: number; ev: number } {
  switch (defect.type) {
    case "scratch": {
      const t = (defect.angle_deg * Math.PI) / 180;
      const h = defect.length_m / 2;
      return {
        eu: h * Math.abs(Math.cos(t)) + defect.width_m,
        ev: h * Math.abs(Math.sin(t)) + defect.width_m,
      };
    }
    case "dent":
      return { eu: 1.2 * defect.radius_m, ev: 1.2 * defect.radius_m };
    case "contamination":
      return { eu: 1.6 * defect.radius_m, ev: 1.6 * defect.radius_m };
  }
}

/** spec 07 5절 buildShapes(defect, rng) */
export function buildShapes(defect: Defect, rng: Rng): Shapes {
  let items: ShapeItem[];
  switch (defect.type) {
    case "scratch":
      items = scratch(defect, rng);
      break;
    case "dent":
      items = dent(defect);
      break;
    case "contamination":
      items = contamination(defect, rng);
      break;
  }
  return { items, bounds: itemsBounds(items) };
}

function add(p: Point, du: number, dv: number): Point {
  return [p[0] + du, p[1] + dv];
}

/**
 * scratch: 중심·길이·각도의 선분을 12구간으로 나누고 꼭짓점을 수직 방향 ±0.5w 안에서 흔든다.
 * 같은 경로를 0.4w 두께로 (+0.3w, −0.3w) 옮긴 그림자 선을 먼저(아래에) 그린다.
 */
function scratch(d: ScratchDefect, rng: Rng): ShapeItem[] {
  const t = (d.angle_deg * Math.PI) / 180;
  const w = d.width_m;
  const dir: Point = [Math.cos(t), Math.sin(t)];
  const normal: Point = [-Math.sin(t), Math.cos(t)];
  const points: Point[] = [];
  for (let i = 0; i <= SCRATCH_SEGMENTS; i++) {
    const s = (i / SCRATCH_SEGMENTS - 0.5) * d.length_m;
    const j = uniform(rng, -0.5 * w, 0.5 * w);
    points.push([
      d.center_m[0] + dir[0] * s + normal[0] * j,
      d.center_m[1] + dir[1] * s + normal[1] * j,
    ]);
  }
  const shadow = points.map((p) => add(p, 0.3 * w, -0.3 * w));
  return [
    { kind: "polyline", points: shadow, width: 0.4 * w, color: SCRATCH_SHADOW, alpha: 0.6 },
    { kind: "polyline", points, width: w, color: SCRATCH_COLOR, alpha: 0.9 },
  ];
}

/** 테두리 호의 가운데 방향: 조명 반대편(u 증가·v 감소), −45° */
const DENT_RIM_CENTER = -Math.PI / 4;
const DENT_RIM_SPAN = (120 * Math.PI) / 180;

/**
 * dent: 반지름 r의 방사형 그라디언트 원(중심 검정 alpha 0.55·depth → 가장자리 투명).
 * 테두리: 반지름 1.05r~1.2r 사이의 띠, 조명 반대편 중심 120°, 흰색 alpha 0.35·depth.
 */
function dent(d: DentDefect): ShapeItem[] {
  const r = d.radius_m;
  const c: Point = [d.center_m[0], d.center_m[1]];
  return [
    { kind: "radial", center: c, radius: r, color: `rgba(0,0,0,${round4(0.55 * d.depth)})` },
    {
      kind: "arc",
      center: c,
      inner: 1.05 * r,
      outer: 1.2 * r,
      start: DENT_RIM_CENTER - DENT_RIM_SPAN / 2,
      end: DENT_RIM_CENTER + DENT_RIM_SPAN / 2,
      color: `rgba(255,255,255,${round4(0.35 * d.depth)})`,
    },
  ];
}

/**
 * contamination: 64각형 얼룩 ρ(φ) = r·(1 + Σ a_j·sin(m_j·φ + b_j)), [0.7r, 1.3r]로 자름.
 * 난수 순서: a_1..a_3 (U(0, 0.1)), b_1..b_3 (U(0, 2π)), 점 개수(3~6), 점마다 각도·거리·반지름.
 */
function contamination(d: ContaminationDefect, rng: Rng): ShapeItem[] {
  const r = d.radius_m;
  const [cu, cv] = d.center_m;
  const m = [d.lobes, d.lobes + 2, 2 * d.lobes + 1];
  const a = [0, 1, 2].map(() => uniform(rng, 0, 0.1));
  const b = [0, 1, 2].map(() => uniform(rng, 0, 2 * Math.PI));
  const blob: Point[] = [];
  for (let i = 0; i < BLOB_VERTICES; i++) {
    const phi = (2 * Math.PI * i) / BLOB_VERTICES;
    let k = 1;
    for (let j = 0; j < 3; j++) k += a[j]! * Math.sin(m[j]! * phi + b[j]!);
    const rho = Math.min(1.3 * r, Math.max(0.7 * r, r * k));
    blob.push([cu + rho * Math.cos(phi), cv + rho * Math.sin(phi)]);
  }
  const items: ShapeItem[] = [
    { kind: "polygon", points: blob, color: d.color, alpha: d.opacity, blur: BLOB_BLUR_M },
  ];
  const dots = 3 + Math.min(3, Math.floor(rng() * 4));
  for (let i = 0; i < dots; i++) {
    const phi = uniform(rng, 0, 2 * Math.PI);
    const dist = uniform(rng, 1.1 * r, 1.45 * r);
    const radius = uniform(rng, 0.05 * r, 0.15 * r);
    items.push({
      kind: "disc",
      center: [cu + dist * Math.cos(phi), cv + dist * Math.sin(phi)],
      radius,
      color: d.color,
      alpha: 0.8 * d.opacity,
    });
  }
  return items;
}

function round4(x: number): number {
  return Math.round(x * 1e4) / 1e4;
}

class BoundsBuilder {
  uMin = Infinity;
  uMax = -Infinity;
  vMin = Infinity;
  vMax = -Infinity;

  /** 점 p 주위 반지름 pad의 원 */
  point(p: Point, pad = 0): void {
    this.uMin = Math.min(this.uMin, p[0] - pad);
    this.uMax = Math.max(this.uMax, p[0] + pad);
    this.vMin = Math.min(this.vMin, p[1] - pad);
    this.vMax = Math.max(this.vMax, p[1] + pad);
  }

  build(): Bounds {
    return { uMin: this.uMin, uMax: this.uMax, vMin: this.vMin, vMax: this.vMax };
  }
}

/** 호 띠(각도 start→end, 반지름 inner~outer)의 정확한 AABB에 필요한 점 */
function arcPoints(item: ArcItem): Point[] {
  const angles = [item.start, item.end];
  for (let k = Math.ceil(item.start / (Math.PI / 2)); k * (Math.PI / 2) <= item.end; k++) {
    angles.push(k * (Math.PI / 2));
  }
  const out: Point[] = [];
  for (const t of angles) {
    for (const rad of [item.inner, item.outer]) {
      out.push([item.center[0] + rad * Math.cos(t), item.center[1] + rad * Math.sin(t)]);
    }
  }
  return out;
}

/** items가 칠하는 영역 전체의 AABB */
export function itemsBounds(items: readonly ShapeItem[]): Bounds {
  const b = new BoundsBuilder();
  for (const item of items) {
    switch (item.kind) {
      case "polyline":
        for (const p of item.points) b.point(p, item.width / 2);
        break;
      case "radial":
      case "disc":
        b.point(item.center, item.radius);
        break;
      case "arc":
        for (const p of arcPoints(item)) b.point(p);
        break;
      case "polygon":
        for (const p of item.points) b.point(p, 3 * item.blur);
        break;
    }
  }
  return b.build();
}
