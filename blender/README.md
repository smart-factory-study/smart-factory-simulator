# Blender 모델링 작업 공간

생산라인 3D 씬에 쓸 모델을 Blender로 만드는 폴더다. 이 문서는 준비, 모델링 규칙, 모델 하나를 만드는 절차를 적는다.

> 아키텍처(`docs/ARCHITECTURE.md`) 2절의 3D 에셋 결정과 9절 디렉터리 구조를 따른다. `docs/COMPONENT.md` 구조 절에 반영되어 있다(BOOT-1). 미결이던 사항의 결정은 `docs/spec/01-assets.md` 3절이다.

## 1. 범위

| Blender로 만든다 | Blender로 만들지 않는다 |
|---|---|
| 형상이 고정된 물체: 컨베이어, 연마·세정 장비, 검사 카메라 하우징, 투입·배출부 | 결함(Scratch, Dent, Contamination). server가 보낸 파라미터와 seed로 매 제품 다르게 그려야 하므로 `web/src/defects/`에서 코드로 그린다 |
| | 칩 윗면 마킹. 크기·색·마킹이 설정 파라미터이므로 코드로 그린다(`CanvasTexture`) |
| | 애니메이션. 회전·이동·흔들림은 `LineState`와 진동 값에 따라 web 코드가 움직인다 |
| | 조명, 카메라, 바닥. web 코드에서 둔다 |

칩 몸체는 모서리를 깎은 상자라 코드로 만든다. Blender가 필요해지면 이 표를 고친다.

외부에서 받은 모델, 텍스처, HDRI는 쓰지 않는다(아키텍처 2절). MCP의 부가 연동(Poly Haven, Sketchfab, Hyper3D 등)은 켜지 않는다.

## 2. 폴더 구조

```text
blender/
├─ README.md          # 이 문서
├─ docs/
│  └─ ASSET_PLAN.md   # 모델 전체의 작업 계획과 공용 기준 (치수, 노드 이름, 검사)
├─ scripts/           # 모델 생성 스크립트 (bpy). 모델의 원본이다
│  ├─ <model>.py
│  ├─ line_preview.py # 전체 조립 미리보기 (모델을 만들지 않는다)
│  └─ check_glb.py    # GLB 검사 (Blender 없이 python3)
├─ exports/           # 스크립트가 만든 glTF 바이너리. web이 불러온다
│  └─ <model>.glb
├─ renders/           # 리뷰용 미리보기 이미지
│  ├─ <model>.png
│  └─ line.png        # 전체 조립 미리보기
└─ sources/           # GUI에서 손으로 편집한 .blend (예외일 때만)
```

- **원본은 `scripts/<model>.py`다.** 스크립트가 빈 씬에서 모델을 만들고 `.glb`로 내보낸다. 치수 변경이 diff로 보이고, 같은 스크립트로 언제든 다시 만들 수 있다.
- `exports/`와 `renders/`는 스크립트의 결과물이지만 commit한다. web 빌드와 PR 리뷰에 Blender가 필요 없게 하기 위해서다.
- 스크립트로 표현하기 어려워 GUI에서 직접 편집한 모델만 `sources/<model>.blend`를 commit하고, 4절 모델 목록에 그 이유를 적는다.

## 3. 준비 (한 번)

1. 맥북에 Blender를 설치한다(blender.org). 설치한 버전을 7절에 적는다. 스크립트와 exporter 동작이 버전에 따라 달라질 수 있기 때문이다.
2. Claude 데스크톱 앱에서 Customize > Connectors로 공식 Blender 커넥터를 추가하고, 안내에 따라 Blender에 add-on을 설치한다.
3. MCP로 작업하는 동안에는 Blender를 켜 둔다. 커넥터는 실행 중인 Blender와 로컬 소켓으로 통신한다.
4. 스크립트를 명령줄에서 실행할 수 있게 한다. macOS 기본 경로는 `/Applications/Blender.app/Contents/MacOS/Blender`다. Homebrew로 설치하면 `blender` 명령도 생긴다.

## 4. 모델 목록

| 모델 | 스크립트 | 상태 | 비고 |
|---|---|---|---|
| conveyor | `scripts/conveyor.py` | 완료(ASSET-2) | 벨트, 롤러 11개(끝면 표시 막대), 프레임, 다리. 라인 좌표의 기준점(`belt_*`, `inspect_point`, `mount_*`) |
| polisher | `scripts/polisher.py` | 완료(ASSET-3) | 연마·세정 장비. 바닥 고정부(받침, 다리, 방진 패드)는 `body` 밖, 흔드는 `body`(문형 프레임, 모터 하우징, 세정 노즐)와 그 자식인 회전 헤드 `rotor`(테두리 돌기·윗면 표시 막대), `sensor_motor01` |
| inspection_camera | `scripts/inspection_camera.py` | 완료(ASSET-4) | 외형만: 벨트 양옆 기둥 두 개와 가로 암, 암 가운데에 매단 하우징·링 조명·렌즈. `capture_origin` = 렌즈 앞면 중심(칩 윗면 위 0.30 m). 캡처 카메라는 web 코드가 같은 위치에 둔다. 배치 검사는 `check_glb.py --assembly` |
| feeder, outlet | `scripts/conveyor.py` | 완료(ASSET-2) | 투입·배출부. 컨베이어 스크립트 안의 `feeder`, `outlet` 메시다(ASSET_PLAN 4절 D2) |

