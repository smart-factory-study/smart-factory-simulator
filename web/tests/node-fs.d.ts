// 테스트가 쓰는 node:fs 함수 하나의 타입. @types/node 전체를 넣으면 src의 타이머 타입까지
// node 쪽으로 바뀌므로(브라우저 코드) 필요한 선언만 둔다. 테스트는 vitest node 환경에서 돈다(D-10).
declare module "node:fs" {
  interface NodeBuffer extends Uint8Array {
    readUInt32LE(offset: number): number;
    subarray(start?: number, end?: number): NodeBuffer;
    toString(encoding: "utf8"): string;
  }
  export function readFileSync(path: URL): NodeBuffer;
}
