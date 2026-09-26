# 07 web

> 목적: 브라우저 앱의 구조, 씬 구성, 칩·결함 렌더링, 애니메이션, 검사 카메라 캡처와 업로드, 화면(와이어프레임), WebSocket client를 정한다.
> 읽어야 할 때: `web/`의 모든 task. 메시지 형식은 `06-internal-api.md`, 에셋 노드는 `01-assets.md` 2절.

## 1. 스택과 구조

- Vite + TypeScript(strict) + three, 테스트 vitest(node 환경). UI는 DOM 직접 조작, CSS 한 파일(`DECISIONS.md` D-10, 버전 D-11).
- three 부가 모듈은 `three/examples/jsm/`에서 `GLTFLoader`, `OrbitControls`, `RoundedBoxGeometry`만 쓴다.
- 외부 폰트·CDN을 쓰지 않는다. 글꼴은 시스템 글꼴(`-apple-system, "Apple SD Gothic Neo", sans-serif`, 숫자는 `ui-monospace, "SF Mono", Menlo, monospace`).

```text
web/
├─ package.json            # scripts: dev, build, typecheck(tsc --noEmit), test(vitest run)
├─ package-lock.json
├─ tsconfig.json
├─ vite.config.ts          # dev 서버 5173, /api·/ws·/models·/healthz를 127.0.0.1:8000으로 프록시(ws: true)
├─ index.html
├─ src/
│  ├─ main.ts              # 조립: WS 연결 → hello → 에셋 로드 → 루프 시작
│  ├─ bridge/protocol.ts   # 06의 메시지 타입과 파서(검증 실패 시 null)
│  ├─ bridge/ws.ts         # 연결·재연결·송신
│  ├─ bridge/lineClock.ts  # line_time 추정 (3절)
│  ├─ scene/assets.ts      # .glb 로드, 노드 찾기, 배치, 기준값 계산 (2절)
│  ├─ scene/stage.ts       # renderer, 조명, 바닥, 시점 카메라, 컨트롤
│  ├─ scene/kinematics.ts  # 칩 위치·결함 표시·캡처·제거 판정 (순수)
│  ├─ scene/chip.ts        # 칩 메시와 윗면 텍스처 (4절)
│  ├─ scene/flow.ts        # 벨트 위 칩 목록: spawn → stepChip 판정 적용 → 제거 (3절)
│  ├─ scene/machines.ts    # 롤러·헤드 회전, body 흔들림 (6절)
│  ├─ scene/randomization.ts # 제품별 오프셋·yaw·조명 변화 (10절, 순수)
│  ├─ defects/shapes.ts    # 결함 파라미터 → 그릴 도형과 로컬 AABB (순수)
│  ├─ defects/paint.ts     # 도형을 canvas에 그림
│  ├─ capture/camera.ts    # 캡처 카메라 생성(화각·방향) (순수에 가깝다)
│  ├─ capture/bbox.ts      # 로컬 AABB → 이미지 bbox (순수)
│  ├─ capture/capture.ts   # 캡처 renderer, JPEG, 캡처 대기열
│  ├─ capture/upload.ts    # 업로드 요청과 실패 수 (fetch 주입, 7절 6번)
│  ├─ ui/                  # panel.ts, thumbs.ts, overlays.ts, debug.ts(8절 debug), styles.css
│  └─ util/prng.ts         # mulberry32
└─ tests/                  # *.test.ts
```

## 2. 씬 구성

