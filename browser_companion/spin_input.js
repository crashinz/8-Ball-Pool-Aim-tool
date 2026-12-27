// Capture the inline HUD's calculated spin and the corresponding mouse layout.
// Observation only: no game writes, mouse injection, screenshots or network.
import {SCRIPT} from './adapter.js';
export const SPIN_INPUT_MARKER='POOL_AIM_LOCAL_SPIN_INPUT_V1';
export const SPIN_INPUT_OFFSET=15663667;
export const SPIN_INPUT_CONDITION=`(()=>{let d=new DataView(memories["$env.memory"].buffer),u=p=>d.getUint32(p,true),f=p=>d.getFloat64(p,true),g=p=>d.getFloat32(p,true),s=$var1.value,r=$var0.value,c=r+u(u(20973100));console.debug(${JSON.stringify(SPIN_INPUT_MARKER)},JSON.stringify({sampledAt:Date.now()/1000,cursor:[f(c),f(c+8)],radii:[g(s+128),g(s+120)],rawSpin:[g(s+112),g(s+104)]}));return false;})()`;

export function spinInputEvent(params,scriptId) {
  const a=params?.args;
  if(a?.[0]?.value!==SPIN_INPUT_MARKER || typeof a[1]?.value!=='string')return null;
  if(!params.stackTrace?.callFrames?.some(f=>f.scriptId===scriptId && f.url===SCRIPT && f.columnNumber===SPIN_INPUT_OFFSET))return null;
  const v=JSON.parse(a[1].value),vec=(x,b)=>Array.isArray(x)&&x.length===2&&x.every(n=>Number.isFinite(n)&&Math.abs(n)<=b);
  if(!Number.isFinite(v.sampledAt)||v.sampledAt<=0||!vec(v.cursor,8192)||!vec(v.radii,512)||v.radii.some(n=>n<=0)||!vec(v.rawSpin,1.000001))throw Error('Unsupported inline spin geometry');
  return {sampledAt:v.sampledAt,cursor:v.cursor,radii:v.radii,rawSpin:v.rawSpin};
}

export function observePointer() {
  let last=null,disposed=false;
  const geometry=()=>{
    if(disposed)return null;
    const canvases=[...document.querySelectorAll('canvas')].filter(c=>{
      const r=c.getBoundingClientRect(),s=getComputedStyle(c);
      return r.width>0&&r.height>0&&s.visibility==='visible'&&s.display!=='none';
    });
    if(canvases.length!==1)return null;
    const c=canvases[0],r=c.getBoundingClientRect();
    return {at:Date.now()/1000,canvasRect:[r.x,r.y,r.width,r.height],canvasSize:[c.width,c.height],viewport:[innerWidth,innerHeight],dpr:devicePixelRatio};
  };
  const listener=e=>{
    if(!e.isTrusted || e.target?.tagName!=='CANVAS')return;
    const c=e.target,r=c.getBoundingClientRect();
    last={at:Date.now()/1000,kind:e.type,screen:[e.screenX,e.screenY],client:[e.clientX,e.clientY],
      canvasRect:[r.x,r.y,r.width,r.height],canvasSize:[c.width,c.height],viewport:[innerWidth,innerHeight],dpr:devicePixelRatio};
  };
  for(const kind of ['mousemove','mousedown','mouseup'])document.addEventListener(kind,listener,true);
  return {read(){return last;},geometry,dispose(){for(const kind of ['mousemove','mousedown','mouseup'])document.removeEventListener(kind,listener,true);last=null;disposed=true;}};
}
export const OBSERVE_POINTER=`(${observePointer.toString()})()`;
export const READ_POINTER='function(){return this.read();}';
export const READ_GEOMETRY='function(){return this.geometry();}';
export const DISPOSE_POINTER='function(){this.dispose();}';
// The game's iframe is navigated after creation and has an empty src attribute.
// Use only an unambiguous single frame, then compare its size with the actual
// pinned game context. Never choose the first of several potential frames.
export const READ_LAYOUT=`(()=>{const frames=[...document.querySelectorAll('iframe')];if(frames.length!==1)return null;const f=frames[0],r=f.getBoundingClientRect();return {at:Date.now()/1000,rect:[r.x,r.y,r.width,r.height],size:[f.clientWidth,f.clientHeight],viewport:[innerWidth,innerHeight],dpr:devicePixelRatio};})()`;

