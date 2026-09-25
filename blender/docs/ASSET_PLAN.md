# 3D 에셋 작업 계획 (초안)

> 상태: **초안**. Codex 리뷰(2026-09-25)를 반영했고 사람 리뷰 전이다. 확정되면 5절의 task를 계획 작업에서 `agent/PLAN.yaml`에 `proposed: true`로 올린다.
> 기준 문서: `docs/ARCHITECTURE.md`(2절 3D 에셋, 4.1절 생산라인, 9절 디렉터리), `docs/WIREFRAME.html`, `blender/README.md`.

`blender/README.md`는 모델 **하나**를 만드는 규칙과 절차다. 이 문서는 생산라인 씬에 필요한 모델 **전체**를 어떤 순서로, 어떤 공용 기준으로 만들지 정한다. 두 문서가 충돌하면 README를 고치고 이 문서를 맞춘다.

## 1. 목표와 완료 기준

목표: web이 불러와 배치만 하면 와이어프레임의 3D 생산라인(투입 → 컨베이어 → 연마·세정 장비 → 검사 카메라 → 배출)이 되는 `.glb` 세트를 만든다.

완료 기준:

- 4절의 모델이 모두 `blender/exports/`에 있고, 각 스크립트를 명령줄로 다시 실행하면 오류 없이 같은 결과가 나온다(3.5절 판정 기준).
- 2.3절의 노드 이름과 기준점이 모두 있고, 검사 스크립트(3.4절)가 통과한다.
- 전체 라인을 조립한 미리보기(`renders/line.png`)를 사람이 리뷰했다.
- Three.js 안에서의 확인(README 7절 네 번째 항목)은 web이 생긴 뒤 web task에서 한다. 이 계획의 완료 조건이 아니다.

범위 밖: 칩 몸체, 결함, 칩 마킹, 애니메이션, 조명·카메라·바닥(README 1절). 이들은 web 코드가 만든다.

## 2. 공용 기준

모델마다 따로 정하면 조립할 때 어긋나는 값을 먼저 정한다. 값은 모두 `scripts/_lib/contract.py` 한 곳에 상수로 두고, 모델 스크립트와 검사 스크립트가 이 파일을 import한다. web은 나중에 이 파일의 값 중 필요한 것만 옮긴다(2.3절).

### 2.1 시연 배율과 라인 치수

실제 DRAM 패키지(FBGA, 약 8 × 11 mm)는 라인 전체를 보여 주는 화면에서 보이지 않는다. 칩은 web 코드가 시연 배율로 키워 그리므로, 장비 치수는 그 배율에 맞춘다. 아래는 초안 값이며 ASSET-2(컨베이어) 리뷰에서 확정한다.

| 항목 | 초안 값 | 근거 |
|---|---|---|
| 칩 시연 크기 | 0.11 × 0.08 × 0.012 m (약 10배) | 라인 전체 화면에서 칩 하나가 식별되는 크기. 실제 값은 web 설정이 소유하며, 여기서는 벨트 폭을 정하는 데만 쓴다 |
| 벨트 폭 | 0.30 m | 칩 긴 변의 약 2.7배. 약한 Randomization(위치·회전 변화)을 넣어도 벨트 밖으로 나가지 않는다 |
| 벨트 윗면 높이 | 0.80 m | 일반 작업대 높이 |
| 벨트 길이 | 3.0 m | 장비 두 대와 투입·배출 여유 |
| 벨트 속도 (참고) | 0.15 m/s | web 설정 값이다. 2초 간격 투입이면 칩 간격 0.30 m, 끝에서 끝까지 20초, 벨트 위 칩 약 10개 |
| 연마·세정 장비 위치 | 벨트 시작에서 1.0 m | 투입부터 장비까지 약 7초. Fault Level 변경이 칩에 보이기까지의 지연(ARCHITECTURE 4.1절)을 시연에서 기다릴 만한 길이로 둔다 |
| 검사 지점 | 벨트 시작에서 2.0 m | 장비를 지난 칩이 결함을 보인 채 카메라에 도착한다 |

벨트 속도는 모델에 들어가지 않는다. 다만 장비 위치를 정하는 근거이므로 web 설정의 기본값과 같이 적어 둔다.

