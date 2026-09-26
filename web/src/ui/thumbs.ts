// 4. 최근 제품 이미지: 썸네일 6칸, 최신이 왼쪽, 빈 칸은 "—" (spec 07 8절).

import type { RecentProduct } from "../bridge/protocol";

export const THUMB_COUNT = 6;

export class Thumbs {
  private shown: string[] = [];
  private ids: string[] = [];
  private readonly cells: { root: HTMLElement; img: HTMLElement; label: HTMLElement }[] = [];

  constructor(private readonly doc: Document, container: HTMLElement) {
    container.replaceChildren();
    for (let i = 0; i < THUMB_COUNT; i++) {
      const root = doc.createElement("div");
      root.className = "thumb empty";
      const img = doc.createElement("div");
      img.className = "img";
      const label = doc.createElement("span");
      label.textContent = "—";
      root.append(img, label);
      container.append(root);
      this.cells.push({ root, img, label });
    }
  }

  /** 제품 이미지를 담는 칸(최신이 0). debug 표시가 이 위에 그린다. */
  cell(index: number): HTMLElement | undefined {
    return this.cells[index]?.img;
  }

  /** 칸에 보이는 product_id (빈 칸이면 undefined) */
  productId(index: number): string | undefined {
    return this.ids[index];
  }

  update(products: readonly RecentProduct[]): void {
    const items = products.slice(0, THUMB_COUNT);
    this.ids = items.map((p) => p.product_id);
    const key = items.map((p) => p.product_id + " " + p.image_url);
    if (key.length === this.shown.length && key.every((k, i) => k === this.shown[i])) return;
    this.shown = key;
    this.cells.forEach((cell, i) => {
      const p = items[i];
      if (!p) {
        cell.root.classList.add("empty");
        cell.img.replaceChildren();
        cell.label.textContent = "—";
        return;
      }
      const current = cell.img.querySelector("img");
      if (current?.getAttribute("src") !== p.image_url) {
        const img = this.doc.createElement("img");
        img.src = p.image_url;
        img.alt = p.product_id;
        img.decoding = "async";
        cell.img.replaceChildren(img);
      }
      cell.root.classList.remove("empty");
      cell.label.textContent = p.product_id;
    });
  }
}
