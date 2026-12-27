/**
 * Emergency fallback only: amplitude can animate a subtle jaw opening, but
 * cannot determine phonemes and must never be presented as accurate lip sync.
 */
export class AudioAmplitudeFallback {
  private envelope=0;
  update(rms:number,dt:number):number {
    const target=Math.min(0.18,Math.max(0,rms)*0.35);
    const smoothing=target>this.envelope?0.18:0.08;
    this.envelope+=(target-this.envelope)*Math.min(1,dt/(smoothing||0.001));
    return this.envelope;
  }
}