- `WebGLRenderer({antialias: true})`, `outputColorSpace = SRGBColorSpace`, `toneMapping = ACESFilmicToneMapping`, `toneMappingExposure = 1.0`, `shadowMap.enabled = true`(`PCFShadowMap`. three 0.186에서 `PCFSoftShadowMap`이 없어져 경고 뒤 `PCFShadowMap`으로 바뀌므로 처음부터 이것을 쓴다, WEB-2), pixel ratio `min(devicePixelRatio, 2)`.
- 배경색 `#e9edee`. 바닥: 8 × 4 m 평면, `#d9dddf`, roughness 0.9, 그림자 받음.
- 조명: `HemisphereLight(#ffffff, #5a6064, 0.8)`, `DirectionalLight(#ffffff, 2.2)` 위치 (2.0, 4.0, 3.0), 그림자 2048², 그림자 카메라가 라인(−2~2 m × −1~1 m)을 덮음.
- 시점 카메라: `PerspectiveCamera(35°)`, 위치 (1.2, 2.3, 3.4), 목표 (0.2, 0.8, 0). `OrbitControls`(damping, 극각 20°~80°, 거리 1.5~6 m, 목표 높이 고정). 더블클릭하면 처음 시점으로.
- 에셋 로드 순서: `/models/conveyor.glb`, `/models/polisher.glb`, `/models/inspection_camera.glb`를 병렬 로드 → conveyor 루트를 월드 원점에 → `updateMatrixWorld(true)` → `mount_*` 월드 위치에 장비 루트 배치 → 다시 `updateMatrixWorld(true)` → 기준값 계산(`01-assets.md` 2절 표) → 모든 메시 `castShadow = receiveShadow = true`.
- 기준값은 `Layout` 객체 하나로 둔다: `beltStart: Vector3`, `beltTopY`, `inspectDist`, `defectDist`, `endDist`, `rollers: {node, radius}[]`, `body`, `bodyRest: Vector3`, `rotor`, `sensorPos`, `captureOrigin`.

## 3. 라인 시계와 칩 이동

- `LineClock`: `state`를 받을 때 `(L_srv, active, t_recv = performance.now())`를 저장한다. 현재 추정값은 `active ? L_srv + min((now − t_recv)/1000, 1.5) : L_srv`. 1.5초 상한은 `state`가 끊겼을 때 칩이 계속 달아나지 않게 한다. 새 `state`가 오면 그 값으로 바로 맞춘다(되돌아가는 폭은 수 ms라 보이지 않는다).
- 칩 하나: `product.spawn`을 받으면 생성. 이동 거리 `d = belt_speed × (L − spawn_line_time)`, 위치 = `beltStart + (d, 0, 0)` + Randomization 오프셋(10절), 칩 바닥이 `beltTopY`.
- 판정(`kinematics.ts`, 순수 함수 `stepChip(chip, L, layout, speed) -> {pos, showDefect, captureNow, remove}`):
  - `d ≥ defectDist`면 결함 텍스처로 바꾼다(한 번).
  - `d ≥ inspectDist`이고 아직 캡처하지 않았으면 캡처한다(한 번). 프레임이 늦어 지나쳤어도 캡처는 검사 지점 위치에서 한다(7절).
  - `d ≥ endDist`면 제거하고 텍스처·재질·geometry를 dispose한다.
- 새 `hello`를 받으면(재연결) 벨트 위 칩과 아직 보내지 않은 캡처·업로드 대기열을 모두 지운다. server가 `in_flight`를 비웠고, server가 재기동했다면 같은 `product_id`가 다른 제품에 다시 발급될 수 있기 때문이다(`04-products.md` 6절).

## 4. 칩 메시와 텍스처

