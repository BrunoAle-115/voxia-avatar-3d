import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

export type CameraPreset = 'portrait' | 'bust' | 'full';

const PRESETS: Record<CameraPreset, { pos: [number, number, number]; target: [number, number, number] }> = {
  portrait: { pos: [0.0, 1.49, 0.72], target: [0.0, 1.47, 0.0] },
  bust:     { pos: [0.08, 1.38, 1.24], target: [0.0, 1.28, 0.0] },
  full:     { pos: [0.16, 1.05, 2.85], target: [0.0, 0.86, 0.0] },
};

/**
 * Cinematic corporate studio scene following VoxIA 01_ART_DIRECTION.md:
 * Soft warm key, cool blue fill, subtle violet rim, cyan accent rim,
 * and subtle architectural depth backdrop ring.
 */
export class VoxIAScene {
  readonly scene = new THREE.Scene();
  readonly camera: THREE.PerspectiveCamera;
  readonly renderer: THREE.WebGLRenderer;
  readonly controls: OrbitControls;
  private targetPos = new THREE.Vector3(...PRESETS.bust.pos);
  private targetLook = new THREE.Vector3(...PRESETS.bust.target);
  private studioRing: THREE.Mesh;
  private subtleTime = 0;

  constructor(private readonly container: HTMLElement) {
    const w = container.clientWidth || window.innerWidth;
    const h = container.clientHeight || window.innerHeight;

    this.scene.background = new THREE.Color('#0B1024');
    this.scene.fog = new THREE.Fog('#0B1024', 5.5, 14.0);

    this.camera = new THREE.PerspectiveCamera(34, w / h, 0.05, 30);
    this.camera.position.set(...PRESETS.bust.pos);

    this.renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true, // ensures crisp frame capture for promo video recording
      powerPreference: 'high-performance',
    });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.minDistance = 0.45;
    this.controls.maxDistance = 4.6;
    this.controls.target.set(...PRESETS.bust.target);
    this.controls.update();

    // Soft ambient hemisphere bounce
    const hemi = new THREE.HemisphereLight('#DCE8FF', '#191D36', 0.95);
    this.scene.add(hemi);

    // Warm soft key light (front-right)
    const key = new THREE.DirectionalLight('#FFF5EB', 2.15);
    key.position.set(1.6, 2.3, 2.4);
    this.scene.add(key);

    // Cool corporate blue fill (front-left)
    const fill = new THREE.DirectionalLight('#A6C8FF', 1.05);
    fill.position.set(-2.2, 1.5, 1.8);
    this.scene.add(fill);

    // Subtle violet rim light behind for VoxIA silhouette separation
    const violetRim = new THREE.DirectionalLight('#A87CFF', 1.65);
    violetRim.position.set(-1.3, 2.1, -2.2);
    this.scene.add(violetRim);

    // Subtle cyan headset rim accent
    const cyanRim = new THREE.DirectionalLight('#38C9F4', 1.05);
    cyanRim.position.set(1.7, 1.6, -1.9);
    this.scene.add(cyanRim);

    // Sleek studio floor pedestal
    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(4.5, 64),
      new THREE.MeshStandardMaterial({ color: '#10162E', roughness: 0.85, metalness: 0.15 }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = 0;
    this.scene.add(floor);

    // Subtle luminous studio backdrop halo ring matching VoxIA brand gradient
    this.studioRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.92, 0.008, 16, 96),
      new THREE.MeshBasicMaterial({ color: '#268BFF', transparent: true, opacity: 0.34 }),
    );
    this.studioRing.position.set(0, 1.28, -1.15);
    this.scene.add(this.studioRing);

    const outerRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.18, 0.004, 16, 96),
      new THREE.MeshBasicMaterial({ color: '#8956D8', transparent: true, opacity: 0.24 }),
    );
    outerRing.position.set(0, 1.28, -1.35);
    this.scene.add(outerRing);

    // Soft radial backdrop glow disk
    const canvas = document.createElement('canvas');
    canvas.width = 512; canvas.height = 512;
    const ctx = canvas.getContext('2d')!;
    const grad = ctx.createRadialGradient(256, 256, 18, 256, 256, 256);
    grad.addColorStop(0.0, 'rgba(38, 139, 255, 0.28)');
    grad.addColorStop(0.45, 'rgba(137, 86, 216, 0.12)');
    grad.addColorStop(1.0, 'rgba(11, 16, 36, 0.0)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 512, 512);
    const glowTex = new THREE.CanvasTexture(canvas);
    const glowPlane = new THREE.Mesh(
      new THREE.PlaneGeometry(3.8, 3.8),
      new THREE.MeshBasicMaterial({ map: glowTex, transparent: true, depthWrite: false }),
    );
    glowPlane.position.set(0, 1.32, -1.45);
    this.scene.add(glowPlane);

    window.addEventListener('resize', this.handleResize);
  }

  setPreset(preset: CameraPreset, instant = false): void {
    const p = PRESETS[preset];
    this.targetPos.set(...p.pos);
    this.targetLook.set(...p.target);
    if (instant) {
      this.camera.position.copy(this.targetPos);
      this.controls.target.copy(this.targetLook);
      this.controls.update();
    }
  }

  setCinematicDrift(elapsedSec: number, active: boolean): void {
    if (!active) return;
    const swayX = Math.sin(elapsedSec * 0.28) * 0.14;
    const swayY = Math.sin(elapsedSec * 0.19) * 0.025;
    const dollyZ = 1.56 + Math.cos(elapsedSec * 0.22) * 0.08;
    this.camera.position.set(swayX, 1.32 + swayY, dollyZ);
    this.controls.target.set(0.0, 1.24, 0.0);
    this.controls.update();
  }

  updateAndRender(dt: number, useSmoothPreset = false, speakingEnergy = 0): void {
    this.subtleTime += dt;
    const mat = this.studioRing.material as THREE.MeshBasicMaterial;
    mat.opacity = 0.26 + speakingEnergy * 0.28;
    const sc = 1.0 + Math.sin(this.subtleTime * 1.1) * 0.01 + speakingEnergy * 0.035;
    this.studioRing.scale.setScalar(sc);

    if (useSmoothPreset) {
      const k = 1 - Math.exp(-dt * 4.5);
      this.camera.position.lerp(this.targetPos, k);
      this.controls.target.lerp(this.targetLook, k);
    }
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }

  handleResize = (): void => {
    const w = this.container.clientWidth || window.innerWidth;
    const h = this.container.clientHeight || window.innerHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  };

  dispose(): void {
    window.removeEventListener('resize', this.handleResize);
    this.controls.dispose();
    this.renderer.dispose();
  }
}
