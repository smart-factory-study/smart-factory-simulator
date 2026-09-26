// 검사 카메라 캡처와 업로드 대기열 (spec 07 7절, D-25, D-26, D-38).
//
// 두 번째 WebGLRenderer(640 × 640, preserveDrawingBuffer, DOM에 붙이지 않음)로 주 scene을 렌더한다.
// 한 프레임에 최대 한 개를 찍고 나머지는 대기열에서 다음 프레임에 찍는다. 찍을 때는 칩을
// 검사 지점 위치(Randomization 오프셋 유지)로 옮겼다가 되돌린다. 캡처 전에 벨트 끝에 닿은 칩은
// flow가 벨트에서 빼고 숨긴 채 이 대기열이 맡아 찍은 뒤 dispose한다.
// 새 hello(재연결)에서 clear()가 대기열과 아직 보내지 않은 업로드를 버린다(D-38).

import { PointLight, WebGLRenderer, type PerspectiveCamera, type Scene } from "three";
import type { HelloMessage } from "../bridge/protocol";
import type { Layout } from "../scene/assets";
import { TOP_LIFT } from "../scene/chip";
import type { FlowChip } from "../scene/flow";
import { captureAt } from "../scene/kinematics";
import { configureRenderer } from "../scene/stage";
import { projectBounds, type Bbox } from "./bbox";
import { createCaptureCamera } from "./camera";
import type { Uploader } from "./upload";

/** ?debug=bbox용 bbox 보관 개수(썸네일 6칸보다 넉넉히) */
const BBOX_CACHE_SIZE = 64;
/** 캡처 조명 거리(m) (07 7절) */
const LIGHT_DISTANCE = 1.0;

interface Pending {
  readonly entry: FlowChip;
  /** 벨트에서 빠진 칩: 찍은 뒤 이 대기열이 dispose한다 */
  owned: boolean;
}

interface Config {
  readonly camera: PerspectiveCamera;
  readonly width: number;
  readonly height: number;
  readonly jpegQuality: number;
  readonly lightIntensity: number;
}

export class Capturer {
  /** product_id → 업로드에 붙인 bbox (이 탭에서 찍은 불량만) */
  readonly bboxCache = new Map<string, Bbox>();
  private readonly light = new PointLight("#ffffff", 0, LIGHT_DISTANCE);
  private queue: Pending[] = [];
  /** clear()마다 늘린다. 이전 세대의 toBlob 결과는 올리지 않는다 */
  private generation = 0;
  private config: Config | null = null;

  private constructor(
    private readonly renderer: WebGLRenderer,
    private readonly scene: Scene,
    private readonly layout: Layout,
    private readonly uploader: Uploader,
  ) {
    configureRenderer(renderer);
    renderer.setPixelRatio(1);
    // 조명은 늘 scene에 두고 세기만 바꾼다. 켜고 끌 때 광원 수가 바뀌어 셰이더를 다시 만들지 않게 한다.
    this.light.name = "capture_light";
    this.light.castShadow = false;
    this.light.position.copy(layout.captureOrigin);
    scene.add(this.light);
  }