- 몸체: `RoundedBoxGeometry(L, T, W, 2, 0.0015)`(three 좌표: x 길이, y 두께, z 폭), `MeshStandardMaterial(color render.chip_color, roughness 0.55, metalness 0.0)`.
- 윗면: `PlaneGeometry(L − 0.003, W − 0.003)`를 몸체 윗면 0.0002 m 위에 수평으로 둔다. 재질 `MeshStandardMaterial(map: CanvasTexture, roughness 0.5)`, 텍스처 `colorSpace = SRGBColorSpace`, anisotropy는 renderer 최댓값.
- canvas: 가로 1024 px, 세로 `round(1024 × W / L)` px(기본 745). 좌표 변환: canvas x = `(u / L + 0.5) × 1024`, canvas y = `(0.5 − v / W) × 높이`(`v`가 위쪽). 윗면 plane의 UV가 이 방향과 맞도록 plane을 회전한다(u → +X, v → −Z).
- 기본 그림(`render_seed`의 mulberry32 사용): 몰드 색으로 채움 → 명도 ±3% 미세 얼룩 200개(반지름 2~6 px, alpha 0.05) → 마킹 두 줄 `render.chip_marking`(글자색 `#8F979B`, 굵은 monospace, 높이 각각 윗면 폭의 14%, 11%, 왼쪽 정렬 u = −0.35L) → 1번 핀 점(지름 0.006 m, 왼쪽 위 모서리에서 0.008 m, `#3A4044`).
- 양품 텍스처와 결함 텍스처 두 장을 투입 때 만들고, 결함 표시 시점에 `map`을 바꾼다. 양품은 한 장만.

## 5. 결함 렌더링

`defects/shapes.ts`의 `buildShapes(defect, rng) -> {items: ShapeItem[], bounds: {uMin, uMax, vMin, vMax}}`가 칩 로컬 좌표(m)의 도형을 만든다. `bounds`는 `items`가 실제로 칠하는 영역 전체의 AABB다. `paint.ts`는 `items`만 그린다. 같은 입력이면 같은 결과다(난수는 `render_seed`에서 만든 mulberry32).

| 유형 | 도형 | 칠하기 |
|---|---|---|
| `scratch` | 중심·길이·각도의 선분을 12구간 폴리라인으로 나누고 각 꼭짓점을 수직 방향 ±`0.5 × width` 안에서 흔든다. 같은 경로를 `0.4 × width` 두께로 `(+0.3w, −0.3w)` 옮긴 그림자 선 | 본선 `#C9CFD2` alpha 0.9, 두께 `width`, 둥근 끝. 그림자 선 `#0E1012` alpha 0.6 |
| `dent` | 중심·반지름 원. 테두리 호: 안쪽 반지름 `1.05r`, 바깥 반지름 `1.2r`인 띠, 조명 반대편(u 증가·v 감소 방향, −45° 중심) 120° | 원: 방사형 그라디언트 중심 `rgba(0,0,0,0.55·depth)` → 가장자리 투명. 호: `rgba(255,255,255,0.35·depth)` |
| `contamination` | 64각형 얼룩: `ρ(φ) = r·(1 + Σ_{j=1..3} a_j·sin(m_j·φ + b_j))`, `m_1 = lobes`, `m_2 = lobes + 2`, `m_3 = 2·lobes + 1`, `a_j ∈ [0, 0.1]`, `b_j ∈ [0, 2π)`, 결과를 `[0.7r, 1.3r]`로 자름. 주변 점 3~6개: 중심 거리 `1.1r~1.45r`, 반지름 `0.05r~0.15r` | 얼룩 `color` alpha `opacity`, 가장자리 블러 0.1 mm(기본 canvas에서 약 1 px, `bounds`는 3배 여유). 점은 같은 색 alpha `0.8·opacity` |

- 모든 도형은 `04-products.md` 4절의 반폭(`e_u`, `e_v`) 안에 있다. 테스트가 `bounds`로 확인한다.
- 난수 순서: scratch는 꼭짓점 13개의 흔들림, dent는 난수를 쓰지 않음, contamination은 `a_1..a_3` → `b_1..b_3` → 점 개수 → 점마다 각도·거리·반지름.
- `render_seed`의 mulberry32는 용도마다 새로 만든다: 양품 그림(4절), 결함 도형(이 절), Randomization(10절). 각각 `mulberry32(render_seed)`의 첫 값부터 쓴다(WEB-3).

## 6. 애니메이션

