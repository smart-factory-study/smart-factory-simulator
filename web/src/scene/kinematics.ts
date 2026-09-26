// 칩 위치와 결함 표시·캡처·제거 판정 (spec 07 3절, D-12). 순수 함수만 둔다.
//
// 이동 거리 d = belt_speed × (L − spawn_line_time). 위치는 d로만 정해지므로
// 탭 숨김·STOP·프레임 지연 뒤에도 칩 간격과 판정 지점이 어긋나지 않는다.
// 판정은 "d가 그 지점 이상이고 아직 하지 않았다"로 한다. 그래서 큰 dt로 여러 지점을
// 한 번에 지나도 모든 판정이 같은 step에서 참이 되고, 각 판정은 한 번만 참이다.

export interface Vec3Like {
  readonly x: number;
  readonly y: number;
  readonly z: number;
}

/** 칩 경로에 필요한 Layout의 일부 (spec 07 2절, 01 2절) */
export interface LinePath {
  /** belt_start의 월드 위치. 벨트 윗면 높이, 폭 중앙 */
  readonly beltStart: Vec3Like;
  /** 벨트 윗면 높이 = 칩 바닥 높이 */
  readonly beltTopY: number;
  /** mount_polisher.x − belt_start.x: 여기를 지나면 결함을 보인다 */
  readonly defectDist: number;
  /** inspect_point.x − belt_start.x: 여기를 지나면 캡처한다 */
  readonly inspectDist: number;
  /** belt_end.x − belt_start.x: 여기를 지나면 제거한다 */
  readonly endDist: number;
}

/** 칩 하나의 이동 상태. stepChip은 이 값을 바꾸지 않고 다음 값을 돌려준다. */
export interface ChipKinematics {
  readonly spawnLineTime: number;
  /** 칩 몸체 중심이 칩 바닥보다 높은 거리(두께의 절반) */
  readonly halfThickness: number;
  /** Randomization 벨트 방향 오프셋(m, 07 10절). 꺼져 있으면 0 */
  readonly offsetAlong: number;
  /** Randomization 폭 방향 오프셋(m). 꺼져 있으면 0 */
  readonly offsetAcross: number;
  readonly defectShown: boolean;
  readonly captured: boolean;
  readonly removed: boolean;
}

export interface ChipStep {
  /** 이동 거리 d(m). 0보다 작지 않다 */
  readonly d: number;
  /** 칩 몸체 중심의 월드 위치 */
  readonly pos: Vec3Like;
  /** 이번 step에서 결함 텍스처로 바꾼다 (한 번) */
  readonly showDefect: boolean;
  /** 이번 step에서 캡처한다 (한 번). 위치는 captureAt(07 7절) */
  readonly captureNow: boolean;
  /** 이번 step에서 제거한다 (한 번) */
  readonly remove: boolean;
  /** 판정을 반영한 다음 상태 */
  readonly next: ChipKinematics;
}

export function newChip(
  spawnLineTime: number,
  halfThickness: number,
  offsetAlong = 0,
  offsetAcross = 0,
): ChipKinematics {
  return {
    spawnLineTime,
    halfThickness,
    offsetAlong,
    offsetAcross,
    defectShown: false,
    captured: false,
    removed: false,
  };
}

/** 이동 거리 d. L이 spawn_line_time보다 작으면(추정 오차) 0 */
export function chipDistance(chip: ChipKinematics, lineTime: number, speed: number): number {
  return Math.max(0, speed * (lineTime - chip.spawnLineTime));
}

/** 이동 거리 d에서 칩 몸체 중심의 월드 위치 */
export function chipPosition(chip: ChipKinematics, d: number, path: LinePath): Vec3Like {
  return {
    x: path.beltStart.x + d + chip.offsetAlong,
    y: path.beltTopY + chip.halfThickness,
    z: path.beltStart.z + chip.offsetAcross,
  };
}

/** 검사 지점에서의 칩 위치. 프레임이 늦어 지나쳤어도 캡처는 이 위치에서 한다(07 7절) */
export function captureAt(chip: ChipKinematics, path: LinePath): Vec3Like {
  return chipPosition(chip, path.inspectDist, path);
}

/** spec 07 3절 stepChip(chip, L, layout, speed) */
export function stepChip(
  chip: ChipKinematics,
  lineTime: number,
  path: LinePath,
  speed: number,
): ChipStep {
  const d = chipDistance(chip, lineTime, speed);
  const showDefect = !chip.defectShown && d >= path.defectDist;
  const captureNow = !chip.captured && d >= path.inspectDist;
  const remove = !chip.removed && d >= path.endDist;
  return {
    d,
    pos: chipPosition(chip, Math.min(d, path.endDist), path),
    showDefect,
    captureNow,
    remove,
    next: {
      ...chip,
      defectShown: chip.defectShown || showDefect,
      captured: chip.captured || captureNow,
      removed: chip.removed || remove,
    },
  };
}
