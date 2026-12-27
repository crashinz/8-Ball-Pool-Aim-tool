// Practice-only small pull, then measured zero cancellation. Never release power.
import {ready} from './tab_input_probe.js';
import {allowedTab} from './adapter.js';
import {layoutSample} from './spin_input.js';

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export const ballsKey=s=>s?.balls?.map(b=>[b.address,b.number,b.state,...b.position]);
export const frameKey=g=>g && [g.layout.rect,g.layout.size,g.layout.viewport,g.layout.dpr,
  g.canvas.canvasRect,g.canvas.canvasSize,g.canvas.viewport,g.canvas.dpr];

export function rackReady(s,now) {
  if(!ready(s,now) || s.balls.some(b=>b.state!==1 || !b.angular?.every(v=>v===0)))return false;
  const numbers=s.balls.map(b=>b.number);
  if(new Set(numbers).size!==16 || !numbers.every(n=>Number.isInteger(n)&&n>=0&&n<=15))return false;
  const cue=s.balls[0];
  if(cue.number!==0 || Math.hypot(cue.position[0]+63.5,cue.position[1])>.01)return false;
  // This diagnostic is only for the untouched standard rack, not arbitrary balls.
  return s.balls.slice(1).every(b=>b.position[0]>62 && b.position[0]<92 && Math.abs(b.position[1])<17);
}

