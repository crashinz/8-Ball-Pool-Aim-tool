// One pocket nomination, bound to the hidden prompt and exact stationary rack.
import {validShot,shotBalls} from './tab_shot_request.js';
import {validMenu,cityMenu} from './tab_menu_request.js';
import {frameKey} from './tab_pull_probe.js';
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export function validPocket(v) {
  return !!(v&&Object.keys(v).sort().join(',')==='eight,group,point,regular,shot,slot'&&
    validShot(v.shot)&&Number.isInteger(v.slot)&&v.slot>=0&&v.slot<=5&&
    ['solids','stripes'].includes(v.group)&&typeof v.regular==='boolean'&&typeof v.eight==='boolean'&&
    validMenu({city:'Moscow',kind:'home',point:v.point,layout:v.shot.frame.slice(0,4)}));
}
export function pocketContext(s,v,now) {
  const c=s?.controls,m=c?.matchState,r=m?.pocketRules,hidden=c?.hiddenCandidates;
  if(!validPocket(v)||!s||!Number.isFinite(s.at)||now-s.at<0||now-s.at>=.5||
    s.sceneStatus!=='running'||c?.opponentCue?.gameMode!==5||c.visible!==0||c.diagnosticOnly!==true||c.phase!==6||
    m?.status!=='unsupported-nomination-state'||m.nominatedPocket!==9001||
    r?.status!=='observed-pocket-rules'||r.source!=='authenticated-rule-registry'||
    r.regular!==v.regular||r.eight!==v.eight||!same(shotBalls(s),v.shot.balls)||
    !c.geometry||now-c.geometry.at<0||now-c.geometry.at>=.75||!same(frameKey(c.geometry),v.shot.frame)||
    !s.balls.every(b=>b.state===4||(b.state===1&&b.velocity.every(x=>x===0)&&b.angular.every(x=>x===0)))||
    !Array.isArray(hidden)||hidden.length<1||hidden.length>4)return false;
  const matches=hidden.filter(h=>h.visible===0&&h.phase===6&&same(h.matchState,m));
  if(matches.length!==1||hidden.some(h=>h!==matches[0]&&h.matchState?.status!=='different-table'))return false;
  const own=s.balls.filter(b=>v.group==='solids'?b.number>=1&&b.number<=7:b.number>=9&&b.number<=15);
  return s.balls.some(b=>b.number===8&&b.state===1)&&(own.every(b=>b.state===4)?v.eight:v.regular);
}
export async function nominatePocket(api,request) {
  const v=request.pocket;
  const result=await cityMenu({...api,
    beforePress:()=>{if(!pocketContext(api.sample(),v,api.now()))throw Error('Pocket prompt or stationary scene changed');},
    publish:()=>{}}, {...request,menu:{city:'Moscow',kind:'home',point:v.point,layout:v.shot.frame.slice(0,4)}});
  result.action='nominate-pocket';result.slot=v.slot;
  result.status=result.status==='menu-clicked'?'pocket-clicked':'pocket-unconfirmed';
  api.publish(result);return result;
}
