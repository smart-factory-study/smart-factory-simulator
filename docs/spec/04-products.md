# 04 제품

> 목적: 제품 투입, 불량 추첨과 결함 파라미터, `in_flight`와 만료, `product_id` 발급, 이미지 저장, Ground Truth 기록을 정한다.
> 읽어야 할 때: `server/factory_simulator/products/`, 업로드 API. 파일 배치·Ground Truth 형식·ID 규칙의 외부 약속은 `AGREEMENTS.md` A-06~A-09.

## 1. 흐름

```text
server (tick)                         web                                server (HTTP)
1. line_time ≥ next_spawn_at
   product_id 발급, 불량 추첨
   in_flight 추가, spawned += 1
2. ── WS product.spawn ─────────────▶ 3. 칩을 belt_start에 두고 line_time으로 이동
                                       4. 장비 아래를 지나면 결함 표시
                                       5. 검사 지점에서 캡처 → JPEG, bbox
                                       6. POST /api/products/{id}/image ──▶ 7. 처리(7절)
                                                                            Product Created 발행
8. ◀── WS state (recent_products) ────────────────────────────────────────
```

## 2. 투입

- 규칙은 `02-server-core.md` 5절(라인 시계). 기본 주기 `line.spawn_period_s` 2.0초.
- 투입 한 번의 처리(이 순서, 한 번의 루프 턴 안에서):
  1. `product_seq += 1`, `product_id = "P-%08d" % product_seq`. 99,999,999를 넘으면 ERROR 로그를 남기고 더 투입하지 않는다(볼륨 초기화가 필요하다, A-09).
  2. 불량 추첨(3절)으로 `defect`(dict \| None)와 `render_seed`를 얻는다.
  3. `InFlight`를 `in_flight`에 넣고 `spawned += 1`.
  4. 렌더러에 `product.spawn`을 보낸다(`06-internal-api.md` 2절).

## 3. 불량 추첨

```text
p(s) = p_min + (p_max − p_min) · s²
```

| 설정 키 | 기본값 |
|---|---|
| `defects.p_min` | 0.02 |
| `defects.p_max` | 0.60 |
| `defects.type_weights` | {scratch: 1, dent: 1, contamination: 1} |
| `defects.margin_m` | 0.004 |

| Fault Level | s | p | 150개 중 예상 불량 |
|---|---|---|---|
| 0 | 0.0000 | 0.0200 | 3.0 |
| 3 | 0.2091 | 0.0453 | 6.8 |
| 5 | 0.4061 | 0.1157 | 17.3 |
| 8 | 0.7482 | 0.3447 | 51.7 |
| 10 | 1.0000 | 0.6000 | 90.0 |

- 난수기: 제품마다 `rng = numpy.random.default_rng([seed, 3, product_seq])`. 같은 seed·같은 번호면 같은 결과다.
- 뽑는 순서(고정): `render_seed = rng.integers(0, 2**32)` → `u = rng.random()` → `u < p`면 불량. 불량이면 유형을 `type_weights` 비율로 `rng.choice` → 유형별 파라미터(4절) 순서로 뽑는다.
- 투입 시점의 `fault_level`, `severity`, `p`를 `InFlight`에 저장한다(`DECISIONS.md` D-15).
- 제품 하나에 결함은 최대 하나다.

## 4. 칩 치수와 결함 좌표계

| 설정 키 | 기본값 | 의미 |
|---|---|---|
| `chip.size_m` | [0.11, 0.08, 0.012] | 길이(벨트 방향) × 폭 × 두께. web이 `hello`로 받는다 |

결함 좌표계: 칩 윗면 중심이 원점, `u`는 칩 길이 방향(벨트 진행 +X), `v`는 폭 방향으로 월드 −Z 쪽이 양수(위에서 본 이미지의 위쪽). 단위 m. 칩 윗면 범위는 `|u| ≤ L/2`, `|v| ≤ W/2`.

| 유형 | 필드 | 범위(균등 분포) |
|---|---|---|
| `scratch` | `center_m` [u, v], `length_m`, `angle_deg`, `width_m` | length 0.025~0.060, angle 0~180(u축에서 반시계), width 0.0006~0.0012 |
| `dent` | `center_m`, `radius_m`, `depth` | radius 0.004~0.009, depth 0.3~1.0(음영 세기, 무차원) |
| `contamination` | `center_m`, `radius_m`, `color`, `opacity`, `lobes` | radius 0.005~0.012, color는 [`#C8B89A`, `#9C8A6E`, `#D9D4C7`] 중 하나, opacity 0.55~0.90, lobes 정수 5~9 |

- 결함 전체가 윗면 안쪽 `margin_m` 안에 들어가게 중심을 뽑는다. 결함의 반폭 `(e_u, e_v)`를 먼저 구하고 `u ~ U(−L/2 + margin + e_u, L/2 − margin − e_u)`, `v`도 같게.
  - scratch: `e_u = (length/2)·|cos θ| + width`, `e_v = (length/2)·|sin θ| + width`(선 두께, 흔들림, 그림자 선 포함)
  - dent: `e = 1.2·radius`(음영 테두리 포함)
  - contamination: `e = 1.6·radius`(얼룩과 주변 점 포함. `07-web.md` 5절이 이 범위 안에 그린다)