프레임마다(rAF, `dt = min(실제 경과, 0.1초)`):

| 대상 | `conveyor == RUNNING`이고 `production_active` | 그 밖 |
|---|---|---|
| 칩 | 3절 위치 | 제자리 |
| 롤러 | 로컬 z 각도 `−= (belt_speed / r) × dt` | 정지 |
| `rotor` | 로컬 y 각도 `+= 2π × render.rotor_rps × dt` | `conveyor == RUNNING`이면 계속 회전, `STOPPED`면 정지 |
| `body` | `bodyRest + (A·w(t), 0, A·w(t + 0.37))`, `w(t) = 0.6·sin(2π·9.1t) + 0.4·sin(2π·13.7t + 1.0)`, `A = render.shake_base_m + render.shake_max_m × severity` | `conveyor == RUNNING`이면 계속 흔들림, `STOPPED`면 `bodyRest` |

- 모터는 렌더러 상태와 무관하게 `conveyor`를 따른다(진동 생성과 같다). 벨트와 칩만 `production_active`를 따른다.
- 센서 라벨: `sensorPos`를 시점 카메라로 투영해 DOM 라벨 "motor01 · 진동 센서"를 그 위치에 둔다.

## 7. 캡처와 업로드

**캡처 카메라**(`capture/camera.ts`):
- 위치 `captureOrigin`, 아래(−Y)를 본다. `up = (0, 0, −1)`이라 이미지 오른쪽이 +X(벨트 진행), 위쪽이 −Z다.
- 수직 화각 `fov = 2·atan((field_m / 2) / h)`, `h = captureOrigin.y − (beltTopY + chip 두께)`, aspect `width/height`(1). near 0.01, far 2.
- `h`가 0.20~0.45 m 밖이면 시작 오류로 표시한다(`01-assets.md` 3절). overlay "3D 에셋 오류: 캡처 높이 …"를 띄우고 씬을 시작하지 않는다. 재연결의 `hello`마다 다시 검사한다.

**캡처 renderer**: 두 번째 `WebGLRenderer({antialias: true, preserveDrawingBuffer: true})`, 크기 640 × 640(pixel ratio 1), 주 renderer와 같은 색 공간·톤 매핑·그림자 설정. canvas는 DOM에 붙이지 않는다(`DECISIONS.md` D-25).

**캡처 한 번**(한 프레임에 최대 한 개, 나머지는 대기열에서 다음 프레임. 주 화면 렌더 전에 한다):
1. 칩을 검사 지점 위치(`beltStart.x + inspectDist`, Randomization 오프셋 유지)로 옮기고 결함 텍스처를 보장한다.
2. 캡처 조명 `PointLight(#ffffff, render.capture_light_intensity × (1 + 조명 변화), 거리 1.0)`를 `captureOrigin`에 켠다. 조명은 scene에 늘 두고 평소 세기를 0으로 둔다(켜고 끌 때 광원 수가 바뀌어 셰이더를 다시 만들지 않게).
3. 캡처 renderer로 `render(scene, captureCamera)` → `canvas.toBlob(cb, "image/jpeg", capture.jpeg_quality)`.
4. 조명을 끄고 칩을 원래 위치로 되돌린다.
5. 불량이면 bbox를 계산한다(아래). 결과를 이 탭의 `bboxCache[product_id]`에 둔다(`?debug=bbox`용).
6. `fetch("/api/products/{id}/image" + (bbox ? "?bbox=" + bbox.join(",") : ""), {method: "POST", headers: {"Content-Type": "image/jpeg"}, body: blob})`. 201이면 끝. 409는 `console.warn`, 그 밖(네트워크 오류, `toBlob` 실패 포함)은 `console.error`와 화면의 업로드 실패 수 +1. 재시도하지 않는다(`DECISIONS.md` D-38). 요청은 `capture/upload.ts`의 `Uploader`(fetch 주입)가 한다. `toBlob` 결과가 나오기 전에 새 `hello`를 받았으면 올리지 않는다.

