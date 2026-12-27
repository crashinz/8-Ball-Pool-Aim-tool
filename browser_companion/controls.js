// Read-only fields independently checked against a held pull, return to zero,
// turn reset and the subsequent exact launch in build 4.4.3_8602f.
import {SCRIPT,readTableGeometry,READ_TABLE_GEOMETRY,packedRack} from './adapter.js';
import {readSelectedCue} from './selected_cue.js';
import {readOpponentCue} from './opponent_cue.js';
import {readMatchState} from './match_state.js';
import {readRenderFrame} from './render_frame.js';
import {readSceneState} from './scene_state.js';
import {readTurnState} from './turn_state.js';
import {readTurnTimer} from './turn_timer.js';
export const CONTROL_MARKER = 'POOL_AIM_LOCAL_CONTROLS_V1';
export const CONTROL_HOOKS = [{kind:'cue', offset:7693972}, {kind:'spin', offset:7635808}];
export function controlCondition(kind) {
  return `(()=>{console.debug(${JSON.stringify(CONTROL_MARKER)},JSON.stringify({kind:${JSON.stringify(kind)},controller:$var0.value}),memories["$env.memory"]);return false;})()`;
}
export function controlEvent(params, scriptId) {
  const a=params?.args;
  if(a?.[0]?.value!==CONTROL_MARKER || typeof a[1]?.value!=='string' || !a[2]?.objectId)return null;
  const data=JSON.parse(a[1].value), hook=CONTROL_HOOKS.find(h=>h.kind===data.kind);
  if(!hook || !params.stackTrace?.callFrames?.some(f=>f.scriptId===scriptId && f.url===SCRIPT && f.columnNumber===hook.offset))return null;
  if(!Number.isInteger(data.controller) || data.controller<=0 || data.controller>=2**32)throw Error('Invalid control handle');
  return {...data,memory:a[2].objectId};
}
export function readControls(cue, spin, engine) {
  if(!cue || !spin)return null;
  const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),f=p=>v.getFloat64(p,true),o=p=>u(u(p));
  const value={power:f(cue+o(24174608))*100,angle:f(u(cue+o(24174604))+24),
    phase:u(cue+o(24174972)),visible:v.getUint8(cue+o(24174624)),
    spin:[f(spin+o(24191356)),f(spin+o(24191356)+8)],
    maxStrength:f(781040),maxSpin:f(781048),selectedCue:readSelectedCue.call(this),
    turnState:readTurnState.call(this,engine),turnTimer:readTurnTimer.call(this,engine),opponentCue:readOpponentCue.call(this,engine,cue),matchState:readMatchState.call(this,engine,cue),renderFrame:readRenderFrame.call(this,engine)};
  if(!Number.isFinite(value.power)||value.power<0||value.power>100 ||
     !Number.isFinite(value.angle)||Math.abs(value.angle)>100 ||
     value.spin.some(n=>!Number.isFinite(n)||Math.abs(n)>1.000001) || Math.hypot(...value.spin)>1.000001 ||
     ![0,1].includes(value.visible)||value.phase>16 ||
     !Number.isFinite(value.maxStrength)||value.maxStrength<100||value.maxStrength>1100 ||
     !Number.isFinite(value.maxSpin)||value.maxSpin<.1||value.maxSpin>2)throw Error('Unsupported control state');
  if(engine){const geometry=readTableGeometry.call(this,engine);if(geometry)value.tablePhysics=geometry;}
  return value;
}
export const READ_CONTROLS=`function(cue,spin,engine){const readSelectedCue=${readSelectedCue.toString()};const readOpponentCue=${readOpponentCue.toString()};const readMatchState=${readMatchState.toString()};const readTurnState=${readTurnState.toString()};const readTurnTimer=${readTurnTimer.toString()};const readRenderFrame=${readRenderFrame.toString()};const readTableGeometry=${READ_TABLE_GEOMETRY};return (${readControls.toString()}).call(this,cue,spin,engine);}`;

// A remote/hidden controller can call the same setter after the local one.
// Retain a bounded set of authenticated handles; never select by event order.
export function rememberCue(previous, cue) {
  return [cue,...previous.filter(p=>p!==cue)].slice(0,8);
}
export function readActiveControls(cues, spin, engine) {
  if(!Array.isArray(cues)||cues.length>8)throw Error('Invalid control candidates');
  const sceneStatus=readSceneState.call(this,engine);
  if(!spin)return {controls:null,reason:'waiting-for-spin-control',sceneStatus};
  const visible=[],hidden=[];
  for(const cue of new Set(cues)) {
    if(!Number.isInteger(cue)||cue<=0||cue>=2**32)continue;
    try {
      const value=readControls.call(this,cue,spin,engine);
      // Old racks can leave visible flags on retained cue objects. The pinned
      // match reader checks both GameManager -> table and cue -> table links.
      // A proven different table cannot supply controls for this ball map.
      // Unknown layouts remain candidates, preserving ambiguity rejection.
      if(value?.visible===1 && value.matchState?.status!=='different-table')visible.push(value);
      if(value?.visible===0)hidden.push({cue,value});
    }catch{}
  }
  // Pocket nomination can hide every cue. Preserve bounded read-only evidence
  // instead of discarding the state needed to authenticate that phase. This
  // is NOT an active-controller selection: visible remains zero and the app
  // continues rejecting it for planning or shooting, including ambiguous sets.
  const diagnostic=!visible.length&&hidden.length?{...hidden[0].value,diagnosticOnly:true,
    hiddenCandidates:hidden.map(({cue,value})=>({cue,visible:value.visible,phase:value.phase,
      power:value.power,angle:value.angle,spin:value.spin,matchState:value.matchState,
      selectedCue:value.selectedCue,opponentCue:value.opponentCue}))}:null;
  return {controls:visible.length===1?visible[0]:null,diagnostic,sceneStatus,
    reason:visible.length===1?'visible-control':visible.length?'ambiguous-visible-controls':'no-visible-control'};
}
export const READ_ACTIVE_CONTROLS=`function(cues,spin,engine){const readSceneState=${readSceneState.toString()};const readSelectedCue=${readSelectedCue.toString()};const readOpponentCue=${readOpponentCue.toString()};const readMatchState=${readMatchState.toString()};const readTurnState=${readTurnState.toString()};const readTurnTimer=${readTurnTimer.toString()};const readRenderFrame=${readRenderFrame.toString()};const readTableGeometry=${READ_TABLE_GEOMETRY};const readControls=${readControls.toString()};return (${readActiveControls.toString()}).call(this,cues,spin,engine);}`;

export function controlRecovery(state,balls,controls,reason,now,fresh=true) {
  // A correct ball map can coexist with unusable hidden cue handles. Restrict
  // recovery to the observed opening-rack stall, not ordinary mid-shot hiding.
  const continuous=fresh&&Number.isFinite(state.at)&&now>=state.at&&now-state.at<=2000;
  state.at=now;
  if(!continuous){state.since=null;state.reads=0;state.healthySince=null;}
  if(fresh&&controls?.visible===1) {
    state.since=null;state.reads=0;state.healthySince??=now;
    if(now-state.healthySince>=30000)state.reconnects=0;
    return false;
  }
  state.healthySince=null;
  if(!fresh||!['no-visible-control','ambiguous-visible-controls'].includes(reason)||!packedRack(balls)) {
    state.since=null;state.reads=0;return false;
  }
  state.since??=now;state.reads=(state.reads||0)+1;
  return (state.reconnects||0)<2&&state.reads>=6&&now-state.since>=12000;
}