export function layoutSample(value,at) {
  const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&Math.abs(x)<16384);
  if(!value||!Number.isFinite(value.at)||Math.abs(value.at-at)>.5||!vec(value.rect,4)||
    value.rect.slice(2).some(n=>n<=0)||!vec(value.size,2)||value.size.some(n=>n<=0)||
    !vec(value.viewport,2)||value.viewport.some(n=>n<=0)||!Number.isFinite(value.dpr)||value.dpr<=0||value.dpr>8)return null;
  return Object.fromEntries(['at','rect','size','viewport','dpr'].map(k=>[k,value[k]]));
}

export function pointerSample(value,at) {
  const vec=(v,n,b)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&Math.abs(x)<=b);
  if(!value || !Number.isFinite(value.at)||Math.abs(at-value.at)>.25 ||
    !['mousemove','mousedown','mouseup'].includes(value.kind)||!vec(value.screen,2,65536)||!vec(value.client,2,16384)||
    !vec(value.canvasRect,4,16384)||value.canvasRect.slice(2).some(n=>n<=0)||!vec(value.canvasSize,2,8192)||
    value.canvasSize.some(n=>!Number.isInteger(n)||n<=0)||!vec(value.viewport,2,16384)||value.viewport.some(n=>n<=0)||
    !Number.isFinite(value.dpr)||value.dpr<=0||value.dpr>8)return null;
  return Object.fromEntries(['at','kind','screen','client','canvasRect','canvasSize','viewport','dpr'].map(k=>[k,value[k]]));
}

// This is current DOM layout, independent of the last spin click. Consumers
// must still match a fresh native content rectangle before drawing a target.
export function geometrySample(canvas,parent,at) {
  const p=pointerSample({...canvas,kind:'mousemove',screen:[0,0],client:[0,0]},at);
  const layout=layoutSample(parent,at);
  if(!p||!layout||layout.size.some((n,i)=>Math.abs(n-p.viewport[i])>1)||
    Math.abs(layout.dpr-p.dpr)>1e-6||Math.abs(layout.at-p.at)>.25)return null;
  const sx=layout.rect[2]/layout.size[0],sy=layout.rect[3]/layout.size[1];
  if(Math.abs(sx-sy)>1e-4)return null;
  return {at:Math.min(p.at,layout.at),canvas:Object.fromEntries(['at','canvasRect','canvasSize','viewport','dpr'].map(k=>[k,p[k]])),layout};
}

export function matchingInput(input,spin,now) {
  // Do not claim an old click after a turn reset, or infer the unit-circle
  // clamp outside the independently exercised range.
  return input && input.pointer && input.pointerMatchesCursor && now-input.sampledAt>=0 && now-input.sampledAt<30 &&
    Array.isArray(spin)&&spin.length===2&&Math.hypot(...input.rawSpin)<=1.000001 &&
    Math.hypot(input.rawSpin[0]-spin[0],input.rawSpin[1]-spin[1])<1e-6;
}

export function pointerMatchesCursor(input,pointer) {
  const [x,y,w,h]=pointer.canvasRect,[cw,ch]=pointer.canvasSize;
  const cursor=[Math.trunc(Math.trunc(pointer.client[0]-x)/Math.trunc(w)*cw),
    ch-Math.trunc(Math.trunc(pointer.client[1]-y)/Math.trunc(h)*ch)];
  return cursor.every((v,i)=>v===input.cursor[i]);
}
