import expressions from '../expressions.json';
import type { RuntimeState } from '../types';
import { BlendshapeMixer } from './BlendshapeMixer';
import { VisemeScheduler } from './VisemeScheduler';
import { combineVisemes } from './VisemeProfiles';
const clamp=(x:number)=>Math.max(0,Math.min(1,x));
const lerp=(a:number,b:number,t:number)=>a+(b-a)*clamp(t);
/** Procedural idle overlays; deliberately low amplitude so speech remains legible. */
export class FacialAnimator {
  state:RuntimeState='idle';
  private expressionName='neutral';
  private blinkClock=0;
  private nextBlink=3.4;
  private blink=0;
  private elapsed=0;
  constructor(readonly mixer:BlendshapeMixer,readonly visemes:VisemeScheduler,private seed=13) {}
  setState(state:RuntimeState):void { this.state=state; }
  setExpression(name:string):void { if(name in expressions) this.expressionName=name; }
  update(dt:number, atAudioSec?:number):void {
    this.elapsed+=dt; this.blinkClock+=dt;
    if(this.blinkClock>=this.nextBlink){ this.blinkClock=0; this.nextBlink=2.4+this.random()*3.4; }
    const phase=this.blinkClock;
    this.blink=phase<0.13?Math.sin(Math.PI*phase/0.13):0;
    const emotion=(expressions as Record<string,Record<string,number>>)[this.expressionName]??{};
    const speech=this.state==='speaking'?combineVisemes(this.visemes.sample(atAudioSec)):{};
    this.mixer.setLayer('expression',emotion,{mode:'additive',weight:1,priority:10});
    this.mixer.setLayer('viseme',speech,{mode:'override',weight:1,priority:30});
    this.mixer.setLayer('blink',{'eyeBlinkLeft':this.blink,'eyeBlinkRight':this.blink},{mode:'override',weight:1,priority:40});
    this.mixer.apply();
  }
  private random():number { this.seed=(this.seed*16807)%2147483647; return (this.seed-1)/2147483646; }
}
