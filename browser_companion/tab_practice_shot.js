import {validMatch,matchContext} from './tab_online_policy.js';
import {PracticeBreak} from './tab_practice_break.js';
import {frameKey} from './tab_pull_probe.js';
import {shotBalls,validShot,requestedSpin,spinMatches,cueScales} from './tab_shot_request.js';
import {ready} from './tab_input_probe.js';
import {locateSpinPoint} from './tab_spin_point.js';
import {AIM_TOLERANCE} from './tab_aim_policy.js';
const delta=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

export class PracticeShot extends PracticeBreak {
  constructor(api,request) {
    super(api);this.request=request;this.allowPotted=true;this.ballKey=shotBalls;
    this.report.action=request.action;this.decision=null;
  }
  allowedMode(s) {return this.request.action==='match-shot'?s?.controls?.opponentCue?.gameMode===5:super.allowedMode(s);}
  spinMatches(spin) {return spinMatches(requestedSpin(this.request.shot),spin,this.request.action==='match-shot');}
  async adjustHeld(d,live) {
    const c=this.report.checked,q=this.request.shot;
    if(!this.held||this.powerAdjusted||c.revision!==0||d.allow!==false||d.adjustPower!==q.power||
       !Number.isFinite(d.adjustPower)||Math.abs(d.adjustPower-c.power)<=.02||Math.abs(d.adjustPower-c.power)>1||
       d.angle!==c.angle||d.power!==c.power||this.now()>=d.expires||this.now()+1.5>=this.deadline)
      throw Error('Held correction rejected or stale');
    const steps=this.report.steps.filter(s=>s.kind==='shot-pull'||s.kind==='power-correction');
    const last=steps.at(-1),prior=steps.slice(0,-1).reverse().find(s=>last.distance-s.distance>=1&&last.power-s.power>=.1);
    const slope=prior?(last.power-prior.power)/(last.distance-prior.distance):NaN;
    if(!Number.isFinite(slope)||slope<=.05||slope>2)throw Error('Held correction has no measured pull response');
    this.powerAdjusted=true;this.decision=null;
    const sign=Math.sign(d.adjustPower-c.power),origin=this.state.origin;
    let travel=Math.min(4,Math.max(.5,Math.abs(d.adjustPower-c.power)/slope)),distance,s;
    // Subpixel browser movement can leave the integer game cursor unchanged.
    // Only that unchanged response permits another bounded step. Never chase
    // a wrong-direction/oversized response or make a second physics correction.
    for(let attempt=0;attempt<3;attempt++) {
      if(this.now()+.35>=this.deadline)throw Error('Held correction ran out of time');
      distance=last.distance+sign*travel;
      if(distance<0||distance>400)throw Error('Held correction exceeded bounded travel');
      const point=[origin[0]-distance*Math.cos(this.state.angle),origin[1]+distance*Math.sin(this.state.angle)];
      const at=await this.move(point);s=this.inputs(await this.fresh({freshAfter:at+.05}));
      this.report.steps.push({kind:'held-correction-probe',attempt:attempt+1,fromPower:c.power,
        power:s.controls.power,target:q.power,distance,at:s.at});
      if(s.controls.angle!==c.angle||!same(s.controls.spin,c.spin))throw Error('Held correction input changed');
      if(s.controls.power!==c.power)break;
      if(attempt===2||travel===4)throw Error('Held correction did not move game power');
      travel=Math.min(4,travel+.75);
    }
    if(s.controls.angle!==c.angle||!same(s.controls.spin,c.spin)||Math.abs(s.controls.power-c.power)>1||
       Math.abs(s.controls.power-q.power)>.6||(s.controls.power-c.power)*(q.power-c.power)<=0)
      throw Error('Held correction exceeded the reachable power bounds');
    // Integer game coordinates can cross the target in one pixel. This is
    // only a new measurement: the controller must approve its actual physics.
    this.report.steps.push({kind:'checked-power-correction',fromPower:c.power,power:s.controls.power,target:q.power,distance,at:s.at});
    this.report.checked={at:s.at,angle:s.controls.angle,power:s.controls.power,spin:s.controls.spin,revision:1};
    this.checkStarted=this.now();this.emit('awaiting-release-check');
  }
  recheckPower(s) {
    const old=this.report.checked,c=s.controls,revision=old.revision||0;
    if(this.request.action!=='match-shot'||this.now()-this.checkStarted>1.5||revision>=2||
       c.angle!==old.angle||!same(c.spin,old.spin)||!Number.isFinite(c.power)||c.power<0||c.power>100||
       c.power===old.power)return false;
    // Ask the shared Python controller policy. Only its fresh approval may
    // release; this adapter does not decide which power changes are acceptable.
    this.report.steps.push({kind:'power-readback-recheck',before:old.power,after:c.power,at:s.at});
    this.report.checked={at:s.at,angle:c.angle,power:c.power,spin:c.spin,revision:revision+1};
    this.decision=null;this.emit('awaiting-release-check');return true;
  }
  inputs(s,options={}) {
    if(this.request.action==='match-shot'&&!matchContext(s,this.request.match))throw Error('Online rule context changed');
    if(this.cancelRequested||this.now()>this.deadline)throw Error('Practice shot cancelled or expired');
    const c=s.controls,scales=cueScales(c);
    if(!scales||scales.id!==this.state.cueId||scales.maxStrength!==this.state.maxStrength||
      scales.maxSpin!==this.state.maxSpin||c.phase!==this.state.phase||
      !this.spinMatches(c.spin)||(options.zero&&c.power!==0))throw Error('Practice spin or cue settings changed');
    if(delta(s.controls.angle,this.request.shot.angle)>AIM_TOLERANCE)throw Error('Measured aim differs from planned shot');
    return s;
  }
  async measuredPoint(point,at,{zero=false,aiming=false}={}) {
    // Pair the game reading with the pointer that produced it. A later native
    // mouse event can otherwise invalidate move()'s earlier acknowledgement.
    for(let attempt=0;attempt<3;attempt++) {
      const s=await this.fresh({zero,freshAfter:at+.05});
      const matches=await this.pointerAt(point,'mousemove',at),p=this.lastPointerObservation;
      if(matches && s.at>=p.at+.05)return aiming?s:this.inputs(s,{zero});
      if(!matches)this.report.lastPointerFailure={at:this.now(),requested:point,held:this.held,
        observedAt:p?.at??null,kind:p?.kind??null,client:p?.client??null};
      if(attempt===2||this.now()+.6>=this.deadline)throw Error('Pointer and measured input did not settle together');
      if(!aiming)this.inputs(s,{zero});
      this.report.steps.push({kind:'pointer-measurement-retry',at:this.now(),point,
        sampledAt:s.at,pointerAt:p?.at??null,client:p?.client??null,power:s.controls.power});
      at=await this.move(point);
    }
  }
  observeLaunch() {
    if(!super.observeLaunch())return false;
    const l=this.report.launch,c=this.report.checked;
    this.report.launchMatched=Number.isFinite(l.force)&&this.state.maxStrength>0&&
      Math.abs(l.force/this.state.maxStrength-c.power/100)<.002&&delta(l.angle,c.angle)<=AIM_TOLERANCE&&delta(l.angle,this.request.shot.angle)<=AIM_TOLERANCE&&
      Array.isArray(l.scaledSpin)&&l.scaledSpin.length===2&&l.scaledSpin.every((v,i)=>Math.abs(v-c.spin[i]*this.state.maxSpin)<2e-6);
    return true;
  }
  async runInner() {
    this.emit('preparing-shot');
    try {
      const s=this.sample(),g=s?.controls?.geometry,q=this.request.shot;
      if(!validShot(q)||!ready(s,this.now(),this.request.action==='match-shot'?5:7)||
        (this.request.action==='match-shot'&&(!validMatch(this.request.match)||!matchContext(s,this.request.match)))||!same(shotBalls(s),q.balls)||!same(frameKey(g),q.frame)||
        !same(g?.canvas?.canvasSize,[1154,768])||s.controls.spin?.length!==2||s.controls.spin.some(v=>!Number.isFinite(v)))
        throw Error('Practice shot requires the exact planned stationary scene');
      this.deadline=Math.min(this.now()+17,this.request.expires);
      const scales=cueScales(s.controls);
      if(!scales)throw Error('Selected game cue levels unavailable');
      this.state={balls:q.balls,frame:q.frame,geometry:g,angle:q.angle,
        maxStrength:scales.maxStrength,maxSpin:scales.maxSpin,cueId:scales.id,phase:s.controls.phase};
      if(!this.spinMatches(s.controls.spin)) {
        if(!q.spinPoint)throw Error('Center spin required for legacy practice requests');
        const spinPoint=await locateSpinPoint(this,q);
        this.state.origin=spinPoint;
        if(this.cancelRequested)throw Error('Cancelled before setting spin');
        this.held=true;this.emit('setting-spin');const at=this.now();
        await this.send('Input.dispatchMouseEvent',{type:'mousePressed',x:spinPoint[0],y:spinPoint[1],button:'left',buttons:1,clickCount:1});
        await this.wait(250);await this.fresh({zero:true,freshAfter:at+.05});
        if(!await this.pointerAt(spinPoint,'mousedown',at))throw Error('Spin press not confirmed');
        const moved=await this.move(spinPoint);await this.fresh({zero:true,freshAfter:moved+.05});
        await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:spinPoint[0],y:spinPoint[1],button:'left',buttons:0,clickCount:1});
        this.held=false;await this.wait(250);
        const spinRead=await this.fresh({zero:true,freshAfter:moved+.05});
        this.report.spinTarget.observedSpin=spinRead.controls.spin;
        if(!this.spinMatches(spinRead.controls.spin))throw Error('Game spin did not match the attainable target');
        this.report.steps.push({kind:'spin-confirmed',spin:spinRead.controls.spin,point:spinPoint,at:spinRead.at});
      }
      let aimed=false;
      for(const point of q.points) {
        if(this.cancelRequested)throw Error('Practice shot cancelled');
        await this.fresh({zero:true});
        const at=await this.move(point),measured=await this.measuredPoint(point,at,{zero:true,aiming:true});
        this.report.steps.push({kind:'aim',point,angle:measured.controls.angle,at:measured.at});
        if(delta(measured.controls.angle,q.angle)<=AIM_TOLERANCE) {
          this.inputs(measured,{zero:true});this.state.origin=point;this.state.angle=measured.controls.angle;aimed=true;break;
        }
      }
      if(!aimed)throw Error('No supplied point attained the planned angle');
      const origin=this.state.origin;
      // Following a scratch the first click can confirm aim without entering
      // the pull state. Match the existing native controller: a zero-power
      // click and release, freshly verified, before the separate held pull.
      const primeAt=this.now();this.held=true;this.emit('confirming-aim');
      await this.send('Input.dispatchMouseEvent',{type:'mousePressed',x:origin[0],y:origin[1],button:'left',buttons:1,clickCount:1});
      await this.wait(250);
      const prime=this.inputs(await this.fresh({zero:true,freshAfter:primeAt+.05}),{zero:true});
      if(!await this.pointerAt(origin,'mousedown',primeAt))throw Error('Game did not confirm the aim click');
      const primeUp=this.now();
      await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:origin[0],y:origin[1],button:'left',buttons:0,clickCount:1});
      this.held=false;await this.wait(250);
      this.inputs(await this.fresh({zero:true,freshAfter:primeUp+.05}),{zero:true});
      if(!await this.pointerAt(origin,'mouseup',primeUp))throw Error('Game did not confirm the zero-power aim release');
      this.report.steps.push({kind:'aim-confirmed',at:this.now(),measuredAt:prime.at,power:prime.controls.power,point:origin});
      const downAt=this.now();this.held=true;this.emit('pulling-shot');
      await this.send('Input.dispatchMouseEvent',{type:'mousePressed',x:origin[0],y:origin[1],button:'left',buttons:1,clickCount:1});
      await this.wait(250);this.inputs(await this.fresh({zero:true,freshAfter:downAt+.05}),{zero:true});
      if(!await this.pointerAt(origin,'mousedown',downAt))throw Error('Game did not confirm the hold');
      let distance=0,previous=null,atTarget=false,corrections=0;
      for(let n=0;n<40;n++) {
        const current=distance?await this.measuredPoint(this.state.lastPoint,this.state.lastMove):this.inputs(await this.fresh());
        const power=current.controls.power;
        if(distance>=36&&power===0)throw Error('Cue pull did not respond after 36 pixels; cancelling');
        if(Math.abs(power-q.power)<=(q.power===100?.05:.6)){atTarget=true;break;}
        if(power>q.power+.6) {
          // Keep holding: a small forward movement reduces pull power. Do not
          // release or reuse an approval until fresh measured input is checked.
          const failed=this.report.lastPointerFailure;
          if(power-q.power>3&&!this.restoredOvershoot&&failed?.held&&
              this.now()-failed.at<2&&this.now()+1<this.deadline) {
            // One observed pointer disturbance permits restoring exactly the
            // last requested point, never increasing power or changing aim.
            this.restoredOvershoot=true;previous=null;
            const point=this.state.lastPoint,at=await this.move(point);
            const measured=await this.measuredPoint(point,at);
            this.report.steps.push({kind:'restored-held-point',at:measured.at,point,
              distance,fromPower:power,power:measured.controls.power});
            this.emit('pulling-shot');continue;
          }
          if(power-q.power>3||corrections>=3)throw Error('Power overshot the plan; cancelling');
          const backoff=Math.min(6,Math.max(.5,distance/power*(power-q.power)*.65));
          distance=Math.max(0,distance-backoff);corrections++;previous=null;
          const point=[origin[0]-distance*Math.cos(this.state.angle),origin[1]+distance*Math.sin(this.state.angle)];
          const at=await this.move(point),measured=await this.measuredPoint(point,at);
          this.report.steps.push({kind:'power-correction',distance,fromPower:power,power:measured.controls.power,
            attempt:corrections,at:measured.at});this.emit('pulling-shot');continue;
        }
        let step=12;
        if(previous&&power>previous.power+.1)step=Math.max(.5,Math.min(24,(distance-previous.distance)/(power-previous.power)*(q.power-power)*.65));
        else if(power>0)step=1;
        // Like native practice_pull_control.step, also bound travel by the
        // cumulative measured response. One unusually small pixel increment
        // must not inflate the final step and overshoot an otherwise valid shot.
        if(distance>=2&&power>=1)step=Math.min(step,Math.max(.5,distance/power*(q.power-power)*.65));
        previous={distance,power};distance+=step;
        if(distance>400)throw Error('Pull exceeded its bounded travel');
        const point=[origin[0]-distance*Math.cos(this.state.angle),origin[1]+distance*Math.sin(this.state.angle)];
        const at=await this.move(point),measured=await this.measuredPoint(point,at);
        this.report.steps.push({kind:'shot-pull',distance,power:measured.controls.power,at:measured.at});this.emit('pulling-shot');
      }
      if(!atTarget)throw Error('Planned power was not reached');
      const measured=this.inputs(await this.fresh());
      this.checkStarted=this.now();
      this.report.checked={at:measured.at,angle:measured.controls.angle,power:measured.controls.power,spin:measured.controls.spin,revision:0};
      this.emit('awaiting-release-check');
      let approved=false;
      for(let n=0;n<35;n++) {
        const live=this.inputs(await this.fresh()),d=this.decision,c=this.report.checked;
        if(live.controls.angle!==c.angle||live.controls.power!==c.power||!same(live.controls.spin,c.spin)) {
          if(this.recheckPower(live))continue;
          throw Error('Inputs changed during physics check');
        }
        if(d) {
          if((d.revision||0)!==c.revision){this.decision=null;await this.wait(100);continue;}
          if(q.spin&&(!d.spin||!d.spin.every((v,i)=>Math.abs(v-c.spin[i])<1e-6)))throw Error('Spin release approval missing or changed');
          if('adjustPower' in d){await this.adjustHeld(d,live);continue;}
          if(!d.allow||this.now()>=d.expires||d.angle!==c.angle||d.power!==c.power)throw Error('Release rejected or stale');
          const final=this.inputs(await this.fresh({freshAfter:live.at}));
          if(final.controls.angle!==d.angle||final.controls.power!==d.power||!same(final.controls.spin,c.spin)) {
            if(this.recheckPower(final))continue;
            throw Error('Approved inputs changed');
          }
          if(this.now()>=d.expires)throw Error('Release approval expired');
          if(!await this.pointerAt(this.state.lastPoint,'mousemove',this.state.lastMove)) {
            // A long physics check ages the pointer observation: resend the
            // same held point and require an independent identical reading.
            const at=await this.move(this.state.lastPoint),again=this.inputs(await this.fresh({freshAfter:at+.05}));
            if(again.controls.angle!==d.angle||again.controls.power!==d.power||!same(again.controls.spin,c.spin)) {
              if(this.recheckPower(again))continue;
              throw Error('Held-point recheck changed approved inputs');
            }
            if(this.now()>=d.expires)throw Error('Release approval expired');
          }
          this.report.releaseAttempted=true;this.report.releaseAt=this.now();
          await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:this.state.lastPoint[0],y:this.state.lastPoint[1],button:'left',buttons:0,clickCount:1});
          this.held=false;approved=true;break;
        }
        await this.wait(100);
      }
      if(!approved)throw Error('No timely physics approval; cancelling');
      this.emit('waiting-for-launch');
      for(let i=0;i<25;i++){if(this.observeLaunch())break;await this.wait(100);}
    }catch(e){this.report.reason=String(e.message||e).slice(0,200);}
    finally {
      if(this.held)await this.cancelHeld();
      this.emit(this.held?'needs-cancellation':this.report.launch?(this.report.launchMatched?'shot-launch-observed':'shot-launch-mismatch'):
        this.report.releaseAttempted?'release-unconfirmed':'stopped',{finished:this.now()});
    }
    return this.report;
  }
}
