import './style.css';
import * as THREE from 'three';
import { WebAudioClock } from './audio/AudioClock';
import { StreamingAudioPlayer } from './audio/StreamingAudioPlayer';
import { BlendshapeMixer } from './facial/BlendshapeMixer';
import { FacialAnimator } from './facial/FacialAnimator';
import { VisemeScheduler } from './facial/VisemeScheduler';
import { GeminiLiveBridge } from './adapters/GeminiLiveBridge';
import { GeminiLiveWsClient } from './adapters/GeminiLiveWsClient';
import { BodyGestureController, type GestureId } from './animation/BodyGestureController';
import { loadVoxIA } from './avatar/loadAvatar';
import { VoxIAScene, type CameraPreset } from './scene/VoxIAScene';
import type { TimedViseme } from './types';

interface PromoCue {
  id: string;
  startSec: number;
  endSec: number;
  subtitle: string;
  tag: string;
  expression: string;
  gesture: GestureId;
}

interface PromoTimeline {
  durationSec: number;
  envelopeStepSec: number;
  envelope: number[];
  cues: PromoCue[];
  visemes: TimedViseme[];
}

declare global {
  interface Window {
    __voxiaReady?: boolean;
    __voxiaPromoDuration?: number;
    __voxiaRenderAt?: (timeSec: number) => void;
    __voxiaErrors?: string[];
  }
}

window.__voxiaErrors = [];
window.addEventListener('error', (e) => window.__voxiaErrors?.push(e.message));

const params = new URLSearchParams(window.location.search);
const isPromoMode = params.get('mode') === 'promo';
if (isPromoMode) {
  document.body.classList.add('mode-promo');
}

const viewport = document.getElementById('viewport')!;
const statusPill = document.getElementById('status-pill')!;
const connLabel = document.getElementById('conn-label')!;
const btnConnect = document.getElementById('btn-connect') as HTMLButtonElement;
const btnMic = document.getElementById('btn-mic') as HTMLButtonElement;
const chatForm = document.getElementById('chat-form') as HTMLFormElement;
const chatInput = document.getElementById('chat-input') as HTMLInputElement;
const btnSend = document.getElementById('btn-send') as HTMLButtonElement;
const transcriptBox = document.getElementById('transcript-box')!;
const btnPromoPlay = document.getElementById('btn-promo-play') as HTMLButtonElement;
const btnPromoStop = document.getElementById('btn-promo-stop') as HTMLButtonElement;
const promoOverlay = document.getElementById('promo-overlay')!;
const promoTag = document.getElementById('promo-tag')!;
const promoSubtitle = document.getElementById('promo-subtitle')!;
const promoEqBars = Array.from(document.querySelectorAll<HTMLElement>('#promo-eq span'));
const teleVisemes = document.getElementById('tele-visemes')!;
const teleMorphs = document.getElementById('tele-morphs')!;
const teleFps = document.getElementById('tele-fps')!;
const teleGesture = document.getElementById('tele-gesture')!;

const scene = new VoxIAScene(viewport);
const audioCtx = new AudioContext();
const clock = new WebAudioClock(audioCtx);
const player = new StreamingAudioPlayer(audioCtx, 0.05);
const mixer = new BlendshapeMixer();
const scheduler = new VisemeScheduler(clock, 0.032, 0.055);
const facial = new FacialAnimator(mixer, scheduler, 21);
facial.setExpression('warm_smile');

let gestures: BodyGestureController | null = null;
let useSmoothPreset = false;
let promoData: PromoTimeline | null = null;
let promoAudioSource: AudioBufferSourceNode | null = null;
let promoStartAudioSec = 0;
let promoActive = false;
let activeCueId = '';

const bridge = new GeminiLiveBridge(
  player,
  scheduler,
  (speaking) => {
    facial.setState(speaking ? 'speaking' : 'idle');
    if (speaking) {
      statusPill.textContent = 'Hablando…';
      statusPill.dataset.state = 'speaking';
    }
  },
);

function appendTranscript(role: 'user' | 'assistant', text: string, final = true): void {
  const cls = role === 'user' ? 'msg-user' : 'msg-assistant';
  const last = transcriptBox.lastElementChild;
  if (role === 'assistant' && last?.classList.contains('msg-assistant-live')) {
    last.textContent = `VoxIA: ${text}`;
    if (final) last.classList.remove('msg-assistant-live');
  } else {
    const p = document.createElement('p');
    p.className = role === 'assistant' && !final ? `${cls} msg-assistant-live` : cls;
    p.textContent = role === 'user' ? `Tú: ${text}` : `VoxIA: ${text}`;
    transcriptBox.appendChild(p);
  }
  transcriptBox.scrollTop = transcriptBox.scrollHeight;
}

