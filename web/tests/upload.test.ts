// WEB-3 A5: 업로드 요청과 실패 수 (spec 07 7절 6번, 06 3절, 10 3.5절, D-38, D-48).
import { describe, expect, it } from "vitest";
import { Uploader, uploadUrl, type FetchLike, type UploadInit } from "../src/capture/upload";

interface Call {
  url: string;
  init: UploadInit;
}

/** 요청을 기록하고 정해진 응답(상태 코드 또는 예외)을 돌려주는 가짜 fetch */
function fakeFetch(response: number | Error): { fetch: FetchLike; calls: Call[] } {
  const calls: Call[] = [];
  const fetch: FetchLike = async (url, init) => {
    calls.push({ url, init });
    if (response instanceof Error) throw response;
    return { status: response };
  };
  return { fetch, calls };
}

function quietLog() {
  const warns: unknown[][] = [];
  const errors: unknown[][] = [];
  return {
    log: { warn: (...a: unknown[]) => void warns.push(a), error: (...a: unknown[]) => void errors.push(a) },
    warns,
    errors,
  };
}

const JPEG = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00, 0xff, 0xd9])], { type: "image/jpeg" });

describe("uploadUrl", () => {
  it("불량이면 ?bbox=x1,y1,x2,y2, 양품이면 query 없음", () => {
    expect(uploadUrl("P-00000063", [101, 202, 143, 250])).toBe("/api/products/P-00000063/image?bbox=101,202,143,250");
    expect(uploadUrl("P-00000063", null)).toBe("/api/products/P-00000063/image");
  });
});

describe("Uploader", () => {
  it("불량: POST, Content-Type image/jpeg, bbox query, 요청 한 번, 201이면 성공", async () => {
    const f = fakeFetch(201);
    const q = quietLog();
    const counts: number[] = [];
    const up = new Uploader(f.fetch, (n) => counts.push(n), q.log);
    expect(await up.upload("P-00000001", JPEG, [10, 20, 30, 40])).toBe("created");
    expect(f.calls).toHaveLength(1);
    const call = f.calls[0]!;
    expect(call.url).toBe("/api/products/P-00000001/image?bbox=10,20,30,40");
    expect(call.init.method).toBe("POST");
    expect(call.init.headers).toEqual({ "Content-Type": "image/jpeg" });
    expect(call.init.body).toBe(JPEG);
    expect(up.failures).toBe(0);
    expect(counts).toEqual([]);
    expect(q.warns.length + q.errors.length).toBe(0);
  });

  it("양품: query 없이 요청 한 번", async () => {
    const f = fakeFetch(201);
    const up = new Uploader(f.fetch, () => {}, quietLog().log);
    expect(await up.upload("P-00000002", JPEG, null)).toBe("created");
    expect(f.calls.map((c) => c.url)).toEqual(["/api/products/P-00000002/image"]);
    expect(f.calls[0]!.init.headers["Content-Type"]).toBe("image/jpeg");
  });

  it("409는 warn만 하고 실패 수를 늘리지 않는다", async () => {
    const f = fakeFetch(409);
    const q = quietLog();
    const up = new Uploader(f.fetch, () => {}, q.log);
    expect(await up.upload("P-00000003", JPEG, null)).toBe("conflict");
    expect(f.calls).toHaveLength(1);
    expect(up.failures).toBe(0);
    expect(q.warns).toHaveLength(1);
    expect(q.errors).toHaveLength(0);
  });

  it("500은 재시도 없이 실패 수 +1", async () => {
    const f = fakeFetch(500);
    const q = quietLog();
    const counts: number[] = [];
    const up = new Uploader(f.fetch, (n) => counts.push(n), q.log);
    expect(await up.upload("P-00000004", JPEG, [1, 2, 3, 4])).toBe("failed");
    expect(f.calls).toHaveLength(1);
    expect(up.failures).toBe(1);
    expect(counts).toEqual([1]);
    expect(q.errors).toHaveLength(1);
  });

  it("네트워크 오류는 재시도 없이 실패 수 +1", async () => {
    const f = fakeFetch(new TypeError("Failed to fetch"));
    const q = quietLog();
    const counts: number[] = [];
    const up = new Uploader(f.fetch, (n) => counts.push(n), q.log);
    expect(await up.upload("P-00000005", JPEG, null)).toBe("failed");
    expect(f.calls).toHaveLength(1);
    expect(up.failures).toBe(1);
    expect(counts).toEqual([1]);
    expect(q.errors).toHaveLength(1);
  });

  it("다른 4xx도 실패로 센다. 실패 수는 누적된다", async () => {
    const q = quietLog();
    let status = 422;
    const calls: string[] = [];
    const up = new Uploader(
      async (url) => {
        calls.push(url);
        return { status };
      },
      () => {},
      q.log,
    );
    await up.upload("P-00000006", JPEG, null);
    status = 400;
    await up.upload("P-00000007", JPEG, [1, 1, 2, 2]);
    status = 409;
    await up.upload("P-00000008", JPEG, null);
    expect(calls).toHaveLength(3);
    expect(up.failures).toBe(2);
  });
});
