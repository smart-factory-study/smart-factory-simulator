# Gazebo Vision 이미지 생성: 첫 경로 검증

Ubuntu 22.04 + Gazebo Harmonic을 Docker에서 CPU 소프트웨어 렌더링한다.
기존 Three.js 시뮬레이터와 실행 중인 통합 시연은 바꾸지 않는다.

## 실행 (PowerShell, simulator 저장소 루트)

```powershell
docker build -t sf-gazebo-capture:local gazebo
New-Item -ItemType Directory -Force C:\smart-factory-data\vision\gazebo | Out-Null
docker run --rm --init --shm-size=512m --mount "type=bind,source=C:\smart-factory-data\vision\gazebo,target=/output" sf-gazebo-capture:local --output /output/review-080 --per-class 20
```

매번 새로운 출력 폴더명을 지정한다. 기존 데이터를 덮어쓰지 않는다.
--init는 xvfb-run의 준비 신호 처리에 필요하다.
호스트의 데이터 경로는 --mount source 값으로 바꿀 수 있다.
Gazebo 내부 토픽은 별도 GZ_PARTITION을 사용하고 기존 MQTT 시연과 연결하지 않는다.

## 데이터 보관 정책

Git에는 생성 코드, 테스트, 이 문서만 보관한다.
이미지와 라벨은 저장소 밖 C:\smart-factory-data\vision\gazebo\에 보관한다.
원격 데이터 저장소 업로드는 수행하지 않는다. 다른 PC에서 참조하려면
공유 스토리지 주소와 접근 방법을 별도로 정하고 해당 경로를 마운트한다.
초기 실패 진단 파일이 남은 gazebo/output/도 .gitignore로 제외되어 있다.

## 출력

- images/: Gazebo native bbox 카메라가 저장한 원본 640x640 RGB PNG.
- labels/: YOLO 형식 class/x_center/y_center/width/height (0~1). 정상은 빈 파일.
- preview/: 빨간 bbox 검수용 이미지. 학습에 사용하지 않는다.
- scenes/: 재현용 SDF/STL, 원본 이미지/CSV 쌍, Gazebo 로그.
- manifest.json: seed/group, 생성기 해시, Gazebo 버전, 이미지 체크섬.
- data.yaml: 클래스 이름만 포함. 학습용 train/val/test 경로는 아직 없다.

클래스: 0 scratch, 1 dent, 2 contamination.
Gazebo의 background 0을 제외한 1~3 라벨을 YOLO 0~2로 변환한다.
bbox는 임의 화면 좌표가 아니라 Gazebo visible_2d 카메라 출력이다.
카메라 렌더 갱신을 위해 생성기가 bbox 토픽을 구독한다.

## 범위와 다음 검수

정지 장면 4개로 실제 카메라→자동 라벨 경로만 검증한다.
스크래치·찍힘은 단순화한 함몰 표면 메시, 오염은 단순 3D 물체다.
최종 학습 데이터나 사실적인 공장 결함 모델로 승인된 상태가 아니다.
사람이 가시성·bbox 정렬을 확인한 뒤 결함/제품/조명/카메라 다양화를 추가한다.
같은 장면의 연속 프레임을 Train/Test 양쪽에 나누지 않는다.
독립 seed/run 그룹 분할과 별도 Test 시나리오 생성이 다음 단계다.
ROS2 통합, 공장 라인 전체의 Gazebo 전환, YOLO 학습, mAP/FPS 평가는 이번 범위 밖이다.

## 검증

```powershell
python -m unittest discover -s gazebo -p "test_*.py" -v
```

OSRF stable apt 저장소에서 설치하므로 패키지 버전이 영구 고정된 이미지는 아니다.
동일 seed라도 렌더러/설치 버전에 따라 이미지 바이트는 달라질 수 있다.

## 공식 참고 자료

- https://gazebosim.org/docs/harmonic/install_ubuntu/
- https://gazebosim.org/docs/harmonic/troubleshooting/
- https://github.com/gazebosim/gz-sim/blob/gz-sim8/examples/worlds/boundingbox_camera.sdf
## 별도 평가 이미지 생성

위 Docker 명령의 이미지 이름 뒤에 아래 인자를 지정한다.
카메라를 기울이고 조명을 어둡게 하며, 작고 얕은 결함과 납작한 이물질을 생성한다.
이 묶음은 기존 모델의 실패 분석에 사용한다.

```text
--output /output/challenge-080-v1 --profile challenge --seed 20261201 --per-class 20
```

## Metal adaptation dataset

Append these arguments after the image name in the Docker command above:

```text
--output /output/metal-adapt-064-v1 --profile metal --seed 20261304 --per-class 16
```

This writes 64 captures in 16 groups. Each group contains one normal image and
one of each defect class, with the same camera and lighting. Within each of the
four scratch shapes, allocate whole seed groups to training, validation, and
test. Keep the test groups out of model fitting and checkpoint selection.
The presentation profile remains available as `--profile demo`.