이 값에서 칩은 투입 약 13.3초 뒤에 캡처된다. 그래서 시연 중에는 이미지 수가 투입 수보다 약 7개 적다. ARCHITECTURE 11절의 150건 확인은 투입을 멈춘 뒤 마지막 칩이 검사 지점을 지날 때까지 라인을 가동한 뒤에 한다. 검사 지점을 옮기면 이 지연도 함께 바뀐다.

### 2.2 좌표와 원점

README 5절을 따른다. 추가로 정하는 것:

- 모든 모델의 원점은 **바닥 중심**이다. 컨베이어는 벨트 진행 방향 +X, 벨트 폭 방향 Y, 위 +Z(Blender 기준).
- 장비는 컨베이어 좌표계 안의 위치에 놓인다. 그 위치는 컨베이어 모델의 Empty(2.3절 `mount_*`)가 원본이다. web은 컨베이어를 월드 원점에 두고, 다른 장비를 해당 Empty의 월드 위치에 둔다. 배치 좌표를 web 코드에 따로 적지 않기 위해서다.
- Empty는 **위치만** 의미를 가진다. 방향은 쓰지 않는다. Blender(Z-up)에서 glTF(Y-up)로 바꿀 때 Empty의 로컬 축이 어떻게 옮겨지는지에 의존하지 않기 위해서다. 검사 카메라의 촬영 방향은 web이 "월드 아래(−Y) 방향"으로 고정한다.
- Blender의 Empty는 glTF에서 **메시가 없는 이름 붙은 노드**가 된다. web과의 약속은 이 glTF 노드의 이름과 월드 위치이며, Blender 객체 종류가 아니다. web은 장면에 붙인 뒤 월드 변환을 갱신하고 나서 위치를 읽는다(부모 변환이 합성된 값이어야 하므로).

### 2.3 노드 이름 (web 코드와의 약속)

web이 이름으로 찾는 노드만 적는다. 그 밖의 노드 이름은 자유이며 바뀌어도 된다.

| 모델 | 노드 | 종류 | web이 하는 일 |
|---|---|---|---|
| conveyor | `conveyor` | 루트 | 월드 원점에 배치 |
| conveyor | `roller_00` … `roller_NN` | Mesh | 벨트 속도에 맞춰 자기 축(Blender Y)으로 회전. 원점이 회전축 위에 있다 |
| conveyor | `belt_start`, `belt_end` | Empty | 칩 경로의 시작·끝. 벨트 윗면 높이, 폭 중앙 |
| conveyor | `inspect_point` | Empty | 칩이 이 X를 지나면 캡처. 벨트 윗면 높이 |
| conveyor | `mount_polisher`, `mount_camera` | Empty | 장비 배치 위치(바닥 높이) |
| conveyor | `feeder`, `outlet` | Mesh | 투입·배출부. 움직이지 않는다 (4절 결정 D2) |
| polisher | `polisher` | 루트 | `mount_polisher`에 배치. 움직이지 않는다 |
| polisher | `body` | 노드 | 진동 크기만큼 흔든다. 바닥 고정부(다리, 받침)는 `body` 밖에 둔다 (4절 D3) |
| polisher | `rotor` | Mesh | `body`의 자식. 가동 중 회전. 회전축은 Blender Z(수직)이고 노드 원점을 지난다 |
| polisher | `sensor_motor01` | Empty | 화면의 "motor01 · 진동 센서" 표시 위치 |
| inspection_camera | `inspection_camera` | 루트 | `mount_camera`에 배치 |
| inspection_camera | `capture_origin` | Empty | web의 캡처 카메라 위치. 렌즈 앞면 중심 |

"종류"의 Mesh는 메시가 있는 노드, Empty는 메시가 없는 노드다. 에셋 task는 이 이름을 만들고 검사로 고정하는 데까지만 책임진다. web 코드가 이 이름을 쓰기 시작한 뒤에 이름을 바꾸는 일은 한 task 안에서 `blender/`와 `web/`을 함께 고쳐야 하므로, 그런 변경은 두 폴더를 scope에 넣은 별도 task로 계획한다. 그 전까지는 `contract.py`, README 5절, 이 표만 함께 고친다.

### 2.4 재질과 색

README 5절(Principled BSDF의 Base Color·Metallic·Roughness만)을 따른다. 색은 `contract.py`에 이름 붙인 팔레트로 두고 모델마다 재사용한다. 칩(web의 어두운 몰드 색)과 결함이 잘 보이도록 장비는 채도 낮은 밝은 회색 계열, 벨트는 칩과 대비되는 중간 회색으로 둔다.

