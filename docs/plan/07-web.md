# 07 web 계획 (M4)

> 목적: WEB-1~3의 PLAN 정의와 단계 개요.
> 읽어야 할 때: web task를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/07-web.md`, `docs/spec/06-internal-api.md`.

## 1. 요약

| task | 선행 | size | 내용 |
|---|---|---|---|
| WEB-1 | SRV-1 | M | Vite 프로젝트, `protocol.ts`·`ws.ts`·`lineClock.ts`·`prng.ts`, 화면 틀(패널·썸네일·overlay·CSS), Makefile web 대상, verify `web` |
| WEB-2 | WEB-1, ASSET-5 | M | `assets.ts`(노드 찾기, `Layout`), `stage.ts`, `kinematics.ts`, `chip.ts`(양품 텍스처), `machines.ts`, 칩 흐름 연결 |
| WEB-3 | WEB-2 | M | `shapes.ts`·`paint.ts`(결함), `camera.ts`·`bbox.ts`·`capture.ts`·`upload.ts`(캡처·업로드), debug 표시 |

- WEB-1은 `Makefile`이 있어야 하므로 SRV-1 뒤다. server 코드에는 의존하지 않는다(테스트는 node 환경 vitest).
- WEB-2는 실제 `.glb`의 노드 이름을 테스트로 확인한다(`tests/assets.test.ts`, D-42). 그래서 M1 뒤다.
- web 테스트 명령 형식: `make web-install >/dev/null && cd web && npx vitest run tests/<파일>.test.ts`. 파일이 없으면 vitest가 실패한다.
- 렌더링·애니메이션·캡처 이미지·성능은 자동 검사가 없다. HUM-1(M-02~M-14)에서 본다. 그래서 web task의 PR 본문에는 "사람 확인: HUM-1 M-xx"로 관련 항목만 적는다.
- verify 비용: `web` 약 30초(첫 `npm ci`는 약 1분 추가, 추정). 이 영역이 생긴 뒤 모든 task가 낸다.
- 06을 바꿔야 하면 멈춘다(`06-internal-api.md` 1절).

## 2. task

### WEB-1 web 골격과 연결

```yaml
  - id: WEB-1
    milestone: M4
    type: feature
    title: web 골격, WebSocket client, 라인 시계, 화면 틀
    why: 씬·결함·캡처를 얹기 전에 server와의 메시지 파싱·재연결·라인 시계 추정과 와이어프레임 화면 틀, web 검증 진입점이 있어야 한다 (spec 07 1·3·8·9절, D-10, D-11, D-12)
    depends_on: [SRV-1]
    scope: [web/**, Makefile, agent/config.yaml, docs/spec/07-web.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: web 타입 검사·단위 테스트·빌드가 통과한다 (C-10)
        check: {type: command, run: "make web-check"}
      - id: A2
        text: protocol.ts가 06의 예시 메시지를 파싱하고 필드 누락·타입 오류면 null, lineClock이 활성 중 경과만큼 증가·1.5초 상한·비활성 고정·새 state로 맞춤, mulberry32가 알려진 값을 낸다 (10 3.5절)
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/protocol.test.ts tests/lineClock.test.ts tests/prng.test.ts"}
      - id: A3
        text: package.json 의존이 모두 정확한 버전(^·~ 없음)이고 package-lock.json이 있으며, scripts가 dev·build·typecheck(tsc --noEmit)·test(vitest run)이고 tsconfig가 strict다 (D-10, D-11)
        check: {type: command, run: "test -f web/package-lock.json && python3 -c \"import json, sys; p = json.load(open('web/package.json')); d = {**p.get('dependencies', {}), **p.get('devDependencies', {})}; bad = [k for k, v in d.items() if not v[:1].isdigit()]; s = p.get('scripts', {}); ok = not bad and 'dev' in s and 'build' in s and s.get('typecheck', '').startswith('tsc --noEmit') and s.get('test', '').startswith('vitest run'); print(bad, s); sys.exit(0 if ok else 1)\" && grep -Eq '\"strict\" *: *true' web/tsconfig.json"}
      - id: A4
        text: 외부 폰트·CDN 주소를 쓰지 않는다 (07 1절. XML 네임스페이스 http://www.w3.org/는 주소가 아니므로 제외)
        check: {type: command, run: "! grep -rEn 'https?://' web/index.html web/src | grep -v 'http://www.w3.org/'"}
      - id: A5
        text: agent/config.yaml verify에 spec 10 4절의 web 명령이 그대로 있다
        check: {type: command, run: "python3 -c \"import sys, yaml; v = yaml.safe_load(open('agent/config.yaml'))['verify']; sys.exit(0 if {'name': 'web', 'run': 'make web-check'} in v else 1)\" && make -n web-build >/dev/null"}
    size: M
```

단계 개요:
1. `web/` Vite 프로젝트: `package.json`(D-11 버전 고정), `tsconfig.json`(strict), `vite.config.ts`(5173, `/api`·`/ws`·`/models`·`/healthz` 프록시, vitest node 환경), `index.html`. → A3, A4
2. `Makefile`: `web-install`, `web-check`, `web-build`(10 2절).
3. `bridge/protocol.ts`(06의 모든 메시지 타입과 파서), `util/prng.ts`. → A2
4. `bridge/ws.ts`(주소, 재연결 1·2·4·5초, 4001이면 멈춤, `visibilitychange`), `bridge/lineClock.ts`(3절). → A2
5. `ui/`: 상단 표시, Fault Level 슬라이더(150 ms debounce), 라인 상태, 썸네일 6칸, overlay 문구(8절), CSS(와이어프레임 변수). `main.ts`는 WS 연결과 화면 갱신까지. 3D 영역은 WEB-2.
6. 테스트. → A1, A2
7. `agent/config.yaml`에 `web` 추가 → `validate.py --remote`. → A5

읽을 spec: 07 1·3·8·9절, 06 전체, `docs/WIREFRAME.html`, 10 2·3.5절, D-10·D-11·D-30.

### WEB-2 3D 씬과 칩 이동

```yaml
  - id: WEB-2
    milestone: M4
    type: feature
    title: 3D 씬, 에셋 배치, 칩 이동, 장비 동작
    why: 에셋의 기준점으로 라인을 배치하고 line_time으로 칩을 움직여야 탭 숨김·STOP 뒤에도 칩 간격과 캡처 위치가 맞는다 (spec 01 2절, 07 2·3·4·6절, D-12)
    depends_on: [WEB-1, ASSET-5]
    scope: [web/**, docs/spec/07-web.md, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: stepChip이 d가 defectDist, inspectDist, endDist를 지날 때 각 판정을 한 번만 참으로 내고, 큰 dt로 여러 지점을 한 번에 지나도 결함 표시와 캡처가 모두 일어난다 (10 3.5절)
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/kinematics.test.ts"}
      - id: A2
        text: assets.ts가 찾는 노드 목록(REQUIRED_NODES, ASSET_PLAN 2.3절)이 blender/exports의 세 GLB에 모두 있고 roller_NN이 하나 이상이며, 합성 노드 트리에서 Layout의 inspectDist·defectDist·endDist·롤러 반지름이 기대값이다 (D-42)
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/assets.test.ts"}
      - id: A3
        text: web 타입 검사·단위 테스트·빌드가 통과한다 (C-10)
        check: {type: command, run: "make web-check"}
    size: M
```

단계 개요:
1. `scene/stage.ts`: renderer·조명·바닥·시점 카메라·OrbitControls(2절).
2. `scene/assets.ts`: 병렬 로드, 배치, `updateMatrixWorld(true)`, `Layout`, 누락 노드 overlay(01 2절). → A2
3. `scene/kinematics.ts`(순수 `stepChip`). → A1
4. `scene/chip.ts`: `RoundedBoxGeometry` 몸체, 윗면 canvas 텍스처(4절 기본 그림). 결함 텍스처 자리만 둔다(WEB-3).
5. `scene/machines.ts`: 롤러·rotor·body(6절), 센서 라벨.
6. `main.ts`: `product.spawn` → 칩 생성, rAF 루프, 새 `hello`에서 칩 비움(3절).
7. 테스트, `make web-check`. → A1~A3

읽을 spec: 07 2·3·4·6절, 01 2절, ASSET_PLAN 2.2·2.3절, 10 3.5절.

### WEB-3 결함, 캡처, 업로드

```yaml
  - id: WEB-3
    milestone: M4
    type: feature
    title: 결함 그리기, 검사 카메라 캡처, bbox, 업로드
    why: 결함이 장비 통과 뒤 보이고 검사 지점에서 위에서 찍은 640 × 640 JPEG와 정확한 bbox가 server로 가야 제품 이미지와 Ground Truth가 생긴다 (spec 07 5·7절, D-24, D-25, D-26, D-38)
    depends_on: [WEB-2]
    scope: [web/**, docs/spec/07-web.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: buildShapes가 같은 입력에 같은 출력을 내고, 세 유형 × 파라미터 범위 양 끝에서 bounds가 04 4절 반폭 안이다
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/shapes.test.ts"}
      - id: A2
        text: h = 0.3, field 0.16에서 fov가 29.86° ± 0.05°이고 칩 윗면의 +X 점이 이미지 중앙 오른쪽, −Z 점이 위쪽이다. h가 0.20~0.45 밖이면 오류다
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/camera.test.ts"}
      - id: A3
        text: 알려진 카메라에서 칩 윗면 전체 AABB의 투영이 이미지 중앙에 대칭이고 폭이 640 × 0.11 / 0.16 ± 2 px, 범위 밖 점은 잘리고, 결과가 정수이며 x1 < x2, y1 < y2다
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/bbox.test.ts"}
      - id: A4
        text: web 타입 검사·단위 테스트·빌드가 통과한다 (C-10)
        check: {type: command, run: "make web-check"}
      - id: A5
        text: 업로드 함수(fetch 주입)가 불량이면 POST /api/products/{id}/image?bbox=x1,y1,x2,y2, 양품이면 query 없이 Content-Type image/jpeg로 한 번만 요청하고, 201은 성공, 409는 실패 수를 늘리지 않으며, 500과 네트워크 오류는 재시도 없이 실패 수를 1 늘린다 (07 7절 6번, D-38, D-48)
        check: {type: command, run: "make web-install >/dev/null && cd web && npx vitest run tests/upload.test.ts"}
    size: M
```

단계 개요:
1. `defects/shapes.ts`(5절 표, mulberry32), `defects/paint.ts`. → A1
2. `chip.ts`에 결함 텍스처와 표시 시점 교체.
3. `capture/camera.ts`(화각·방향·높이 검사, 높이 오류 overlay). → A2
4. `capture/bbox.ts`(`projectBounds`). → A3
5. `capture/capture.ts`: 두 번째 renderer, 한 프레임 하나, 조명, `toBlob`, `bboxCache`, 재연결 시 대기열 비움. 업로드 요청은 fetch를 주입받는 순수 함수(`capture/upload.ts`)로 분리해 node 환경에서 테스트한다(재시도 없음, 실패 수). JPEG 내용은 HUM-1 M-07. → A5
6. Randomization(10절), `?debug=bbox`·`?debug=stats`(8절).
7. 테스트, `make web-check`. → A1~A5

읽을 spec: 07 4·5·7·8·10절, 04 4절(결함 좌표계·반폭), 06 3절(업로드), 10 3.5절, D-24~D-30·D-38.
