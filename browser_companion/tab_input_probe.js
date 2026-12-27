// Explicit practice-only feasibility check. No mouse press/release or shots.
import {allowedTab} from './adapter.js';
import {READ_LAYOUT,layoutSample} from './spin_input.js';

export function ready(sample,now,mode=7) {
  const c=sample?.controls;
  return !!(sample && Number.isFinite(sample.at) && now-sample.at>=0 && now-sample.at<.75 &&
    sample.sceneStatus==='running' && c?.visible===1 && !c.diagnosticOnly && c.power===0 &&
    Number.isFinite(c.angle) && c.opponentCue?.gameMode===mode && sample.balls?.length===16 &&
    sample.balls[0].state===1 && typeof sample.balls[0].placement?.movable==='boolean' &&
    sample.balls.every(b=>b.state===4 || (b.state===1 && b.velocity?.length===2 &&
      b.velocity.every(v=>Number.isFinite(v)&&Math.abs(v)<.001))));
}

export async function probe({send,tab,sample,pointer,alive,publish,wait,now=()=>Date.now()/1000}) {
  const report={id:crypto.randomUUID(),started:now(),status:'waiting',steps:[],shotsAllowed:false};
  let identity;
  const check=async()=>{
    if(!alive())throw Error('Test stopped or measurement session changed.');
    const selected=await tab();
    if(!allowedTab(selected.url))throw Error('Selected tab left the pool game.');
    const value=sample();
    if(!ready(value,now()) || JSON.stringify(value.balls.map(b=>[b.address,...b.position]))!==JSON.stringify(identity))
      throw Error('Practice state changed; test stopped without a shot.');
    return value;
  };
  publish(report);
  try {
    if(!alive())throw Error('Test stopped or measurement session changed.');
    const initial=sample();
    if(!ready(initial,now()))throw Error('Load an ordinary practice table and wait at zero power.');
    identity=initial.balls.map(b=>[b.address,...b.position]);
    // Time to close the popup and use another window. Do not activate Chrome.
    await wait(4000);
    for(const [u,v] of [[.68,.57],[.77,.69],[.61,.66]]) {
      const before=(await check()).controls.angle;
      const raw=await send('Runtime.evaluate',{expression:READ_LAYOUT,returnByValue:true});
      const layout=layoutSample(raw.result?.value,now());
      if(!layout)throw Error('Fresh game-frame layout unavailable.');
      const [x,y,w,h]=layout.rect;
      const point=[x+w*u,y+h*v];
      if(point.some((n,i)=>n<0||n>=layout.viewport[i]))throw Error('Game frame is outside the viewport.');
      await check();
      const dispatched=now();
      await send('Input.dispatchMouseEvent',{type:'mouseMoved',x:point[0],y:point[1],button:'none',buttons:0});
      await wait(450);
      const after=await check();
      // The game's aim normally needs a click. Verify delivery through the
      // existing trusted canvas-event observer; do not infer aim from a move.
      const observed=await pointer();
      const expected=[u*layout.size[0],v*layout.size[1]];
      const delivered=!!(observed?.kind==='mousemove' && observed.at>=dispatched &&
        now()-observed.at<.75 && Array.isArray(observed.client) && observed.client.length===2 &&
        observed.client.every((n,i)=>Number.isFinite(n)&&Math.abs(n-expected[i])<=2));
      const focus=await send('Runtime.evaluate',{expression:'({focused:document.hasFocus(),visibility:document.visibilityState})',returnByValue:true});
      report.steps.push({at:now(),point,before,after:after.controls.angle,
        power:after.controls.power,delivered,expectedClient:expected,observedClient:observed?.client,
        focused:focus.result?.value?.focused,visibility:focus.result?.value?.visibility});
      publish({...report,status:'testing'});
    }
    // Exercise a modifier pair only; never type text or press a game action key.
    await check();
    await send('Input.dispatchKeyEvent',{type:'rawKeyDown',key:'Shift',code:'ShiftLeft',windowsVirtualKeyCode:16,modifiers:8});
    try {await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Shift',code:'ShiftLeft',windowsVirtualKeyCode:16,modifiers:0});}
    catch(error) {await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Shift',code:'ShiftLeft',windowsVirtualKeyCode:16,modifiers:0});throw error;}
    report.keyboardDispatched=true;
    const delivered=report.steps.filter(s=>s.delivered);
    report.status=delivered.length===report.steps.length?'pointer-observed':'pointer-unconfirmed';
    report.documentUnfocusedEventObserved=delivered.some(s=>s.focused===false);
    report.backgroundVerified=false; // Browser focus may be emulated; compare real OS samples.
  } catch(error) {report.status='stopped';report.reason=String(error.message||error).slice(0,200);}
  report.finished=now();publish(report);return report;
}