| 재질 | 용도 | 초안 값 (Base Color, Metallic, Roughness) |
|---|---|---|
| `mat_frame` | 프레임, 다리, 하우징 | #B8BEC1, 0.6, 0.45 |
| `mat_belt` | 벨트 | #6E7477, 0.0, 0.8 |
| `mat_roller` | 롤러 | #9AA1A4, 0.8, 0.3 |
| `mat_accent` | 장비 식별색(연마 헤드, 카메라 링) | #2F7D8A, 0.2, 0.5 |
| `mat_dark` | 렌즈, 모터 | #2B3033, 0.1, 0.6 |

재질 이름이 glTF에 그대로 들어가므로 web은 필요하면 재질 이름으로 색을 바꿀 수 있다(예: 정지 상태 표시). 지금은 약속하지 않는다.

### 2.5 예산

| 항목 | 값 |
|---|---|
| `.glb` 하나 | 1 MB 이하 (README 5절) |
| 삼각형 수 | 모델 하나 20,000개 이하, 전체 50,000개 이하 |
| 곡면 분할 | 롤러·회전체 24 vertices부터 시작. 미리보기에서 각이 보이면 늘린다 |
| 미리보기 PNG | 1280 × 800, 500 KB 이하 |

삼각형 예산은 맥북 브라우저에서 시연 프레임이 떨어지지 않게 하려는 여유 값이다. Draco 압축은 web에 디코더가 필요하므로 쓰지 않는다.

## 3. 공용 도구

모델 스크립트보다 먼저 만든다(ASSET-1). 모델마다 같은 코드를 복사하지 않고, 검사를 사람의 눈이 아니라 명령으로 하기 위해서다.

```text
blender/scripts/
├─ _lib/
│  ├─ contract.py      # 2절 상수: 치수, 노드 이름, 재질 팔레트, 예산
│  ├─ build.py         # 씬 초기화, 재질 생성, transform 적용, glTF 내보내기, 미리보기 렌더
│  └─ selftest.py      # 도구 확인용 시험 모델. 결과는 임시 폴더에만 쓴다 (ASSET-1)
├─ conveyor.py         # 모델 스크립트 (4절)
├─ polisher.py
├─ inspection_camera.py
├─ line_preview.py     # 전체 조립 미리보기 (3.3절)
└─ check_glb.py        # 검사 (3.4절). Blender 없이 python3로 실행
```

### 3.1 스크립트 실행 방식

- 명령줄: `blender --background --factory-startup --python blender/scripts/<model>.py`. `--factory-startup`으로 사용자 설정과 add-on의 영향을 없앤다.
- `--python`으로 실행한 스크립트는 자기 폴더가 `sys.path`에 없다. 각 스크립트 첫머리에서 `Path(__file__).resolve().parent`를 `sys.path`에 넣은 뒤 `_lib`을 import한다.
- 출력 경로는 `__file__` 기준으로 계산한다(`scripts/../exports/`). 현재 작업 폴더에 의존하지 않는다. `--` 뒤의 `--out <폴더>` 인자를 주면 GLB와 PNG를 그 폴더에 쓴다. 재현성 확인(3.5절)과 시험 실행에 쓴다.
- MCP로 실행할 때는 `execute_blender_code`에서 `exec(compile(src, path, "exec"), {"__file__": path, "__name__": "__main__"})`처럼 `__file__`을 넘긴다. 코드를 붙여 넣어 실행하지 않고 항상 파일을 실행한다. 그래야 MCP 결과와 명령줄 결과가 같은 코드에서 나온다.

### 3.2 `build.py`의 공용 함수

| 함수 | 하는 일 |
|---|---|
| `reset_scene()` | 모든 객체·메시·재질·Empty를 지우고 단위를 미터로 둔다 |
| `material(name)` | `contract.py` 팔레트에서 Principled BSDF 재질을 만든다. Workbench 미리보기에 같은 색이 보이도록 Viewport Display 색·Metallic·Roughness도 같은 값으로 둔다. 이미 있으면 재사용한다 |
| `finalize(root)` | 모든 객체의 scale·rotation을 적용하고, 부모를 `root`로 묶는다. 회전 노드(`rotor`, `roller_*`)는 원점을 회전축에 둔 채 적용한다 |
| `export_glb(name)` | `exports/<name>.glb`로 내보낸다. 옵션: GLB, `+Y Up`, 선택 객체만이 아니라 씬 전체, 카메라·조명 제외, 애니메이션 제외, extras 제외, Draco 끔 |
| `render_preview(name)` | 고정된 3/4 시점 카메라와 조명을 **임시로** 추가해 `renders/<name>.png`를 렌더하고, 추가한 카메라·조명은 지운다. 내보내기 뒤에 호출하므로 `.glb`에 들어가지 않는다 |

