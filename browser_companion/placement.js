// Read-only placement metadata for pinned build 4.4.3_8602f.
// Live foul, relocation, zero-power and shot-launch transitions checked.
export function readPlacement(engine, cue) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),f=p=>v.getFloat64(p,true),o=p=>u(u(p));
    if(!Number.isInteger(engine)||engine<=0||!Number.isInteger(cue)||cue<=0 ||
       o(19702500)!==129||o(23612940)!==712||o(23612944)!==744)return null;
    const movable=v.getUint8(cue+129);
    const tableBounds=Array.from({length:4},(_,i)=>f(engine+712+8*i));
    const respotBounds=Array.from({length:4},(_,i)=>f(engine+744+8*i));
    const valid=r=>r.every(n=>Number.isFinite(n)&&Math.abs(n)<1024)&&r[2]>7.60095&&r[3]>7.60095&&r[2]<=512&&r[3]<=512;
    if(![0,1].includes(movable)||!valid(tableBounds)||!valid(respotBounds))return null;
    return {schema:1,movable:movable===1,tableBounds,respotBounds};
  }catch{return null;}
}
export const READ_PLACEMENT=readPlacement.toString();
