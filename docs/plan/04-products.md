# 04 제품 계획 (M3)

> 목적: SRV-5(업로드 처리, 이미지 저장, Ground Truth)의 PLAN 정의와 단계 개요.
> 읽어야 할 때: SRV-5를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/04-products.md`, `docs/spec/06-internal-api.md` 3절. server task 공통 규칙은 `02-server-core.md` 2절.

## 1. 요약

spec 04의 1~6절(투입, 불량 추첨, 결함 파라미터, `in_flight`·만료, `product_id` 발급)은 SRV-3이 구현한다(`02-server-core.md`, D-39). 이 파일의 task는 7·8절이다.

| task | 선행 | size | 내용 |
|---|---|---|---|
| SRV-5 | SRV-4 | M | `products/storage.py`·`ground_truth.py`·`service.py`, `POST/GET /api/products/{id}/image`, `payloads.product`, 기동 시 Ground Truth 끝 정리 |

## 2. task

### SRV-5 제품 이미지 저장과 Ground Truth

```yaml
  - id: SRV-5
    milestone: M3
    type: feature
    title: 제품 이미지 업로드, 저장, Ground Truth
    why: 업로드된 제품마다 이미지 rename → Ground Truth 한 줄 → Product Created 순서를 지켜야 소비자가 파일과 Ground Truth를 믿을 수 있다 (AGREEMENTS A-06~A-08, D-20, D-37, C-04)
    depends_on: [SRV-4]
    scope: [server/**, config/**, docs/spec/04-products.md, docs/spec/06-internal-api.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: publish_product가 불릴 때 최종 파일이 있고 Ground Truth 마지막 줄이 그 제품이며 tmp 파일이 없다 (C-04)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py::test_publish_after_file_and_ground_truth"}
      - id: A2
        text: 06 3절 업로드 표의 오류 코드가 각 입력에서 나오고, 실패 뒤 in_flight가 남는다(storage_error 제외). already_exists는 덮어쓰지 않는다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py::test_error_codes server/tests/test_upload.py::test_already_exists_not_overwritten"}
      - id: A3
        text: Ground Truth 쓰기 실패면 500 storage_error, 최종 이미지 없음, publish_product 호출 없음, products.jsonl 크기가 쓰기 전과 같다 (D-37)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py::test_ground_truth_failure_rolls_back"}
      - id: A4
        text: 마지막 줄이 줄바꿈 없이 잘린 products.jsonl로 기동한 뒤 업로드하면 모든 줄이 JSON으로 읽히고 새 제품 줄이 마지막이다 (04 8절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py::test_truncated_ground_truth_is_repaired"}
      - id: A5
        text: Product Created Payload에 A-06 네 필드만 있고 A-08 Ground Truth 필드 이름이 없으며 product_id·timestamp 정규식에 맞는다. Ground Truth 줄이 A-08 필드를 모두 가진다
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py::test_product_payload_has_no_ground_truth_fields server/tests/test_upload.py::test_ground_truth_fields"}
      - id: A6
        text: 이미지 GET이 200 image/jpeg와 immutable Cache-Control, 형식 오류 400, 없는 파일 404를 돌려준다. 업로드 성공 뒤 created·recent_products(최대 6개)가 갱신된다 (06 3절)
        check: {type: command, run: "make venv >/dev/null && server/.venv/bin/python -m pytest -q server/tests/test_upload.py server/tests/test_http.py::test_image_get"}
      - id: A7
        text: server 단위 테스트 전체가 통과한다
        check: {type: command, run: "make server-test"}
    size: M
```

단계 개요:
1. `storage.py`: tmp 쓰기 → `os.rename`, 실패 처리(7절 4번).
2. `ground_truth.py`: append·flush, 실패 시 truncate, 기동 시 끝 정리(8절, 02 9절 5번). → A3, A4
3. `mqtt/payloads.py`에 `product()`(A-06). → A5
4. `service.py`: 7절 1~8번 순서, 검증 순서(id → in_flight → Content-Type → 크기 → JPEG → bbox). → A1, A2
5. `api/http.py`: 업로드 POST(원본 바이트, query `bbox`), 이미지 GET. → A2, A6
6. 테스트(`FakePublisher.publish_product` 안에서 파일·Ground Truth·tmp를 확인하는 가짜). → A1~A6
7. `make server-test`. → A7

읽을 spec: 04 7·8절, 06 3·4절, 02 9절, AGREEMENTS A-06~A-09, 10 3.3절, D-20·D-37·D-38.
