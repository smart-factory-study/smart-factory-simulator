# 01 에셋 계획 (M1)

> 목적: ASSET-1~5의 PLAN 정의(기존 ID 유지, acceptance를 spec `01-assets.md` 3절대로 고침)와 단계 개요.
> 읽어야 할 때: ASSET task를 실행하거나 등록할 때. 같이 읽을 spec: `docs/spec/01-assets.md`, `blender/README.md`, `blender/docs/ASSET_PLAN.md`.

## 1. 요약

| task | 선행 | size | 내용 |
|---|---|---|---|
| ASSET-1 | BOOT-1 | M | `_lib/contract.py`·`build.py`·`selftest.py`, `check_glb.py`(3.4절 검사 + `--same`), ASSET_PLAN 문구를 D-05·D-31·D-32에 맞춤 |
| ASSET-2 | ASSET-1 | M | `conveyor.py`, 치수 확정 검사 |
| ASSET-3 | ASSET-2 | M | `polisher.py` |
| ASSET-4 | ASSET-2 | S | `inspection_camera.py`, `check_glb.py --assembly`(캡처 높이 범위 포함, D-44) |
| ASSET-5 | ASSET-3, ASSET-4 | S | `line_preview.py`, README 4절 정리, verify `assets` 추가 |

기존 PLAN과 달라진 점:

| 기존 | 바뀐 것 | 근거 |
|---|---|---|
| 모든 ASSET task `proposed: true` | 지운다 | D-02 |
| A3 재현성 `cmp` | `check_glb.py --same`(sha256 동일을 먼저, 아니면 D-32 정규화 비교). ASSET-1에 음성 검사(A4) 추가 | D-32, D-43 |
| ASSET-2~4 A4(미리보기 판정, manual) | 삭제. HUM-1 M-01로 옮김 | spec 01 3절, D-03 |
| ASSET-2 A5(치수 승인, manual) | A4: `contract.py` 상수가 ASSET_PLAN 2.1절 표와 같다(command) | spec 01 3절 |
| ASSET-3 A5(부모 관계) | A2와 같은 명령이라 A2에 합침 | |
| ASSET-4 A5(`--assembly`) | A4. 캡처 높이 범위(칩 윗면 위 0.20~0.45 m)를 JSON 출력으로 확인 | spec 01 3절, D-44 |
| ASSET-5 A2(조립 리뷰, manual) | 삭제. HUM-1 M-01로 옮김 | spec 01 3절 |
| ASSET-5 scope `blender/**` | `agent/config.yaml` 추가, A3·A4로 verify `assets` 확인 | D-05, spec 10 4절 |
| scope `blender/**` | `docs/spec/01-assets.md`, `docs/spec/DECISIONS.md` 추가 | D-41 |
| ASSET-1 A2·A4 음성 검사 | 변형 GLB가 있는지 먼저 `test -f` (파일이 없어서 실패해도 통과하던 구멍) | Codex 리뷰 1 |
| ASSET-1 A5 | commit된 시험용 파일, `blender/` 전체 untracked, `__pycache__` 무시까지 확인 | Codex 리뷰 1, D-48 |

M1 milestone의 `proposed`와 "사람이 리뷰했다" exit criteria는 `00-overview.md` 1절 블록으로 바꾼다.

## 2. 공통

- 명령의 `blender`는 `/opt/homebrew/bin/blender`(5.2.2). 한 번 실행에 수 초~수십 초.
- 결과물(`exports/`, `renders/`)은 명령줄 실행 결과만 commit한다(AGENTS.md Blender 절).
- `check_glb.py`의 stdout은 JSON 하나다(ASSET_PLAN 3.4절 9번). 로그는 stderr.
- `contract.py` 상수 이름(D-43): `BELT_WIDTH`, `BELT_TOP_HEIGHT`, `BELT_LENGTH`, `POLISHER_OFFSET`, `INSPECT_OFFSET`(벨트 시작 기준 거리), `CHIP_SIZE`(길이, 폭, 두께). 단위 m.
- `check_glb.py --same A B`: 두 GLB의 sha256이 같으면 통과. 다르면 D-32 정규화 비교(glTF JSON을 키 정렬해 노드 계층·transform·재질 비교, 메시 데이터는 accessor별 sha256)로 판정한다. 어느 기준으로 통과했는지 JSON에 `rule: "sha256" | "normalized"`로 적는다. 노드 목록·삼각형 수·바운딩 박스만 비교하지 않는다.
- verify 공통 명령: ASSET-1~4는 `agent-files`만(수 초). ASSET-5부터 `assets`(수 초). 병렬 실행은 `README.md` 4절.

