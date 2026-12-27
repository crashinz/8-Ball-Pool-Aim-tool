// Read-only diagnostic for pinned build 4.4.3_8602f. GameManager's
// sharedGameManager (75097) retains the singleton at 270408. setOpponentCue
// (74786) copies id and CueStats; updateCueStatsAndVisualGuide (75044) uses them
// on the opponent turn. No game function is called by this reader.
export function readOpponentCue(engine, cue, launchOnly=false) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),i=p=>v.getInt32(p,true),o=p=>u(u(p));
    const pointer=p=>Number.isInteger(p)&&p>0&&p%4===0&&p+4<=v.byteLength;
    const atLaunch=launchOnly===true;
    if(!pointer(engine)||(!atLaunch&&!pointer(cue)))return {status:'missing-table-context'};
    const manager=u(270408);
    if(!pointer(manager))return {status:'missing-game-manager'};
    const table=o(20971740),idOffset=o(20972352),stats=o(20972584),mode=o(20971512);
    const cueTable=o(24174600);
    // Ivars acquire a superclass offset at runtime. Require their exact
    // relative layout, bounded aligned offsets and both independent table links.
    if(![table,idOffset,stats,mode,cueTable].every(n=>n%4===0&&n>=0&&n<=4096)||
       idOffset-table!==228||stats-table!==232||mode-table!==212)
      return {status:'unsupported-match-layout'};
    if(u(manager+table)!==engine||(!atLaunch&&u(cue+cueTable)!==engine))
      return {status:'different-table'};
    const id=i(manager+idOffset),gameMode=i(manager+mode);
    if(id<0)return {status:'missing-opponent-cue',gameMode};
    if(id>10000000)return {status:'invalid-opponent-cue'};
    const [force,spin,aim,time]=[0,4,8,12].map(off=>i(manager+stats+off));
    if(![force,spin,aim,time].every(n=>n>=0&&n<=13))return {status:'invalid-opponent-stats'};
    // Diagnostic only: mode/turn provenance still needs live verification.
    // Never substitute this for the locally selected owned cue.
    // Launch diagnostics authenticate the engine from the physics logpoint;
    // they do not claim a visible local cue controller or replace its stats.
    return {status:atLaunch?'observed-launch-match-stats':'observed-match-stats',id,force,spin,aim,time,gameMode};
  }catch{return {status:'unreadable-opponent-cue'};}
}