렌더 엔진은 Workbench(색: Material)를 기본으로 한다. 결과가 안정적이고 가볍기 때문이다. Workbench는 Principled BSDF 노드를 읽지 않고 Viewport Display 값을 쓰므로, 미리보기의 색은 `material()`이 맞춰 둔 표시색이다. 즉 미리보기는 **형상과 대략의 색** 확인용이다. glTF 재질 값은 3.4절 검사가 GLB 안에서 직접 확인하고, 실제 조명 아래의 모습은 web에서 본다. `--background` 렌더가 맥북에서 실제로 되는지는 ASSET-1의 acceptance로 확인한다.

### 3.3 전체 조립 미리보기

`line_preview.py`는 모델을 새로 만들지 않고 `exports/*.glb`를 불러와 2.2절 규칙(컨베이어는 원점, 장비는 `mount_*` 위치)대로 배치한 뒤 `renders/line.png`를 렌더한다. web이 하게 될 배치를 Blender에서 먼저 흉내 내는 것이다. 칩 자리에는 2.1절 크기의 상자를 `belt_start`부터 0.30 m 간격으로 임시로 놓아 크기 비례를 본다. 이 상자는 내보내지 않는다.

와이어프레임의 3D 영역은 화면 전체보다 좁다. 1280 × 800 이미지로 보면 칩이 실제보다 잘 보일 수 있으므로, 사람 리뷰는 원본과 함께 와이어프레임 3D 영역 폭(약 750 px)으로 줄인 이미지로도 한다. 와이어프레임의 장비 위치(약 40%, 76%)는 도식이며 실측이 아니다. 비율은 이 미리보기로 정한다.

### 3.4 검사 스크립트

`check_glb.py`는 `python3 blender/scripts/check_glb.py <model> [--glb <경로>]`로 실행한다. **Blender를 쓰지 않고** GLB 파일을 직접 읽는다(표준 라이브러리만 사용). web이 받는 것은 Blender 씬이 아니라 GLB 안의 glTF 데이터이므로, 그 데이터를 그대로 검사한다. `contract.py`는 bpy를 import하지 않아 여기서도 쓸 수 있다. 하나라도 실패하면 0이 아닌 코드로 끝난다.

좌표는 glTF 기준(Y-up, Blender의 (x, y, z)가 (x, z, −y))으로 비교한다. 검사 항목:

1. **크기**: 파일 크기가 2.5절 예산 이하다.
2. **노드**: 2.3절에서 그 모델의 노드가 모두 있고, 메시 유무(Mesh/Empty)와 부모 관계(모두 루트 아래, `rotor`는 `body` 아래)가 맞다.
3. **transform 적용**: 모든 노드의 rotation이 단위 쿼터니언이고 scale이 1이다(README 5절 apply 규칙). 그래서 노드의 월드 위치는 조상 노드 translation의 합이다.
4. **기준점 위치**: `belt_start`·`belt_end`·`inspect_point`·`mount_*`·`capture_origin`의 월드 위치가 `contract.py` 값과 1 mm 안에서 같다.
5. **바닥과 원점**: 모든 메시의 월드 바운딩 박스(POSITION accessor의 min/max + 노드 위치) 합의 바닥이 0이고, 수평 중심이 원점에서 1 cm 안이다.
6. **회전축**: 회전 노드의 메시 로컬 바운딩 박스가 회전축 위에 중심을 둔다. `roller_*`는 축이 glTF 로컬 Z이므로 x·y 중심이, `rotor`는 축이 glTF 로컬 Y이므로 x·z 중심이 0에서 0.5 mm 안이다. 3번에서 회전이 없음을 확인했으므로 로컬 축이 곧 월드 축이다. `roller_*`의 월드 높이는 벨트 윗면에서 롤러 반지름을 뺀 값과 같다.
7. **삼각형**: 삼각형 수(primitive `mode` 4의 index 수 / 3)가 2.5절 예산 이하다.
8. **재질**: 재질 이름이 모두 2.4절 팔레트에 있고, `baseColorFactor`·`metallicFactor`·`roughnessFactor`가 팔레트 값과 같다(허용 오차 1e-3). `images`·`textures`가 없다.
9. **요약 출력**: 노드 계층, 노드별 위치, 삼각형 수, 바운딩 박스, 재질, 파일 크기, sha256을 JSON으로 출력한다. PR 본문과 3.5절 조사에 쓴다.