## 3. task

### ASSET-1 에셋 공용 도구와 기준

```yaml
  - id: ASSET-1
    milestone: M1
    type: feature
    title: 에셋 공용 도구와 기준
    why: 모델마다 같은 코드를 복사하지 않고, 노드 이름·기준점·재현성 검사를 사람의 눈이 아니라 명령으로 하기 위해 (ASSET_PLAN 3절, spec 01-assets 3절)
    depends_on: [BOOT-1]
    scope: [blender/**, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 시험용 모델 스크립트가 명령줄에서 성공하고 GLB와 PNG를 임시 폴더에만 만든다
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-selftest\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out \"$out\" && test -f \"$out/selftest.glb\" && test -f \"$out/selftest.png\""}
      - id: A2
        text: check_glb.py가 시험용 GLB를 통과시키고, 노드 이름을 하나 뺀 시험용 GLB는 실패시킨다
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-check\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out \"$out\" && test -f \"$out/selftest_missing_node.glb\" && python3 blender/scripts/check_glb.py selftest --glb \"$out/selftest.glb\" && ! python3 blender/scripts/check_glb.py selftest --glb \"$out/selftest_missing_node.glb\""}
      - id: A3
        text: 같은 스크립트를 두 번 실행한 GLB가 check_glb.py --same으로 같다 (sha256 동일을 먼저 보고, 다르면 D-32 정규화 비교. 통과 기준을 출력한다)
        check: {type: command, run: "a=\"${TMPDIR:-/tmp}/asset-repro-a\"; b=\"${TMPDIR:-/tmp}/asset-repro-b\"; rm -rf \"$a\" \"$b\"; blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out \"$a\" && blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out \"$b\" && python3 blender/scripts/check_glb.py --same \"$a/selftest.glb\" \"$b/selftest.glb\""}
      - id: A4
        text: check_glb.py --same가 정점 하나를 1 mm 옮긴 GLB와 재질 값 하나를 바꾼 GLB를 다르다고 판정한다 (selftest.py가 두 변형을 만든다)
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-same\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/_lib/selftest.py -- --out \"$out\" && test -f \"$out/selftest_moved_vertex.glb\" && test -f \"$out/selftest_changed_material.glb\" && ! python3 blender/scripts/check_glb.py --same \"$out/selftest.glb\" \"$out/selftest_moved_vertex.glb\" && ! python3 blender/scripts/check_glb.py --same \"$out/selftest.glb\" \"$out/selftest_changed_material.glb\""}
      - id: A5
        text: blender/exports와 blender/renders에 시험용 파일이 없고(작업 트리와 commit 모두), Python 캐시가 git에 잡히지 않는다
        check: {type: command, run: "test -z \"$(git status --porcelain --untracked-files=all blender)\" && ! git ls-files blender/exports blender/renders | grep -q selftest && git check-ignore -q blender/scripts/_lib/__pycache__/contract.cpython-312.pyc"}
      - id: A6
        text: contract.py의 라인 치수 상수가 ASSET_PLAN 2.1절 값이다 (D-31, 상수 이름은 D-43)
        check: {type: command, run: "python3 -c \"import sys; sys.path.insert(0, 'blender/scripts/_lib'); import contract as c; want = {'BELT_WIDTH': 0.30, 'BELT_TOP_HEIGHT': 0.80, 'BELT_LENGTH': 3.0, 'POLISHER_OFFSET': 1.0, 'INSPECT_OFFSET': 2.0, 'CHIP_SIZE': (0.11, 0.08, 0.012)}; got = {k: getattr(c, k, None) for k in want}; got = {k: tuple(v) if isinstance(v, (list, tuple)) else v for k, v in got.items()}; bad = {k: got[k] for k in want if got[k] != want[k]}; print(bad or 'ok'); sys.exit(1 if bad else 0)\""}
      - id: A7
        text: ASSET_PLAN이 치수 확정(D-31)과 재현성 대체 기준(D-32)을 가리키고, 대체 기준에 사람 승인을 요구하는 문장이 없다
        check: {type: command, run: "grep -q 'D-31' blender/docs/ASSET_PLAN.md && grep -q 'D-32' blender/docs/ASSET_PLAN.md && ! grep -qF '사람이 승인하고 README 7절과 ARCHITECTURE 11절을 먼저 고친 뒤에만 쓴다' blender/docs/ASSET_PLAN.md"}
    size: M
```

