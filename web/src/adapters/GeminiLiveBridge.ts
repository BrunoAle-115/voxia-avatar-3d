import type { GeminiAudioChunk, TimedViseme } from '../types';
import type { StreamingAudioPlayer } from '../audio/StreamingAudioPlayer';
import type { VisemeScheduler } from '../facial/VisemeScheduler';
/**
 * SDK-neutral boundary. The Google GenAI/Gemini Live adapter should translate
 * the actual SDK events to these methods. Keep all SDK-version coupling here.
 */
export class GeminiLiveBridge {
  private chunkStarts=new Map<string,number>();
  constructor(private player:StreamingAudioPlayer,private scheduler:VisemeScheduler,
              private onSpeaking:(speaking:boolean)=>void,private onLowFidelity?:()=>void) {}
  async onAudioChunk(chunk:GeminiAudioChunk):Promise<void> {
    const ctx=this.player.audioContext;
    const buffer=ctx.createBuffer(chunk.channels,chunk.pcm.length/chunk.channels,chunk.sampleRate);
    for(let c=0;c<chunk.channels;c++){
      const channel=buffer.getChannelData(c);
      for(let i=0;i<channel.length;i++) channel[i]=chunk.pcm[i*chunk.channels+c];
    }
    const playback=this.player.enqueue(chunk.id,buffer);
    this.chunkStarts.set(chunk.id,playback.startAudioSec);
    if(chunk.alignment?.length) this.onAlignment(chunk.id,chunk.alignment);
    else this.onLowFidelity?.();
  }
  /** Can be called more than once as a streaming aligner revises future events. */
  onAlignment(chunkId:string,events:TimedViseme[]):void {
    const start=this.chunkStarts.get(chunkId);
    if(start===undefined) throw new Error(`Unknown audio chunk id: ${chunkId}`);
    this.scheduler.replaceChunk(chunkId,start,events);
    if(events.length) this.onSpeaking(true);
  }
  onBargeIn():void {
    this.player.interrupt();
    this.scheduler.cancelFuture();
    this.chunkStarts.clear();
    this.onSpeaking(false);
  }
  onTurnComplete():void { /* let queued audio and visemes finish naturally */ }
}
