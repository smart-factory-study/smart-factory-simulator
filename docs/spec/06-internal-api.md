# 06 내부 API (web ↔ server)

> 목적: web과 server 사이의 WebSocket 메시지와 HTTP endpoint 형식을 정한다. Shared 계약이 아니며 이 저장소 안에서만 쓴다. web과 server를 같은 PR에서 함께 바꾼다.
> 읽어야 할 때: `server/factory_simulator/api/`, `web/src/bridge/`, 업로드·이미지 표시.

## 1. 원칙

- 모든 메시지는 UTF-8 JSON 객체이고 `type` 필드를 가진다. 필드 이름은 snake_case.
- server가 상태의 원본이다. web은 요청만 하고 결과를 `state`로 받는다.
- 인증 없음(Shared 13절). 동시 접속은 고려하지 않는다(마지막 연결이 렌더러).
- 양쪽 타입 정의: server는 pydantic 모델(`api/ws.py`), web은 `web/src/bridge/protocol.ts`의 타입과 파서. 모르는 `type`은 `error`로 응답하거나(server) 무시한다(web).

## 2. WebSocket `/ws`

### 2.1 연결 수명

1. web이 `ws://<host>/ws`에 연결한다.
2. server가 세션 ID(UUID4 16진수 앞 12자리)를 만들고 `renderer_connect`(`02-server-core.md` 4절). 이전 렌더러에는 `superseded`를 보내고 코드 4001로 닫는다.
3. server → `hello`, 이어서 `state`.
4. web → 즉시 `visibility`(현재 `document.visibilityState`).
5. 이후 server는 상태가 바뀔 때와 1초마다 `state`, 투입 때 `product.spawn`을 보낸다. "상태가 바뀔 때"는 `conveyor`, `fault_level`, `production_active`, `renderer_visible`, `mqtt_connected`, `last_command`, `recent_products` 중 하나가 바뀔 때다. `line_time`·`counters`·`in_flight`만 바뀐 경우는 1초 `state`가 전한다. `visibility visible`로 생산이 활성이 되면 `state` 다음에 곧바로 첫 `product.spawn`이 온다.
6. 끊기면 `renderer_disconnect(sid)`.

닫힘 코드: 1000 정상, 1001 server 종료, 4001 다른 연결이 렌더러가 됨. web은 4001이면 재연결하지 않는다(8절 overlay).

### 2.2 server → web

**`hello`** (`chip`, `capture`, `render`는 해당 설정 절 전체, `line`은 두 키만 옮긴다. `07-web.md` 10절)

```json
{
  "type": "hello",
  "session_id": "3f9a1c0b7d2e",
  "mode": "interactive",
  "server_time": "2026-09-25T05:20:00.000Z",
  "line": {"belt_speed_mps": 0.15, "spawn_period_s": 2.0},
  "chip": {"size_m": [0.11, 0.08, 0.012]},
  "capture": {"width": 640, "height": 640, "jpeg_quality": 0.92, "field_m": 0.16},
  "render": {
    "chip_color": "#1E2124",
    "chip_marking": ["SF-D8G", "DDR4-3200"],
    "rotor_rps": 1.5,
    "shake_base_m": 0.0005,
    "shake_max_m": 0.006,
    "capture_light_intensity": 1.5,
    "randomization": {"enabled": false, "offset_along_m": 0.01, "offset_across_m": 0.02, "yaw_deg": 10, "light_jitter": 0.15}
  }
}
```

**`state`**

```json
{
  "type": "state",
  "line_time": 123.45,
  "conveyor": "RUNNING",
  "fault_level": 3,
  "severity": 0.2091,
  "defect_probability": 0.0453,
  "motor_rpm": 1800.0,
  "production_active": true,
  "renderer_visible": true,
  "mqtt_connected": true,
  "counters": {"spawned": 62, "created": 55, "expired": 0, "in_flight": 7},
  "recent_products": [
    {"product_id": "P-00000055", "timestamp": "2026-09-25T05:22:03.120Z", "image_url": "/api/products/P-00000055/image"}
  ]
}
```

- `line_time`은 server가 메시지를 만든 순간의 값이다(`07-web.md` 3절).
- `recent_products`는 최신이 앞, 최대 6개.
- `severity`와 `defect_probability`는 화면 표시용 내부 값이다(와이어프레임 2번). 제품별 불량 여부는 보내지 않는다.

**`product.spawn`**

```json
{
  "type": "product.spawn",
  "product_id": "P-00000063",
  "spawn_line_time": 124.0,
  "render_seed": 3735928559,
  "defect": {"type": "scratch", "center_m": [0.012, -0.008], "length_m": 0.04, "angle_deg": 35.0, "width_m": 0.0009}
}
```