단계 개요:
1. `_lib/contract.py`: ASSET_PLAN 2절 상수(치수는 D-43 이름, 노드 이름 표, 재질 팔레트, 예산), `selftest` 모델의 노드 정의. bpy를 import하지 않는다.
2. `_lib/build.py`: 3.2절 함수 다섯 개, `--out` 인자 처리(3.1절).
3. `_lib/selftest.py`: 시험 모델과 변형 세 개(`_missing_node`, `_moved_vertex`, `_changed_material`)를 `--out`에만 쓴다. → A1
4. `check_glb.py`: 3.4절 1~9번, `--glb`, `--same`(2절). `--assembly`는 ASSET-4. → A2, A4
5. 재현성 확인. sha256이 다르면 원인을 PR에 적고 D-32 정규화 비교로 통과시킨다. → A3
6. ASSET_PLAN 고치기: 머리말 상태(spec 01이 미결 사항을 정함), 2.1절 "초안 값/ASSET-2 리뷰에서 확정" → D-31, 3.5절 사람 승인 → D-32, 5절 공통 사항의 scope·verify 문장 → spec 10 4절(D-05), 8절 미결 → spec 01 3절. → A6, A7
7. `blender/.gitignore`에 `__pycache__/`를 넣고(`python3`·Blender가 `_lib`를 import하면 생긴다. 무시하지 않으면 `agent.py verify`·`finish`가 untracked 파일로 거부한다. 루트 `.gitignore`는 SRV-1이 만든다), `git status`로 `blender/`가 깨끗한지 확인. → A5

읽을 spec: 01 3절, ASSET_PLAN 2·3·5절, README 5·6절, DECISIONS D-31·D-32·D-43.

### ASSET-2 컨베이어 모델

```yaml
  - id: ASSET-2
    milestone: M1
    type: feature
    title: 컨베이어 모델
    why: 컨베이어의 기준점(belt_*, inspect_point, mount_*)이 라인 전체 배치의 원본이므로 가장 먼저 만든다 (ASSET_PLAN 2.2절, 4절)
    depends_on: [ASSET-1]
    scope: [blender/**, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 모델 스크립트가 명령줄에서 성공하고 exports/conveyor.glb와 renders/conveyor.png를 만든다
        check: {type: command, run: "blender --background --factory-startup --python blender/scripts/conveyor.py && test -f blender/exports/conveyor.glb && test -f blender/renders/conveyor.png"}
      - id: A2
        text: ASSET_PLAN 3.4절 검사를 통과한다
        check: {type: command, run: "python3 blender/scripts/check_glb.py conveyor"}
      - id: A3
        text: 임시 폴더에 다시 만든 GLB가 commit한 GLB와 check_glb.py --same으로 같다
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-conveyor\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/conveyor.py -- --out \"$out\" && python3 blender/scripts/check_glb.py --same \"$out/conveyor.glb\" blender/exports/conveyor.glb"}
      - id: A4
        text: contract.py의 라인 치수가 ASSET_PLAN 2.1절 표의 값과 같고, 2.1절이 확정값으로 적혀 있다 (spec 01 3절, 기존 A5 대체)
        check:
          type: command
          run: |
            python3 -c "import sys; sys.path.insert(0, 'blender/scripts/_lib'); import contract as c; want = {'BELT_WIDTH': 0.30, 'BELT_TOP_HEIGHT': 0.80, 'BELT_LENGTH': 3.0, 'POLISHER_OFFSET': 1.0, 'INSPECT_OFFSET': 2.0, 'CHIP_SIZE': (0.11, 0.08, 0.012)}; got = {k: getattr(c, k, None) for k in want}; got = {k: tuple(v) if isinstance(v, (list, tuple)) else v for k, v in got.items()}; bad = {k: got[k] for k in want if got[k] != want[k]}; print(bad or 'ok'); sys.exit(1 if bad else 0)" \
            && grep -qF '| 벨트 폭 | 0.30 m |' blender/docs/ASSET_PLAN.md \
            && grep -qF '| 벨트 윗면 높이 | 0.80 m |' blender/docs/ASSET_PLAN.md \
            && grep -qF '| 벨트 길이 | 3.0 m |' blender/docs/ASSET_PLAN.md \
            && grep -qF '| 연마·세정 장비 위치 | 벨트 시작에서 1.0 m |' blender/docs/ASSET_PLAN.md \
            && grep -qF '| 검사 지점 | 벨트 시작에서 2.0 m |' blender/docs/ASSET_PLAN.md \
            && grep -qF '| 칩 시연 크기 | 0.11 × 0.08 × 0.012 m' blender/docs/ASSET_PLAN.md \
            && ! grep -qF 'ASSET-2(컨베이어) 리뷰에서 확정' blender/docs/ASSET_PLAN.md
    size: M
```

