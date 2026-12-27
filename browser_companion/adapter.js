import {READ_PLACEMENT} from './placement.js';
import {readSelectedCue} from './selected_cue.js';
import {readOpponentCue} from './opponent_cue.js';
import {readSceneState} from './scene_state.js';
// Version-pinned, read-only calibration adapter. No game methods are invoked.
export const BUILD = '4.4.3_8602f';
export const SCRIPT = 'https://static-web-pool-production.pool.miniclippt.com/game/' + BUILD + '/game.wasm';
export const MARKER = 'POOL_AIM_LOCAL_MEASUREMENT_V1';
export const HOST = 'com.poolaim.measurements';
export const LAUNCH_OFFSET = 8706881;
// Entry of getBallByNumber: (45493). Its first argument is the engine,
// independently confirmed by its mBalls ivar access in the pinned binary.
export const RACK_OFFSET = 8713595;
export const RACK_MARKER = 'POOL_AIM_LOCAL_RACK_V1';
export const RACK_CONDITION = `(()=>{try{const memory=memories["$env.memory"],engine=$var0.value,
v=new DataView(memory.buffer),u=p=>v.getUint32(p,true);if(u(u(engine+u(u(23612916)))+4)===16)
console.debug(${JSON.stringify(RACK_MARKER)},engine,memory);}catch{}return false;})()`;
export function rackEvent(params,scriptId) {
  const a=params?.args;
  if(a?.[0]?.value!==RACK_MARKER || !a[2]?.objectId ||
      !params.stackTrace?.callFrames?.some(f=>f.scriptId===scriptId && f.url===SCRIPT && f.columnNumber===RACK_OFFSET))return null;
  const engine=a[1]?.value;
  if(!Number.isInteger(engine)||engine<=0||engine>=2**32)return null;
  return {engine,memory:a[2].objectId};
}
export function packedRack(balls) {
  // Replacement engines are accepted only on a complete stationary new rack.
  // This is independent of the shuffled object numbers and memory addresses.
  if(!Array.isArray(balls)||balls.length!==16||balls.some(b=>b.state!==1||
      b.velocity.some(v=>v!==0)||b.angular.some(v=>v!==0)))return false;
  const cue=balls.find(b=>b.number===0),r=cue?.radius;
  if(!(r>3.79&&r<3.81)||balls.some(b=>Math.abs(b.radius-r)>1e-8)||
      !(cue.position[0]>-123&&cue.position[0]<0)||Math.abs(cue.position[1])>59)return false;
  const objects=balls.filter(b=>b.number!==0).sort((a,b)=>a.position[0]-b.position[0]);
  if(objects.length!==15)return false;
  const [x,y]=objects[0].position;
  if(Math.abs(x-63.5)>r*.3||Math.abs(y)>r*.3)return false;
  let offset=0;
  for(let column=0;column<5;column++) {
    const row=objects.slice(offset,offset+column+1).sort((a,b)=>a.position[1]-b.position[1]);
    offset+=column+1;
    if(row.some((b,i)=>Math.hypot(b.position[0]-x-column*Math.sqrt(3)*r,
        b.position[1]-y-(i-column/2)*2*r)>r*.25))return false;
  }
  return true;
}
export function allowedTab(url) {
  try {const u = new URL(url); return u.protocol === 'https:' && u.hostname === '8ballpool.com' && u.pathname === '/game';}
  catch {return false;}
}
export function allowedFrame(url) {
  try {const u = new URL(url); return u.protocol === 'https:' && u.hostname === 'prod-web-pool.miniclip.com';}
  catch {return false;}
}

