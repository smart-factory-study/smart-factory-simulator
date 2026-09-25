// 3D 영역 위 overlay와 정지 띠 (spec 07 8절).

import type { ConnectionStatus } from "../bridge/ws";
import { byId } from "./dom";

export const TEXT_CONNECTING = "server에 연결하는 중…";
export const TEXT_SUPERSEDED = "다른 탭이 렌더러가 되었습니다. 이 탭은 멈췄습니다.";
export const TEXT_WEBGL = "WebGL을 쓸 수 없습니다";
export const assetErrorText = (detail: string) => `3D 에셋 오류: ${detail}`;

export class Overlays {
  private readonly overlay: HTMLElement;
  private readonly text: HTMLElement;
  private readonly button: HTMLButtonElement;
  private readonly stoppedBand: HTMLElement;

  private connection: ConnectionStatus = "connecting";
  private assetError: string | null = null;
  private webglError = false;

  constructor(doc: Document, onRestart: () => void) {
    this.overlay = byId(doc, "overlay");
    this.text = byId(doc, "overlay-text");
    this.button = byId<HTMLButtonElement>(doc, "overlay-button");
    this.stoppedBand = byId(doc, "stopped-band");
    this.button.addEventListener("click", onRestart);
    this.render();
  }

  setConnection(status: ConnectionStatus): void {
    this.connection = status;
    this.render();
  }

  /** 에셋 노드 누락, 캡처 높이 범위 밖 (WEB-2·WEB-3). null이면 지운다. */
  setAssetError(detail: string | null): void {
    this.assetError = detail;
    this.render();
  }

  setWebglError(): void {
    this.webglError = true;
    this.render();
  }

  /** conveyor == STOPPED면 상단 띠를 보인다. 칩은 가리지 않는다. */
  setStopped(stopped: boolean): void {
    this.stoppedBand.hidden = !stopped;
  }

  private render(): void {
    let text: string | null = null;
    let button = false;
    if (this.webglError) {
      text = TEXT_WEBGL;
    } else if (this.connection === "superseded") {
      text = TEXT_SUPERSEDED;
      button = true;
    } else if (this.connection === "connecting") {
      text = TEXT_CONNECTING;
    } else if (this.assetError !== null) {
      text = assetErrorText(this.assetError);
    }
    this.overlay.hidden = text === null;
    this.text.textContent = text ?? "";
    this.button.hidden = !button;
  }
}
