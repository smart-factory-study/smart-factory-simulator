// 칩 메시와 윗면 텍스처 (spec 07 4절, D-28).
// 좌표: three x = 칩 길이(u, 벨트 진행 +X), y = 두께, z = 폭(v는 −Z 쪽이 양수, 04 4절).
// 객체 원점은 몸체 중심이다. 윗면은 로컬 y = T/2 + 0.0002 (07 7절 bbox와 같은 높이).

import {
  CanvasTexture,
  Color,
  Group,
  Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { paintShapes } from "../defects/paint";
import type { ShapeItem } from "../defects/shapes";
import { mulberry32, uniform, type Rng } from "../util/prng";

export const CANVAS_WIDTH = 1024;
/** 윗면 plane이 몸체 윗면보다 높은 거리(m) */
export const TOP_LIFT = 0.0002;
const MARKING_COLOR = "#8F979B";
const PIN_COLOR = "#3A4044";
const MARKING_FONT = 'ui-monospace, "SF Mono", Menlo, monospace';

export interface ChipLook {
  /** [길이, 폭, 두께] m (chip.size_m) */
  readonly size: readonly [number, number, number];
  /** render.chip_color */
  readonly color: string;
  /** render.chip_marking (두 줄) */
  readonly marking: readonly string[];
}

/** canvas 크기: 가로 1024 px, 세로 round(1024 × W / L) (기본 745) */
export function canvasSize(look: ChipLook): { width: number; height: number } {
  const [L, W] = look.size;
  return { width: CANVAS_WIDTH, height: Math.round((CANVAS_WIDTH * W) / L) };
}

/** 칩 윗면 좌표 (u, v) m → canvas 픽셀 (07 4절) */
export function uvToCanvas(look: ChipLook, u: number, v: number): { x: number; y: number } {
  const [L, W] = look.size;
  const { width, height } = canvasSize(look);
  return { x: (u / L + 0.5) * width, y: (0.5 - v / W) * height };
}

/** 양품 기본 그림 (07 4절). 난수는 render_seed의 mulberry32 */
export function paintBase(ctx: CanvasRenderingContext2D, look: ChipLook, rng: Rng): void {
  const [L, W] = look.size;
  const { width, height } = canvasSize(look);
  const pxPerM = width / L;

  // 1. 몰드 색
  ctx.fillStyle = look.color;
  ctx.fillRect(0, 0, width, height);

  // 2. 명도 ±3% 미세 얼룩 200개 (반지름 2~6 px, alpha 0.05)
  const base = new Color(look.color);
  const speck = new Color();
  ctx.save();
  ctx.globalAlpha = 0.05;
  for (let i = 0; i < 200; i++) {
    const x = rng() * width;
    const y = rng() * height;
    const r = uniform(rng, 2, 6);
    speck.copy(base).offsetHSL(0, 0, uniform(rng, -0.03, 0.03));
    ctx.fillStyle = `#${speck.getHexString()}`;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  // 3. 마킹 두 줄: 높이는 윗면 폭의 14%, 11%, 왼쪽 정렬 u = −0.35L
  const left = uvToCanvas(look, -0.35 * L, 0).x;
  const lines: [number, number][] = [
    [0.14, 0.12], // [글자 높이 / W, 줄 중심 v / W]
    [0.11, -0.1],
  ];
  ctx.fillStyle = MARKING_COLOR;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  look.marking.slice(0, 2).forEach((text, i) => {
    const [h, v] = lines[i]!;
    ctx.font = `bold ${Math.round(h * height)}px ${MARKING_FONT}`;
    ctx.fillText(text, left, uvToCanvas(look, 0, v * W).y);
  });

  // 4. 1번 핀 점: 지름 0.006 m, 왼쪽 위 모서리에서 0.008 m
  const pin = uvToCanvas(look, -L / 2 + 0.008, W / 2 - 0.008);
  ctx.fillStyle = PIN_COLOR;
  ctx.beginPath();
  ctx.arc(pin.x, pin.y, 0.003 * pxPerM, 0, Math.PI * 2);
  ctx.fill();
}

function makeTexture(canvas: HTMLCanvasElement, anisotropy: number): CanvasTexture {
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  tex.anisotropy = anisotropy;
  return tex;
}

export class Chip {
  /** 몸체 중심이 원점인 칩 전체 */
  readonly object = new Group();
  private readonly body: Mesh<RoundedBoxGeometry, MeshStandardMaterial>;
  private readonly top: Mesh<PlaneGeometry, MeshStandardMaterial>;
  private readonly goodTexture: CanvasTexture;
  private defectTexture: CanvasTexture | null = null;

  constructor(
    readonly look: ChipLook,
    private readonly renderSeed: number,
    private readonly anisotropy: number,
    private readonly doc: Document = document,
  ) {
    const [L, W, T] = look.size;
    this.body = new Mesh(
      new RoundedBoxGeometry(L, T, W, 2, 0.0015),
      new MeshStandardMaterial({ color: look.color, roughness: 0.55, metalness: 0.0 }),
    );
    this.body.castShadow = true;
    this.body.receiveShadow = true;

    this.goodTexture = makeTexture(this.paint([]), anisotropy);

    // plane의 +x → +X(u), +y → −Z(v): x축으로 −90° 눕힌다. canvas 위쪽이 v = +W/2다.
    this.top = new Mesh(
      new PlaneGeometry(L - 0.003, W - 0.003),
      new MeshStandardMaterial({ map: this.goodTexture, roughness: 0.5 }),
    );
    this.top.rotation.x = -Math.PI / 2;
    this.top.position.y = T / 2 + TOP_LIFT;
    this.top.receiveShadow = true;

    this.object.add(this.body, this.top);
  }

  /** 양품 그림(같은 render_seed) 위에 items를 그린 canvas */
  private paint(items: readonly ShapeItem[]): HTMLCanvasElement {
    const canvas = this.doc.createElement("canvas");
    const { width, height } = canvasSize(this.look);
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("canvas 2d context를 만들 수 없습니다");
    paintBase(ctx, this.look, mulberry32(this.renderSeed));
    if (items.length > 0) paintShapes(ctx, this.look, items);
    return canvas;
  }

  /** 투입 때 결함 텍스처를 만든다(07 4절: 양품·결함 두 장). 표시는 showDefect에서 */
  setDefectShapes(items: readonly ShapeItem[]): void {
    this.setDefectCanvas(this.paint(items));
  }

  /** 결함 텍스처 canvas. 표시는 showDefect에서 */
  setDefectCanvas(canvas: HTMLCanvasElement): void {
    this.defectTexture?.dispose();
    this.defectTexture = makeTexture(canvas, this.anisotropy);
  }

  get hasDefect(): boolean {
    return this.defectTexture !== null;
  }

  /** 결함 표시 시점(d ≥ defectDist)에 map을 바꾼다. 양품이면 아무것도 하지 않는다 */
  showDefect(): void {
    if (!this.defectTexture || this.top.material.map === this.defectTexture) return;
    this.top.material.map = this.defectTexture;
    this.top.material.needsUpdate = true;
  }

  dispose(): void {
    this.object.removeFromParent();
    this.goodTexture.dispose();
    this.defectTexture?.dispose();
    this.body.geometry.dispose();
    this.body.material.dispose();
    this.top.geometry.dispose();
    this.top.material.dispose();
  }
}
