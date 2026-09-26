// ?debug= 해석과 bbox 표시 비율 (spec 07 8절, D-30).
import { describe, expect, it } from "vitest";
import { bboxPercent, debugFlags } from "../src/ui/debug";

describe("debugFlags", () => {
  it("bbox·stats를 따로, 쉼표로, 반복으로 받는다", () => {
    expect(debugFlags("")).toEqual({ bbox: false, stats: false });
    expect(debugFlags("?debug=bbox")).toEqual({ bbox: true, stats: false });
    expect(debugFlags("?debug=stats")).toEqual({ bbox: false, stats: true });
    expect(debugFlags("?debug=bbox,stats")).toEqual({ bbox: true, stats: true });
    expect(debugFlags("?debug=bbox&debug=stats")).toEqual({ bbox: true, stats: true });
    expect(debugFlags("?debug=other")).toEqual({ bbox: false, stats: false });
  });
});

describe("bboxPercent", () => {
  it("이미지 크기에 대한 비율", () => {
    expect(bboxPercent([160, 320, 480, 640], 640, 640)).toEqual({
      left: "25.000%",
      top: "50.000%",
      width: "50.000%",
      height: "50.000%",
    });
  });
});
