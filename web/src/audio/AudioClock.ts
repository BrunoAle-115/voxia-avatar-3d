export interface AudioClock { now(): number; }
export class WebAudioClock implements AudioClock {
  constructor(private readonly context: AudioContext) {}
  now(): number { return this.context.currentTime; }
}
export class ManualAudioClock implements AudioClock {
  constructor(private t = 0) {}
  now(): number { return this.t; }
  set(t: number): void { this.t = t; }
  advance(dt: number): void { this.t += dt; }
}
