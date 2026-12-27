import { describe,it,expect } from 'vitest';
import { ManualAudioClock } from '../src/audio/AudioClock';
import { VisemeScheduler } from '../src/facial/VisemeScheduler';
describe('VisemeScheduler',()=>{
 it('schedules events on the audio clock, not wall clock',()=>{
  const clock=new ManualAudioClock(10);const s=new VisemeScheduler(clock);
  s.schedule(10,[{viseme:'A',startOffsetSec:.2,durationSec:.1}]);
  clock.set(10.25);expect(s.sample().get('A')).toBeGreaterThan(0);
 });
 it('rejects invalid events',()=>{
  const s=new VisemeScheduler(new ManualAudioClock(0));
  s.schedule(0,[{viseme:'A',startOffsetSec:-1,durationSec:0},{viseme:'O',startOffsetSec:0,durationSec:.1}]);
  expect(s.pendingCount).toBe(1);
 });
 it('cancels future scheduled mouth poses on interruption',()=>{
  const clock=new ManualAudioClock(1);const s=new VisemeScheduler(clock);
  s.schedule(1,[{viseme:'A',startOffsetSec:.2,durationSec:.2},{viseme:'O',startOffsetSec:.5,durationSec:.2}]);
  s.cancelFuture(1);expect(s.pendingCount).toBe(0);
 });
 it('replaces future events without duplicating active straddling events',()=>{
  const clock=new ManualAudioClock(1);const s=new VisemeScheduler(clock);
  s.schedule(1,[
   {viseme:'A',startOffsetSec:0.0,durationSec:0.25,audioChunkId:'c1'},
   {viseme:'E',startOffsetSec:0.3,durationSec:0.2,audioChunkId:'c1'},
  ],'c1');
  s.replaceChunk('c1',1,[
   {viseme:'A',startOffsetSec:0.0,durationSec:0.25,audioChunkId:'c1'},
   {viseme:'O',startOffsetSec:0.3,durationSec:0.2,audioChunkId:'c1'},
   {viseme:'U',startOffsetSec:-0.1,durationSec:0.1,audioChunkId:'c1'},
  ],1.1);
  // Active straddler 'A' preserved once + new 'O' added once; invalid 'U' rejected
  expect(s.pendingCount).toBe(2);
 });
});
