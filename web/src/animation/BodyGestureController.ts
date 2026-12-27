import * as THREE from 'three';
import type { RuntimeState } from '../types';

export type GestureId =
  | 'idle'
  | 'greeting_wave'
  | 'present_open_palm'
  | 'explain_small_hand'
  | 'emphasize_point'
  | 'confirm_nod'
  | 'deny_shake'
  | 'thinking_glance'
  | 'thanks_hand_chest'
  | 'farewell_wave';

interface BoneRot { x: number; y: number; z: number }
const ZERO: BoneRot = { x: 0, y: 0, z: 0 };
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/**
 * Procedural skeletal gesture & breathing engine operating in clean character
 * WORLD-SPACE axes (+X = character LEFT, +Y = UP, +Z = FORWARD toward camera):
 *   - For downward-hanging arms/forearms:
 *       rotX < 0  => lifts FORWARD & UP toward camera
 *       rotZ < 0  => swings RIGHT arm OUT sideways (or swings L arm IN)
 *       rotZ > 0  => swings LEFT arm OUT sideways (or swings R arm IN)
 *   - Converted cleanly into each bone's rest-space local quaternion via:
 *       qLocal = qRestWorld^-1 * qWorldDelta * qRestWorld
 * Completely decoupled from mouth morph targets (lip-sync owns the face mouth).
 */
export class BodyGestureController {
  private restQuats = new Map<string, THREE.Quaternion>();
  private restWorldQuats = new Map<string, THREE.Quaternion>();
  private restWorldInv = new Map<string, THREE.Quaternion>();
  private curRots = new Map<string, BoneRot>();
  private activeGesture: GestureId = 'idle';
  private gestureElapsed = 0;
  private gestureDuration = 2.0;
  private clock = 0;
  private nextSaccade = 2.4;
  private eyeTarget = { x: 0, y: 0 };
  private eyeCurrent = { x: 0, y: 0 };
  private speechEnergy = 0;

  private tmpEuler = new THREE.Euler(0, 0, 0, 'XYZ');
  private tmpQWorld = new THREE.Quaternion();
  private tmpQLocal = new THREE.Quaternion();

  constructor(private readonly bones: Record<string, THREE.Bone>) {
    // Capture exact rest-pose local AND world quaternions once
    const first = Object.values(bones)[0];
    if (first) first.parent?.updateMatrixWorld(true);
    for (const [name, bone] of Object.entries(bones)) {
      this.restQuats.set(name, bone.quaternion.clone());
      const wq = new THREE.Quaternion();
      bone.getWorldQuaternion(wq);
      this.restWorldQuats.set(name, wq);
      this.restWorldInv.set(name, wq.clone().invert());
      this.curRots.set(name, { x: 0, y: 0, z: 0 });
    }
  }

  triggerGesture(id: GestureId, durationSec?: number): void {
    this.activeGesture = id;
    this.gestureElapsed = 0;
    const defaults: Record<GestureId, number> = {
      idle: 1.0,
      greeting_wave: 2.8,
      present_open_palm: 3.4,
      explain_small_hand: 3.6,
      emphasize_point: 2.8,
      confirm_nod: 2.0,
      deny_shake: 1.8,
      thinking_glance: 2.0,
      thanks_hand_chest: 3.0,
      farewell_wave: 2.8,
    };
    this.gestureDuration = durationSec ?? defaults[id] ?? 2.4;
  }

  setSpeechEnergy(energy: number): void {
    this.speechEnergy = Math.max(0, Math.min(1, energy));
  }

  get currentGesture(): GestureId {
    return this.activeGesture;
  }