회전축 검사(6번)는 "축으로 돌렸을 때 흔들리지 않는다"를 데이터로 바꾼 것이다. 실제로 돌려 보는 확인은 web task에서 첫 로드 때 한다.

### 3.5 재현성 판정

README와 ARCHITECTURE 11절은 "같은 `.glb`가 나오는지" 확인하라고 한다. 판정 기준은 **sha256 바이트 동일**이다. 같은 Blender 버전에서 같은 스크립트를 두 번 실행해 결과 파일의 sha256이 다르면 실패로 보고한다.

ASSET-1에서 시험용 모델로 이것이 실제로 성립하는지 먼저 확인한다. 성립하지 않으면(exporter의 순서·부동소수 표현 차이 등) 원인을 조사해 보고하고 멈춘다. 대체 기준(예: glTF JSON을 정규화해 노드 계층·transform·재질을 비교하고, 메시 데이터를 accessor별 해시로 비교)은 사람이 승인하고 README 7절과 ARCHITECTURE 11절을 먼저 고친 뒤에만 쓴다. 노드 목록·삼각형 수·바운딩 박스만 비교하는 기준은 정점 위치나 재질이 달라도 통과하므로 쓰지 않는다.

## 4. 모델 목록과 결정

| 모델 | 부품 | 핵심 노드 | 비고 |
|---|---|---|---|
| conveyor | 프레임, 다리 4~6개, 벨트(윗면·아랫면), 롤러, 양 끝 드럼, 투입부, 배출부 | `roller_*`, `belt_*`, `inspect_point`, `mount_*`, `feeder`, `outlet` | 라인의 좌표 기준이므로 가장 먼저 만든다 |
| polisher | 고정부(다리, 받침), `body`(벨트를 가로지르는 문형 프레임, 모터 하우징, 세정 노즐), 회전 연마 헤드(`rotor`) | `body`, `rotor`, `sensor_motor01` | 진동은 `body`만 흔든다 (D3) |
| inspection_camera | 기둥, 암, 카메라 하우징, 렌즈, 링 조명 | `capture_origin` | 외형만. 촬영은 web 카메라가 한다 |

결정:

| ID | 질문 | 결정(초안) | 근거 |
|---|---|---|---|
| D1 | 모델을 장비별 파일로 나눌지, 라인 전체를 한 파일로 만들지 | 장비별 파일 | README 4절 구조와 같다. 장비 하나를 고쳐도 다른 파일의 diff가 생기지 않는다. 배치는 컨베이어의 `mount_*`가 원본이므로 어긋나지 않는다 |
| D2 | 투입·배출부를 어떻게 만들지 | 컨베이어 스크립트 안의 `feeder`, `outlet` 메시 | 벨트 양 끝에 고정된 단순 형상이다. 따로 파일을 두면 배치 기준만 늘어난다. README 4절 표의 "미정"을 이 결정으로 고친다 |
| D3 | 흔들림을 어느 노드에 줄지 | `body` 노드. 바닥 고정부는 움직이지 않는다 | 루트 전체를 흔들면 바닥에 고정된 다리까지 움직여 설치면에서 떨어지는 것처럼 보인다. 노드를 나누는 비용은 스크립트에서 부모를 하나 더 두는 정도라 처음부터 나눈다 |
| D4 | 벨트가 움직이는 것을 어떻게 보여 줄지 | 롤러 회전과 칩 이동으로만 보여 준다. 벨트 표면은 무늬 없이 둔다 | 벨트 텍스처 스크롤에는 이미지 텍스처와 UV 약속이 필요하다(README 5절 기본값 위반). 와이어프레임의 벨트 줄무늬는 이동을 나타내는 도식이다. 롤러와 칩만으로 가동·정지가 읽히는지는 ASSET-5 사람 리뷰 항목으로 확인하고, 읽히지 않으면 스크립트로 만든 줄무늬 텍스처를 검토한다 |