  /** 캡처 renderer를 만들 수 없으면(WebGL) null */
  static create(scene: Scene, layout: Layout, uploader: Uploader): Capturer | null {
    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    } catch (e) {
      console.error("캡처 renderer 초기화 실패", e);
      return null;
    }
    return new Capturer(renderer, scene, layout, uploader);
  }

  /**
   * hello의 capture·render 설정으로 카메라와 크기를 맞춘다. 캡처 높이가 범위 밖이면
   * 오류 문구를 돌려주고 캡처하지 않는다(시작 오류, 07 7절·8절).
   */
  configure(hello: HelloMessage): string | null {
    const cam = createCaptureCamera({
      origin: this.layout.captureOrigin,
      beltTopY: this.layout.beltTopY,
      chipThickness: hello.chip.size_m[2],
      fieldM: hello.capture.field_m,
      width: hello.capture.width,
      height: hello.capture.height,
    });
    if (!cam.ok) {
      this.config = null;
      return cam.error;
    }
    this.renderer.setSize(hello.capture.width, hello.capture.height, false);
    this.config = {
      camera: cam.camera,
      width: hello.capture.width,
      height: hello.capture.height,
      jpegQuality: hello.capture.jpeg_quality,
      lightIntensity: hello.render.capture_light_intensity,
    };
    return null;
  }

  get pending(): number {
    return this.queue.length;
  }

  /** flow onCapture: d ≥ inspectDist가 된 칩을 대기열에 넣는다 */
  enqueue(entry: FlowChip): void {
    if (!this.config) return;
    this.queue.push({ entry, owned: false });
  }

  /** flow onRemove: 아직 찍지 않은 칩이면 dispose를 맡는다(true) */
  holdForCapture(entry: FlowChip): boolean {
    const item = this.queue.find((p) => p.entry === entry);
    if (!item) return false;
    item.owned = true;
    return true;
  }

  /** 프레임마다 한 번: 대기열의 첫 칩 하나를 찍고 업로드를 시작한다 */
  tick(): void {
    const item = this.queue.shift();
    if (!item) return;
    try {
      if (this.config) this.shoot(item.entry, this.config);
    } finally {
      if (item.owned) item.entry.chip.dispose();
    }
  }

  /** 새 hello(재연결): 찍지 않은 칩과 아직 보내지 않은 업로드를 버린다 (07 3절, D-38) */
  clear(): void {
    this.generation += 1;
    for (const item of this.queue) if (item.owned) item.entry.chip.dispose();
    this.queue = [];
    this.bboxCache.clear();
  }

  private shoot(entry: FlowChip, cfg: Config): void {
    const { chip, spawn } = entry;
    const obj = chip.object;
    const saved = { pos: obj.position.clone(), visible: obj.visible };

    // 1. 검사 지점 위치(Randomization 오프셋·yaw 유지)로 옮기고 결함 텍스처를 보장한다
    const at = captureAt(entry.kin, this.layout);
    obj.position.set(at.x, at.y, at.z);
    obj.visible = true;
    chip.showDefect();
    obj.updateWorldMatrix(true, false);

    // 2~3. 캡처 조명을 켜고 렌더 → JPEG
    this.light.intensity = cfg.lightIntensity * (1 + entry.random.light);
    let bbox: Bbox | null = null;
    try {
      this.renderer.render(this.scene, cfg.camera);
      // 5. 불량이면 캡처 자세의 matrixWorld로 bbox를 계산한다
      if (entry.shapes) {
        const topY = chip.look.size[2] / 2 + TOP_LIFT;
        bbox = projectBounds(entry.shapes.bounds, obj.matrixWorld, cfg.camera, cfg.width, cfg.height, topY);
        this.rememberBbox(spawn.product_id, bbox);
      }
    } finally {
      // 4. 조명을 끄고 칩을 되돌린다
      this.light.intensity = 0;
      obj.position.copy(saved.pos);
      obj.visible = saved.visible;
    }

    // 6. toBlob은 호출 시점의 canvas를 복사한다(preserveDrawingBuffer). 인코딩은 비동기다.
    const generation = this.generation;
    const id = spawn.product_id;
    this.renderer.domElement.toBlob(
      (blob) => {
        if (generation !== this.generation) return; // 재연결 뒤: 보내지 않는다(D-38)
        if (!blob) {
          this.uploader.fail(`업로드 실패 ${id}: JPEG 인코딩 실패`);
          return;
        }
        void this.uploader.upload(id, blob, bbox);
      },
      "image/jpeg",
      cfg.jpegQuality,
    );
  }

  private rememberBbox(id: string, bbox: Bbox): void {
    this.bboxCache.delete(id);
    this.bboxCache.set(id, bbox);
    while (this.bboxCache.size > BBOX_CACHE_SIZE) {
      const oldest = this.bboxCache.keys().next().value;
      if (oldest === undefined) break;
      this.bboxCache.delete(oldest);
    }
  }
}
