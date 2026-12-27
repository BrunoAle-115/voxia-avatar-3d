import visemeData from '../visemes_es.json';
import type { BlendshapeWeights, VisemeId } from '../types';
const profiles = new Map<VisemeId, BlendshapeWeights>();
for (const v of (visemeData as any).viseme_set) profiles.set(v.id, v.channels);
export function profileFor(viseme:VisemeId):BlendshapeWeights { return profiles.get(viseme) ?? {}; }
export function combineVisemes(weights:Map<VisemeId,number>):BlendshapeWeights {
  const out:BlendshapeWeights={};
  for(const [id,w] of weights){ for(const [channel,value] of Object.entries(profileFor(id))) out[channel]=Math.max(out[channel]??0,value*w); }
  return out;
}