export class PullProbe {
  constructor(api) {
    Object.assign(this,api);this.now??=()=>Date.now()/1000;
    this.held=false;this.cancelRequested=false;this.operation=null;this.state=null;
    this.report={id:crypto.randomUUID(),started:this.now(),status:'waiting',steps:[],shotsAllowed:false,held:false};
  }
  emit(status,extra={}) {
    Object.assign(this.report,{status,held:this.held},extra);this.publish(structuredClone(this.report));
  }
  allowedMode(s) {return s?.controls?.opponentCue?.gameMode===7;}
  async valid({zero=false,freshAfter=-Infinity}={}) {
    if(!this.alive() || !allowedTab((await this.tab()).url))throw Error('Measurement session or game tab changed');
    const s=this.sample(),c=s?.controls,g=c?.geometry;
    if(!s || !Number.isFinite(s.at) || this.now()-s.at<0 || this.now()-s.at>=.75 || s.at<=freshAfter ||
      s.sceneStatus!=='running' || c?.visible!==1 || c.diagnosticOnly || !this.allowedMode(s) ||
      !Number.isFinite(c.power) || c.power<0 || c.power>100 || !Number.isFinite(c.angle) ||
      !s.balls?.every(b=>(this.allowPotted&&b.number!==0&&b.state===4) ||
        (b.state===1 && b.velocity?.every(v=>v===0) && b.angular?.every(v=>v===0))) ||
      !same((this.ballKey||ballsKey)(s),this.state?.balls) || !g || !layoutSample(g.layout,this.now()) ||
      this.now()-g.at<0 || this.now()-g.at>=.75 || !same(frameKey(g),this.state.frame) || (zero && c.power!==0))
    {
      const age=value=>Number.isFinite(value)?this.now()-value:null;
      const error=Error('Fresh unchanged practice geometry and controls required');
      error.validation={at:this.now(),sampleAge:age(s?.at),geometryAge:age(g?.at),layoutAge:age(g?.layout?.at),
        requiredAfter:Number.isFinite(freshAfter)?freshAfter:null,sampleAt:s?.at??null,
        scene:s?.sceneStatus??null,visible:c?.visible??null,diagnosticOnly:!!c?.diagnosticOnly,
        mode:c?.opponentCue?.gameMode??null,power:c?.power??null,zeroRequired:zero,
        ballMapMatches:same((this.ballKey||ballsKey)(s),this.state?.balls),
        frameMatches:same(frameKey(g),this.state?.frame),layoutValid:!!g&&!!layoutSample(g.layout,this.now()),
        stationary:!!s?.balls?.every(b=>(this.allowPotted&&b.number!==0&&b.state===4)||
          (b.state===1&&b.velocity?.every(v=>v===0)&&b.angular?.every(v=>v===0)))};
      throw error;
    }
    return s;
  }
  async pointerAt(point,kind,after) {
    const p=await this.pointer();const l=this.state.geometry.layout;
    this.lastPointerObservation=p;
    const expected=point.map((v,i)=>(v-l.rect[i])/l.rect[i+2]*l.size[i]);
    return !!(p && p.kind===kind && p.at>=after && this.now()-p.at>=0 && this.now()-p.at<.75 &&
      p.client?.length===2 && p.client.every((v,i)=>Number.isFinite(v)&&Math.abs(v-expected[i])<=2));
  }
  async move(point) {
    const l=this.state.geometry.layout;
    if(point.some((v,i)=>!Number.isFinite(v)||v<l.rect[i]+2||v>l.rect[i]+l.rect[i+2]-2))throw Error('Pointer would leave the game frame');
    for(let attempt=0;attempt<3;attempt++) {
      if(attempt) {
        await this.valid(); // Never resend into a changed table, frame or session.
        this.report.pointerRetries=(this.report.pointerRetries||0)+1;
      }
      const at=this.now();await this.send('Input.dispatchMouseEvent',{type:'mouseMoved',x:point[0],y:point[1],button:this.held?'left':'none',buttons:this.held?1:0});
      this.state.lastPoint=point;this.state.lastMove=at;
      await this.wait(250);
      if(await this.pointerAt(point,'mousemove',at))return at;
      const p=this.lastPointerObservation;
      this.report.lastPointerFailure={at:this.now(),requested:point,held:this.held,
        observedAt:p?.at??null,kind:p?.kind??null,client:p?.client??null};
    }
    throw Error('Game did not confirm the requested pointer position');
  }
  async cancelHeld() {
    if(this.cancellation)return this.cancellation;
    this.cancellation=this.cancelHeldInner();
    try{return await this.cancellation;}finally{this.cancellation=null;}
  }
  async releaseAtZero() {
    // A timer reset can already have cleared power. Moving first can create a
    // new pull from the game's new origin. Two fresh zero samples and an
    // unchanged observed pointer authorize only mouse-up, never another move.
    const first=await this.valid({zero:true});
    const pointer=await this.pointer(),l=this.state.geometry.layout;
    if(!pointer?.client?.every(Number.isFinite)||pointer.client.length!==2)return false;
    const point=pointer.client.map((v,i)=>l.rect[i]+v/l.size[i]*l.rect[i+2]);
    if(point.some((v,i)=>v<l.rect[i]+2||v>l.rect[i]+l.rect[i+2]-2))return false;
    await this.wait(100);
    const s=await this.valid({zero:true,freshAfter:first.at});
    if(!same(pointer,await this.pointer()))return false;
    const at=this.now();
    await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:point[0],y:point[1],button:'left',buttons:0,clickCount:1});
    await this.wait(100);
    await this.valid({zero:true,freshAfter:at});
    if(!await this.pointerAt(point,'mouseup',at))throw Error('Zero-power mouse release was not confirmed');
    this.held=false;delete this.report.cancelReason;
    this.report.steps.push({kind:'zero-release',at:this.now(),measuredAt:s.at,power:0,point,confirmed:true});
    return true;
  }
  async releaseExitedScene() {
    // An opponent can leave while a pull is held. The retired scene retains
    // its last power value, so it cannot satisfy the normal zero-power path.
    // Only two fresh, unchanged, explicitly exited scene reads permit up.
    // Never move the pointer, start a new pull, or accept a running/unknown scene.
    const check=()=>{
      const s=this.sample(),c=s?.controls,g=c?.geometry;
      if(!this.alive()||this.request?.action!=='match-shot'||s?.session!==this.request.session||
        s?.build!=='4.4.3_8602f'||s.sceneStatus!=='exited'||s.status!=='stationary'||
        !Number.isFinite(s.at)||this.now()-s.at<0||this.now()-s.at>=.75||
        c?.visible!==0||c.diagnosticOnly!==true||c.turnState?.stateId!==1||!this.allowedMode(s)||
        !same((this.ballKey||ballsKey)(s),this.state?.balls)||!g||
        !layoutSample(g.layout,this.now())||this.now()-g.at<0||this.now()-g.at>=.75||
        !same(frameKey(g),this.state.frame))throw Error('Exited scene release not confirmed');
      return s;
    };
    if(!allowedTab((await this.tab()).url))return false;
    const first=check(),pointer=await this.pointer(),l=this.state.geometry.layout;
    if(pointer?.client?.length!==2||!pointer.client.every(Number.isFinite))return false;
    const point=pointer.client.map((v,i)=>l.rect[i]+v/l.size[i]*l.rect[i+2]);
    if(point.some((v,i)=>v<l.rect[i]+2||v>l.rect[i]+l.rect[i+2]-2))return false;
    await this.wait(100);if(this.refresh)await this.refresh();
    if(check().at<=first.at||!same(pointer,await this.pointer()))return false;
    const at=this.now();
    await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:point[0],y:point[1],button:'left',buttons:0,clickCount:1});
    await this.wait(100);if(this.refresh)await this.refresh();
    if(check().at<=at||!await this.pointerAt(point,'mouseup',at))return false;
    this.held=false;delete this.report.cancelReason;
    this.report.steps.push({kind:'exited-scene-release',at:this.now(),point,confirmed:true,shotsAllowed:false});
    return true;
  }
  async cancelHeldInner() {
    if(!this.held)return true;
    this.emit('cancelling');
    // Forward travel clamps power at zero. Feedback, never distance, permits up.
    for(let attempt=0;attempt<8 && this.held;attempt++) {
      try {
        if(this.refresh)await this.refresh();
        if(this.sample()?.sceneStatus==='exited') {
          if(await this.releaseExitedScene())break;
          await this.wait(100);continue;
        }
        const initial=await this.valid();
        if(initial.controls.power===0) {
          if(await this.releaseAtZero())break;
          // Missing pointer evidence is not permission to start another pull.
          await this.wait(100);continue;
        }
        // A changed drag origin can need more than the old 64px total.
        // Stay in the observed frame; measured zero is still mandatory.
        const distance=[8,24,48,80,128,192,272,368][attempt],a=this.state.angle;
        const point=[this.state.origin[0]+distance*Math.cos(a),this.state.origin[1]-distance*Math.sin(a)];
        const at=await this.move(point);
        const s=await this.valid({freshAfter:at+.05});
        this.report.steps.push({kind:'cancel-feedback',at:this.now(),distance,point,
          before:initial.controls.power,power:s.controls.power});
        if(s.controls.power!==0)continue;
        if(!await this.pointerAt(point,'mousemove',at))continue;
        await this.releaseAtZero();
      } catch(error) {this.report.cancelReason=String(error.message||error).slice(0,160);await this.wait(150);}
    }
    this.emit(this.held?'needs-cancellation':'cancelled');
    return !this.held;
  }
  async run() {
    if(this.operation)return this.operation;
    this.operation=this.runInner();return this.operation;
  }
  async cancel() {
    this.cancelRequested=true;
    if(this.operation)await this.operation;
    return this.held?this.cancelHeld():true;
  }
  async runInner() {
    this.emit('waiting');
    try {
      const s=this.sample(),g=s?.controls?.geometry;
      if(!rackReady(s,this.now()) || !g || !layoutSample(g.layout,this.now()) ||
        !same(g.canvas?.canvasSize,[1154,768]) || g.canvas.dpr!==1 || g.layout.dpr!==1 ||
        Math.abs(g.layout.size[0]/g.layout.size[1]-1.5)>.01)
        throw Error('Leave the ordinary practice rack unbroken, at zero power, with current table geometry');
      this.state={balls:ballsKey(s),frame:frameKey(g),geometry:g};
      await this.valid({zero:true});
      const l=g.layout,origin=[l.rect[0]+l.rect[2]*.61,l.rect[1]+l.rect[3]*.66];
      this.state.origin=origin;
      const at=await this.move(origin);
      const aimed=await this.valid({zero:true,freshAfter:at+.05});
      this.state.angle=aimed.controls.angle;
      if(this.cancelRequested)throw Error('Test cancelled before holding');
      const downAt=this.now();
      // Mark potentially held BEFORE sending; a transport error may follow delivery.
      this.held=true;this.emit('holding');
      await this.send('Input.dispatchMouseEvent',{type:'mousePressed',x:origin[0],y:origin[1],button:'left',buttons:1,clickCount:1});
      await this.wait(250);
      await this.valid({zero:true,freshAfter:downAt+.05});
      if(!await this.pointerAt(origin,'mousedown',downAt))throw Error('Game did not confirm mouse hold');
      if(this.cancelRequested)throw Error('Cancellation requested');
      // In the pinned engine, touchesMoved can consume a move to decide
      // aim vs power mode, applying power only on a later move. Keep the
      // diagnostic bounded, and stop advancing as soon as power is observed.
      for(const distance of [12,24,36]) {
        if(this.cancelRequested)throw Error('Cancellation requested');
        await this.valid({zero:true});
        const a=this.state.angle,pulled=[origin[0]-distance*Math.cos(a),origin[1]+distance*Math.sin(a)];
        const movedAt=await this.move(pulled);
        const measured=await this.valid({freshAfter:movedAt+.05});
        this.report.steps.push({kind:'small-pull',distance,at:this.now(),measuredAt:measured.at,
          power:measured.controls.power,angle:measured.controls.angle,point:pulled});
        this.report.pullObserved=measured.controls.power>0;
        this.emit('pull-measured');
        if(this.report.pullObserved)break;
      }
    } catch(error) {this.report.reason=String(error.message||error).slice(0,200);}
    finally {
      if(this.held)await this.cancelHeld();
      this.emit(this.held?'needs-cancellation':this.report.pullObserved?'pull-cancel-observed':'stopped',{finished:this.now()});
    }
    return this.report;
  }
}
