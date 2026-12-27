// Pinned GoldenShotTableBehaviour / BallPropertiesGoldenShot (4.4.3_8602f).
// Diagnostic measurements only: no launch, game calls, or memory writes.
import {readTableGeometry,SCRIPT} from './adapter.js';
import {readRenderFrame} from './render_frame.js';

// updateCue (40037) runs while merely aiming. The ordinary setPower hook is
// not called on an untouched Lucky table after reconnecting the extension.
export const LUCKY_OFFSET=7695460;
export const LUCKY_MARKER='POOL_AIM_LOCAL_LUCKY_CUE_V1';
export const LUCKY_CONDITION=`(()=>{try{const memory=memories["$env.memory"],cue=$var0.value,
v=new DataView(memory.buffer),u=p=>v.getUint32(p,true),o=p=>u(u(p)),engine=u(cue+o(24174600)),
list=u(engine+o(23612916)),n=u(list+4),data=u(list+12);
if(n>=2&&n<=17&&Array.from({length:n},(_,i)=>u(u(data+4*i)+116)).filter(t=>t===6).length===1)
console.debug(${JSON.stringify(LUCKY_MARKER)},cue,memory);}catch{}return false;})()`;
export function luckyEvent(params,scriptId) {
  const a=params?.args;
  if(a?.[0]?.value!==LUCKY_MARKER||!a[2]?.objectId||!Number.isInteger(a[1]?.value)||a[1].value<=0||a[1].value>=2**32||
      !params.stackTrace?.callFrames?.some(f=>f.scriptId===scriptId&&f.url===SCRIPT&&f.columnNumber===LUCKY_OFFSET))return null;
  return {kind:'cue',controller:a[1].value,memory:a[2].objectId};
}

