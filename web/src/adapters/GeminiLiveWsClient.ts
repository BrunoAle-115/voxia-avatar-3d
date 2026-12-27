import { base64ToInt16, pcm16ToFloat32 } from '../audio/PcmCodec';
import type { GeminiLiveBridge } from './GeminiLiveBridge';
import { StreamingAligner } from '../lipsync/StreamingAligner';

export interface GeminiLiveCallbacks {
  onStatus: (status: string, connected: boolean) => void;
  onTranscript: (role: 'user' | 'assistant', text: string, final?: boolean) => void;
  onGestureHint?: (gesture: string) => void;
  onExpressionHint?: (expression: string) => void;
  onError: (message: string) => void;
}

const VOXIA_SYSTEM_PROMPT =
  'Eres VoxIA, la asistente virtual corporativa de VoxTi Labs (iaxti.cl y sentry.voxtilabs.cl). ' +
  'Hablas en español chileno neutro, cálido, profesional, claro y cercano. ' +
  'Tus respuestas deben ser concisas (2 a 3 frases) para conversación fluida en tiempo real.';

function inferGestureAndExpression(text: string): { gesture?: string; expression?: string } {
  const t = text.toLowerCase();
  if (/\b(hola|bienvenid|buen día|buenas tardes|buenos días)\b/.test(t)) return { gesture: 'greeting_wave', expression: 'warm_smile' };
  if (/\b(gracias|un gusto|encantad|placer|adiós|hasta pronto|chao)\b/.test(t)) return { gesture: 'thanks_hand_chest', expression: 'grateful' };
  if (/\b(iaxti|sentrycore|solución|soluciones|plataforma|presento)\b/.test(t)) return { gesture: 'present_open_palm', expression: 'excited' };
  if (/\b(sí|claro|perfecto|exacto|por supuesto|confirmo)\b/.test(t)) return { gesture: 'confirm_nod', expression: 'confident' };
  if (/\b(no |disculp|lament|perdón|error)\b/.test(t)) return { gesture: 'deny_shake', expression: 'empathetic' };
  if (/\b(importante|clave|recuerda|primero|control|resultado)\b/.test(t)) return { gesture: 'emphasize_point', expression: 'focused' };
  return { gesture: 'explain_small_hand', expression: 'friendly' };
}

/**
 * Browser WebSocket client for Gemini Live `BidiGenerateContent`.
 * Receives 24 kHz PCM16 audio + `outputTranscription` deltas, aligns phonemes
 * in real time via StreamingAligner, and dispatches synchronized chunks to
 * GeminiLiveBridge (AudioContext master clock).
 */
export class GeminiLiveWsClient {
  private ws: WebSocket | null = null;
  private aligner = new StreamingAligner();
  private chunkCounter = 0;
  private assistantTurnText = '';
  private lastGestureHint = '';
  private lastGestureHintAt = 0;
  private msgQueue: Promise<void> = Promise.resolve();
  private micStream: MediaStream | null = null;
  private micCtx: AudioContext | null = null;
  private micProcessor: ScriptProcessorNode | null = null;
  private isListening = false;

  constructor(
    private readonly bridge: GeminiLiveBridge,
    private readonly cb: GeminiLiveCallbacks,
  ) {}

  private parseSampleRate(mimeType: string): number {
    const m = /rate\s*=\s*(\d+)/i.exec(mimeType);
    const rate = m ? Number(m[1]) : 24000;
    return Number.isFinite(rate) && rate >= 8000 && rate <= 96000 ? rate : 24000;
  }

