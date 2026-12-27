export type VisemeId = 'REST'|'A'|'E'|'I'|'O'|'U'|'MBP'|'FV'|'TDN'|'L'|'R'|'SZ'|'CH'|'KG'|'J'|'NY'|'Y';
export type BlendshapeWeights = Record<string, number>;
export interface TimedViseme {
  viseme: VisemeId; startOffsetSec: number; durationSec: number;
  weight?: number; confidence?: number; sequence?: number; audioChunkId?: string;
}
export interface ScheduledViseme extends TimedViseme { startAudioSec: number; endAudioSec: number; }
export interface AudioChunkResult { id: string; startAudioSec: number; endAudioSec: number; scheduledLateBySec: number; }
export type RuntimeState = 'idle'|'listening'|'thinking'|'speaking'|'interrupted'|'greeting'|'confirming'|'farewell';
export interface AlignmentProvider {
  align(input: { chunkId: string; text?: string; pcm?: Float32Array; sampleRate?: number; audioDurationSec: number }): Promise<TimedViseme[]>;
}
export interface GeminiAudioChunk {
  id: string; pcm: Float32Array; sampleRate: number; channels: number; text?: string;
  alignment?: TimedViseme[];
}
export interface FaceMeshBinding {
  name: string; dictionary: Record<string, number>; influences: number[];
}
