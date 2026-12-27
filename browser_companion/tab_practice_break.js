// One explicitly requested standard practice break. No navigation or online play.
import {PullProbe,rackReady,ballsKey,frameKey} from './tab_pull_probe.js';
import {layoutSample} from './spin_input.js';
const errorAngle=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));

export class PracticeBreak extends PullProbe {
  constructor(api) {super(api);this.report.shotsAllowed=true;this.report.action='practice-break';}
  observeLaunch() {
    const launch=this.launch?.();
    if(!this.report.releaseAttempted || !launch || launch.at<this.report.releaseAt || launch.at-this.report.releaseAt>=5)return false;
    this.report.launch={at:launch.at,angle:launch.angle,force:launch.force,scaledSpin:launch.scaledSpin};
    this.report.launchMatched=Number.isFinite(launch.force)&&this.state.maxStrength>0&&
      Math.abs(launch.force/this.state.maxStrength-1)<.002 &&
      errorAngle(launch.angle,this.report.checked.angle)<.005 &&
      Array.isArray(launch.scaledSpin)&&launch.scaledSpin.length===2&&launch.scaledSpin.every(v=>v===0);
    this.held=false;return true;
  }
  async cancelHeld() {
    if(this.observeLaunch())return true;
    const cancelled=await super.cancelHeld();
    return this.observeLaunch() || cancelled;
  }
  async fresh(options={}) {
    // Measurements and geometry are published at different rates. Wait for a
    // bounded fresh pair rather than relaxing either freshness requirement.
    let last,requested=false;
    for(let i=0;i<10;i++) {
      try {
        const sample=await this.valid(options);
        if(requested) {
          this.report.freshness.recovered++;
          this.report.freshness.lastRecovery={at:this.now(),sampleAge:this.now()-sample.at,
            geometryAge:this.now()-sample.controls.geometry.at};
        }
        return sample;
      }catch(e){last=e;}
      if(!this.alive())break;
      if(this.cancelRequested||Number.isFinite(this.deadline)&&this.now()>=this.deadline)break;
      // Ask for a new read once instead of relying only on the periodic poll.
      // The identical validation runs again before any input is authorized.
      const unchanged=last?.validation?.frameMatches&&last?.validation?.ballMapMatches&&last?.validation?.stationary;
      if((i===0||i===4&&unchanged||i===8&&unchanged) && last?.validation && this.refresh) {
        requested=true;
        this.report.freshness??={requested:0,recovered:0};
        this.report.freshness.requested++;
        this.report.freshness.lastFailure=last.validation;
        try{await this.refresh();}catch{/* Keep the original bounded validation. */}
      }
      await this.wait(100);
    }
    if(last?.validation)this.report.validationFailure=last.validation;
    throw last;
  }
  inputs(s,{zero=false}={}) {
    if(this.cancelRequested)throw Error('Practice break cancelled');
    if(this.now()>this.deadline)throw Error('Practice break input deadline exceeded');
    const c=s.controls;
    if(errorAngle(c.angle,this.state.angle)>.005 ||
       c.maxStrength!==this.state.maxStrength || c.maxSpin!==this.state.maxSpin || c.phase!==this.state.phase ||
       !Array.isArray(c.spin)||c.spin.length!==2||c.spin.some(v=>!Number.isFinite(v)||v!==0) ||
       (zero&&c.power!==0))throw Error('Break requires confirmed straight aim and center spin');
    return s;
  }
  async runInner() {
    this.emit('preparing-break');
    try {
      const s=this.sample(),g=s?.controls?.geometry;
      if(!rackReady(s,this.now()) || !g || !layoutSample(g.layout,this.now()) ||
         JSON.stringify(g.canvas?.canvasSize)!=='[1154,768]' || g.canvas.dpr!==1 || g.layout.dpr!==1 ||
         Math.abs(g.layout.size[0]/g.layout.size[1]-1.5)>.01)
        throw Error('Leave an untouched standard practice rack at zero power');
      this.deadline=this.now()+15;
      this.state={balls:ballsKey(s),frame:frameKey(g),geometry:g,angle:0,
        maxStrength:s.controls.maxStrength,maxSpin:s.controls.maxSpin,phase:s.controls.phase};
      const initial=await this.fresh({zero:true});
      if(!Array.isArray(initial.controls.spin)||initial.controls.spin.length!==2||initial.controls.spin.some(v=>v!==0))
        throw Error('Practice break requires center spin');
      // Pinned web input origin (40007/40010/45518), not the rendered sprite
      // center. Engine angle feedback below must independently confirm it.
      const f=Math.fround,scale=f(f(f(1154/768)-f(1.3333))*f(1.32))+3.11811023622047;
      const cy=f(100+f(63.5*scale)),cx=577-63.5/f(1/f(scale));
      const l=g.layout,c=g.canvas,canvasPoint=[cx+200,768-cy];
      const origin=canvasPoint.map((v,i)=>l.rect[i]+(c.canvasRect[i]+v/c.canvasSize[i]*Math.trunc(c.canvasRect[i+2]))*l.rect[i+2]/l.size[i]);
      this.state.origin=origin;
      const moved=await this.move(origin);
      const aimed=this.inputs(await this.fresh({zero:true,freshAfter:moved+.05}),{zero:true});
      this.state.angle=aimed.controls.angle;
      this.report.aim={angle:this.state.angle,point:origin,measuredAt:aimed.at};
      const downAt=this.now();this.held=true;this.emit('pulling-break');
      await this.send('Input.dispatchMouseEvent',{type:'mousePressed',x:origin[0],y:origin[1],button:'left',buttons:1,clickCount:1});
      await this.wait(250);
      this.inputs(await this.fresh({zero:true,freshAfter:downAt+.05}),{zero:true});
      if(!await this.pointerAt(origin,'mousedown',downAt))throw Error('Game did not confirm the hold');
      let distance=0,previous=null,released=false;
      for(let n=0;n<40;n++) {
        const current=this.inputs(await this.fresh()),power=current.controls.power;
        if(power>=99.95) {
          const final=this.inputs(await this.fresh({freshAfter:current.at}));
          if(final.controls.power<99.95)throw Error('Break power changed before release');
          if(!await this.pointerAt(this.state.lastPoint,'mousemove',this.state.lastMove))throw Error('Pull pointer changed before release');
          this.report.checked={at:final.at,power:final.controls.power,angle:final.controls.angle,spin:final.controls.spin};
          // A lost response does not establish whether the release arrived.
          // Recovery requires an observed launch or measured-zero cancellation.
          this.report.releaseAttempted=true;this.report.releaseAt=this.now();
          await this.send('Input.dispatchMouseEvent',{type:'mouseReleased',x:this.state.lastPoint[0],y:this.state.lastPoint[1],button:'left',buttons:0,clickCount:1});
          this.held=false;released=true;break;
        }
        let step=12;
        if(previous && power>previous.power+.1) {
          const pixelsPerPercent=(distance-previous.distance)/(power-previous.power);
          step=Math.max(1,Math.min(24,pixelsPerPercent*(100-power)*.75));
        } else if(power>0)step=12;
        previous={distance,power};distance+=step;
        if(distance>400)throw Error('Break pull exceeded its bounded travel');
        const point=[origin[0]-distance*Math.cos(this.state.angle),origin[1]+distance*Math.sin(this.state.angle)];
        const at=await this.move(point),measured=this.inputs(await this.fresh({freshAfter:at+.05}));
        this.report.steps.push({kind:'break-pull',distance,power:measured.controls.power,at:this.now(),measuredAt:measured.at});
        this.emit('pulling-break');
      }
      if(!released)throw Error('Full break power was not reached');
      this.emit('waiting-for-launch');
      for(let n=0;n<25;n++) {
        if(this.observeLaunch())break;
        await this.wait(100);
      }
    } catch(e) {this.report.reason=String(e.message||e).slice(0,200);}
    finally {
      if(this.held)await this.cancelHeld();
      this.emit(this.held?'needs-cancellation':this.report.launch?(this.report.launchMatched?'break-launch-observed':'break-launch-mismatch'):
        this.report.releaseAttempted?'release-unconfirmed':'stopped',{finished:this.now()});
    }
    return this.report;
  }
}