## 5. 작업 순서 (PLAN.yaml 후보)

`agent/PLAN.yaml`의 task로 올릴 후보다. **PLAN에 올리는 일은 ASSET task가 하지 않는다.** 이 문서가 확정된 뒤, `agent/PLAN.yaml`을 scope에 둔 계획 작업(BOOT-1의 A3에서 함께, 또는 BOOT-1 뒤의 별도 계획 변경 PR)에서 `20-plan.md` 절차에 따라 `proposed: true`로 추가한다.

공통 사항:

- 모든 ASSET task의 `scope`는 `blender/**`다. `agent/config.yaml`, `docs/`, `web/`은 고치지 않는다. `verify` 명령 추가나 ARCHITECTURE 반영이 필요하면 PR 본문에 제안으로만 적는다.
- 명령의 `blender`는 Homebrew가 설치한 `/opt/homebrew/bin/blender`(5.2.2 LTS)다.
- 재현성 확인은 `blender/scripts/`의 모델 스크립트가 `--out <폴더>` 인자를 받아 다른 폴더로도 내보낼 수 있게 하고, 임시 폴더에 한 번 더 만들어 `exports/`의 파일과 sha256을 비교하는 방식으로 한다.
- 사람 리뷰(manual)는 볼 파일과 판정 항목을 적는다.

| ID | 제목 | 선행 |
|---|---|---|
| ASSET-1 | 공용 도구와 기준 | BOOT-1 |
| ASSET-2 | 컨베이어 | ASSET-1 |
| ASSET-3 | 연마·세정 장비 | ASSET-2 |
| ASSET-4 | 검사 카메라 | ASSET-2 |
| ASSET-5 | 조립 미리보기와 문서 정리 | ASSET-3, ASSET-4 |

ASSET-3과 ASSET-4는 서로 의존하지 않지만, `00-session.md`에 따라 task 하나가 PR 하나이고 merge되지 않은 task에 의존할 수 없으므로 ASSET-2가 merge된 뒤에 시작한다.

acceptance 초안(`<m>`은 해당 모델 이름):

| task | ID | 결과 | check |
|---|---|---|---|
| ASSET-1 | A1 | 시험용 모델 스크립트가 명령줄에서 성공하고 GLB와 PNG를 만든다. 결과는 임시 폴더에만 쓴다 | command: `blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out "$TMPDIR/asset-selftest"` 종료 코드 0, 두 파일 존재 |
| | A2 | `check_glb.py`가 시험용 GLB를 통과시키고, 노드 이름을 하나 뺀 GLB는 실패시킨다 | command: 두 경우의 종료 코드 확인 |
| | A3 | 같은 스크립트를 두 번 실행한 GLB의 sha256이 같다(3.5절). 다르면 이 task를 멈추고 보고한다 | command |
| | A4 | `exports/`와 `renders/`에 시험용 파일이 없다 | command: `git status --porcelain blender/exports blender/renders`가 비어 있다 |
| ASSET-2~4 | A1 | 모델 스크립트가 명령줄에서 성공하고 `exports/<m>.glb`, `renders/<m>.png`를 만든다 | command: `blender --background --factory-startup --python blender/scripts/<m>.py` 종료 코드 0 |
| | A2 | 3.4절 검사를 통과한다 | command: `python3 blender/scripts/check_glb.py <m>` 종료 코드 0 |
| | A3 | 임시 폴더에 다시 만든 GLB와 commit한 GLB의 sha256이 같다 | command |
| | A4 | 미리보기에서 형상이 명세와 맞다 | manual: `renders/<m>.png`를 보고 docstring의 부품이 모두 보이는지, 비례가 어색하지 않은지 판정 |
| ASSET-2 | A5 | 2.1절 치수를 확정해 `contract.py`와 이 문서에 같은 값으로 적었다 | manual: 사람이 값과 미리보기를 승인 |
| ASSET-3 | A5 | `body`와 `rotor`가 분리되어 있고 고정부는 `body` 밖에 있다 | command: `check_glb.py polisher`의 부모 관계 검사 |
| ASSET-4 | A5 | `mount_camera`에 배치했을 때 `capture_origin`의 수평 위치가 `inspect_point`와 1 mm 안에서 같고 벨트 윗면보다 위에 있다 | command: `python3 blender/scripts/check_glb.py --assembly` (conveyor와 inspection_camera를 함께 읽는다) |
| ASSET-5 | A1 | `line_preview.py`가 `renders/line.png`를 만든다 | command: 종료 코드 0, 파일 존재 |
| | A2 | 조립한 라인의 비례와 가독성이 시연에 맞다 | manual: `renders/line.png` 원본과 약 750 px 축소본에서 칩이 식별되는지, 장비가 칩 경로를 가리지 않는지, 롤러·칩 이동만으로 가동이 읽힐 것 같은지(D4) 판정 |
| | A3 | README 4절 모델 목록의 상태와 D2가 반영되었다 | command: `! grep -q '미착수' blender/README.md` |

