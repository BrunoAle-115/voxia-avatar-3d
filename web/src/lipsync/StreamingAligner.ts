import type { TimedViseme, VisemeId } from '../types';
import { textToVisemes, VISEME_RELATIVE_WEIGHT, VOWEL_VISEMES } from './SpanishG2P';

/**
 * Hybrid streaming phoneme/viseme aligner for Gemini Live audio + transcript deltas.
 *
 * Gemini Live streams 24 kHz PCM16 audio chunks asynchronously alongside
 * `outputTranscription` text fragments that do NOT include phoneme timestamps.
 * This aligner:
 *   1. Measures real acoustic RMS envelope & voiced regions on each PCM chunk.
 *   2. Draws phonemes from the pending transcript queue (SpanishG2P).
 *   3. Maps phonemes cleanly onto voiced audio frames (silence stays REST!).
 *   4. Scales vowel openness proportionally to real local vocal energy.
 *   5. Falls back gracefully to articulated energy-based vowel motion when
 *      audio arrives slightly before the matching transcript delta, and marks
 *      confidence accurately for debug telemetry.
 */
export class StreamingAligner {
  private pendingVisemes: VisemeId[] = [];
  private lastTranscriptText = '';
  private avgRms = 0.08;

  reset(): void {
    this.pendingVisemes = [];
    this.lastTranscriptText = '';
    this.avgRms = 0.08;
  }

  /** Feed newly arrived Gemini Live `outputTranscription` delta text. */
  pushTranscriptDelta(text: string): void {
    if (!text) return;
    this.lastTranscriptText += text;
    // Wait lightly on mid-word fragments or consume words + trailing chars cleanly
    const vis = textToVisemes(text);
    this.pendingVisemes.push(...vis);
  }

  /** Align a single incoming PCM float32 audio chunk into chunk-relative TimedViseme[]. */
  alignChunk(chunkId: string, pcm: Float32Array, sampleRate: number): { events: TimedViseme[]; confidence: number } {
    const durSec = pcm.length / Math.max(1, sampleRate);
    if (durSec <= 0.005) return { events: [], confidence: 0 };

    // Compute 12 ms frame RMS envelope
    const frameSec = 0.012;
    const hop = Math.max(1, Math.floor(sampleRate * frameSec));
    const nFrames = Math.max(1, Math.floor(pcm.length / hop));
    const rms = new Float32Array(nFrames);
    let maxFrameRms = 0;

    for (let f = 0; f < nFrames; f++) {
      let sum = 0;
      const start = f * hop;
      const end = Math.min(pcm.length, start + hop);
      for (let i = start; i < end; i++) sum += pcm[i] * pcm[i];
      const v = Math.sqrt(sum / Math.max(1, end - start));
      rms[f] = v;
      if (v > maxFrameRms) maxFrameRms = v;
    }

    // Track adaptive speech loudness baseline
    if (maxFrameRms > 0.015) {
      this.avgRms = this.avgRms * 0.78 + maxFrameRms * 0.22;
    }
    const thresh = Math.max(0.012, this.avgRms * 0.14);

    // Find contiguous voiced intervals
    const intervals: Array<[number, number]> = [];
    let s = -1;
    for (let f = 0; f < nFrames; f++) {
      if (rms[f] >= thresh) {
        if (s === -1) s = f;
      } else if (s !== -1) {
        intervals.push([s, f]);
        s = -1;
      }
    }
    if (s !== -1) intervals.push([s, nFrames]);

    if (intervals.length === 0) {
      return {
        events: [{ viseme: 'REST', startOffsetSec: 0, durationSec: durSec, weight: 0.9, confidence: 0.95, audioChunkId: chunkId }],
        confidence: 0.95,
      };
    }

    const totalVoicedSec = intervals.reduce((acc, [a, b]) => acc + (b - a) * frameSec, 0);
    // Estimate how many phonemes naturally fit this chunk (~11.5 phonemes/sec Spanish speech)
    const targetCount = Math.max(1, Math.round(totalVoicedSec * 11.5));

    let chosen: VisemeId[];
    let confidence: number;
    if (this.pendingVisemes.length > 0) {
      const take = Math.min(this.pendingVisemes.length, Math.max(targetCount, 1));
      chosen = this.pendingVisemes.splice(0, take);
      confidence = 0.86;
    } else {
      // Transcript hasn't arrived yet: generate restrained energy-modulated vowel fallback
      // clearly flagged with lower confidence (0.45) so telemetry stays honest!
      const meanE = maxFrameRms / Math.max(0.05, this.avgRms);
      const fallbackPool: VisemeId[] = meanE > 0.72 ? ['A', 'E', 'O'] : meanE > 0.42 ? ['E', 'I', 'TDN'] : ['SZ', 'REST'];
      chosen = Array.from({ length: Math.min(2, targetCount) }, (_, idx) => fallbackPool[idx % fallbackPool.length]);
      confidence = 0.45;
    }

    const events: TimedViseme[] = [];
    const totalW = chosen.reduce((acc, v) => acc + (VISEME_RELATIVE_WEIGHT[v] ?? 0.9), 0);
    let cursor = 0;

    for (const [fa, fb] of intervals) {
      const segStart = fa * frameSec;
      const segDur = (fb - fa) * frameSec;
      const share = segDur / Math.max(1e-4, totalVoicedSec);
      const segTake = cursor >= chosen.length ? 0 : Math.max(1, Math.round(chosen.length * share));
      const sub = chosen.slice(cursor, cursor + segTake);
      cursor += sub.length;
      if (sub.length === 0) continue;

      const subW = sub.reduce((acc, v) => acc + (VISEME_RELATIVE_WEIGHT[v] ?? 0.9), 0);
      let t = 0;
      for (const vis of sub) {
        const w = VISEME_RELATIVE_WEIGHT[vis] ?? 0.9;
        const d = Math.max(0.028, (w / Math.max(1e-4, subW)) * segDur);
        const fIdx = Math.min(nFrames - 1, Math.max(fa, fa + Math.floor(t / frameSec)));
        const localE = Math.min(1.2, rms[fIdx] / Math.max(0.04, this.avgRms));
        const weight = VOWEL_VISEMES.has(vis)
          ? Math.max(0.45, Math.min(1.0, 0.48 + localE * 0.52))
          : vis === 'MBP' ? 0.95 : Math.max(0.45, Math.min(0.92, 0.48 + localE * 0.35));

        events.push({
          viseme: vis,
          startOffsetSec: Number((segStart + t).toFixed(4)),
          durationSec: Number(d.toFixed(4)),
          weight: Number(weight.toFixed(3)),
          confidence,
          audioChunkId: chunkId,
        });
        t += d;
      }
    }

    // Keep unused tail gently queued if intervals truncated slightly
    if (cursor < chosen.length && confidence > 0.5) {
      this.pendingVisemes.unshift(...chosen.slice(cursor));
    }
    void totalW;
    return { events, confidence };
  }

  get transcript(): string { return this.lastTranscriptText; }
  get pendingCount(): number { return this.pendingVisemes.length; }
}
