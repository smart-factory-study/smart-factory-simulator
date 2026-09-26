"""에셋 공용 기준 (ASSET_PLAN 2절).

모델 스크립트(Blender 안)와 check_glb.py(Blender 밖, python3)가 함께 import한다.
그래서 이 파일은 bpy를 import하지 않고 표준 라이브러리만 쓴다.

단위는 m. 좌표는 Blender 기준(Z-up, 벨트 진행 +X, 벨트 폭 Y)으로 적는다.
glTF(Y-up)로 옮기면 Blender (x, y, z)가 (x, z, -y)가 된다(`to_gltf`).
"""

# ---------------------------------------------------------------------------
# 2.1 라인 치수 (D-31 확정값, 상수 이름은 D-43)
# ---------------------------------------------------------------------------

BELT_WIDTH = 0.30
BELT_TOP_HEIGHT = 0.80
BELT_LENGTH = 3.0
POLISHER_OFFSET = 1.0  # 벨트 시작(belt_start)에서 연마·세정 장비까지의 거리
INSPECT_OFFSET = 2.0  # 벨트 시작(belt_start)에서 검사 지점까지의 거리
CHIP_SIZE = (0.11, 0.08, 0.012)  # 길이, 폭, 두께. 원본은 server 설정 chip.size_m
BELT_SPEED_MPS = 0.15  # 참고값. 모델에 들어가지 않는다. 원본은 server 설정 line.belt_speed_mps

# 컨베이어는 원점(바닥 중심)을 벨트 길이의 가운데에 둔다.
BELT_START_X = -BELT_LENGTH / 2
BELT_END_X = BELT_LENGTH / 2
POLISHER_X = BELT_START_X + POLISHER_OFFSET
INSPECT_X = BELT_START_X + INSPECT_OFFSET

# 롤러 반지름(벨트 두께 포함, 롤러 축에서 벨트 윗면까지). web은 belt_start.y - roller.y로 읽는다.
# 모델 형상 값이라 ASSET-2가 컨베이어와 함께 정했다: 롤러 0.034 m + 벨트 두께 0.006 m (conveyor.py).
ROLLER_RADIUS = 0.04

# capture_origin 목표 높이: 칩 윗면 위 약 0.30 m (D-44). 허용 범위는 0.20~0.45 m.
CAPTURE_HEIGHT_ABOVE_CHIP = 0.30
CAPTURE_HEIGHT_RANGE = (0.20, 0.45)
CAPTURE_ORIGIN_Z = BELT_TOP_HEIGHT + CHIP_SIZE[2] + CAPTURE_HEIGHT_ABOVE_CHIP

# ---------------------------------------------------------------------------
# 2.3 노드 이름 (web 코드와의 약속)
# ---------------------------------------------------------------------------
# kind: "empty"(메시 없음), "mesh"(메시 있음), "any"(둘 다 가능)
# parent: None이면 루트의 자손이기만 하면 된다. 이름이 있으면 그 노드가 직접 부모다.
# pattern이 있으면 name 대신 정규식으로 찾고, min_count개 이상 있어야 한다.
# 각 모델의 첫 항목이 루트다. 루트는 씬의 유일한 최상위 노드이고 원점에 있다.

NODES = {
    "conveyor": [
        {"name": "conveyor", "kind": "empty"},
        {"pattern": r"^roller_\d{2}$", "kind": "mesh", "parent": "conveyor", "min_count": 2},
        {"name": "belt_start", "kind": "empty", "parent": "conveyor"},
        {"name": "belt_end", "kind": "empty", "parent": "conveyor"},
        {"name": "inspect_point", "kind": "empty", "parent": "conveyor"},
        {"name": "mount_polisher", "kind": "empty", "parent": "conveyor"},
        {"name": "mount_camera", "kind": "empty", "parent": "conveyor"},
        {"name": "feeder", "kind": "mesh", "parent": "conveyor"},
        {"name": "outlet", "kind": "mesh", "parent": "conveyor"},
    ],
    "polisher": [
        {"name": "polisher", "kind": "empty"},
        {"name": "body", "kind": "any", "parent": "polisher"},
        {"name": "rotor", "kind": "mesh", "parent": "body"},
        {"name": "sensor_motor01", "kind": "empty", "parent": None},
    ],
    "inspection_camera": [
        {"name": "inspection_camera", "kind": "empty"},
        {"name": "capture_origin", "kind": "empty", "parent": None},
    ],
    # 도구 확인용 시험 모델 (selftest.py). 실제 모델과 같은 종류의 검사를 모두 거치게 만든다.
    "selftest": [
        {"name": "selftest", "kind": "empty"},
        {"name": "st_base", "kind": "mesh", "parent": "selftest"},
        {"name": "st_body", "kind": "any", "parent": "selftest"},
        {"name": "st_rotor", "kind": "mesh", "parent": "st_body"},
        {"pattern": r"^st_roller_\d{2}$", "kind": "mesh", "parent": "selftest", "min_count": 1},
        {"name": "st_point", "kind": "empty", "parent": "selftest"},
    ],
}