- `defect`는 양품이면 null. 형식은 `04-products.md` 4절. 렌더링에만 쓰고 화면 문자로 표시하지 않는다.

**`superseded`** `{"type": "superseded"}` 직후 코드 4001로 닫는다.

**`error`** `{"type": "error", "code": "invalid_fault_level", "message": "0~10 정수여야 합니다"}`. 코드: `invalid_json`(JSON 텍스트가 아님, binary frame 포함), `unknown_type`(객체가 아니거나 `type`이 없거나 모르는 값), `invalid_fault_level`, `invalid_visibility`. 연결은 유지한다.

### 2.3 web → server

| 메시지 | 형식 | 처리 |
|---|---|---|
| `visibility` | `{"type": "visibility", "state": "visible" \| "hidden"}` | `set_visibility`. 연결 직후와 `visibilitychange` 때 보낸다 |
| `fault_level.set` | `{"type": "fault_level.set", "value": 5}` | `set_fault_level`. 정수 0~10이 아니면 `error`. 결과는 `state`로 |

## 3. HTTP

| 메서드와 경로 | 요청 | 응답 |
|---|---|---|
| `GET /healthz` | | 200 `{"status":"ok","mode":"interactive","mqtt_connected":true}`. 프로세스가 떠 있으면 항상 200 |
| `GET /api/state` | | 200 `state` 메시지에서 `type`을 뺀 객체 |
| `PUT /api/fault-level` | `{"value": 5}` | 200 상태 객체. 범위 밖 422 `invalid_fault_level` |
| `POST /api/conveyor` | `{"command": "STOP", "reason": "demo"}` (`reason` 선택) | 200 `{"last_command": {…}, "state": {…}}`. `command`가 틀리면 422 `invalid_command`, `reason`이 200자 이하 문자열이 아니면 422 `invalid_reason`(둘 다 `last_command`에 `REJECTED` 기록) |
| `POST /api/products/{product_id}/image` | 본문 JPEG, `Content-Type: image/jpeg`, 불량이면 query `bbox=x1,y1,x2,y2` | 아래 표 |
| `GET /api/products/{product_id}/image` | | 200 `image/jpeg`, `Cache-Control: public, max-age=31536000, immutable`. 형식이 틀리면 400, 파일이 없으면 404 |
| `GET /models/{name}.glb` | | `paths.models_dir`의 파일(`model/gltf-binary`). 없거나 `name`이 `^[A-Za-z0-9_-]+$`가 아니면 404 `not_found` |
| `GET /`와 그 밖의 경로 | | `paths.web_dist`의 정적 파일, 없는 경로는 `index.html`. `web_dist`(`index.html`)가 없으면 `/`와 그 밖의 경로는 503 `web_build_missing` `web build가 없습니다: make web-build`. `/api/`·`/models/` 아래의 없는 경로는 `index.html`로 보내지 않고 404 `not_found` |

업로드 응답(검사 순서는 `04-products.md` 7절):

| 상태 | `error.code` | 조건 |
|---|---|---|
| 201 | | `{"product_id":"P-00000063","timestamp":"…","image_path":"products/P-00000063.jpg"}` |
| 400 | `invalid_product_id` | `^P-[0-9]{8}$`가 아님 |
| 409 | `not_in_flight` | `in_flight`에 없음(만료, 렌더러 교체, 이미 저장, 발급 안 됨) |
| 415 | `unsupported_media_type` | Content-Type이 `image/jpeg`가 아님 |
| 413 | `too_large` | 2 MiB 초과 |
| 422 | `invalid_jpeg` | 비었거나 `FF D8 FF`로 시작·`FF D9`로 끝나지 않음 |
| 400 | `bbox_required` / `bbox_unexpected` / `invalid_bbox` | 불량인데 없음 / 양품인데 있음 / 정수 4개가 아니거나 `0 ≤ x1 < x2 ≤ width`, `0 ≤ y1 < y2 ≤ height`를 어김 |
| 409 | `already_exists` | 최종 파일이 이미 있음 |
| 500 | `storage_error` | 쓰기·rename 실패 |

## 4. 오류 형식

HTTP 오류 본문은 `{"error": {"code": "<코드>", "message": "<사람이 읽는 한국어 설명>"}}`이다. FastAPI 기본 검증 오류(422)도 이 형식으로 바꾼다(`code: "invalid_request"`).

- 요청 본문이 JSON이 아니거나 필요한 키가 없는 객체면(`PUT /api/fault-level`에 `value`가 없음 등) 422 `invalid_request`다. JSON이지만 객체가 아닌 `POST /api/conveyor` 본문은 제어 처리기가 `invalid_command`로 거부하고 기록한다.
- 없는 경로는 404 `not_found`, 허용되지 않는 메서드는 405 `method_not_allowed`도 같은 형식이다.