// Kept as a pure function so the identical field reader is tested on saved
// observations. The object is the WebAssembly.Memory handle supplied by CDP.
export function readBalls(engine) {
  const v = new DataView(this.buffer);
  const u = at => v.getUint32(at, true), f = at => v.getFloat64(at, true);
  const offset = u(u(23612916)), list = u(engine + offset);
  // Constructor 22374 and getBallByNumber: 45493 use this runtime ivar.
  // It is independent of array order; the inspected runtime offset is 124.
  const numberOffset = u(u(19702468));
  const count = u(list + 4), data = u(list + 12);
  if (count !== 16) throw Error('Unsupported ball list');
  const balls = Array.from({length: count}, (_, index) => {
    const p = u(data + 4 * index);
    return {index, address: p, type: u(p + 116), number: numberOffset === 124 ? u(p + numberOffset) : null, radius: f(p + 80),
      position: [f(p + 32), f(p + 40)], velocity: [f(p + 48), f(p + 56)],
      angular: [f(p + 8), f(p + 16), f(p + 24)], state: u(p + 120)};
  });
  if (new Set(balls.map(b => b.address)).size !== 16 || balls[0].type !== 0 ||
      balls.some(b => Math.abs(b.radius - 3.800475) > 1e-9 ||
        ![0, 1, 2, 3, 4, 8].includes(b.type) || !Number.isInteger(b.state) || b.state < 0 || b.state > 16 ||
        [...b.position, ...b.velocity, ...b.angular].some(n => !Number.isFinite(n)) ||
        b.position.some(n => Math.abs(n) > 1024))) throw Error('Unsupported engine state');
  const numbersValid = balls[0].number === 0 && new Set(balls.map(b => b.number)).size === 16 &&
    balls.every(b => Number.isInteger(b.number) && b.number >= 0 && b.number <= 15 &&
      b.type === (b.number === 0 ? 0 : b.number === 8 ? 4 : b.number < 8 ? 1 : 2));
  // A different/unsupported number layout must not stop physics recording.
  if (!numbersValid) for (const ball of balls) delete ball.number;
  return balls;
}
// Optional placement fields, checked against live foul/drag/launch transitions.
export const READ_BALLS = `function(engine){const balls=(${readBalls.toString()}).call(this,engine);
const placement=(${READ_PLACEMENT}).call(this,engine,balls[0].address);
if(placement)balls[0].placement=placement;return balls;}`;
// The same authenticated GameManager -> table link used by scene/nomination
// validation can find a replacement rack before getBallByNumber runs again.
// Only a complete stationary opening layout may establish this new binding.
export function readCurrentRack(previous) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true);
    const manager=u(270408),offset=u(u(20971740));
    if(!Number.isInteger(manager)||manager<=0||manager%4||offset>4096||offset%4)return null;
    const engine=u(manager+offset);
    if(engine===previous||readSceneState.call(this,engine)!=='running')return null;
    const balls=readBalls.call(this,engine);
    return packedRack(balls)?{engine,balls}:null;
  }catch{return null;}
}
export const READ_CURRENT_RACK=`function(previous){const readSceneState=${readSceneState.toString()};const readBalls=${readBalls.toString()};const packedRack=${packedRack.toString()};return (${readCurrentRack.toString()}).call(this,previous);}`;
// Collision search 45475 selects the second contour when rule bit 128 is set.
// The overlay compares every measured vertex with its pinned geometry.
export function readTableGeometry(engine) {
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),f=p=>v.getFloat64(p,true),o=p=>u(u(p));
    if(!Number.isInteger(engine)||engine<=0||o(23612900)!==652||o(23612948)!==676||o(23612952)!==688)return null;
    const rule=u(engine+652);if(!rule)return null;
    const flags=u(rule),vector=engine+((flags&128)===128?688:676);
    const start=u(vector),end=u(vector+4);
    if(!start||start%8||end-start!==46*16||end>v.byteLength)return null;
    const vertices=Array.from({length:46},(_,i)=>[f(start+16*i),f(start+16*i+8)]);
    if(vertices.some(p=>p.some(n=>!Number.isFinite(n)||Math.abs(n)>1024)))return null;
    return {flags,vertices};
  }catch{return null;}
}
export const READ_TABLE_GEOMETRY=readTableGeometry.toString();
export const LAUNCH_CONDITION = `(() => {
  const memory = memories["$env.memory"], v = new DataView(memory.buffer), engine = $var0.value;
  const balls = (${READ_BALLS}).call(memory, engine), cue = $var2.value;
  if (balls[0].address !== cue) return false;
  console.debug(${JSON.stringify(MARKER)}, JSON.stringify({engine, radius: balls[0].radius,
    position: balls[0].position, force: v.getFloat64($var3.value, true),
    maxStrength: v.getFloat64(781040, true), maxSpin: v.getFloat64(781048, true),
    angle: v.getFloat64($var4.value, true),
    scaledSpin: [v.getFloat64($var5.value, true), v.getFloat64($var5.value + 8, true)],
    tablePhysics: (${READ_TABLE_GEOMETRY}).call(memory,engine),
    cueContext: {selectedCue: (${readSelectedCue.toString()}).call(memory),
      opponentCue: (${readOpponentCue.toString()}).call(memory,engine,null,true)}, balls}), memory);
  return false;
})()`;
export function launchEvent(params, scriptId) {
  const a = params?.args;
  if (a?.[0]?.value !== MARKER || typeof a[1]?.value !== 'string' || !a[2]?.objectId) return null;
  // Console text from the page cannot masquerade as the pinned engine hook.
  if (!params.stackTrace?.callFrames?.some(f => f.scriptId === scriptId &&
      f.columnNumber === LAUNCH_OFFSET && f.url === SCRIPT)) return null;
  const launch = JSON.parse(a[1].value);
  if (!Number.isInteger(launch.engine) || launch.engine <= 0 ||
      !Number.isFinite(launch.force) || launch.force < 0 || launch.force > 1100 ||
      !Number.isFinite(launch.angle) || !Array.isArray(launch.scaledSpin) ||
      launch.scaledSpin.length !== 2 || launch.scaledSpin.some(n => !Number.isFinite(n) || Math.abs(n) > 2) ||
      launch.balls?.length !== 16) throw Error('Invalid launch observation');
  return {launch, memory: a[2].objectId};
}