# 기준점의 월드 위치 (Blender 좌표). 검사 4번: glTF 월드 위치가 1 mm 안에서 같아야 한다.
ANCHORS = {
    "conveyor": {
        "belt_start": (BELT_START_X, 0.0, BELT_TOP_HEIGHT),
        "belt_end": (BELT_END_X, 0.0, BELT_TOP_HEIGHT),
        "inspect_point": (INSPECT_X, 0.0, BELT_TOP_HEIGHT),
        "mount_polisher": (POLISHER_X, 0.0, 0.0),
        "mount_camera": (INSPECT_X, 0.0, 0.0),
    },
    "polisher": {},
    "inspection_camera": {
        # ASSET-4가 모델과 함께 정했다: 루트 원점 바로 위, 렌즈 앞면 중심(inspection_camera.py). 높이는 D-44 범위 안.
        "capture_origin": (0.0, 0.0, CAPTURE_ORIGIN_Z),
    },
    "selftest": {
        "st_point": (0.2, 0.0, 0.5),
    },
}

# 흔드는 노드 (검사 2번, ASSET_PLAN 4절 D3). web이 position에 진동 오프셋을 더하는 노드다.
# 그 노드와 자손의 메시는 바닥(높이 0)에 닿지 않고, 바닥에 닿는 고정부(다리, 받침) 메시가 그 밖에 있어야 한다.
SHAKING = {
    "conveyor": [],
    "polisher": ["body"],
    "inspection_camera": [],
    "selftest": [],
}

# 회전 노드 (검사 6번). axis는 glTF 로컬 축이다.
#   roller_*: Blender Y → glTF -Z 축. 메시 로컬 바운딩 박스의 x·y 중심이 0.
#   rotor:    Blender Z → glTF Y 축. 메시 로컬 바운딩 박스의 x·z 중심이 0.
# height가 있으면 노드의 월드 높이(glTF y)가 그 값이어야 한다.
ROTATING = {
    "conveyor": [
        {"pattern": r"^roller_\d{2}$", "axis": "z", "height": BELT_TOP_HEIGHT - ROLLER_RADIUS},
    ],
    "polisher": [
        {"pattern": r"^rotor$", "axis": "y", "height": None},
    ],
    "inspection_camera": [],
    "selftest": [
        {"pattern": r"^st_rotor$", "axis": "y", "height": None},
        {"pattern": r"^st_roller_\d{2}$", "axis": "z", "height": 0.3},
    ],
}

# ---------------------------------------------------------------------------
# 2.4 재질 팔레트 (Base Color는 sRGB 16진수, Metallic, Roughness)
# ---------------------------------------------------------------------------

PALETTE = {
    "mat_frame": ("#B8BEC1", 0.6, 0.45),
    "mat_belt": ("#6E7477", 0.0, 0.8),
    "mat_roller": ("#9AA1A4", 0.8, 0.3),
    "mat_accent": ("#2F7D8A", 0.2, 0.5),
    "mat_dark": ("#2B3033", 0.1, 0.6),
}

MATERIAL_TOLERANCE = 1e-3


def srgb_to_linear(c):
    """sRGB 채널 값(0~1)을 선형 값으로 바꾼다. Blender 색 속성과 glTF baseColorFactor는 선형이다."""
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def palette_linear(name):
    """재질 이름 → (선형 RGBA, metallic, roughness)."""
    hex_color, metallic, roughness = PALETTE[name]
    h = hex_color.lstrip("#")
    rgb = [srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4)]
    return (rgb[0], rgb[1], rgb[2], 1.0), metallic, roughness


# ---------------------------------------------------------------------------
# 2.5 예산
# ---------------------------------------------------------------------------

GLB_MAX_BYTES = 1_000_000
TRIANGLES_PER_MODEL = 20_000
TRIANGLES_TOTAL = 50_000
CURVE_VERTICES = 24  # 롤러·회전체 곡면 분할 시작값
PREVIEW_SIZE = (1280, 800)
PREVIEW_MAX_BYTES = 500_000

# ---------------------------------------------------------------------------
# 검사 허용 오차 (ASSET_PLAN 3.4절)
# ---------------------------------------------------------------------------

ANCHOR_TOLERANCE = 0.001  # 4번 기준점, 1 mm
FLOOR_TOLERANCE = 0.0005  # 5번 바닥 높이 0
CENTER_TOLERANCE = 0.01  # 5번 수평 중심, 1 cm
AXIS_TOLERANCE = 0.0005  # 6번 회전축, 0.5 mm
HEIGHT_TOLERANCE = 0.001  # 6번 롤러 높이, 1 mm
TRANSFORM_TOLERANCE = 1e-6  # 3번 단위 회전·scale 1


def to_gltf(p):
    """Blender 좌표 (x, y, z) → glTF 좌표 (x, z, -y)."""
    x, y, z = p
    return (x, z, -y)