- 뽑는 순서: 크기 관련 값 → 각도·색·opacity·lobes → `u` → `v`.
- 필드 이름과 값이 그대로 `product.spawn`의 `defect`와 Ground Truth `defect_params`가 된다. 예: `{"type":"dent","center_m":[-0.021,0.013],"radius_m":0.0062,"depth":0.71}`. 실수는 소수 5자리로 반올림한다(각도 2자리).

## 5. `in_flight`와 만료

- 만료 조건: `line_time − spawn_line_time > line.inflight_timeout_s`(기본 60.0초, `DECISIONS.md` D-13). 정상 이동은 약 13.3초다.
- 만료하면 항목을 지우고 `expired += 1`, WARNING 로그(`product_id`, 나이). Product Created·Ground Truth 없음. 재시도 없음(Shared 12절).
- 렌더러 교체·끊김으로 비울 때는 `expired`에 세지 않고 INFO 로그로 개수만 남긴다.
- `in_flight`에 없는 id의 업로드는 거부한다(409).

## 6. `product_id` 발급과 재기동

- 기동 시 `IMAGE_ROOT/products/`에서 `^P-(\d{8})\.jpg$`에 맞는 파일 이름의 최댓값을 `product_seq`로 둔다. 없으면 0. 다음 발급은 +1(`AGREEMENTS.md` A-09). 그래서 이전 실행에서 발급만 하고 저장하지 않은 번호는 재기동 뒤 다시 쓰인다. 발행된 적이 없는 번호라 외부와 충돌하지 않는다.
- 임시 파일(`.P-*.jpg.tmp`)은 탐색 전에 지운다(`02-server-core.md` 9절).
- 탐색은 `os.scandir` 한 번이다. 파일이 수만 개여도 기동 지연은 1초 미만이다.

## 7. 업로드 처리

`POST /api/products/{product_id}/image`(형식은 `06-internal-api.md` 3절). 처리 순서:

1. `now = wall_ns()`를 먼저 읽는다. 이것이 제품 `timestamp`다.
2. 검증: id 형식 → `in_flight`에 있는지 → Content-Type `image/jpeg` → 크기(1 byte ~ 2 MiB) → JPEG 시작(`FF D8 FF`)과 끝(`FF D9`) → bbox 규칙(불량이면 필수, 양품이면 없어야 함, 범위). 실패하면 해당 오류를 돌려주고 `in_flight`는 그대로 둔다. web은 재시도하지 않으므로(`DECISIONS.md` D-38) 그 제품은 결국 만료로 세어진다. 남겨 두는 이유는 테스트 도구나 수동 재전송이 같은 id로 다시 올릴 수 있게 하기 위해서다.
3. 최종 경로 `products/{id}.jpg`가 이미 있으면 409 `already_exists`, 덮어쓰지 않는다.
4. 임시 파일 `products/.{id}.jpg.tmp`에 쓰고 닫는다 → `os.rename(tmp, final)`. 실패하면 임시 파일을 지우고, `in_flight`에서 제거하고, ERROR 로그, 500 `storage_error`. 발행하지 않는다.
5. Ground Truth 한 줄 추가(8절). 실패하면 방금 rename한 최종 파일을 지우고(아직 발행 전이라 외부에 알려지지 않았다), `in_flight`에서 제거하고, ERROR 로그, 500 `storage_error`. 발행하지 않는다(`DECISIONS.md` D-37). Product Created는 Ground Truth가 있는 제품에만 나간다(`AGREEMENTS.md` A-06·A-08).
6. `Publisher.publish_product({schema_version, product_id, timestamp, image_path})`.
7. `in_flight`에서 제거, `created += 1`, `recent_products` 앞에 추가(최대 6개), 상태 변경 알림.
8. 201 응답.

- 1~8은 한 요청 처리기 안에서 순서대로 하고, 파일 쓰기는 이벤트 루프에서 동기로 한다(수십 KB, 2초에 한 번).
- fsync는 하지 않는다(`AGREEMENTS.md` A-07).

## 8. Ground Truth 기록

- 파일 `IMAGE_ROOT/ground_truth/products.jsonl`을 append 모드로 열어 한 줄(`json.dumps(…, separators=(",", ":"), ensure_ascii=False) + "\n"`)을 쓰고 flush한다. 프로세스 동안 파일을 열어 둔다.
- 기동 때 열기 전에 파일이 `\n`으로 끝나지 않으면(이전 실행이 줄을 쓰다 죽음) 마지막 `\n` 뒤를 잘라 내고 WARNING 로그를 남긴다. 그러지 않으면 새 줄이 깨진 줄에 붙어 새 기록까지 망가진다.
- 한 줄을 쓰기 전 파일 크기를 기억하고, 쓰기·flush가 실패하면 그 크기로 truncate한 뒤 7절 5번의 실패 처리로 간다.
- 필드는 `AGREEMENTS.md` A-08. 값의 출처: `timestamp`·`image_path`는 7절, `image_size`는 설정 `capture.width/height`, `spawned_at`·`fault_level`·`severity`·`defect_probability`·`render_seed`·`defect_params`는 `InFlight`, `bbox`는 업로드 query.
- Ground Truth 필드는 MQTT Payload, 파일 이름, 로그의 INFO 이하 메시지에 넣지 않는다.
