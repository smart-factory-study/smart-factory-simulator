# 01 3D 에셋

> 목적: web이 에셋에서 무엇을 쓰는지와, `blender/docs/ASSET_PLAN.md`가 남긴 미결 사항의 결정을 적는다. 모델링 규칙·치수·노드 이름·검사의 원본은 `blender/README.md`와 `blender/docs/ASSET_PLAN.md`다. 여기서 반복하지 않는다.
> 읽어야 할 때: ASSET task, `.glb`를 불러오는 web task(WEB-2), 에셋 task의 acceptance를 정할 때.

## 1. 요약

| 모델 | 파일 | 원본 절 |
|---|---|---|
| conveyor(프레임, 벨트, 롤러, feeder, outlet, 기준점) | `blender/exports/conveyor.glb` | ASSET_PLAN 4절, D2 |
| polisher(고정부, 흔들리는 `body`, 회전 `rotor`) | `blender/exports/polisher.glb` | ASSET_PLAN 4절, D3 |
| inspection_camera(외형, `capture_origin`) | `blender/exports/inspection_camera.glb` | ASSET_PLAN 4절 |

칩, 결함, 마킹, 애니메이션, 조명, 카메라, 바닥은 web 코드가 만든다(`07-web.md`).

## 2. web이 쓰는 것

노드 이름과 기준점의 약속은 `ASSET_PLAN.md` 2.3절이다. web은 그 표의 노드만 이름으로 찾는다. 찾는 방법과 파생 값:

| 쓰는 값 | 얻는 방법 | 용도 |
|---|---|---|
| 벨트 경로 | `belt_start`, `belt_end`의 월드 위치 | 칩 이동 직선. 진행 방향은 +X(glTF) |
| 벨트 윗면 높이 | `belt_start`의 월드 y | 칩 바닥 높이 |
| 검사 거리 | `inspect_point.x − belt_start.x` | 캡처 시점 |
| 결함 표시 거리 | `mount_polisher.x − belt_start.x` | 칩 중심이 장비 아래를 지나면 결함을 보인다 |
| 배출 거리 | `belt_end.x − belt_start.x` | 칩 제거 시점 |
| 장비 배치 | `mount_polisher`, `mount_camera`의 월드 위치 | `polisher`, `inspection_camera` 루트를 그 위치에 둔다 |
| 롤러 | 이름이 `^roller_\d{2}$`인 노드. 반지름 = `belt_start.y − roller.y`(ASSET_PLAN 3.4절 6번) | 각속도 `v / r`로 glTF 로컬 −Z 축 회전(ASSET_PLAN 7절 표: Blender Y → glTF −Z) |
| 장비 흔들림 | `body` 노드의 position에 오프셋을 더함 | `07-web.md` 6절 |
| 헤드 회전 | `rotor` 노드의 glTF 로컬 Y 축 회전 | `07-web.md` 6절 |
| 센서 표시 | `sensor_motor01`의 월드 위치 | 화면 라벨 "motor01 · 진동 센서" |
| 캡처 카메라 | `capture_origin`의 월드 위치 | `07-web.md` 7절 |

- 장면에 붙인 뒤 `updateMatrixWorld(true)`를 호출하고 나서 월드 위치를 읽는다(ASSET_PLAN 2.2절).
- 위 노드가 하나라도 없으면 web은 없는 이름을 화면에 표시하고 시작하지 않는다. 대체 위치를 추측하지 않는다.
- 파일은 server가 `/models/<model>.glb`로 제공한다(`DECISIONS.md` D-23).

## 3. ASSET_PLAN 미결 사항의 결정

| 항목 | 결정 | 근거 |
|---|---|---|
| 2.1절 라인 치수 | 표의 초안 값을 그대로 확정한다. 값은 여기 옮기지 않는다. 원본: 라인 치수는 ASSET_PLAN 2.1절(= `contract.py`), 칩 크기는 server 설정 `chip.size_m`(`04-products.md` 4절), 벨트 속도는 `line.belt_speed_mps`(`02-server-core.md` 5절) | D-31 |
| 8절 칩 시연 크기 | ASSET_PLAN 2.1절 값. 원본은 server 설정 `chip.size_m`이다("web 설정"이 아니다) | D-28 |
| 8절·README 8절 `.glb` 경로 | server `/models/` 제공, 원본은 `blender/exports/` 하나 | D-23 |
| 8절 정지 상태 색 표시 | 하지 않는다 | D-31 |
| README 8절 Git LFS | 쓰지 않는다 | D-31 |
| 3.5절 재현성 대체 기준 | sha256 동일이 안 되면 정규화 비교를 승인 없이 쓴다 | D-32 |
| `capture_origin` 높이 | 칩 윗면(벨트 윗면 + `CHIP_SIZE` 두께)보다 0.20~0.45 m 위. web의 `h`(`07-web.md` 7절)와 같은 식이다. web은 실제 높이로 화각을 계산하므로 이 범위 안이면 어느 값이든 된다. ASSET-4가 칩 윗면 위 0.30 m(`CAPTURE_ORIGIN_Z` = 1.112 m)로 두고, `check_glb.py --assembly`가 이 범위와 수평 위치(`inspect_point`와 1 mm 안)를 검사한다 | `07-web.md` 7절, D-44 |
| 기존 manual acceptance | ASSET-2~4 A4(미리보기 판정)와 ASSET-5 A2(조립 리뷰)는 사람 task HUM-1의 M-01로 옮긴다. ASSET-2 A5(치수 승인)는 "`contract.py`의 치수가 ASSET_PLAN 2.1절 표의 값과 같다"는 command 검사로 바꾼다 | D-03 |

## 4. 변경 규칙

- WEB-2가 merge된 뒤에는 `ASSET_PLAN.md` 2.3절의 노드 이름과 기준점 의미를 `blender/`만 고치는 task에서 바꾸지 않는다(`AGENTS.md`). 바꿔야 하면 `blender/**`와 `web/**`를 함께 scope에 넣은 task로 한다.
- 치수를 바꾸면 벨트 속도·검사 거리에서 나오는 시간 관계(`AGREEMENTS.md` A-06의 6.7초·13.3초)가 바뀐다. 그 문장도 같은 PR에서 고친다.
