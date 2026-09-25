// WebSocket client: 연결·재연결·송신 (spec 07 9절, 06 2.1절).

import {
  faultLevelSetMessage,
  parseServerMessage,
  visibilityMessage,
  type ClientMessage,
  type ServerMessage,
  type VisibilityState,
} from "./protocol";

/** 끊긴 뒤 다시 연결하기까지 기다리는 시간(ms). 마지막 값이 상한이다. */
export const RECONNECT_DELAYS_MS = [1000, 2000, 4000, 5000] as const;

/** 다른 연결이 렌더러가 되어 server가 닫은 코드. 재연결하지 않는다. */
export const CLOSE_SUPERSEDED = 4001;

export type ConnectionStatus = "connecting" | "open" | "superseded";

export function reconnectDelayMs(attempt: number): number {
  const i = Math.min(Math.max(attempt, 0), RECONNECT_DELAYS_MS.length - 1);
  return RECONNECT_DELAYS_MS[i]!;
}

export function wsUrl(loc: { protocol: string; host: string }): string {
  return (loc.protocol === "https:" ? "wss" : "ws") + "://" + loc.host + "/ws";
}

export interface WsClientOptions {
  url: string;
  onMessage: (msg: ServerMessage) => void;
  onStatus: (status: ConnectionStatus) => void;
  /** 현재 document.visibilityState */
  visibility: () => VisibilityState;
}

export class WsClient {
  private socket: WebSocket | null = null;
  private attempt = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private stopped = false;

  constructor(private readonly opts: WsClientOptions) {}

  /** 연결을 시작한다. 4001로 멈춘 뒤 다시 부르면 처음부터 연결한다. */
  start(): void {
    this.stop();
    this.stopped = false;
    this.attempt = 0;
    this.connect();
  }

  /** 연결을 닫고 재연결하지 않는다. */
  stop(): void {
    this.stopped = true;
    this.clearTimer();
    const s = this.socket;
    this.socket = null;
    if (s) {
      this.detach(s);
      s.close(1000);
    }
  }

  get isOpen(): boolean {
    return this.socket !== null && this.socket.readyState === WebSocket.OPEN;
  }

  send(msg: ClientMessage): boolean {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return false;
    this.socket.send(JSON.stringify(msg));
    return true;
  }

  sendVisibility(): boolean {
    return this.send(visibilityMessage(this.opts.visibility()));
  }

  sendFaultLevel(value: number): boolean {
    return this.send(faultLevelSetMessage(value));
  }

  private connect(): void {
    this.opts.onStatus("connecting");
    let s: WebSocket;
    try {
      s = new WebSocket(this.opts.url);
    } catch (e) {
      console.error("WebSocket 생성 실패", e);
      this.scheduleReconnect();
      return;
    }
    this.socket = s;
    s.onopen = () => {
      this.attempt = 0;
      this.opts.onStatus("open");
      // 06 2.1절 4번: 연결 직후 현재 visibility를 보낸다.
      this.sendVisibility();
    };
    s.onmessage = (ev: MessageEvent) => {
      if (typeof ev.data !== "string") {
        console.warn("텍스트가 아닌 WebSocket 메시지를 무시합니다");
        return;
      }
      const msg = parseServerMessage(ev.data);
      if (msg === null) {
        console.warn("처리할 수 없는 메시지를 무시합니다", ev.data);
        return;
      }
      this.opts.onMessage(msg);
    };
    s.onclose = (ev: CloseEvent) => {
      if (this.socket !== s) return;
      this.socket = null;
      if (ev.code === CLOSE_SUPERSEDED) {
        this.stopped = true;
        this.opts.onStatus("superseded");
        return;
      }
      if (!this.stopped) this.scheduleReconnect();
    };
    // 오류 뒤에는 항상 close가 오므로 재연결은 onclose에서만 한다.
    s.onerror = () => {};
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    this.opts.onStatus("connecting");
    const delay = reconnectDelayMs(this.attempt);
    this.attempt += 1;
    this.clearTimer();
    this.timer = setTimeout(() => {
      this.timer = null;
      if (!this.stopped) this.connect();
    }, delay);
  }

  private clearTimer(): void {
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
  }

  private detach(s: WebSocket): void {
    s.onopen = null;
    s.onmessage = null;
    s.onclose = null;
    s.onerror = null;
  }
}

/** `visibilitychange`마다 현재 상태를 보낸다(07 9절). blur·focus는 쓰지 않는다. 해제 함수를 돌려준다. */
export function bindVisibility(client: WsClient, doc: Document): () => void {
  const listener = () => {
    client.sendVisibility();
  };
  doc.addEventListener("visibilitychange", listener);
  return () => doc.removeEventListener("visibilitychange", listener);
}