## Varied training dataset (varied-v1)

`--profile varied` draws, per seed group, the camera (tilt, height, yaw, offset), lighting, and
machined-surface finish (grain direction/strength, tint, metalness, roughness). The four classes of
a group share these. Defects then vary continuously: scratch length/width/depth/shape, horizontal or
vertical; dent size/aspect/depth; contamination as particle, chip, flat residue or flattened lump in
eight colors. Defects stay on the machined face and clear of the corner seats. A stalled Gazebo start
is retried up to three times. Existing profiles render unchanged.

The dataset runs as ten shards with disjoint seed ranges (about 1.7 hours with all ten in parallel):

| Output under `varied-v1/` | Arguments | Use |
|---|---|---|
| `pool-groups-0`..`4` | `--seed 40000000+200*i --per-class 200` | train/val, 1,000 four-kind groups |
| `pool-normal-0`..`2` | `--kind normal --seed 41000000/41000667/41001334 --per-class 667/667/666` | train/val, 2,000 normals |
| `final-groups` | `--seed 42000000 --per-class 200` | final test only |
| `final-normal` | `--kind normal --seed 43000000 --per-class 400` | final test only |

Each shard uses `--output /output/varied-v1/<name> --profile varied --timeout 180`.
Splits are made by seed group in `C:\smart-factory-data\vision\yolov8-varied-v1\prepare.py`
(85/15 train/val of the pool). The `final-*` seed ranges are never used for fitting or checkpoint selection.

## Bright chip scratch adaptation

Use the Gazebo capture profile 'chip' with '--kind normal' or '--kind scratch'.
Run both with the same start seed and count for matched normal and scratch
scenes. Use separate seed ranges for training and validation. These samples
render narrow bright scratch meshes on a plain chip package. Keep Three.js
captures outside the training list and use them to measure transfer.

The first experiment generated paired training scenes from seed 410101
(24 pairs) and paired validation scenes from seed 410201 (8 pairs).


## Printed chip scratch adaptation

The 'printed-chip' variant adds rendered package markings and a broad
brightness gradient to the chip surface. Normal and scratch frames from the
same seed share the exact surface texture, camera, and illumination.

Generate each kind separately as for the 'chip' profile. The first experiment
uses 22 complete pairs from seed 410401 for fitting, and 8 pairs from seed 410501 for
validation. Three.js frames are used only for diagnostic comparison.


## Bright chip demo-matched profile (bright-chip)

The 'bright-chip' variant is 'printed-chip' with a uniform emissive lift on the
surface and a fainter, longer scratch. Its ranges (`BRIGHT_*` in capture.py) were
tuned so the rendered pixels match the Three.js demo captures, measured with
`C:\smart-factory-data\vision\demo\scratch-domain-study-v1\measure.py` logic
(matched normal as reference, pixels >= reference+12 inside the scratch box):

| Median | Three.js (30 scratches) | bright-chip (seed 450051, 12 pairs) | printed-chip |
|---|---:|---:|---:|
| Surface luma | 220 | 218 | 110 |
| Scratch gain over surface | +27 | +28 | +100 |
| Bright stroke width | 4.1 px | 4.9 px | 3.3 px |
| Bright stroke length | 119 px | 119 px | 94 px |

'bright-chip' also renders `--kind dent` (a faint light rim arc, 120 degrees, over a
nearly invisible pit) and `--kind contamination` (a pale lobed residue with satellite
dots over a nearly invisible halo). The invisible parts make the labeled box span 1.2 r
and 1.6 r, the same extents as the demo ground truth. Tuned on Three.js captures from
seed 555001 (`demo/threejs-dev-v1`), changed pixels (>= reference+6) inside the box:

| Median | Three.js dent | bright-chip dent | Three.js residue | bright-chip residue |
|---|---:|---:|---:|---:|
| Box width | 63 px | 59 px | 85 px | 86 px |
| Brightness gain | +10.5 | +21 | +25 | +30.5 |

Generate every kind with the same start seed so the four images of a seed share the
chip surface, camera and light. Seeds 450001-450062 and 452001-452312 were used for
tuning; use other ranges for training and validation.

## Demo-chip profile (demo-chip)

'demo-chip' is 'bright-chip' with three more differences from the Three.js demo:
bold monospace marking text (DejaVu Sans Mono Bold, which is in the capture image), a
surface texture darkened by 30 with the emissive lift raised by 0.07, and the dent rim
on the opposite side (`DEMO_*` in capture.py). It uses the same random draws as
'bright-chip', so a seed gives the same defect position in both profiles.

Models fine-tuned only on 'demo-chip' did not transfer to the Three.js demo (the
held-out `demo/threejs-fresh-v1` set), so the deployed model also trains on Three.js
captures from separate seeds (`threejs-adaptation-v1`). Keep this profile for
reproducing those experiments. Run the unit tests inside the capture image, because
the font is not installed on Windows.
