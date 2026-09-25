// index.html의 요소를 id로 찾는다. 없으면 바로 오류를 낸다(화면 틀과 코드가 어긋난 경우).

export function byId<T extends HTMLElement = HTMLElement>(doc: Document, id: string): T {
  const el = doc.getElementById(id);
  if (!el) throw new Error(`화면 요소가 없습니다: #${id}`);
  return el as T;
}

export function formatCount(n: number): string {
  return n.toLocaleString("en-US");
}