단계 개요:
1. docstring에 부품·치수·노드 이름(ASSET_PLAN 4절, 2.3절).
2. 프레임·다리·벨트·롤러·드럼·`feeder`·`outlet`, Empty(`belt_*`, `inspect_point`, `mount_*`). → A1
3. `check_glb.py conveyor` 통과(롤러 축·높이 포함). → A2
4. `--out` 재생성 비교. → A3
5. ASSET_PLAN 2.1절 표를 확정값 표로 정리(값은 그대로). → A4
6. README 4절 conveyor, feeder·outlet 행 상태 갱신.

읽을 spec: 01 2·3절, ASSET_PLAN 2·4절.

### ASSET-3 연마·세정 장비 모델

```yaml
  - id: ASSET-3
    milestone: M1
    type: feature
    title: 연마·세정 장비 모델
    why: 진동(body 흔들림)과 회전(rotor)을 보여 줄 장비이며, 불량 원인 가정의 중심이다 (ARCHITECTURE 2절, ASSET_PLAN D3)
    depends_on: [ASSET-2]
    scope: [blender/**, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 모델 스크립트가 명령줄에서 성공하고 exports/polisher.glb와 renders/polisher.png를 만든다
        check: {type: command, run: "blender --background --factory-startup --python blender/scripts/polisher.py && test -f blender/exports/polisher.glb && test -f blender/renders/polisher.png"}
      - id: A2
        text: ASSET_PLAN 3.4절 검사를 통과한다. body와 rotor가 분리되어 있고 rotor는 body의 자식, 고정부는 body 밖에 있다 (기존 A5 포함)
        check: {type: command, run: "python3 blender/scripts/check_glb.py polisher"}
      - id: A3
        text: 임시 폴더에 다시 만든 GLB가 commit한 GLB와 check_glb.py --same으로 같다
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-polisher\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/polisher.py -- --out \"$out\" && python3 blender/scripts/check_glb.py --same \"$out/polisher.glb\" blender/exports/polisher.glb"}
    size: M
```

단계 개요:
1. docstring(부품, `body`/`rotor`/`sensor_motor01`, D3).
2. 고정부(다리, 받침)와 `body`(문형 프레임, 모터 하우징, 세정 노즐), `rotor`(Blender Z축 회전, 원점이 축 위), `sensor_motor01`. → A1
3. `check_glb.py polisher`(부모 관계, rotor 축 중심). → A2
4. 재생성 비교. → A3
5. README 4절 polisher 행 갱신.

읽을 spec: 01 2절, ASSET_PLAN 2.3·4절.

### ASSET-4 검사 카메라 모델

```yaml
  - id: ASSET-4
    milestone: M1
    type: feature
    title: 검사 카메라 모델
    why: web의 캡처 카메라가 capture_origin 위치에 놓이므로, 카메라가 검사 지점 바로 위, 캡처 화각을 계산할 수 있는 높이에 있어야 한다 (ASSET_PLAN 2.3절, spec 01 3절, 07 7절)
    depends_on: [ASSET-2]
    scope: [blender/**, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: 모델 스크립트가 명령줄에서 성공하고 exports/inspection_camera.glb와 renders/inspection_camera.png를 만든다
        check: {type: command, run: "blender --background --factory-startup --python blender/scripts/inspection_camera.py && test -f blender/exports/inspection_camera.glb && test -f blender/renders/inspection_camera.png"}
      - id: A2
        text: ASSET_PLAN 3.4절 검사를 통과한다
        check: {type: command, run: "python3 blender/scripts/check_glb.py inspection_camera"}
      - id: A3
        text: 임시 폴더에 다시 만든 GLB가 commit한 GLB와 check_glb.py --same으로 같다
        check: {type: command, run: "out=\"${TMPDIR:-/tmp}/asset-inspection-camera\"; rm -rf \"$out\"; blender --background --factory-startup --python blender/scripts/inspection_camera.py -- --out \"$out\" && python3 blender/scripts/check_glb.py --same \"$out/inspection_camera.glb\" blender/exports/inspection_camera.glb"}
      - id: A4
        text: mount_camera에 배치했을 때 capture_origin의 수평 위치가 inspect_point와 1 mm 안에서 같고, 칩 윗면(벨트 윗면 + CHIP_SIZE 두께)보다 0.20~0.45 m 위다. --assembly가 통과하고 JSON에 capture_offset_xz_m, capture_height_above_chip_m을 낸다 (D-44)
        check:
          type: command
          run: |
            f="${TMPDIR:-/tmp}/asset-assembly.json"
            python3 blender/scripts/check_glb.py --assembly > "$f" && python3 -c "import json, sys; d = json.load(open(sys.argv[1])); h = d['capture_height_above_chip_m']; e = d['capture_offset_xz_m']; print('height', h, 'offset', e); sys.exit(0 if 0.20 <= h <= 0.45 and e <= 0.001 else 1)" "$f"
    size: S
```

