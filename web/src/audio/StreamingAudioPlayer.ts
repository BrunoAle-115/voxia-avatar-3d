import type { AudioChunkResult } from '../types';
/**
 * AudioContext is the master timeline. The caller must schedule face events
 * against the returned startAudioSec, not against Date.now()/server timestamps.
 */
export class StreamingAudioPlayer {
  private nextStart = 0;
  private active = new Map<string, AudioBufferSourceNode>();
  constructor(private readonly context: AudioContext, private readonly leadSec = 0.045) {}
  enqueue(id: string, buffer: AudioBuffer): AudioChunkResult {
    const now = this.context.currentTime;
    const start = Math.max(now + this.leadSec, this.nextStart);
    const source = this.context.createBufferSource();
    source.buffer = buffer; source.connect(this.context.destination);
    this.active.set(id, source);
    source.onended = () => this.active.delete(id);
    source.start(start);
    const end = start + buffer.duration;
    this.nextStart = end;
    return { id, startAudioSec: start, endAudioSec: end, scheduledLateBySec: Math.max(0, start-now-this.leadSec) };
  }
  interrupt(fadeOutSec = 0.025): void {
    const now = this.context.currentTime;
    for (const source of this.active.values()) {
      try { source.stop(now + Math.max(0, fadeOutSec)); } catch { /* already ended */ }
    }
    this.active.clear();
    this.nextStart = now + fadeOutSec;
  }
  get audioContext(): AudioContext { return this.context; }
  get scheduledEnd(): number { return this.nextStart; }
}
