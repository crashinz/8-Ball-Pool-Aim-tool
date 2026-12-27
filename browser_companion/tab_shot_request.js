// Parameters are bound to one measured practice scene, never arbitrary CDP.
const vector=(v,n,limit)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&Math.abs(x)<=limit);
export const requestedSpin=s=>s.spin||[0,0];
export function cueScales(controls) {
  const cue=controls?.selectedCue;
  if(cue===undefined)return Number.isFinite(controls?.maxStrength)&&Number.isFinite(controls?.maxSpin)?
    {maxStrength:controls.maxStrength,maxSpin:controls.maxSpin,id:null}:null;
  if(cue?.status!=='owned-stats'||!Number.isInteger(cue.id)||cue.id<0||cue.id>10000000||
     !['force','spin','aim','time'].every(k=>Number.isInteger(cue[k])&&cue[k]>=0&&cue[k]<=13))return null;
  const gain=(level,high,low)=>Math.fround(1+Math.fround((level-3)*(level<3?low:high)));
  return {maxStrength:685*gain(cue.force,.03,.08),maxSpin:(20/29)*gain(cue.spin,.04,.15),id:cue.id};
}
export function spinMatches(wanted,observed,online=false) {
  if(!vector(wanted,2,1)||!vector(observed,2,1)||
     Math.max(Math.hypot(...wanted),Math.hypot(...observed))>1.000001)return false;
  if(Math.hypot(...wanted.map((v,i)=>v-observed[i]))<1e-6)return true;
  // Match the native controller's observed online decimal representation.
  // This identifies the requested setting; approval still uses measured spin.
  return online&&wanted.every((v,i)=>Math.abs(v-observed[i])<1e-6||
    [Math.trunc(v*10000)/10000,Math.round(v*10000)/10000].some(q=>Math.abs(observed[i]-q)<1e-9));
}
export function mappedSpin(point,frame) {
  const [rect,size,,dpr,canvas,canvasSize,viewport,canvasDpr]=frame;
  if(dpr!==1||canvasDpr!==1||JSON.stringify(canvasSize)!=='[1154,768]'||JSON.stringify(size)!==JSON.stringify(viewport))return null;
  const scale=rect[2]/size[0];
  if(Math.abs(scale-rect[3]/size[1])>1e-6)return null;
  const xy=point.map((v,i)=>Math.trunc((v-rect[i])/scale-canvas[i]));
  const cursor=[Math.trunc(xy[0]/Math.trunc(canvas[2])*1154),768-Math.trunc(xy[1]/Math.trunc(canvas[3])*768)];
  const spin=[Math.fround((cursor[0]-1110)/35),Math.fround((cursor[1]-707)/35)];
  return Math.hypot(...spin)<=1.000001?spin:null;
}
export const shotBalls=s=>s?.balls?.map(b=>[b.address,b.number,b.state,...(b.state===1?b.position:[null,null])]);
export function validShot(s) {
  const keys=Object.keys(s||{}).sort().join(','),withSpin=keys==='angle,balls,frame,points,power,spin,spinPoint';
  return !!(s && (keys==='angle,balls,frame,points,power'||withSpin) &&
    Number.isFinite(s.angle)&&Math.abs(s.angle)<=Math.PI*2&&Number.isFinite(s.power)&&s.power>=10&&s.power<=100&&
    Array.isArray(s.points)&&s.points.length>=1&&s.points.length<=6&&s.points.every(p=>vector(p,2,16384))&&
    Array.isArray(s.balls)&&s.balls.length===16&&new Set(s.balls.map(b=>b?.[1])).size===16&&
    s.balls.every(b=>Array.isArray(b)&&b.length===5&&Number.isInteger(b[0])&&b[0]>0&&b[0]<2**32&&
      Number.isInteger(b[1])&&b[1]>=0&&b[1]<=15&&[1,4].includes(b[2])&&
      (b[2]===1?vector(b.slice(3),2,1000):b[3]===null&&b[4]===null))&&s.balls[0][1]===0&&s.balls[0][2]===1&&
    Array.isArray(s.frame)&&s.frame.length===8&&s.frame.every((v,i)=>[3,7].includes(i)?v===1:vector(v,i===0||i===4?4:2,16384))&&
    (!withSpin||(vector(s.spin,2,1)&&Math.hypot(...s.spin)<=1.000001&&vector(s.spinPoint,2,16384)&&
      mappedSpin(s.spinPoint,s.frame)?.every((v,i)=>Math.abs(v-s.spin[i])<1e-6))));
}
export function validDecision(d,id,session,now) {
  if(d&&'adjustPower' in d&&(d.allow!==false||(d.revision||0)!==0||
    !Number.isFinite(d.adjustPower)||d.adjustPower<10||d.adjustPower>100||
    Math.abs(d.adjustPower-d.power)<=.02||Math.abs(d.adjustPower-d.power)>1))return false;
  if(d&&'revision' in d&&(!Number.isInteger(d.revision)||d.revision<0||d.revision>2))return false;
  const keys=Object.keys(d||{}).filter(k=>k!=='revision'&&k!=='adjustPower').sort().join(',');
  return !!(d&&(keys==='allow,angle,expires,id,issued,power,session'||
    (keys==='allow,angle,expires,id,issued,power,session,spin'&&vector(d.spin,2,1)&&Math.hypot(...d.spin)<=1.000001))&&
    d.id===id&&d.session===session&&typeof d.allow==='boolean'&&
    Number.isFinite(d.angle)&&Math.abs(d.angle)<=Math.PI*2&&Number.isFinite(d.power)&&d.power>=0&&d.power<=100&&
    Number.isFinite(d.issued)&&Number.isFinite(d.expires)&&d.issued<=now&&now<d.expires&&d.expires-d.issued<=2);
}