단계 개요:
1. docstring(기둥, 암, 하우징, 렌즈, 링 조명, `capture_origin` = 렌즈 앞면 중심).
2. 모델과 `capture_origin` 높이(목표: 칩 윗면 위 약 0.30 m, 07 3.5절 fov 기준값). → A1
3. `check_glb.py inspection_camera`. → A2
4. 재생성 비교. → A3
5. `check_glb.py --assembly`: conveyor와 inspection_camera를 읽어 A4의 두 값 계산·검사. → A4
6. spec 01 3절 `capture_origin` 높이 행을 D-44 기준(칩 윗면)으로 고친다. README 4절 행 갱신.

읽을 spec: 01 2·3절, 07 7절(캡처 카메라), ASSET_PLAN 2.3·3.4절, D-44.

### ASSET-5 라인 조립 미리보기와 에셋 문서 정리

```yaml
  - id: ASSET-5
    milestone: M1
    type: feature
    title: 라인 조립 미리보기와 에셋 문서 정리
    why: web 전에 전체 라인 배치를 한 장으로 남기고(외형 판정은 HUM-1 M-01), 모델 목록을 실제와 맞추고, 에셋 검사를 공통 verify에 넣는다 (ASSET_PLAN 3.3절, spec 10 4절, D-05)
    depends_on: [ASSET-3, ASSET-4]
    scope: [blender/**, agent/config.yaml, docs/spec/01-assets.md, docs/spec/DECISIONS.md]
    acceptance:
      - id: A1
        text: line_preview.py가 exports의 GLB를 배치해 renders/line.png를 만든다
        check: {type: command, run: "blender --background --factory-startup --python blender/scripts/line_preview.py && test -f blender/renders/line.png"}
      - id: A2
        text: README 4절 모델 목록의 상태와 D2(feeder·outlet은 컨베이어 스크립트 안)가 반영되었다
        check: {type: command, run: "! grep -q '미착수' blender/README.md"}
      - id: A3
        text: agent/config.yaml verify에 spec 10 4절의 assets 명령이 그대로 있다
        check: {type: command, run: "python3 -c \"import sys, yaml; v = yaml.safe_load(open('agent/config.yaml'))['verify']; want = {'name': 'assets', 'run': 'python3 blender/scripts/check_glb.py conveyor && python3 blender/scripts/check_glb.py polisher && python3 blender/scripts/check_glb.py inspection_camera && python3 blender/scripts/check_glb.py --assembly'}; sys.exit(0 if want in v else 1)\""}
      - id: A4
        text: assets 명령이 통과한다
        check: {type: command, run: "python3 blender/scripts/check_glb.py conveyor && python3 blender/scripts/check_glb.py polisher && python3 blender/scripts/check_glb.py inspection_camera && python3 blender/scripts/check_glb.py --assembly"}
    size: S
```

단계 개요:
1. `line_preview.py`(3.3절: GLB 배치, 칩 자리 상자 0.30 m 간격, 내보내지 않음). → A1
2. README 4절 표 정리(상태, feeder·outlet D2), 8절 미결을 spec 01 3절로 가리킴. → A2
3. `agent/config.yaml` verify에 `assets` 추가 → `python3 agent/core/tools/validate.py --remote`. → A3, A4

읽을 spec: 01 3절, ASSET_PLAN 3.3·4절, 10 4절.

## 4. HUM-1로 옮긴 확인

M-01(`10-verification.md` 5절)이 기존 ASSET-2~4 A4와 ASSET-5 A2를 대신한다. 칩 식별·경로 가림·롤러와 칩 이동만으로 가동이 읽히는지(D4)도 M-01·M-03에서 본다. 750 px 축소본은 확인할 때 `sips -Z 750 blender/renders/line.png --out "$TMPDIR/line_750.png"`로 만든다.
