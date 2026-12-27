// Ball-in-hand relocation with mode-specific authority. Every subsequent shot is separately planned.
import {validShot,shotBalls,cueScales} from './tab_shot_request.js';
import {frameKey} from './tab_pull_probe.js';
import {ready} from './tab_input_probe.js';
import {allowedTab} from './adapter.js';
import {validMatch,matchContext} from './tab_online_policy.js';
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const radius=3.800475;
const vec=(v,n,limit)=>Array.isArray(v)&&v.length===n&&v.every(x=>Number.isFinite(x)&&Math.abs(x)<=limit);
export function validPlacement(v) {
  if(!v||Object.keys(v).sort().join(',')!==(v.match?'balls,frame,match,respotBounds,tableBounds,world':'balls,frame,respotBounds,tableBounds,world')||
    (v.match&&!validMatch(v.match))||
    !validShot({angle:0,power:20,points:[[0,0]],balls:v.balls,frame:v.frame})||!vec(v.world,2,1000))return false;
  for(const key of ['tableBounds','respotBounds']) {
    const r=v[key];
    if(!vec(r,4,1024)||!r.slice(2).every(x=>x>2*radius&&x<=512)||
      !v.world.every((x,i)=>x>=r[i]+1.025*radius&&x<=r[i]+r[i+2]-1.025*radius))return false;
  }
  return v.balls.slice(1).every(b=>b[2]===4||Math.hypot(v.world[0]-b[3],v.world[1]-b[4])>=2.025*radius);
}
export function placementContext(s,v,now,moved=false,dragging=false) {
  const c=s?.controls,p=s?.balls?.[0]?.placement,g=c?.geometry;
  const online=!!v?.match;
  // Picking up a movable cue hides the aiming controls. Only an already
  // started placement may use this state; power must still be exactly zero.
  const heldHidden=dragging&&c?.visible===0&&c.diagnosticOnly===true&&c.power===0;
  const readySample=heldHidden?{...s,controls:{...c,visible:1,diagnosticOnly:false}}:s;
  if(!validPlacement(v)||!ready(readySample,now,online?5:7)||s.build!=='4.4.3_8602f'||s.status!=='stationary'||
    (online&&(!matchContext(s,v.match)||c.turnState?.stateId!==4))||
    p?.schema!==1||p.movable!==true||s.balls[0].radius!==radius||
    !same(p.tableBounds,v.tableBounds)||!same(p.respotBounds,v.respotBounds)||
    !g||now-g.at<0||now-g.at>=.75||!same(frameKey(g),v.frame)||
    !same(g.canvas.canvasSize,[1154,768])||!same(c.renderFrame?.matrix,[1,0,0,1,0,0])||
    ![4,7].includes(c.turnState?.stateId)||!cueScales(c)||
    !s.balls.every(b=>b.state===4||(b.velocity.every(x=>x===0)&&b.angular?.every(x=>x===0))))return false;
  const balls=shotBalls(s);
  return balls.slice(1).every((b,i)=>same(b.slice(0,3),v.balls[i+1].slice(0,3))&&
      (b[2]===4||same(b,v.balls[i+1])))&&same(balls[0].slice(0,3),v.balls[0].slice(0,3))&&
    (moved||same(balls[0],v.balls[0])||dragging&&
      Math.hypot(...balls[0].slice(3).map((n,i)=>n-v.balls[0][i+3]))<=radius*.5);
}
function viewport(frame,x,y) {
  const [rect,size,view,dpr,canvas,canvasSize,canvasView,cdpr]=frame;
  const scale=rect[2]/size[0];
  if(dpr!==1||cdpr!==1||Math.abs(scale-rect[3]/size[1])>1e-6||!same(size,canvasView)||
    ![...rect.slice(2),...size,...view,...canvas.slice(2)].every(n=>n>0))throw Error('Unsupported placement frame');
  const p=[rect[0]+(canvas[0]+x/1154*Math.trunc(canvas[2]))*scale,
    rect[1]+(canvas[1]+(768-y)/768*Math.trunc(canvas[3]))*scale].map(Math.round);
  if(!p.every((n,i)=>n>rect[i]+2&&n<rect[i]+rect[i+2]-2&&n>=0&&n<view[i]))throw Error('Placement point outside game');
  return p;
}
export function placementPoints(s,v) {
  // Press the actual sprite center, not the slightly different aiming pivot.
  const sprite=s.controls.renderFrame.sprites?.find(b=>b.index===s.balls[0].index);
  const m=sprite?.matrix,a=sprite?.nodes?.[0]?.anchor;
  if(sprite?.status!=='reconstructed-render-transform'||!vec(m,6,16384)||!vec(a,2,100)||
    m[0]<=0||m[3]<=0||Math.abs(m[1])+Math.abs(m[2])>1e-6)throw Error('Cue sprite transform unavailable');
  const origin=viewport(v.frame,m[0]*a[0]+m[4],m[3]*a[1]+m[5]);
  const f=Math.fround;
  const scale=f(f(f(1154/768)-f(1.3333))*f(1.32))+3.1181102362204722;
  const inverse=f(1/f(scale)),y=f(100+f(63.5*scale));
  return {origin,destination:viewport(v.frame,577+v.world[0]/inverse,y+v.world[1]/inverse)};
}
export async function placeCue(api,request) {
  const report={action:'place-cue',held:false,pressAttempted:false,releaseConfirmed:false,steps:[],shotsAllowed:false};
  let point;
  try {
    const before=api.sample(),v=request.placement;
    if(!api.alive()||api.now()>=request.expires||before?.session!==request.session||
      !allowedTab((await api.tab()).url)||!placementContext(before,v,api.now()))throw Error('Fresh authorized placement required');
    const turn=before.controls.turnState.stateId,scales=cueScales(before.controls);
    const points=placementPoints(before,v);
    const check=(moved=false,dragging=false)=>{
      const s=api.sample();
      if(!api.alive()||api.now()>=request.expires||s?.session!==request.session||
        !placementContext(s,v,api.now(),moved,dragging)||s.controls.turnState.stateId!==turn||
        !same(cueScales(s.controls),scales))throw Error('Placement turn, cue or scene changed');
      return s;
    };
    const send=async(type,p,buttons)=>api.send('Input.dispatchMouseEvent',{
      type,x:p[0],y:p[1],button:type==='mouseMoved'?'none':'left',buttons,clickCount:1});
    point=points.origin;await send('mouseMoved',point,0);await api.refresh();check();
    report.held=true;report.pressAttempted=true;api.publish({...report,status:'placing-cue'});
    await send('mousePressed',point,1);await api.wait(100);await api.refresh();check(false,true);
    point=points.destination;await send('mouseMoved',point,1);
    await api.wait(150);await api.refresh();check(true,true);
    await send('mouseReleased',point,0);report.held=false;report.releaseConfirmed=true;
    const released=api.now();await api.wait(150);await api.refresh();
    const after=check(true);
    if(after.at<=released||Math.hypot(...after.balls[0].position.map((x,i)=>x-v.world[i]))>radius*.35)
      throw Error('Cue placement endpoint unconfirmed');
    report.status='cue-placed';report.position=after.balls[0].position;report.power=after.controls.power;
    report.steps.push({kind:'verified-placement',...points,position:report.position,power:0});
  }catch(error){report.status='placement-unconfirmed';report.reason=String(error.message);}
  if(report.held&&point&&api.sample()?.session===request.session&&
    placementContext(api.sample(),request.placement,api.now(),true,true)) {
    // Balance a placement press only with fresh proof of zero power and the
    // same movable cue. Unknown held state stays blocked for inspection.
    try {await api.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:point[0],y:point[1],button:'left',buttons:0,clickCount:1});report.held=false;report.releaseConfirmed=true;}catch{}
  }
  report.finished=api.now();api.publish(report);return report;
}
