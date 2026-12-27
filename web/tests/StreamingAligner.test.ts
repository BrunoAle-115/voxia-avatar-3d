import { describe, expect, it } from 'vitest';
import { StreamingAligner } from '../src/lipsync/StreamingAligner';

function makeSpeechBurst(sampleRate: number, durationSec: number, amp = 0.35): Float32Array {
  const n = Math.floor(sampleRate * durationSec);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    out[i] = amp * Math.sin((2 * Math.PI * 220 * i) / sampleRate);
  }
  return out;
}

describe('StreamingAligner', () => {
  it('returns REST on silence chunks', () => {
    const aligner = new StreamingAligner();
    const silence = new Float32Array(2400);
    const res = aligner.alignChunk('c0', silence, 24000);
    expect(res.events.length).toBe(1);
    expect(res.events[0].viseme).toBe('REST');
  });

  it('aligns queued transcript phonemes to voiced audio chunks with high confidence', () => {
    const aligner = new StreamingAligner();
    aligner.pushTranscriptDelta('Hola mundo');
    const pcm = makeSpeechBurst(24000, 0.5, 0.4);
    const res = aligner.alignChunk('c1', pcm, 24000);
    expect(res.confidence).toBeGreaterThan(0.75);
    expect(res.events.length).toBeGreaterThan(2);
    for (const ev of res.events) {
      expect(ev.startOffsetSec).toBeGreaterThanOrEqual(0);
      expect(ev.durationSec).toBeGreaterThan(0);
    }
  });

  it('flags lower confidence explicitly when transcript has not arrived yet', () => {
    const aligner = new StreamingAligner();
    const pcm = makeSpeechBurst(24000, 0.25, 0.4);
    const res = aligner.alignChunk('c2', pcm, 24000);
    expect(res.confidence).toBeLessThan(0.6);
    expect(res.events.length).toBeGreaterThan(0);
  });

  it('resets cleanly on barge-in', () => {
    const aligner = new StreamingAligner();
    aligner.pushTranscriptDelta('Texto pendiente');
    expect(aligner.pendingCount).toBeGreaterThan(0);
    aligner.reset();
    expect(aligner.pendingCount).toBe(0);
    expect(aligner.transcript).toBe('');
  });

  it('preserves split digraphs across streaming transcript deltas', () => {
    const aligner = new StreamingAligner();
    aligner.pushTranscriptDelta('c');
    aligner.pushTranscriptDelta('h');
    aligner.pushTranscriptDelta('ile ');
    const pcm = makeSpeechBurst(24000, 0.35, 0.4);
    const res = aligner.alignChunk('c-digraph', pcm, 24000);
    expect(res.events[0].viseme).toBe('CH');
    expect(res.events.map((e) => e.viseme)).toContain('I');
    expect(res.events.map((e) => e.viseme)).toContain('L');
  });

  it('never overflows event end time past chunk duration on short voiced bursts', () => {
    const aligner = new StreamingAligner();
    aligner.pushTranscriptDelta('hola mundo prueba rápida ');
    const sr = 24000;
    const pcm = new Float32Array(Math.floor(sr * 0.12));
    // Two very short 24 ms bursts separated by silence
    for (let i = 0; i < Math.floor(sr * 0.024); i++) {
      pcm[i] = 0.45 * Math.sin((2 * Math.PI * 240 * i) / sr);
      pcm[Math.floor(sr * 0.072) + i] = 0.45 * Math.sin((2 * Math.PI * 240 * i) / sr);
    }
    const res = aligner.alignChunk('c-short', pcm, sr);
    const chunkDur = pcm.length / sr;
    for (const ev of res.events) {
      expect(ev.startOffsetSec + ev.durationSec).toBeLessThanOrEqual(chunkDur + 0.001);
    }
  });
});
