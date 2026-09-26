// buildShapes의 items를 칩 윗면 canvas에 그린다 (spec 07 5절). 도형 계산은 하지 않는다.
// 좌표 변환은 chip.ts의 uvToCanvas(07 4절)와 같다: u → 오른쪽, v → 위쪽.

import { uvToCanvas, canvasSize, type ChipLook } from "../scene/chip";
import type { Point, ShapeItem } from "./shapes";

/** 호를 그릴 때 나누는 구간 수 */
const ARC_STEPS = 48;

function toCanvas(look: ChipLook, p: Point): { x: number; y: number } {
  return uvToCanvas(look, p[0], p[1]);
}

function tracePath(ctx: CanvasRenderingContext2D, look: ChipLook, points: readonly Point[]): void {
  ctx.beginPath();
  points.forEach((p, i) => {
    const c = toCanvas(look, p);
    if (i === 0) ctx.moveTo(c.x, c.y);
    else ctx.lineTo(c.x, c.y);
  });
}

/** 양품 그림 위에 결함 도형을 순서대로 그린다 */
export function paintShapes(
  ctx: CanvasRenderingContext2D,
  look: ChipLook,
  items: readonly ShapeItem[],
): void {
  const pxPerM = canvasSize(look).width / look.size[0];
  for (const item of items) {
    ctx.save();
    switch (item.kind) {
      case "polyline":
        tracePath(ctx, look, item.points);
        ctx.globalAlpha = item.alpha;
        ctx.strokeStyle = item.color;
        ctx.lineWidth = item.width * pxPerM;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.stroke();
        break;
      case "radial": {
        const c = toCanvas(look, item.center);
        const r = item.radius * pxPerM;
        const g = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, r);
        g.addColorStop(0, item.color);
        g.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(c.x, c.y, r, 0, Math.PI * 2);
        ctx.fill();
        break;
      }
      case "arc": {
        // 호 띠를 바깥 호 → 안쪽 호(역방향)로 닫은 다각형으로 채운다. 각도 변환을 피한다.
        const outer: Point[] = [];
        const inner: Point[] = [];
        for (let i = 0; i <= ARC_STEPS; i++) {
          const t = item.start + ((item.end - item.start) * i) / ARC_STEPS;
          const [cu, cv] = item.center;
          outer.push([cu + item.outer * Math.cos(t), cv + item.outer * Math.sin(t)]);
          inner.push([cu + item.inner * Math.cos(t), cv + item.inner * Math.sin(t)]);
        }
        tracePath(ctx, look, [...outer, ...inner.reverse()]);
        ctx.closePath();
        ctx.fillStyle = item.color;
        ctx.fill();
        break;
      }
      case "polygon":
        tracePath(ctx, look, item.points);
        ctx.closePath();
        ctx.globalAlpha = item.alpha;
        ctx.fillStyle = item.color;
        ctx.filter = `blur(${(item.blur * pxPerM).toFixed(2)}px)`;
        ctx.fill();
        break;
      case "disc": {
        const c = toCanvas(look, item.center);
        ctx.globalAlpha = item.alpha;
        ctx.fillStyle = item.color;
        ctx.beginPath();
        ctx.arc(c.x, c.y, item.radius * pxPerM, 0, Math.PI * 2);
        ctx.fill();
        break;
      }
    }
    ctx.restore();
  }
}