const liveClient = new GeminiLiveWsClient(bridge, {
  onStatus(status, connected) {
    connLabel.textContent = status;
    statusPill.textContent = connected ? 'Gemini Live activo' : 'Listo';
    statusPill.dataset.state = connected ? 'live' : 'idle';
    btnConnect.textContent = connected ? 'Desconectar' : 'Conectar';
    btnMic.disabled = !connected;
    chatInput.disabled = !connected;
    btnSend.disabled = !connected;
  },
  onTranscript: appendTranscript,
  onGestureHint(g) {
    gestures?.triggerGesture(g as GestureId);
  },
  onExpressionHint(expr) {
    facial.setExpression(expr);
  },
  onError(msg) {
    connLabel.textContent = msg;
    statusPill.textContent = 'Error de conexión';
    statusPill.dataset.state = 'idle';
  },
});

function sampleEnvelope(data: PromoTimeline, t: number): number {
  const idx = Math.floor(t / data.envelopeStepSec);
  if (idx < 0 || idx >= data.envelope.length) return 0;
  return data.envelope[idx];
}

function updatePromoUi(data: PromoTimeline, t: number): void {
  const cue = data.cues.find((c) => t >= c.startSec - 0.15 && t <= c.endSec + 0.35);
  if (cue) {
    promoOverlay.classList.remove('hidden');
    promoTag.textContent = cue.tag;
    promoSubtitle.textContent = cue.subtitle;
    if (cue.id !== activeCueId) {
      activeCueId = cue.id;
      facial.setExpression(cue.expression);
      gestures?.triggerGesture(cue.gesture, Math.max(1.8, cue.endSec - cue.startSec));
    }
  } else if (t > data.durationSec - 0.15) {
    promoOverlay.classList.add('hidden');
  }
  const e = sampleEnvelope(data, t);
  gestures?.setSpeechEnergy(e);
  promoEqBars.forEach((bar, i) => {
    const wave = 0.55 + 0.45 * Math.sin(t * 14 + i * 1.3);
    bar.style.height = `${Math.round(3 + e * wave * 12)}px`;
  });
}

function stopPromo(): void {
  if (promoAudioSource) {
    try { promoAudioSource.stop(); } catch { /* already ended */ }
    promoAudioSource = null;
  }
  promoActive = false;
  activeCueId = '';
  scheduler.clear();
  facial.setState('idle');
  facial.setExpression('warm_smile');
  gestures?.setSpeechEnergy(0);
  promoOverlay.classList.add('hidden');
  statusPill.textContent = liveClient.connected ? 'Gemini Live activo' : 'Listo';
  statusPill.dataset.state = liveClient.connected ? 'live' : 'idle';
}

async function playPromo(): Promise<void> {
  if (!promoData) return;
  stopPromo();
  await audioCtx.resume();
  const res = await fetch('/demo/voxti_promo_es.wav');
  const buf = await audioCtx.decodeAudioData(await res.arrayBuffer());
  const src = audioCtx.createBufferSource();
  src.buffer = buf;
  src.connect(audioCtx.destination);
  promoStartAudioSec = audioCtx.currentTime + 0.08;
  scheduler.schedule(promoStartAudioSec, promoData.visemes, 'promo');
  facial.setState('speaking');
  statusPill.textContent = 'Reproduciendo promo';
  statusPill.dataset.state = 'speaking';
  promoActive = true;
  promoAudioSource = src;
  src.onended = () => {
    if (promoActive) stopPromo();
  };
  src.start(promoStartAudioSec);
}

// Wire interactive controls
btnConnect.addEventListener('click', async () => {
  if (liveClient.connected) {
    liveClient.disconnect();
    return;
  }
  await audioCtx.resume();
  try {
    const res = await fetch('/api/runtime-config');
    const cfg = await res.json();
    let apiKey = cfg.geminiApiKey ?? '';
    if (!apiKey) {
      apiKey = window.prompt('Ingresa tu GEMINI_API_KEY (se mantiene solo en tu navegador):', '') ?? '';
    }
    if (!apiKey) return;
    await liveClient.connect(apiKey, cfg.model, cfg.voiceName);
  } catch (err) {
    connLabel.textContent = err instanceof Error ? err.message : 'No se pudo conectar';
  }
});

btnMic.addEventListener('click', async () => {
  try {
    const on = await liveClient.toggleMicrophone();
    btnMic.textContent = on ? 'Silenciar mic' : 'Micrófono';
    statusPill.textContent = on ? 'Escuchando…' : 'Gemini Live activo';
    facial.setState(on ? 'listening' : 'idle');
  } catch (err) {
    connLabel.textContent = err instanceof Error ? err.message : 'Error de micrófono';
  }
});

chatForm.addEventListener('submit', (e) => {
  e.preventDefault();
  const txt = chatInput.value.trim();
  if (!txt) return;
  chatInput.value = '';
  liveClient.sendText(txt);
});

btnPromoPlay.addEventListener('click', () => { void playPromo(); });
btnPromoStop.addEventListener('click', stopPromo);