- 전체 조립 미리보기 `scripts/line_preview.py`(ASSET-5, ASSET_PLAN 3.3절): 모델이 아니다. `exports/`의 세 GLB를 컨베이어의 `mount_*`에 배치하고 칩 자리 상자를 0.30 m 간격으로 놓아 `renders/line.png`를 렌더한다. GLB는 내보내지 않는다. 외형 판정은 사람 task HUM-1의 M-01이다.
- 검사: 세 모델의 `check_glb.py <model>`과 조립 검사 `check_glb.py --assembly`는 공통 verify `assets`(`agent/config.yaml`)로 모든 task 완료 전에 실행된다(`docs/spec/10-verification.md` 4절).

## 5. 모델링 규칙

web(Three.js)이 그대로 불러 쓸 수 있게 하는 규칙이다.

**단위와 좌표**
- 1 Blender unit = 1 m. 칩은 코드에서 시연용 배율로 키우므로, 장비 치수는 그 배율에 맞춘 값을 스크립트 상단 상수로 둔다.
- Blender는 Z-up, Three.js는 Y-up이다. glTF exporter의 `+Y Up` 옵션(기본값 켜짐)으로 변환하고, 스크립트 안에서는 Blender 좌표계로 작업한다.
- 원점: 모델의 바닥 중심을 원점(0, 0, 0)에 둔다. 컨베이어는 벨트 진행 방향을 +X로 한다.
- 내보내기 전에 모든 객체의 scale과 rotation을 적용(apply)한다.

**이름 (web 코드와의 약속)**
- web 코드가 찾는 노드 이름은 이 문서와 스크립트에 함께 적고 바꾸지 않는다. 이름을 바꾸면 web 코드도 같은 commit에서 고친다.
- 예: `polisher.py`의 회전 헤드는 `rotor` 노드로 두고, 회전축이 노드 원점을 지나게 한다. web은 이 노드의 rotation만 바꾼다.
- 컨베이어 위 칩이 지나가는 높이·구간은 빈 객체(Empty)로 표시한다. 예: `belt_start`, `belt_end`, `inspect_point`. web은 그 위치를 읽어 칩 경로와 카메라 위치를 정한다.

**재질**
- Principled BSDF의 Base Color, Metallic, Roughness만 쓴다. glTF가 그대로 옮기는 값이다.
- 노이즈 같은 절차적 셰이더 노드는 glTF로 내보내지지 않는다. 쓰지 않거나, 꼭 필요하면 텍스처로 bake한다.
- 이미지 텍스처는 두지 않는 것을 기본으로 한다. 필요하면 스크립트가 직접 만들고 `.glb` 안에 포함한다.

**크기**
- 모델 하나의 `.glb`는 1 MB 이하를 목표로 한다. 시연 화면에서 보이지 않는 디테일(나사, 뒷면)은 만들지 않는다.
- 곡면 분할 수(Cylinder vertices 등)는 화면에서 각이 보이지 않는 최솟값으로 둔다.

## 6. 모델 하나를 만드는 절차

1. **명세**: 4절 표에 모델을 추가하고, 스크립트 상단 docstring에 치수, 부품, web이 쓰는 노드 이름을 적는다.
2. **스크립트 작성**: `scripts/<model>.py`를 쓴다. 스크립트는 다음 순서로 동작한다.
   - 씬을 비운다.
   - 상단 상수로 부품을 만든다.
   - 재질을 붙인다.
   - scale·rotation을 적용한다.
   - `exports/<model>.glb`로 내보낸다.
   - `renders/<model>.png` 미리보기를 렌더한다.
3. **MCP로 반복 조정**: Claude가 Blender 커넥터로 스크립트를 실행하고 씬을 조회·캡처해 모양을 확인한다. 고친 내용은 반드시 스크립트에 반영한다. GUI에서만 고친 내용은 다음 실행 때 사라진다.
4. **명령줄로 다시 만들기**: MCP 없이 스크립트만으로 같은 결과가 나오는지 확인한다.

   ```bash
   /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python blender/scripts/conveyor.py
   ```

5. **확인**: 7절 체크리스트를 통과한다.
6. **commit**: 스크립트, `.glb`, 미리보기 이미지를 같은 commit에 넣는다. PR 본문에 미리보기 이미지와 바뀐 치수·노드 이름을 적는다.

## 7. 확인 체크리스트

- [ ] 4번의 명령줄 실행이 오류 없이 끝나고 `exports/`와 `renders/`가 갱신된다
- [ ] `.glb`가 1 MB 이하다
- [ ] web 코드가 쓰는 노드 이름이 모두 있고 5절 규칙과 맞다
- [ ] Three.js에서 불러왔을 때 크기·방향·원점이 맞다. web이 생긴 뒤 맥북 브라우저에서 확인한다
- [ ] 외부에서 받은 모델, 텍스처가 없다

리뷰 기준 정보:

| 항목 | 값 |
|---|---|
| Blender 버전 | 5.2.2 LTS (Homebrew cask `blender`, 2026-09-25 설치) |

## 8. 미결 사항

초안의 미결 사항은 `docs/spec/01-assets.md` 3절에서 정했다. 남은 미결은 없다.

| 질문 | 결정 | 근거 |
|---|---|---|
| web이 `.glb`를 불러오는 방식 | server가 `/models/<model>.glb`로 제공한다. 원본은 `blender/exports/` 하나이고 `web/public/models/`로 복사하지 않는다 | spec 01 3절, D-23 |
| `.blend`·`.glb`가 커질 때 Git LFS를 쓸지 | 쓰지 않는다. 5절 크기 목표 안에 있다 | spec 01 3절, D-31 |
| `docs/COMPONENT.md` 구조 절 반영 | 반영되었다(BOOT-1) | |
