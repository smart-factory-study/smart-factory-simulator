// renderer, 조명, 바닥, 시점 카메라, 컨트롤 (spec 07 2절).

import {
  ACESFilmicToneMapping,
  Color,
  DirectionalLight,
  Group,
  HemisphereLight,
  MathUtils,
  Mesh,
  MeshStandardMaterial,
  PCFShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  Scene,
  SRGBColorSpace,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export const BACKGROUND = "#e9edee";
const FLOOR_COLOR = "#d9dddf";
const VIEW_POSITION = new Vector3(1.2, 2.3, 3.4);
const VIEW_TARGET = new Vector3(0.2, 0.8, 0);

/**
 * 주 renderer와 캡처 renderer(WEB-3)가 같은 설정을 쓰도록 한 곳에 둔다(07 7절).
 * 그림자: three 0.186에서 PCFSoftShadowMap이 없어져(경고 뒤 PCFShadowMap으로 대체) PCFShadowMap을 쓴다.
 */
export function configureRenderer(renderer: WebGLRenderer): void {
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
}

export class Stage {
  readonly scene = new Scene();
  readonly camera = new PerspectiveCamera(35, 1, 0.05, 50);
  /** 에셋 루트를 붙이는 그룹. 월드 원점, 단위 변환 */
  readonly line = new Group();
  readonly controls: OrbitControls;
  private width = 1;
  private height = 1;

  private constructor(
    readonly renderer: WebGLRenderer,
    private readonly container: HTMLElement,
  ) {
    configureRenderer(renderer);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.appendChild(renderer.domElement);

    this.scene.background = new Color(BACKGROUND);
    this.line.name = "line";
    this.scene.add(this.line);
    this.addFloor();
    this.addLights();

    this.controls = new OrbitControls(this.camera, renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.minPolarAngle = MathUtils.degToRad(20);
    this.controls.maxPolarAngle = MathUtils.degToRad(80);
    this.controls.minDistance = 1.5;
    this.controls.maxDistance = 6;
    // 이동(pan)을 바닥과 평행한 면으로 제한해 목표 높이를 고정한다
    this.controls.screenSpacePanning = false;
    this.resetView();
    renderer.domElement.addEventListener("dblclick", () => this.resetView());

    new ResizeObserver(() => this.resize()).observe(container);
    this.resize();
  }

  /** WebGL을 쓸 수 없으면 null (overlay "WebGL을 쓸 수 없습니다") */
  static create(container: HTMLElement): Stage | null {
    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ antialias: true });
    } catch (e) {
      console.error("WebGL 초기화 실패", e);
      return null;
    }
    return new Stage(renderer, container);
  }

  /** 처음 시점으로 (더블클릭) */
  resetView(): void {
    this.camera.position.copy(VIEW_POSITION);
    this.controls.target.copy(VIEW_TARGET);
    this.controls.update();
  }

  get size(): { width: number; height: number } {
    return { width: this.width, height: this.height };
  }

  resize(): void {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    if (w === this.width && h === this.height) return;
    this.width = w;
    this.height = h;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  render(): void {
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  private addFloor(): void {
    const floor = new Mesh(
      new PlaneGeometry(8, 4),
      new MeshStandardMaterial({ color: FLOOR_COLOR, roughness: 0.9 }),
    );
    floor.name = "floor";
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    this.scene.add(floor);
  }

  private addLights(): void {
    this.scene.add(new HemisphereLight("#ffffff", "#5a6064", 0.8));
    const sun = new DirectionalLight("#ffffff", 2.2);
    sun.position.set(2.0, 4.0, 3.0);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    // 빛 방향에서 본 라인(−2~2 m × −1~1 m, 높이 0~1.5 m)을 덮는 범위.
    // 그 상자의 꼭짓점을 빛 좌표로 옮기면 가로 ±2.33, 세로 −1.57~2.57 m다.
    const cam = sun.shadow.camera;
    cam.left = -2.4;
    cam.right = 2.4;
    cam.top = 2.65;
    cam.bottom = -1.65;
    cam.near = 1;
    cam.far = 12;
    cam.updateProjectionMatrix();
    sun.shadow.bias = -0.0005;
    this.scene.add(sun, sun.target);
  }
}
