// Read-only countdown diagnostics for pinned public build4.4.3_8602f.
// GameManager.gameHUD74654 -> GameHUD view field20923664 -> the two progress
// bars (75378/75377). Progress getter33353 reads24990368; setter33357 clamps
// to[0,1]. HUD remaining-time getter75592 multiplies this by mTurnTime20923648.
// No game function calls or writes; this diagnostic NEVER authorizes input.
export function readTurnTimer(engine) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),o=p=>u(u(p));
    const ptr=(p,size=4096)=>Number.isInteger(p)&&p>0&&p%4===0&&p+size<=v.byteLength;
    const offsets=[20971740,20971788,20923664,20923648,20952892,20952904,24990368].map(o);
    if(!offsets.every(n=>n>=0&&n<=4096&&n%4===0))return {status:'unsupported-timer-layout',diagnosticOnly:true};
    const [table,hudOffset,viewOffset,timeOffset,leftOffset,rightOffset,progressOffset]=offsets;
    if(hudOffset-table!==40||viewOffset-timeOffset!==76||rightOffset-leftOffset!==4)
      return {status:'unsupported-timer-layout',diagnosticOnly:true};
    const manager=u(270408);
    if(!ptr(engine)||!ptr(manager)||u(manager+table)!==engine)
      return {status:'different-timer-table',diagnosticOnly:true};
    const hud=u(manager+hudOffset);
    if(!ptr(hud))return {status:'missing-timer-hud',diagnosticOnly:true};
    const view=u(hud+viewOffset),duration=v.getFloat32(hud+timeOffset,true);
    if(!ptr(view)||!Number.isFinite(duration)||duration<1||duration>180)
      return {status:'unreadable-timer-duration',diagnosticOnly:true};
    const bars=[u(view+leftOffset),u(view+rightOffset)];
    if(!bars.every(p=>ptr(p))||bars[0]===bars[1])return {status:'missing-timer-bars',diagnosticOnly:true};
    const progress=bars.map(p=>v.getFloat32(p+progressOffset,true));
    if(!progress.every(p=>Number.isFinite(p)&&p>=0&&p<=1))return {status:'unreadable-timer-progress',diagnosticOnly:true};
    return {status:'observed-turn-timer',diagnosticOnly:true,source:'game-hud-progress',
      duration,progress,remaining:progress.map(p=>Math.fround(duration*p))};
  }catch{return {status:'unreadable-turn-timer',diagnosticOnly:true};}
}