  update(dt: number, state: RuntimeState, _eulerHelper?: unknown, _quatHelper?: unknown): void {
    this.clock += dt;
    this.gestureElapsed += dt;
    if (this.activeGesture !== 'idle' && this.gestureElapsed >= this.gestureDuration) {
      this.activeGesture = state === 'speaking' ? 'explain_small_hand' : 'idle';
      this.gestureElapsed = 0;
      this.gestureDuration = state === 'speaking' ? 3.4 : 1.0;
    }

    const t = this.clock;
    const g = this.activeGesture;
    const gp = Math.min(1, this.gestureElapsed / Math.max(0.1, this.gestureDuration));
    const env =
      g === 'idle'
        ? 0
        : gp < 0.16
          ? Math.sin((gp / 0.16) * (Math.PI / 2))
          : gp > 0.78
            ? Math.sin(((1 - gp) / 0.22) * (Math.PI / 2))
            : 1;

    const breath = Math.sin(t * 1.45);
    const speakBoost = state === 'speaking' ? 0.35 + this.speechEnergy * 0.65 : 0;

    // Neutral poised presenter base pose (elbows lightly forward, arms softly open)
    const target: Record<string, BoneRot> = {
      Spine: { x: breath * 0.012, y: Math.sin(t * 0.42) * 0.018, z: Math.sin(t * 0.35) * 0.008 },
      Chest: { x: breath * 0.016 - speakBoost * 0.015, y: Math.sin(t * 0.55) * 0.025, z: Math.cos(t * 0.38) * 0.01 },
      Neck: { x: Math.sin(t * 0.7) * 0.016, y: Math.sin(t * 0.5) * 0.024, z: Math.sin(t * 0.4) * 0.012 },
      Head: {
        x: Math.sin(t * 1.15) * 0.020 + speakBoost * Math.sin(t * 5.2) * 0.038,
        y: Math.sin(t * 0.68) * 0.045 + speakBoost * Math.sin(t * 2.4) * 0.030,
        z: Math.sin(t * 0.52) * 0.026 + (state === 'listening' ? 0.075 : 0),
      },
      UpperArm_R: { x: -0.18 - speakBoost * 0.18, y: 0.0, z: -0.06 },
      Forearm_R: { x: -0.35 - speakBoost * 0.32 + Math.sin(t * 2.6) * speakBoost * 0.09, y: 0.0, z: 0.08 },
      Hand_R: { x: Math.sin(t * 3.1) * speakBoost * 0.08, y: 0.0, z: 0.0 },
      UpperArm_L: { x: -0.18 - speakBoost * 0.16, y: 0.0, z: 0.06 },
      Forearm_L: { x: -0.32 - speakBoost * 0.28 + Math.cos(t * 2.3) * speakBoost * 0.08, y: 0.0, z: -0.08 },
      Hand_L: { x: Math.cos(t * 2.8) * speakBoost * 0.08, y: 0.0, z: 0.0 },
    };

    // World-space anatomical choreography matching 05_gestures.png!
    if (g === 'greeting_wave' || g === 'farewell_wave') {
      const wave = Math.sin(this.gestureElapsed * 8.2) * 0.26;
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.58, env), y: 0, z: lerp(target.UpperArm_R.z, -0.78, env) };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -1.05, env), y: 0, z: lerp(target.Forearm_R.z, -0.35 + wave, env) };
      target.Hand_R = { x: -0.18 * env, y: 0.12 * env, z: wave * 0.9 * env };
      target.Head.z += 0.055 * env;
      target.Head.y -= 0.04 * env;
    } else if (g === 'present_open_palm') {
      // Friendly sweeping presentation with LEFT open palm forward-outward
      target.UpperArm_L = { x: lerp(target.UpperArm_L.x, -0.62, env), y: 0, z: lerp(target.UpperArm_L.z, 0.34, env) };
      target.Forearm_L = { x: lerp(target.Forearm_L.x, -0.72, env), y: 0, z: lerp(target.Forearm_L.z, -0.12, env) };
      target.Hand_L = { x: -0.22 * env, y: 0.45 * env, z: 0 };
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.32, env), y: 0, z: -0.12 * env };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -0.62, env), y: 0, z: 0.25 * env };
      target.Chest.y += 0.055 * env;
      target.Head.y += 0.04 * env;
    } else if (g === 'explain_small_hand') {
      // Balanced conversational two-hand explanation in front of torso
      const sway = Math.sin(this.gestureElapsed * 3.4);
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.46, env), y: 0, z: -0.14 * env };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -0.88 + sway * 0.12, env), y: 0, z: 0.22 * env };
      target.Hand_R = { x: -0.18 * env + sway * 0.08, y: -0.25 * env, z: 0 };
      target.UpperArm_L = { x: lerp(target.UpperArm_L.x, -0.44, env), y: 0, z: 0.14 * env };
      target.Forearm_L = { x: lerp(target.Forearm_L.x, -0.84 - sway * 0.10, env), y: 0, z: -0.22 * env };
      target.Hand_L = { x: -0.16 * env - sway * 0.08, y: 0.25 * env, z: 0 };
    } else if (g === 'emphasize_point') {
      // Confident emphasis gesture raising right forearm cleanly
      const beat = Math.sin(this.gestureElapsed * 4.5) * 0.10;
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.66, env), y: 0, z: -0.24 * env };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -0.82 + beat, env), y: 0, z: -0.10 * env };
      target.Hand_R = { x: -0.25 * env, y: 0, z: 0 };
      target.Head.x += 0.05 * env + beat * 0.30;
    } else if (g === 'confirm_nod') {
      target.Head.x += Math.sin(this.gestureElapsed * 7.0) * 0.12 * env;
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.42, env), y: 0, z: -0.14 * env };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -0.86, env), y: 0, z: 0.20 * env };
      target.Chest.x += 0.025 * env;
    } else if (g === 'deny_shake') {
      target.Head.y += Math.sin(this.gestureElapsed * 8.8) * 0.14 * env;
    } else if (g === 'thinking_glance') {
      target.Head.x -= 0.05 * env;
      target.Head.y += 0.10 * env;
      target.Head.z += 0.05 * env;
    } else if (g === 'thanks_hand_chest') {
      // Warm appreciative hand toward chest
      target.UpperArm_R = { x: lerp(target.UpperArm_R.x, -0.48, env), y: 0, z: -0.05 * env };
      target.Forearm_R = { x: lerp(target.Forearm_R.x, -1.12, env), y: 0, z: 0.62 * env };
      target.Hand_R = { x: 0.08 * env, y: -0.25 * env, z: 0.12 * env };
      target.Head.x += 0.07 * env;
      target.Chest.x += 0.025 * env;
    }

    // Subtle micro eye saccades returning toward viewer
    this.nextSaccade -= dt;
    if (this.nextSaccade <= 0) {
      this.nextSaccade = 1.6 + Math.random() * 2.8;
      this.eyeTarget =
        g === 'thinking_glance'
          ? { x: -0.08, y: 0.08 }
          : { x: (Math.random() - 0.5) * 0.06, y: (Math.random() - 0.5) * 0.035 };
    }
    this.eyeCurrent.x = lerp(this.eyeCurrent.x, this.eyeTarget.x, Math.min(1, dt * 8));
    this.eyeCurrent.y = lerp(this.eyeCurrent.y, this.eyeTarget.y, Math.min(1, dt * 8));
    target.Eye_L = { x: this.eyeCurrent.x, y: this.eyeCurrent.y, z: 0 };
    target.Eye_R = { x: this.eyeCurrent.x, y: this.eyeCurrent.y, z: 0 };

    // Apply damped world-space delta quaternion cleanly into each bone's rest frame
    const smooth = 1 - Math.exp(-dt * 9.5);
    for (const [name, bone] of Object.entries(this.bones)) {
      const rest = this.restQuats.get(name);
      const wq = this.restWorldQuats.get(name);
      const wqi = this.restWorldInv.get(name);
      const cur = this.curRots.get(name) ?? { ...ZERO };
      const dst = target[name] ?? ZERO;
      if (!rest || !wq || !wqi) continue;
      cur.x = lerp(cur.x, dst.x, smooth);
      cur.y = lerp(cur.y, dst.y, smooth);
      cur.z = lerp(cur.z, dst.z, smooth);
      this.curRots.set(name, cur);

      this.tmpEuler.set(cur.x, cur.y, cur.z, 'XYZ');
      this.tmpQWorld.setFromEuler(this.tmpEuler);
      // qLocalDelta = qRestWorld^-1 * qWorldDelta * qRestWorld
      this.tmpQLocal.copy(wqi).multiply(this.tmpQWorld).multiply(wq);
      bone.quaternion.copy(rest).multiply(this.tmpQLocal);
    }
  }
}
