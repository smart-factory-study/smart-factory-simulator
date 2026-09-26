// 캡처 이미지 업로드 (spec 07 7절 6번, 06 3절, D-38). fetch를 주입받아 node에서 테스트한다.
//
// POST /api/products/{id}/image, 본문 JPEG, Content-Type image/jpeg, 불량이면 ?bbox=x1,y1,x2,y2.
// 201이면 성공. 409는 console.warn(만료·렌더러 교체 등 이미 server가 정리한 제품).
// 그 밖(네트워크 오류 포함)은 console.error와 화면의 업로드 실패 수 +1. 재시도하지 않는다.

import type { Bbox } from "./bbox";

export interface UploadInit {
  readonly method: "POST";
  readonly headers: Record<string, string>;
  readonly body: Blob;
}

/** fetch의 필요한 부분. 테스트는 가짜를 넣는다 */
export type FetchLike = (url: string, init: UploadInit) => Promise<{ readonly status: number }>;

export interface UploadLog {
  warn(...args: unknown[]): void;
  error(...args: unknown[]): void;
}

export type UploadResult = "created" | "conflict" | "failed";

export function uploadUrl(productId: string, bbox: Bbox | null): string {
  const path = `/api/products/${encodeURIComponent(productId)}/image`;
  return bbox ? `${path}?bbox=${bbox.join(",")}` : path;
}

export class Uploader {
  private failed = 0;

  constructor(
    private readonly fetchFn: FetchLike,
    private readonly onFailures: (count: number) => void = () => {},
    private readonly log: UploadLog = console,
  ) {}

  /** 업로드 실패 수(화면 "업로드 실패") */
  get failures(): number {
    return this.failed;
  }

  /** 요청 한 번. 불량이면 bbox, 양품이면 null */
  async upload(productId: string, jpeg: Blob, bbox: Bbox | null): Promise<UploadResult> {
    const url = uploadUrl(productId, bbox);
    let status: number;
    try {
      const res = await this.fetchFn(url, {
        method: "POST",
        headers: { "Content-Type": "image/jpeg" },
        body: jpeg,
      });
      status = res.status;
    } catch (e) {
      this.fail(`업로드 실패 ${productId}: 네트워크 오류`, e);
      return "failed";
    }
    if (status === 201) return "created";
    if (status === 409) {
      this.log.warn(`업로드 409 ${productId}: server가 받지 않음(만료·교체·이미 저장)`);
      return "conflict";
    }
    this.fail(`업로드 실패 ${productId}: HTTP ${status}`);
    return "failed";
  }

  /** 요청 전에 실패한 경우(JPEG 인코딩 실패 등)도 같은 실패 수에 센다 */
  fail(message: string, cause?: unknown): void {
    if (cause === undefined) this.log.error(message);
    else this.log.error(message, cause);
    this.failed += 1;
    this.onFailures(this.failed);
  }
}