  private downsampleTo16k(input: Float32Array, srcRate: number): Int16Array {
    if (srcRate === 16000) {
      const out = new Int16Array(input.length);
      for (let i = 0; i < input.length; i++) {
        const s = Math.max(-1, Math.min(1, input[i]));
        out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      return out;
    }
    const ratio = srcRate / 16000;
    const outLen = Math.max(1, Math.floor(input.length / ratio));
    const out = new Int16Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(input.length, Math.max(start + 1, Math.floor((i + 1) * ratio)));
      let sum = 0;
      for (let j = start; j < end; j++) sum += input[j];
      const s = Math.max(-1, Math.min(1, sum / (end - start)));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }

  get connected(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  get listening(): boolean {
    return this.isListening;
  }

  async connect(apiKey: string, model = 'models/gemini-2.5-flash-native-audio-latest', voiceName = 'Aoede'): Promise<void> {
    if (!apiKey) throw new Error('Se requiere GEMINI_API_KEY para conectar a Gemini Live.');
    this.disconnect();

    const url =
      'wss://generativelanguage.googleapis.com/ws/' +
      `google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key=${encodeURIComponent(apiKey)}`;

    this.cb.onStatus('Conectando a Gemini Live…', false);

    await new Promise<void>((resolve, reject) => {
      const ws = new WebSocket(url);
      this.ws = ws;
      let settled = false;

      const timer = window.setTimeout(() => {
        if (!settled) {
          settled = true;
          ws.close();
          reject(new Error('Tiempo de espera agotado al conectar con Gemini Live.'));
        }
      }, 15000);

      ws.onopen = () => {
        ws.send(
          JSON.stringify({
            setup: {
              model,
              generationConfig: {
                responseModalities: ['AUDIO'],
                speechConfig: {
                  voiceConfig: {
                    prebuiltVoiceConfig: { voiceName },
                  },
                },
              },
              systemInstruction: {
                parts: [{ text: VOXIA_SYSTEM_PROMPT }],
              },
              outputAudioTranscription: {},
            },
          }),
        );
      };

      ws.onmessage = (evt) => {
        // Serialize async Blob reads so audio chunks always play in strict server order
        this.msgQueue = this.msgQueue
          .then(async () => {
            if (this.ws !== ws) return;
            const rawText = evt.data instanceof Blob ? await evt.data.text() : String(evt.data);
            let msg: Record<string, any>;
            try {
              msg = JSON.parse(rawText);
            } catch {
              return;
            }

            if (msg.setupComplete && !settled) {
              settled = true;
              window.clearTimeout(timer);
              this.cb.onStatus('Conectado · Gemini Live', true);
              resolve();
              return;
            }

            const sc = msg.serverContent;
            if (!sc) return;

            if (sc.interrupted) {
              this.aligner.reset();
              this.assistantTurnText = '';
              this.lastGestureHint = '';
              this.bridge.onBargeIn();
              return;
            }

            const ot = sc.outputTranscription;
            if (ot?.text) {
              this.aligner.pushTranscriptDelta(ot.text);
              this.assistantTurnText += ot.text;
              this.cb.onTranscript('assistant', this.assistantTurnText, false);
              // Evaluate gesture hints against the rolling turn window with cooldown
              const windowText = this.assistantTurnText.slice(-140);
              const hint = inferGestureAndExpression(windowText);
              const nowMs = performance.now();
              if (hint.gesture && (hint.gesture !== this.lastGestureHint || nowMs - this.lastGestureHintAt > 3200)) {
                this.lastGestureHint = hint.gesture;
                this.lastGestureHintAt = nowMs;
                this.cb.onGestureHint?.(hint.gesture);
              }
              if (hint.expression) this.cb.onExpressionHint?.(hint.expression);
            }

            const parts = sc.modelTurn?.parts ?? [];
            for (const part of parts) {
              const inline = part?.inlineData;
              const mime = String(inline?.mimeType ?? '');
              if (!inline?.data || !mime.startsWith('audio/')) continue;

              const sampleRate = this.parseSampleRate(mime);
              const pcm16 = base64ToInt16(inline.data);
              const pcm = pcm16ToFloat32(pcm16);
              const id = `live-${++this.chunkCounter}`;
              const { events } = this.aligner.alignChunk(id, pcm, sampleRate);
              await this.bridge.onAudioChunk({
                id,
                sampleRate,
                channels: 1,
                pcm,
                alignment: events,
              });
            }

            if (sc.turnComplete) {
              this.aligner.flushPendingText();
              this.cb.onTranscript('assistant', this.assistantTurnText, true);
              this.assistantTurnText = '';
              this.lastGestureHint = '';
              this.aligner.reset();
              this.bridge.onTurnComplete();
            }
          })
          .catch((err) => {
            this.cb.onError(err instanceof Error ? err.message : 'Error procesando mensaje de Gemini Live.');
          });
      };

      ws.onerror = () => {
        if (!settled) {
          settled = true;
          window.clearTimeout(timer);
          reject(new Error('Error de WebSocket con Gemini Live.'));
        }
        this.cb.onError('Error de conexión con Gemini Live.');
      };

      ws.onclose = (ev) => {
        window.clearTimeout(timer);
        this.stopMicrophone();
        this.ws = null;
        this.cb.onStatus('Desconectado', false);
        if (!settled) {
          settled = true;
          reject(new Error(`Gemini Live cerró la conexión (${ev.code}).`));
        }
      };
    });
  }

  sendText(text: string): void {
    const trimmed = text.trim();
    if (!trimmed || !this.connected || !this.ws) return;
    // Interrupt any currently speaking output for snappy conversational feel
    this.bridge.onBargeIn();
    this.aligner.reset();
    this.assistantTurnText = '';
    this.cb.onTranscript('user', trimmed, true);
    this.ws.send(
      JSON.stringify({
        clientContent: {
          turns: [{ role: 'user', parts: [{ text: trimmed }] }],
          turnComplete: true,
        },
      }),
    );
  }

  async toggleMicrophone(): Promise<boolean> {
    if (this.isListening) {
      this.stopMicrophone();
      return false;
    }
    if (!this.connected) throw new Error('Primero conecta a Gemini Live.');
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { sampleRate: 16000, channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.micStream = stream;
    let ctx: AudioContext;
    try {
      ctx = new AudioContext({ sampleRate: 16000 });
    } catch {
      ctx = new AudioContext();
    }
    this.micCtx = ctx;
    const src = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    this.micProcessor = proc;
    proc.onaudioprocess = (e) => {
      if (!this.connected || !this.ws) return;
      const input = e.inputBuffer.getChannelData(0);
      const pcm16 = this.downsampleTo16k(input, ctx.sampleRate);
      const bytes = new Uint8Array(pcm16.buffer);
      let bin = '';
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      this.ws.send(
        JSON.stringify({
          realtimeInput: {
            audio: {
              mimeType: 'audio/pcm;rate=16000',
              data: btoa(bin),
            },
          },
        }),
      );
    };
    src.connect(proc);
    proc.connect(ctx.destination);
    this.isListening = true;
    return true;
  }

  stopMicrophone(): void {
    this.micProcessor?.disconnect();
    this.micProcessor = null;
    this.micCtx?.close().catch(() => {});
    this.micCtx = null;
    this.micStream?.getTracks().forEach((t) => t.stop());
    this.micStream = null;
    this.isListening = false;
  }

  disconnect(): void {
    this.stopMicrophone();
    this.bridge.onBargeIn();
    if (this.ws) {
      try { this.ws.close(); } catch { /* ignore */ }
      this.ws = null;
    }
    this.aligner.reset();
    this.assistantTurnText = '';
    this.lastGestureHint = '';
    this.cb.onStatus('Desconectado', false);
  }
}