- 캡처 전에 벨트 끝(`endDist`)에 닿은 칩(큰 dt로 검사 지점과 끝을 한 번에 지난 경우)은 `flow`가 벨트 목록에서 빼고 숨긴다. 캡처 대기열이 그 칩을 찍은 뒤 dispose한다.

**bbox**(`capture/bbox.ts`, 순수 함수 `projectBounds(bounds, chipMatrixWorld, camera, width, height, topY) -> [x1, y1, x2, y2]`):
- `bounds`의 네 모서리 `(u, v)`를 윗면 높이(칩 로컬 y = `topY` = T/2 + 0.0002)의 로컬 점 `(u, topY, −v)`로 만들고 캡처 자세의 칩 `matrixWorld`(Randomization yaw 포함)로 월드로 옮긴다.
- `Vector3.project(camera)` → `x = (ndc.x + 1)/2 × width`, `y = (1 − ndc.y)/2 × height`.
- `x1 = floor(min x)`, `y1 = floor(min y)`, `x2 = ceil(max x)`, `y2 = ceil(max y)`, 각각 `[0, width]`·`[0, height]`로 자른다. `x1 == x2`나 `y1 == y2`면 1 px 넓힌다.

## 8. 화면

`docs/WIREFRAME.html`과 같은 배치·문구다. 와이어프레임의 "와이어프레임 조작" 막대와 아래 설명 영역은 넣지 않는다.

| 영역 | 내용 | 데이터 |
|---|---|---|
| 상단 | 제목 "DRAM 패키징 라인 · Factory Simulator", 표시 세 개: 컨베이어 `RUNNING`/`STOPPED`(색 run/stop), server 연결됨/끊김, MQTT 연결됨/끊김 | `state.conveyor`, WS 상태, `state.mqtt_connected` |
| 1. 3D 생산라인 | three canvas, 센서 라벨, 아래 문구 "칩 1개 / 2초", "결함은 장비 통과 뒤에 보임" | |
| 2. Fault Level | 0~10 정수 슬라이더와 값, "진동 심각도 s"(소수 2자리), "불량 확률 p"(%, 소수 1자리), 안내 "시뮬레이터 내부 값입니다. 개별 칩의 불량 여부는 화면에 표시하지 않습니다." | 슬라이더 `input`을 150 ms debounce해 `fault_level.set`. 끌고 있지 않을 때는 `state.fault_level`로 맞춘다 |
| 3. 라인 상태 | 모터 `1,800 RPM`, 투입, 이미지 저장·발행, 처리 중(in_flight), 만료, 업로드 실패(0이면 숨김) | `state.motor_rpm`, `counters`, 로컬 실패 수 |
| 4. 최근 제품 이미지 | 썸네일 6칸(최신이 왼쪽), 각 칸에 `<img src=image_url>`과 `product_id`, 빈 칸은 "—" | `state.recent_products` |

- 색·간격은 와이어프레임 CSS 변수(`--paper`, `--panel`, `--ink`, `--run`, `--stop` 등)를 그대로 옮긴다. 다크 모드는 넣지 않는다.
- 화면 폭 1280 px 이상을 기준으로 한다(맥북 시연). 3D 영역은 남는 폭을 모두 쓰고 오른쪽 패널은 300 px.
- overlay(3D 영역 위 반투명 판):

| 조건 | 문구 |
|---|---|
| WS 연결 전·재연결 중 | "server에 연결하는 중…" |
| 4001로 닫힘 | "다른 탭이 렌더러가 되었습니다. 이 탭은 멈췄습니다." + 버튼 "이 탭에서 다시 시작"(누르면 재연결) |
| 에셋 노드 누락, 캡처 높이 범위 밖 | "3D 에셋 오류: <내용>" |
| `conveyor == STOPPED` | 상단 띠 "정지됨 · Conveyor Control STOP" (칩은 보이게) |
| WebGL 초기화 실패 | "WebGL을 쓸 수 없습니다" |

