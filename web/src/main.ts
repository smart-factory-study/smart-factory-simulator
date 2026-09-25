// 조립: WS 연결 → hello → (WEB-2: 에셋 로드 → 루프 시작). 이 단계는 WS 연결과 화면 갱신까지다.

import "./ui/styles.css";
import { LineClock } from "./bridge/lineClock";
import type { ServerMessage } from "./bridge/protocol";
import { bindVisibility, WsClient, wsUrl, type ConnectionStatus } from "./bridge/ws";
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

function onStatus(status: ConnectionStatus): void {
  panel.setConnection(status);
  overlays.setConnection(status);
}

function onMessage(msg: ServerMessage): void {
  switch (msg.type) {
    case "hello":
      // 재연결: server가 in_flight를 비웠으므로 이 탭의 칩·캡처 대기열도 비운다(07 3절, WEB-2·3).
      // 설정(line·chip·capture·render)은 WEB-2가 씬 구성에 쓴다.
      clock.reset();
      panel.setSpawnPeriod(msg.line.spawn_period_s);
      break;
    case "state":
      clock.update(msg.line_time, msg.production_active);
      panel.setState(msg);
      thumbs.update(msg.recent_products);
      overlays.setStopped(msg.conveyor === "STOPPED");
      break;
    case "product.spawn":
      // 칩 생성은 WEB-2.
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