document.getElementById('cam-presets')?.addEventListener('click', (e) => {
  const btn = (e.target as HTMLElement).closest<HTMLButtonElement>('[data-cam]');
  if (!btn) return;
  document.querySelectorAll('#cam-presets .chip').forEach((c) => c.classList.remove('active'));
  btn.classList.add('active');
  useSmoothPreset = true;
  scene.setPreset(btn.dataset.cam as CameraPreset);
});

document.getElementById('gesture-buttons')?.addEventListener('click', (e) => {
  const btn = (e.target as HTMLElement).closest<HTMLButtonElement>('[data-gesture]');
  if (!btn) return;
  gestures?.triggerGesture(btn.dataset.gesture as GestureId);
});

document.getElementById('expression-buttons')?.addEventListener('click', (e) => {
  const btn = (e.target as HTMLElement).closest<HTMLButtonElement>('[data-expr]');
  if (!btn) return;
  document.querySelectorAll('#expression-buttons .chip').forEach((c) => c.classList.remove('active'));
  btn.classList.add('active');
  facial.setExpression(btn.dataset.expr ?? 'neutral');
});

scene.controls.addEventListener('start', () => {
  useSmoothPreset = false;
});

// Boot avatar & promo timeline
async function init(): Promise<void> {
  const [avatar, promoRes] = await Promise.all([
    loadVoxIA('/models/voxia_avatar.glb'),
    fetch('/demo/voxti_promo_visemes.json'),
  ]);
  scene.scene.add(avatar.root);

  for (const m of avatar.morphMeshes) {
    mixer.bindMesh({
      name: m.name,
      dictionary: m.morphTargetDictionary!,
      influences: m.morphTargetInfluences!,
    });
  }
  gestures = new BodyGestureController(avatar.bones);
  teleMorphs.textContent = String(avatar.morphNames.length);

  if (promoRes.ok) {
    promoData = (await promoRes.json()) as PromoTimeline;
    window.__voxiaPromoDuration = promoData.durationSec;
  }

  scene.setPreset('bust', true);
  statusPill.textContent = 'Listo';
  statusPill.dataset.state = 'idle';

  // Deterministic frame-accurate stepper for broadcast promo video capture!
  let deterministicMode = false;
  let lastDetSec = 0;
  window.__voxiaRenderAt = (timeSec: number) => {
    if (!promoData || !gestures) return;
    if (!deterministicMode) {
      deterministicMode = true;
      scheduler.clear();
      scheduler.schedule(0, promoData.visemes, 'promo');
      facial.setState('speaking');
      activeCueId = '';
    }
    // Always rebuild events ahead if seeking backwards
    if (timeSec < lastDetSec - 0.01) {
      scheduler.clear();
      scheduler.schedule(0, promoData.visemes, 'promo');
      activeCueId = '';
    }
    const dt = Math.max(0.001, Math.min(0.1, timeSec - lastDetSec || 1 / 30));
    lastDetSec = timeSec;
    updatePromoUi(promoData, timeSec);
    const e = sampleEnvelope(promoData, timeSec);
    facial.update(dt, timeSec);
    gestures.update(dt, 'speaking', THREE.Euler, new THREE.Quaternion());
    scene.setCinematicDrift(timeSec, true);
    scene.updateAndRender(dt, false, e);
  };

  window.__voxiaReady = true;

  // Normal interactive RAF loop (paused automatically once deterministic stepper starts)
  let prev = performance.now();
  let fpsFrames = 0;
  let fpsTimer = prev;
  const tick = (now: number) => {
    requestAnimationFrame(tick);
    if (deterministicMode) return;
    const dt = Math.min(0.05, Math.max(0.001, (now - prev) / 1000));
    prev = now;

    let energy = 0;
    if (promoActive && promoData) {
      const t = audioCtx.currentTime - promoStartAudioSec;
      energy = sampleEnvelope(promoData, t);
      updatePromoUi(promoData, t);
    } else if (facial.state === 'speaking' && scheduler.pendingCount === 0 && audioCtx.currentTime > player.scheduledEnd + 0.15) {
      facial.setState('idle');
      gestures?.setSpeechEnergy(0);
      statusPill.textContent = liveClient.connected ? 'Gemini Live activo' : 'Listo';
      statusPill.dataset.state = liveClient.connected ? 'live' : 'idle';
    }

    facial.update(dt);
    gestures?.update(dt, facial.state, THREE.Euler, new THREE.Quaternion());
    scene.updateAndRender(dt, useSmoothPreset, energy);

    teleVisemes.textContent = String(scheduler.pendingCount);
    teleGesture.textContent = gestures?.currentGesture ?? 'idle';
    fpsFrames++;
    if (now - fpsTimer >= 500) {
      teleFps.textContent = String(Math.round((fpsFrames * 1000) / (now - fpsTimer)));
      fpsFrames = 0;
      fpsTimer = now;
    }
  };
  requestAnimationFrame(tick);
}

init().catch((err) => {
  console.error(err);
  statusPill.textContent = 'Error cargando modelo';
  window.__voxiaErrors?.push(String(err));
});