export function readLucky(cue, spin=null, diagnostic=false) {
  let stage="cue", facts={};
  const decline=()=>diagnostic?{mode:"lucky-unavailable",stage,facts}:null;
  try {
    const v=new DataView(this.buffer),u=p=>v.getUint32(p,true),d=p=>v.getFloat64(p,true),
      f=p=>v.getFloat32(p,true),o=p=>u(u(p));
    const pointer=p=>Number.isInteger(p)&&p>0&&p%4===0&&p<v.byteLength-4096;
    const offset=p=>{const n=o(p);if(n<0||n>4096||n%4)throw Error('layout');return n;};
    if(!pointer(cue))return decline();
    const engine=u(cue+offset(24174600));if(!pointer(engine))return decline();
    const properties=u(engine+offset(23612912));if(!pointer(properties))return decline();
    // Ball type 6 and the matching GoldenShot property pointer jointly identify
    // this mode. An ordinary numbered rack cannot pass this reader.
    stage="ball-list";
    const list=u(engine+offset(23612916)),count=u(list+4),data=u(list+12);facts={count};
    if(count<2||count>17||!pointer(data)||o(19702468)!==124)return decline();
    const balls=Array.from({length:count},(_,index)=>{
      const p=u(data+index*4);if(!pointer(p))throw Error('ball pointer');
      return {index,address:p,type:u(p+116),number:u(p+124),radius:d(p+80),
        position:[d(p+32),d(p+40)],velocity:[d(p+48),d(p+56)],
        angular:[d(p+8),d(p+16),d(p+24)],state:u(p+120)};
    });
    stage="ball-identities";facts={balls:balls.map(b=>[b.type,b.number,b.radius])};
    if(new Set(balls.map(b=>b.address)).size!==count||balls[0].type!==0||balls[0].number!==0||
        balls.filter(b=>b.type===0).length!==1||balls.filter(b=>b.type===6).length!==1||
        balls.some(b=>!([0,6,7].includes(b.type))||b.number!==(b.type===0?0:b.type===6?1000:1001)||
          Math.abs(b.radius-3.800475)>1e-9||!Number.isFinite(b.radius)||b.state>16||
          [...b.position,...b.velocity,...b.angular].some(n=>!Number.isFinite(n)||Math.abs(n)>2000)||
          b.position.some(n=>Math.abs(n)>1024)))return decline();
    stage="gold-property";
    const gold=balls.find(b=>b.type===6);
    if(u(properties+offset(19726276))!==gold.address)return decline();
    // The C++ GoldenShotTable definition embeds targetArea at +40, with a
    // vector<Target> at +52 (getter 1138). Each Target is string[12], radius f32.
    stage="target-definition";facts={};
    const definition=properties+offset(19726256),begin=u(definition+52),end=u(definition+56);
    const rings=(end-begin)/16;facts={rings};
    if(!pointer(begin)||!Number.isInteger(rings)||rings<1||rings>8||end>v.byteLength)return decline();
    const string=p=>{
      const long=v.getUint8(p+11)&128,n=long?u(p+4):v.getUint8(p+11),start=long?u(p):p;
      if(n<1||n>64||start+n>v.byteLength)throw Error('target id');
      const bytes=new Uint8Array(this.buffer,start,n);
      if([...bytes].some(b=>b<32||b>126))throw Error('target id');
      return String.fromCharCode(...bytes);
    };
    stage="target-values";
    const target={position:[f(definition+44),f(definition+48)],scale:f(definition+40),
      rings:Array.from({length:rings},(_,i)=>({id:string(begin+i*16),baseRadius:f(begin+i*16+12)}))};
    facts={target};
    if([...target.position,target.scale,...target.rings.map(r=>r.baseRadius)].some(n=>!Number.isFinite(n)||Math.abs(n)>1024)||
        target.scale<=0||target.rings.some(r=>r.baseRadius<=0))return decline();
    stage="animated-target";facts={};
    const origin=properties+offset(19726264),animated=u(properties+offset(19726268));
    let animatedTarget=null;
    if(pointer(animated)) {
      const position=animated+offset(24862472);
      animatedTarget={position:[f(position),f(position+4)],scale:[f(animated+offset(24862468)),f(animated+offset(24862464))]};
      if([...animatedTarget.position,...animatedTarget.scale].some(n=>!Number.isFinite(n)||Math.abs(n)>1e5))return decline();
      // GoldenShotAnimatedTargets.getHeight (73884) multiplies its target
      // sprite's contentSize.height by scaleY. Preserve the raw UI height;
      // the world conversion in 19572 is verified separately against pixels.
      const sprite=u(animated+offset(21047124));
      if(pointer(sprite)) {
        const height=f(sprite+offset(24862476)+4),scaleY=f(sprite+offset(24862464));
        if(Number.isFinite(height)&&height>0&&height<1e5&&Number.isFinite(scaleY)&&scaleY>0&&scaleY<100)
          animatedTarget.height=Math.fround(height*scaleY);
      }
    }
    // This is not yet a scoring radius: the game's scoring getters also use
    // the animated target's height and the viewport-dependent render scale.
    stage="cue-fields";
    const value={mode:'lucky-shot',diagnosticOnly:true,engine,properties,balls,target,
      tableOrigin:[f(origin),f(origin+4)],animatedTarget,
      maxStrength:d(781040),maxSpin:d(781048),spin:null,
      cue:{address:cue,power:d(cue+offset(24174608))*100,
        angle:d(u(cue+offset(24174604))+24),visible:v.getUint8(cue+o(24174624)),phase:u(cue+offset(24174972))},
      tablePhysics:readTableGeometry.call(this,engine),renderFrame:readRenderFrame.call(this,engine)};
    if(pointer(spin)) {
      const at=spin+offset(24191356),s=[d(at),d(at+8)];
      if(s.every(Number.isFinite)&&Math.hypot(...s)<=1.000001)value.spin=s;
    }
    facts={cue:value.cue,maxStrength:value.maxStrength,maxSpin:value.maxSpin};
    if(!Number.isFinite(value.maxStrength)||value.maxStrength<100||value.maxStrength>1100||
        !Number.isFinite(value.maxSpin)||value.maxSpin<.1||value.maxSpin>2||
        !Number.isFinite(value.cue.power)||value.cue.power<0||value.cue.power>100||
        !Number.isFinite(value.cue.angle)||Math.abs(value.cue.angle)>100||![0,1].includes(value.cue.visible)||value.cue.phase>16)return decline();
    return value;
  }catch{return decline();}
}
export const READ_LUCKY=`function(cue,spin,diagnostic){const readTableGeometry=${readTableGeometry.toString()};const readRenderFrame=${readRenderFrame.toString()};return (${readLucky.toString()}).call(this,cue,spin,diagnostic);}`;
