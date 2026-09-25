// spec 07 9절: 주소와 재연결 간격.
import { describe, expect, it } from "vitest";
import { CLOSE_SUPERSEDED, reconnectDelayMs, wsUrl } from "../src/bridge/ws";

describe("ws", () => {
  it("주소", () => {
    expect(wsUrl({ protocol: "http:", host: "localhost:8000" })).toBe("ws://localhost:8000/ws");
    expect(wsUrl({ protocol: "https:", host: "example.test" })).toBe("wss://example.test/ws");
  });

  it("재연결 1·2·4·5초, 이후 5초", () => {
    expect([0, 1, 2, 3, 4, 10].map(reconnectDelayMs)).toEqual([1000, 2000, 4000, 5000, 5000, 5000]);
  });

  it("교체 닫힘 코드", () => {
    expect(CLOSE_SUPERSEDED).toBe(4001);
  });
});