- debug(`DECISIONS.md` D-30): `?debug=bbox`면 썸네일 위에 `bboxCache`의 사각형(빨강 1 px, 이미지 크기 비율로 축소)을 그린다. `?debug=stats`면 3D 영역 오른쪽 위에 FPS(1초 평균). 두 값은 `?debug=bbox,stats`나 `?debug=bbox&debug=stats`로 같이 켠다. `bboxCache`는 이 탭에서 찍은 최근 64개이고 새 `hello`에서 비운다(재기동 뒤 같은 `product_id`가 다시 쓰일 수 있다).

## 9. WebSocket client

- 주소: `(location.protocol === "https:" ? "wss" : "ws") + "://" + location.host + "/ws"`.
- 재연결: 끊기면 1초, 2초, 4초, 5초(상한) 간격으로 다시 연결한다. 4001이면 하지 않는다.
- `visibilitychange`마다 `visibility`를 보낸다. `blur`·`focus`는 쓰지 않는다.
- 받은 메시지는 `protocol.ts` 파서를 통과한 것만 처리한다. 파싱 실패는 `console.warn`.

## 10. 렌더링 설정 (`render.*`, `capture.*`)

server 설정에 두고 `hello`로 받는다. 벨트 속도·투입 주기는 `line.*`(`02-server-core.md` 5절)이다.

| 설정 키 | 기본값 | 의미 |
|---|---|---|
| `render.chip_color` | `#1E2124` | 몰드 색 |
| `render.chip_marking` | [`SF-D8G`, `DDR4-3200`] | 윗면 두 줄 |
| `render.rotor_rps` | 1.5 | 화면용 헤드 회전(실제 30 rev/s는 화면에서 끊겨 보인다) |
| `render.shake_base_m` | 0.0005 | 결함 없을 때 흔들림 |
| `render.shake_max_m` | 0.006 | s = 1일 때 추가 흔들림 |
| `render.capture_light_intensity` | 1.5 | 캡처 조명 |
| `render.randomization.enabled` | false | D-29 |
| `render.randomization.offset_along_m` | 0.01 | 벨트 방향 ± |
| `render.randomization.offset_across_m` | 0.02 | 폭 방향 ± |
| `render.randomization.yaw_deg` | 10 | ± |
| `render.randomization.light_jitter` | 0.15 | 캡처 조명 ±비율 |
| `capture.width`, `capture.height` | 640, 640 | px |
| `capture.jpeg_quality` | 0.92 | |
| `capture.field_m` | 0.16 | 칩 윗면 높이의 촬영 폭 |

- Randomization 값은 `render_seed`의 mulberry32에서 순서대로 뽑는다: 벨트 방향, 폭 방향, yaw, 조명 변화. 모두 `U(−a, a)`. 꺼져 있으면 0이다.
- 캡처 범위 여유: 칩 반길이 0.055 m를 yaw 10°로 돌리면 가로 반폭 0.0611 m, 여기에 벨트 방향 0.01 m를 더해 0.071 m < 0.08 m. 세로는 0.0490 + 0.02 = 0.069 m < 0.08 m. 범위를 넓히면 이 계산을 다시 한다.

## 11. 테스트 가능 범위

자동(vitest): `protocol.ts` 파서, `lineClock.ts`, `kinematics.ts`, `shapes.ts`(결정성, bounds가 반폭 안), `bbox.ts`, `camera.ts`(화각, +X가 이미지 오른쪽), `upload.ts`(요청 형식, 실패 수), `randomization.ts`, `prng.ts`. 세부는 `10-verification.md` 3.5절.
수동: 그리기 결과, 애니메이션, 캡처 이미지, 탭 숨김 동작, 성능(`10-verification.md` 5절).