`check_glb.py --assembly`는 ASSET-4에서 추가한다. `agent/config.yaml`의 `verify`에는 ASSET-2가 끝난 뒤 만들어진 모델 전체에 `check_glb.py`를 돌리는 명령을 PR 본문에서 제안한다. `config.yaml`은 사람이 관리한다.

## 6. MCP 작업 규칙

- Blender 커넥터는 사용자가 띄워 둔 Blender 인스턴스를 조작한다. 스크립트는 `reset_scene()`으로 씬을 지우므로, 저장하지 않은 작업이 있는 파일에서 처음 실행하기 전에는 사용자에게 확인한다. 기본은 File > New(General)로 빈 씬에서 실행한다.
- MCP에서 확인하고 고친 값은 반드시 스크립트와 `contract.py`에 옮긴 뒤 명령줄로 다시 만든다(README 6절 3~4번). MCP 세션에서 만든 `.glb`는 commit하지 않는다. commit하는 결과물은 항상 명령줄 실행의 결과다.
- 모양 확인은 `get_objects_summary`, `get_object_detail_summary`, 뷰포트 캡처로 한다. `execute_blender_code`는 스크립트 파일 실행과 조회 도구로 알 수 없는 값의 조회에만 쓴다.
- MCP의 외부 에셋 연동(Poly Haven, Sketchfab, Hyper3D 등)은 쓰지 않는다(README 1절).

## 7. 위험과 대응

| 위험 | 대응 |
|---|---|
| 2.1절 치수가 web에서 보면 어색하다(칩이 너무 작거나 장비가 화면을 가림) | 치수는 `contract.py` 상수라 다시 만들기만 하면 된다. ASSET-5 조립 미리보기로 web 전에 한 번 거른다 |
| exporter 결과가 바이트 단위로 재현되지 않는다 | ASSET-1 A3에서 먼저 확인하고, 실패하면 멈춘다(3.5절). 대체 기준은 사람이 승인한다 |
| Blender 버전이 바뀌어 exporter 결과가 달라진다 | README 7절에 버전을 적어 두었다. 버전을 올리면 모든 모델을 다시 만들고, 3.4절 요약 JSON을 이전 값과 비교해 차이를 PR에 적는다 |
| Z-up → Y-up 변환 뒤 회전축이 web의 기대와 다르다 | 회전축을 Blender 축과 glTF 축으로 2.3절·3.4절에 적었다(`rotor`는 Blender Z → glTF Y, `roller_*`는 Blender Y → glTF −Z). 검사가 GLB 안의 축으로 확인하고, web task에서 첫 로드 때 실제로 돌려 본다 |
| `apply` 뒤 회전 노드의 원점이 옮겨진다 | `finalize()`가 회전 노드의 원점을 유지한다. 검사 6번이 회전축과 메시 중심을 확인한다 |
| Workbench 미리보기의 색이 GLB 재질과 다르다 | `material()`이 표시색을 같은 값으로 맞추고, 재질 값은 검사 8번이 GLB에서 확인한다. 미리보기는 형상 확인용이다 |

## 8. 미결 사항

| 질문 | 초안의 가정 | 정하는 곳 |
|---|---|---|
| 칩의 실제 시연 크기(web 설정) | 2.1절 값 | web 칩 task. 크게 다르면 벨트 폭을 다시 정한다 |
| web이 `.glb`를 불러오는 경로 | README 8절과 같다 | web 구조 task |
| 컨베이어 정지 상태를 재질 색으로도 표시할지 | 하지 않는다. 회전·이동이 멈추는 것으로 충분하다 | 필요해지면 web task |
