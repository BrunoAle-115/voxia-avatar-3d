import type { AudioClock, } from '../audio/AudioClock';
import type { ScheduledViseme, TimedViseme, VisemeId } from '../types';
const clamp=(v:number,min=0,max=1)=>Math.max(min,Math.min(max,v));
const smooth=(x:number)=>{x=clamp(x);return x*x*(3-2*x);};
/** Timeline in AudioContext seconds. Overlapping events support coarticulation. */
export class VisemeScheduler {
  private events: ScheduledViseme[] = [];
  constructor(private readonly clock: AudioClock, private readonly attackSec=0.035, private readonly releaseSec=0.060) {}
  schedule(chunkStartAudioSec:number, events:TimedViseme[], chunkId?:string):void {
    for(const e of events){
      if(!Number.isFinite(e.startOffsetSec)||!Number.isFinite(e.durationSec)||e.startOffsetSec<0||e.durationSec<=0) continue;
      const start=chunkStartAudioSec+e.startOffsetSec;
      this.events.push({...e,audioChunkId:e.audioChunkId??chunkId,startAudioSec:start,endAudioSec:start+e.durationSec});
    }
    this.events.sort((a,b)=>a.startAudioSec-b.startAudioSec);
  }
  cancelChunk(chunkId:string, fromAudioSec=this.clock.now()):void {
    this.events=this.events.filter(e=>e.audioChunkId!==chunkId || e.endAudioSec<=fromAudioSec);
  }
  replaceChunk(chunkId:string, chunkStartAudioSec:number, events:TimedViseme[], replaceFromAudioSec=this.clock.now()):void {
    // Keep already-started/presently-active past; replace strictly future events without duplicating straddlers.
    const preserved=this.events.filter(e=>e.audioChunkId!==chunkId || e.startAudioSec<replaceFromAudioSec);
    const incoming:ScheduledViseme[]=[];
    for(const e of events){
      if(!Number.isFinite(e.startOffsetSec)||!Number.isFinite(e.durationSec)||e.startOffsetSec<0||e.durationSec<=0) continue;
      const start=chunkStartAudioSec+e.startOffsetSec;
      const end=start+e.durationSec;
      if(start<replaceFromAudioSec || end<=replaceFromAudioSec) continue;
      incoming.push({...e,audioChunkId:chunkId,startAudioSec:start,endAudioSec:end});
    }
    this.events=[...preserved,...incoming].sort((a,b)=>a.startAudioSec-b.startAudioSec);
  }
  cancelFuture(atAudioSec=this.clock.now()):void {
    this.events=this.events.filter(e=>e.startAudioSec<atAudioSec && e.endAudioSec>atAudioSec);
    this.events=this.events.map(e=>e.endAudioSec>atAudioSec?{...e,durationSec:Math.max(0.025,atAudioSec+0.06-e.startAudioSec),endAudioSec:atAudioSec+0.06}:e);
  }
  clear():void { this.events=[]; }
  sample(atAudioSec=this.clock.now()):Map<VisemeId,number> {
    const out=new Map<VisemeId,number>();
    for(const e of this.events){
      const a=smooth((atAudioSec-(e.startAudioSec-this.attackSec))/this.attackSec);
      const r=1-smooth((atAudioSec-e.endAudioSec)/this.releaseSec);
      const w=clamp((e.weight??1)*(e.confidence??1)*a*r);
      if(w>0.001) out.set(e.viseme,Math.max(out.get(e.viseme)??0,w));
    }
    this.events=this.events.filter(e=>e.endAudioSec+this.releaseSec>atAudioSec);
    return out;
  }
  get pendingCount():number { return this.events.length; }
}
