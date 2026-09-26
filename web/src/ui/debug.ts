// 수동 확인 보조 표시 (spec 07 8절, D-30). 기본 화면에는 없다.
// ?debug=bbox: 썸네일 위에 이 탭이 업로드에 붙인 bbox(빨강 1 px, 이미지 크기 비율로 축소).
// ?debug=stats: 3D 영역 오른쪽 위에 FPS(1초 평균).

import type { Bbox } from "../capture/bbox";
import { THUMB_COUNT, type Thumbs } from "./thumbs";

export interface DebugFlags {
  readonly bbox: boolean;
  readonly stats: boolean;
}

/** `?debug=bbox`, `?debug=stats`, `?debug=bbox,stats`, `?debug=bbox&debug=stats` */
export function debugFlags(search: string): DebugFlags {
  const values = new URLSearchParams(search)
    .getAll("debug")
    .flatMap((v) => v.split(","))
    .map((v) => v.trim());
  return { bbox: values.includes("bbox"), stats: values.includes("stats") };
}

/** bbox를 이미지 크기에 대한 백분율 사각형으로 */
export function bboxPercent(b: Bbox, width: number, height: number) {
  const pct = (n: number, size: number) => `${((n / size) * 100).toFixed(3)}%`;
  return {
    left: pct(b[0], width),
    top: pct(b[1], height),
    width: pct(b[2] - b[0], width),
    height: pct(b[3] - b[1], height),
  };
}

export class BboxDebug {
  constructor(
    private readonly doc: Document,
    private readonly thumbs: Thumbs,
    private readonly cache: () => ReadonlyMap<string, Bbox> | null,
    private readonly imageSize: () => { width: number; height: number },
  ) {}

  /** 썸네일을 갱신한 뒤 부른다. 칸마다 그 제품의 bbox가 있으면 사각형을 둔다 */
  update(): void {
    const cache = this.cache();
    const { width, height } = this.imageSize();
    for (let i = 0; i < THUMB_COUNT; i++) {
      const cell = this.thumbs.cell(i);
      if (!cell) continue;
      const id = this.thumbs.productId(i);
      const bbox = id ? cache?.get(id) : undefined;
      const key = bbox ? `${id} ${bbox.join(",")}` : "";
      let box = cell.querySelector<HTMLElement>(".debug-bbox");
      if (box?.dataset.key === key) continue;
      box?.remove();
      if (!bbox) continue;
      box = this.doc.createElement("div");
      box.className = "debug-bbox";
      box.dataset.key = key;
      Object.assign(box.style, bboxPercent(bbox, width, height));
      cell.append(box);
    }
  }
}

export class FpsMeter {
  private readonly el: HTMLElement;
  private frames = 0;
  private start: number | null = null;

  constructor(doc: Document, parent: HTMLElement) {
    this.el = doc.createElement("div");
    this.el.className = "debug-stats";
    this.el.textContent = "FPS —";
    parent.append(this.el);
  }

  /** rAF마다 부른다. 1초가 지날 때마다 그 사이 평균을 보인다 */
  frame(now: number): void {
    if (this.start === null) {
      this.start = now;
      return;
    }
    this.frames += 1;
    const elapsed = now - this.start;
    if (elapsed >= 1000) {
      this.el.textContent = `FPS ${((this.frames * 1000) / elapsed).toFixed(1)}`;
      this.frames = 0;
      this.start = now;
    }
  }
}
