import type { BlendshapeWeights, FaceMeshBinding } from '../types';
const clamp=(x:number)=>Math.max(0,Math.min(1,x));
type LayerMode='additive'|'override';
interface Layer { weights:BlendshapeWeights; weight:number; mode:LayerMode; priority:number; }
/** Layered facial compositor: articulation and emotion are kept separate. */
export class BlendshapeMixer {
  private layers=new Map<string,Layer>();
  private meshes:FaceMeshBinding[]=[];
  private aliasMap:Record<string,string>={};
  constructor(aliasMap:Record<string,string>={}) { this.aliasMap=aliasMap; }
  bindMesh(mesh:FaceMeshBinding):void { this.meshes.push(mesh); }
  clearMeshes():void { this.meshes=[]; }
  setLayer(name:string,weights:BlendshapeWeights,options:{weight?:number;mode?:LayerMode;priority?:number}={}):void {
    this.layers.set(name,{weights,weight:clamp(options.weight??1),mode:options.mode??'additive',priority:options.priority??0});
  }
  removeLayer(name:string):void { this.layers.delete(name); }
  evaluate():BlendshapeWeights {
    const out:BlendshapeWeights={};
    const layers=[...this.layers.values()].sort((a,b)=>a.priority-b.priority);
    for(const layer of layers){
      for(const [raw,value] of Object.entries(layer.weights)){
        const key=this.aliasMap[raw]??raw;
        const v=clamp(value)*layer.weight;
        if(layer.mode==='override') out[key]=v;
        else out[key]=clamp((out[key]??0)+v);
      }
    }
    // ARKit contract: mouthClose seals lips against jawOpen; clamp to prevent lip inversion when jaw is shut
    if (out.mouthClose !== undefined) {
      out.mouthClose = Math.min(out.mouthClose, out.jawOpen ?? 0);
    }
    return out;
  }
  apply():BlendshapeWeights {
    const weights=this.evaluate();
    for(const mesh of this.meshes){
      for(const [name,index] of Object.entries(mesh.dictionary)){
        const canonical=this.aliasMap[name]??name;
        mesh.influences[index]=weights[canonical]??weights[name]??0;
      }
    }
    return weights;
  }
  missingChannels(required:string[]):string[] {
    const available=new Set(this.meshes.flatMap(m=>Object.keys(m.dictionary)));
    return required.filter(k=>!available.has(k)&&!available.has(this.aliasMap[k]??''));
  }
}
