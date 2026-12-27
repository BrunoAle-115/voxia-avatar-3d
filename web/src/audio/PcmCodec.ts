/**
 * Helpers for PCM payloads once the Gemini Live transport adapter has decoded
 * its wire format. The SDK payload may be base64/bytes; decode that upstream.
 */
export function pcm16leToFloat32(bytes:Uint8Array):Float32Array {
  if(bytes.byteLength % 2 !== 0) throw new Error('PCM16 payload must contain an even number of bytes.');
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  const out=new Float32Array(bytes.byteLength/2);
  for(let i=0;i<out.length;i++){
    const sample=view.getInt16(i*2,true);
    out[i]=sample<0?sample/32768:sample/32767;
  }
  return out;
}
export function interleaveChannels(channels:Float32Array[]):Float32Array {
  if(channels.length===0) return new Float32Array();
  const frames=channels[0].length;
  if(channels.some(c=>c.length!==frames)) throw new Error('All PCM channels must have the same number of frames.');
  const out=new Float32Array(frames*channels.length);
  for(let i=0;i<frames;i++) for(let c=0;c<channels.length;c++) out[i*channels.length+c]=channels[c][i];
  return out;
}
export function base64ToInt16(b64:string):Int16Array {
  const bin=atob(b64);
  const bytes=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
  const evenLen=bytes.byteLength-(bytes.byteLength%2);
  return new Int16Array(bytes.buffer,bytes.byteOffset,evenLen/2);
}
export function pcm16ToFloat32(pcm:Int16Array):Float32Array {
  const out=new Float32Array(pcm.length);
  for(let i=0;i<pcm.length;i++){
    const s=pcm[i];
    out[i]=s<0?s/32768:s/32767;
  }
  return out;
}
