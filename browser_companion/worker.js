import {AIM_TOLERANCE} from './tab_aim_policy.js';
import {placeCue} from './tab_placement_request.js';
import {inputSnapshot} from './tab_sample_context.js';
import {nominatePocket} from './tab_pocket_request.js';
import {BUILD, SCRIPT, HOST, LAUNCH_OFFSET, LAUNCH_CONDITION, READ_BALLS, allowedTab, allowedFrame, launchEvent, RACK_OFFSET, RACK_CONDITION, rackEvent, packedRack} from './adapter.js';
import {CONTROL_HOOKS, controlCondition, controlEvent, rememberCue, READ_ACTIVE_CONTROLS, controlRecovery} from './controls.js';
import {SPIN_INPUT_OFFSET,SPIN_INPUT_CONDITION,spinInputEvent,OBSERVE_POINTER,READ_POINTER,READ_GEOMETRY,DISPOSE_POINTER,READ_LAYOUT,pointerSample,layoutSample,geometrySample,pointerMatchesCursor,matchingInput} from './spin_input.js';
import {READ_LUCKY,LUCKY_OFFSET,LUCKY_CONDITION,luckyEvent} from './lucky.js';
import {probe as probeTabInput} from './tab_input_probe.js';
import {validProbeRequest} from './tab_input_request.js';
import {PullProbe} from './tab_pull_probe.js';
import {PracticeBreak} from './tab_practice_break.js';
import {cityMenu} from './tab_menu_request.js';
import {PracticeShot} from './tab_practice_shot.js';
import {validDecision} from './tab_shot_request.js';
import {READ_CURRENT_RACK} from './adapter.js';
import {releaseReceipt} from './release_receipt.js';
import {recoveryConnection} from './connection_recovery.js';

let run = null;
let starting = false;
let pendingReleaseReceipt = null;
let lifecycle = 0;
let status = 'Off. Select the practice-game tab, then start.';
const MEMORY_GROUP='poolAimLocalMeasurements';
const HOLD_MEMORY='function(){return this;}';
const send = (target, method, params = {}) => chrome.debugger.sendCommand(target, method, params);
function tell(text) {status = text; chrome.action.setBadgeText({text: run ? 'ON' : ''});}
function local(message) {
  if (!run?.port) throw Error('Local measurement host is disconnected');
  run.port.postMessage({schema: 1, build: BUILD, session: run.session, ...message});
}
async function disposePointer({target,objectId}) {
  try {
    await send(target,'Runtime.callFunctionOn',{objectId,functionDeclaration:DISPOSE_POINTER});
    await send(target,'Runtime.releaseObject',{objectId});
  }catch{}
}
async function stop(reason = 'Stopped.', invalidate = true) {
  if(invalidate)lifecycle++;
  const old = run;
  if(old?.menuOperation) {
    old.cancelProbeId=old.tabProbe?.requestId;
    await old.menuOperation;
    if(old.tabProbe?.held){tell('Menu release is unconfirmed. Keep the game unchanged and press Stop again.');return false;}
    if(run!==old)return false;
  }
  if(old?.pullProbe?.held) {
    const cancelled=await old.pullProbe.cancel();
    if(!cancelled){tell('Pull is still held: zero power could not be confirmed. Keep the practice table unchanged and press Stop again.');return false;}
    if(run!==old)return false;
  }
  pendingReleaseReceipt=releaseReceipt(old)||pendingReleaseReceipt;
  run = null;
  if (old) {
    clearInterval(old.timer);clearInterval(old.bridgeTimer);
    for(const pointer of old.pointers.values())await disposePointer(pointer);
    if(old.target)try {await send(old.target,'Runtime.releaseObjectGroup',{objectGroup:MEMORY_GROUP});}catch{}
    // Detaching also removes the temporary breakpoint, even on navigation.
    try {await chrome.debugger.detach({tabId: old.tabId});} catch {}
    try {old.port.postMessage({schema: 1, build: BUILD, session: old.session, kind: 'stop'});} catch {}
    old.port.disconnect();
  }
  tell(reason);
}
async function start(tab, recovery = null) {
  if (!allowedTab(tab?.url)) throw Error('Select the open https://8ballpool.com/game tab.');
  if(recovery && run!==recovery.expected)return;
  const connection=recoveryConnection(recovery?.expected,tab.id,Date.now()/1000);
  const epoch=++lifecycle;
  if(await stop('Reconnecting measurements.',false)===false)throw Error('Cancel the held practice pull before reconnecting');
  if(epoch!==lifecycle)return; // An explicit Stop wins over a pending restart.
  const port = chrome.runtime.connectNative(HOST);
  run = {tabId: tab.id, port, session: crypto.randomUUID(), sessions: new Set(), scripts: new Map(),
    memory: null, engine: null, controlContexts:new Map(), busy: false, connected: false,connection,
    latestSample:null,tabProbe:null,tabProbeBusy:false,pullProbe:null,seenProbeIds:new Set(),
    lucky:null,luckyBusy:false,luckyAttemptAt:0,luckyHooks:new Map(),
    pointers:new Map(),lastSpinInput:null,spinMismatchAt:null,spinSequence:0,geometry:null,geometryCheckedAt:0,geometryBusy:false,
    readFailures:0,firstFailureAt:null,reconnects:recovery?.count||0,restarting:false,
    controlRecovery:{reconnects:recovery?.controlCount||0},
    healthySince:null,lastHealthyAt:null,
    retryAt:0,recovering:false,generation:0,ballIdentity:null,bootstrapping:false,rackHooks:new Map(),rackInstalling:new Set()};
  const current = run;
  port.onDisconnect.addListener(() => {if (run === current) void stop('Local host disconnected. Check companion setup.');});
  port.onMessage.addListener(m => {
    if(run!==current)return;
    if(m?.kind==='ready')current.connected=true;
    if(m?.probeRequest && validProbeRequest(m.probeRequest,current.session))startTabProbe(current,m.probeRequest);
    if(m?.cancelProbe && current.tabProbeBusy && m.cancelProbe.session===current.session &&
      m.cancelProbe.id===current.tabProbe?.requestId) {
      current.cancelProbeId=m.cancelProbe.id;
      if(current.pullProbe)void current.pullProbe.cancel();
    }
    if(current.pullProbe instanceof PracticeShot && current.tabProbeBusy &&
       validDecision(m?.releaseShot,current.tabProbe?.requestId,current.session,Date.now()/1000))
      current.pullProbe.decision=m.releaseShot;
    if(m?.kind==='error')void stop('Local recording error: '+String(m.error || 'Unknown error'));
  });
  try {
    await chrome.debugger.attach({tabId: tab.id}, '1.3');
    if(run!==current){try{await chrome.debugger.detach({tabId:tab.id});}catch{}return;}
    await send({tabId: tab.id}, 'Target.setAutoAttach', {autoAttach: true, waitForDebuggerOnStart: false, flatten: true});
    // A same-process game script can be reported on the parent target.
    await send({tabId: tab.id}, 'Runtime.enable');
    await send({tabId: tab.id}, 'Debugger.enable');
    if(run!==current)return;
    local({kind: 'hello',...(pendingReleaseReceipt?{inputRecovery:pendingReleaseReceipt}:{})});
    pendingReleaseReceipt=null;
    current.timer = setInterval(() => {void poll(current);void pollLucky(current);}, 100);
    current.bridgeTimer=setInterval(()=>{void bridgeHeartbeat(current);},400);
    tell('Connected. Reading the supported game before the first shot.');
  } catch (error) {await stop('Could not connect: ' + error.message); throw error;}
}
async function bridgeHeartbeat(current) {
  if(run!==current||!current.connected||current.bridgeBusy)return;
  current.bridgeBusy=true;
  try {
    if(!allowedTab((await chrome.tabs.get(current.tabId)).url))return;
    const raw=await send({tabId:current.tabId},'Runtime.evaluate',{expression:READ_LAYOUT,returnByValue:true});
    const now=Date.now()/1000,layout=layoutSample(raw.result?.value,now);
    if(run===current&&layout)local({kind:'tab-heartbeat',sampledAt:now,layout,companion:'0.10.57',tabInputProbe:current.tabProbe});
  }catch{}finally{current.bridgeBusy=false;}
}
async function reconnectStalled(current,controlGap=false) {
  // An expired engine/remote handle occasionally outlives the recovery hooks.
  // Repeat the existing user-authorized Start lifecycle on this same tab only.
  // New reads still need authenticated hooks and the app's independent binding.
  if(run!==current || starting || current.restarting)return;
  if(controlGap ? current.controlRecovery.reconnects>=2 :
      (current.reconnects>=2 || current.readFailures<6 || current.firstFailureAt===null ||
      Date.now()-current.firstFailureAt<12000))return;
  current.restarting=true;
  try {
    const tab=await chrome.tabs.get(current.tabId);
    if(run!==current || starting || tab.id!==current.tabId || !allowedTab(tab.url))return;
    starting=true;
    try {await start(tab,{expected:current,count:current.reconnects+(controlGap?0:1),
      controlCount:current.controlRecovery.reconnects+(controlGap?1:0)});}
    finally {starting=false;}
  }catch(error){if(run===current)tell('Automatic reconnect failed: '+String(error.message||error).slice(0,120));}
  finally{current.restarting=false;}
}
async function refreshGeometry(current,observer) {
  current.geometryBusy=true;
  try {
    const [canvas,parent]=await Promise.all([
      send(observer.target,'Runtime.callFunctionOn',{objectId:observer.objectId,functionDeclaration:READ_GEOMETRY,returnByValue:true}),
      send({tabId:current.tabId},'Runtime.evaluate',{expression:READ_LAYOUT,returnByValue:true})]);
    if(run===current)current.geometry=geometrySample(canvas.result?.value,parent.result?.value,Date.now()/1000);
  }catch{if(run===current)current.geometry=null;}
  finally{current.geometryBusy=false;}
}
async function connectLucky(current,source,control) {
  if(!current.connected||control.kind!=='cue'||current.lucky||current.luckyBusy||
      (current.memory&&!current.readFailures)||Date.now()-current.luckyAttemptAt<2000)return;
  current.luckyAttemptAt=Date.now();current.luckyBusy=true;
  let held=null;
  try {
    const retained=await send(source,'Runtime.callFunctionOn',{objectId:control.memory,
      functionDeclaration:HOLD_MEMORY,objectGroup:MEMORY_GROUP,returnByValue:false});
    held=retained.result?.objectId;if(retained.exceptionDetails||!held)return;
    const read=await send(source,'Runtime.callFunctionOn',{objectId:held,functionDeclaration:READ_LUCKY,
      arguments:[{value:control.controller},{value:null},{value:true}],returnByValue:true});
    if(run===current&&read.result?.value?.mode==="lucky-unavailable")tell("Lucky reader: "+read.result.value.stage+" "+JSON.stringify(read.result.value.facts).slice(0,350));
    if(run!==current||read.exceptionDetails||read.result?.value?.mode!=='lucky-shot'||
        !read.result.value.diagnosticOnly||(current.memory&&!current.readFailures))return;
    current.lucky={memory:held,source,cue:control.controller};held=null;
    tell('Lucky Shot measurements connected. No shot has been taken.');
    const hook=current.luckyHooks.get(source.sessionId||'parent');
    if(hook)try{await send(source,'Debugger.removeBreakpoint',{breakpointId:hook});current.luckyHooks.delete(source.sessionId||'parent');}catch{}
  }catch{/* A hidden or ordinary controller is not a Lucky Shot connection. */}
  finally {
    if(held)try{await send(source,'Runtime.releaseObject',{objectId:held});}catch{}
    current.luckyBusy=false;
  }
}
async function pollLucky(current) {
  if(run!==current||!current.lucky||current.luckyBusy)return;
  current.luckyBusy=true;const connection=current.lucky;
  try {
    const tab=await chrome.tabs.get(current.tabId);
    if(!allowedTab(tab.url)){await stop('Stopped: the selected tab left the pool game.');return;}
    const sampledAt=Date.now()/1000;
    const spin=current.controlContexts.get(connection.source.sessionId||'parent')?.spin||null;
    const read=await send(connection.source,'Runtime.callFunctionOn',{objectId:connection.memory,
      functionDeclaration:READ_LUCKY,arguments:[{value:connection.cue},{value:spin}],returnByValue:true});
    if(run!==current||current.lucky!==connection)return;
    if(read.exceptionDetails||read.result?.value?.mode!=='lucky-shot')throw Error('Lucky table unavailable');
    local({kind:'lucky',sampledAt,measurement:read.result.value});
  }catch {
    if(run===current&&current.lucky===connection) {
      current.lucky=null;
      try{local({kind:'lucky',sampledAt:Date.now()/1000,measurement:null});}catch{}
      try{await send(connection.source,'Runtime.releaseObject',{objectId:connection.memory});}catch{}
    }
  }finally{current.luckyBusy=false;}
}
async function poll(current) {
  if (run !== current || current.busy || !current.memory || Date.now()<current.retryAt) return;
  current.busy = true;
  const memory=current.memory,generation=current.generation;
  try {
    const tab = await chrome.tabs.get(current.tabId);
    if (!allowedTab(tab.url)) {await stop('Stopped: the selected tab left the pool game.'); return;}
    if(await recoverCurrentRack(current,current.target,memory))return;
    const readStartedAt=Date.now();
    const sampledAt = readStartedAt/1000;
    const result = await send(current.target, 'Runtime.callFunctionOn', {objectId: memory,
      functionDeclaration: READ_BALLS, arguments: [{value: current.engine}], returnByValue: true});
    if (result.exceptionDetails || !Array.isArray(result.result?.value)) {
      const detail=result.exceptionDetails?.exception?.description || result.exceptionDetails?.text;
      throw Error('Game state changed'+(detail?': '+String(detail).split('\n')[0].slice(0,100):''));
    }
    let controls=null,controlStatus="waiting-for-controls",sceneStatus="unknown";
    const handles=current.controlContexts.get(current.target.sessionId||"parent");
    if(handles) {
      const read=await send(current.target,'Runtime.callFunctionOn',{objectId:memory,
        functionDeclaration:READ_ACTIVE_CONTROLS,arguments:[{value:handles.cues},{value:handles.spin},{value:current.engine}],returnByValue:true});
      if(read.exceptionDetails || !read.result?.value) {
        // A transient control state must not discard the shot recorder or
        // retain yesterday's spin. Wait for newly observed control handles.
        current.controlContexts.delete(current.target.sessionId||"parent");controlStatus="invalid-controls";
        tell('Ball recording active. Waiting for fresh game controls.');
      } else {
        controlStatus=read.result.value.reason;
        sceneStatus=read.result.value.sceneStatus||'unknown';
        controls=read.result.value.controls||read.result.value.diagnostic||null;
        if(controls && matchingInput(current.lastSpinInput,controls.spin,sampledAt)) {
          controls={...controls,spinInput:current.lastSpinInput};current.spinMismatchAt=null;
        } else if(current.lastSpinInput && sampledAt-current.lastSpinInput.sampledAt>.3) {
          current.spinMismatchAt??=sampledAt;
          if(sampledAt-current.lastSpinInput.sampledAt>=30)current.lastSpinInput=null;
        }
      }
    }
    if(controls) {
      if(!current.geometryBusy && sampledAt-current.geometryCheckedAt>=.5) {
        current.geometryCheckedAt=sampledAt;
        const observer=current.pointers.get(current.target.sessionId||'parent');
        // Optional layout reads must never hold up live power or shot capture.
        if(observer)void refreshGeometry(current,observer);
      }
      if(current.geometry && sampledAt-current.geometry.at<.75 && sampledAt-current.geometry.at>-.25)
        controls={...controls,geometry:current.geometry};
    }
    if(run!==current || current.generation!==generation)return;
    if(current.readFailures) {
      tell('Exact measurements reconnected without another shot.');
      void removeRackHooks(current);
    }
    current.readFailures=0;current.firstFailureAt=null;current.retryAt=0;
    current.latestSample=inputSnapshot(current.session,sampledAt,result.result.value,controls,sceneStatus);
    // A disconnected opponent can retire the scene after the shot operation
    // has already reported an uncertain hold. Finish only the guarded mouse-up.
    if(sceneStatus==='exited'&&current.pullProbe?.held&&!current.tabProbeBusy)
      void current.pullProbe.cancel();
    // Input protocol remains compatible with 0.10.30; build identifies diagnostics.
    if(controls)controls={...controls,tabInputBridge:6,tabInputVersion:'0.10.30',tabInputBuild:'0.10.57',tabAimTolerance:AIM_TOLERANCE,...(current.connection?{connectionRecovery:current.connection}:{}),...(current.tabProbe?{tabInputProbe:current.tabProbe}:{})};
    local({kind: 'snapshot', sampledAt, balls: result.result.value, controls,controlStatus,sceneStatus,
      ...(current.tabProbe?{tabInputProbe:current.tabProbe}:{})});
    const checkedAt=Date.now();
    if(controlRecovery(current.controlRecovery,result.result.value,controls,controlStatus,checkedAt,
        checkedAt>=readStartedAt&&checkedAt-readStartedAt<2000)) {
      await reconnectStalled(current,true);return;
    }
    // The restart limit bounds consecutive recovery failures, not the lifetime
    // of a long practice session. Replenish it only after thirty seconds of
    // successfully published fresh reads; isolated reads or suspended polling
    // must not turn a broken feed into an endless restart loop.
    const healthyAt=Date.now();
    if(healthyAt-readStartedAt>=2000 || healthyAt<readStartedAt) {
      current.healthySince=null;current.lastHealthyAt=null;
    } else {
      if(current.lastHealthyAt===null || healthyAt-current.lastHealthyAt>2000 ||
          healthyAt<current.lastHealthyAt)current.healthySince=healthyAt;
      current.lastHealthyAt=healthyAt;
      if(healthyAt-current.healthySince>=30000)current.reconnects=0;
    }
  } catch(error) {
    if(run===current && current.generation===generation) {
      current.healthySince=null;current.lastHealthyAt=null;
      controlRecovery(current.controlRecovery,[],null,'read-failure',Date.now(),false);
      // One failed debugger read is not proof that memory has expired.
      // Invalidate the published frame, keep the authenticated reference,
      // and retry with backoff. The app still requires fresh validated data.
      if(!current.readFailures){local({kind:'stop'});current.firstFailureAt=Date.now();}
      current.readFailures++;
      current.retryAt=Date.now()+Math.min(2000,100*2**Math.min(5,current.readFailures));
      tell('Measurements interrupted; retrying automatically: '+String(error.message||error).slice(0,160));
      // Play Again can replace the engine while retaining the same WASM frame.
      // Re-arm observation; never invoke a game method to obtain a new pointer.
      if(current.readFailures>=2)void ensureRackHook(current,current.target);
      if(await recoverCurrentRack(current,current.target,memory))return;
      void reconnectStalled(current);
    }
  }
  finally {current.busy = false;}
}
function ballIdentity(balls) {
  return JSON.stringify(balls.map(b=>[b.index,b.address,b.type,b.number,b.radius]));
}
async function removeRackHooks(current) {
  for(const [key,hook] of current.rackHooks)try {
    await send(hook.target,'Debugger.removeBreakpoint',{breakpointId:hook.id});
    current.rackHooks.delete(key);
  }catch{}
}
async function ensureRackHook(current,source) {
  const key=source.sessionId||'parent',scriptId=current.scripts.get(key);
  if(run!==current||!scriptId||current.rackHooks.has(key)||current.rackInstalling.has(key)||
      (current.memory&&!current.readFailures))return;
  current.rackInstalling.add(key);
  try {
    const hook=await send(source,'Debugger.setBreakpoint',{location:{scriptId,
      lineNumber:0,columnNumber:RACK_OFFSET},condition:RACK_CONDITION});
    if(!hook.breakpointId)return;
    if(run!==current||(current.memory&&!current.readFailures)) {
      try {await send(source,'Debugger.removeBreakpoint',{breakpointId:hook.breakpointId});}catch{}
    }else current.rackHooks.set(key,{target:source,id:hook.breakpointId});
  }catch{/* Ordinary retries will re-arm if the game frame is temporarily busy. */}
  finally{current.rackInstalling.delete(key);}
}
async function bootstrapRack(current,source,rack) {
  const replacing=!!current.memory;
  const fromManager=rack.managerVerified===true;
  if(!current.connected || current.bootstrapping || (replacing&&
      ((!fromManager&&current.readFailures<2)||source.sessionId!==current.target?.sessionId))||
      (fromManager&&current.pullProbe?.held))return;
  current.bootstrapping=true;
  const generation=current.generation;
  let held=null;
  try {
    const retained=await send(source,'Runtime.callFunctionOn',{objectId:rack.memory,
      functionDeclaration:HOLD_MEMORY,objectGroup:MEMORY_GROUP,returnByValue:false});
    held=retained.result?.objectId;
    if(retained.exceptionDetails || !held)return;
    const read=await send(source,'Runtime.callFunctionOn',{objectId:held,functionDeclaration:READ_BALLS,
      arguments:[{value:rack.engine}],returnByValue:true});
    const balls=read.result?.value;
    if(fromManager) {
      const linked=await send(source,'Runtime.callFunctionOn',{objectId:held,functionDeclaration:READ_CURRENT_RACK,
        arguments:[{value:current.engine}],returnByValue:true});
      if(linked.exceptionDetails||linked.result?.value?.engine!==rack.engine||!packedRack(balls)||
          ballIdentity(linked.result.value.balls)!==ballIdentity(balls))return;
    }
    if(read.exceptionDetails || !Array.isArray(balls) || balls.length!==16 ||
        new Set(balls.map(b=>b.address)).size!==16 || new Set(balls.map(b=>b.number)).size!==16 ||
        balls.some((b,i)=>!Number.isInteger(b.number)||b.number<0||b.number>15||
          b.type!==(b.number===0?0:b.number===8?4:b.number<8?1:2)||(i===0&&b.number!==0)) ||
        run!==current || current.generation!==generation ||
        (replacing ? (!fromManager&&current.readFailures<2)||
          (ballIdentity(balls)!==current.ballIdentity&&!packedRack(balls)) : !!current.memory))return;
    const previous=current.memory;
    current.memory=held;held=null;current.engine=rack.engine;current.target=source;
    current.ballIdentity=ballIdentity(balls);current.generation++;current.retryAt=0;current.readFailures=0;
    if(replacing) {
      current.lastSpinInput=null;current.spinMismatchAt=null;current.spinSequence++;
      current.geometry=null;current.geometryCheckedAt=0;
    }
    // This is a map, never a fabricated launch. Ordinary poll supplies all
    // freshness/control checks; the desktop still independently binds pixels.
    tell(replacing?'Exact measurements reconnected from verified ball identities.':'Rack connected before the first shot.');
    await removeRackHooks(current);
    if(previous)try {await send(source,'Runtime.releaseObject',{objectId:previous});}catch{}
  }catch{/* Initialization may be incomplete; the next authenticated getter retries. */}
  finally {
    if(held)try {await send(source,'Runtime.releaseObject',{objectId:held});}catch{}
    current.bootstrapping=false;
  }
}
async function recoverCurrentRack(current,source,memory) {
  if(run!==current||!current.connected||current.managerRecovering||current.pullProbe?.held||
      (current.memory&&source.sessionId!==current.target?.sessionId)||
      Date.now()<(current.managerReadAt||0)+500)return false;
  const old=current.latestSample;
  if(current.memory&&!current.readFailures&&old?.sceneStatus==='running'&&
      !old.balls.some(b=>b.number===8&&b.state===4))return false;
  current.managerReadAt=Date.now();current.managerRecovering=true;
  const generation=current.generation;
  try {
    const read=await send(source,'Runtime.callFunctionOn',{objectId:memory,functionDeclaration:READ_CURRENT_RACK,
      arguments:[{value:current.engine}],returnByValue:true});
    const rack=read.result?.value;
    if(read.exceptionDetails||!rack||!Number.isInteger(rack.engine)||!packedRack(rack.balls)||run!==current||
        generation!==current.generation)return false;
    await bootstrapRack(current,source,{engine:rack.engine,memory,managerVerified:true});
    return current.generation!==generation;
  }catch{return false;}
  finally{current.managerRecovering=false;}
}
async function recoverMemory(current,source,remote) {
  if(!current.readFailures || current.recovering || !current.engine || !current.ballIdentity ||
      source.sessionId!==current.target?.sessionId)return;
  current.recovering=true;
  const generation=current.generation;
  let held=null;
  try {
    const retained=await send(source,'Runtime.callFunctionOn',{objectId:remote,
      functionDeclaration:HOLD_MEMORY,objectGroup:MEMORY_GROUP,returnByValue:false});
    held=retained.result?.objectId;
    if(retained.exceptionDetails || !held)return;
    const read=await send(source,'Runtime.callFunctionOn',{objectId:held,
      functionDeclaration:READ_BALLS,arguments:[{value:current.engine}],returnByValue:true});
    const balls=read.result?.value;
    if(read.exceptionDetails || !Array.isArray(balls) || balls.length!==16 ||
        ballIdentity(balls)!==current.ballIdentity || run!==current || current.generation!==generation)return;
    const old=current.memory;
    current.memory=held;held=null;current.generation++;current.retryAt=0;
    if(old)try {await send(source,'Runtime.releaseObject',{objectId:old});}catch{}
    // Publish only through the normal validated poll, not this recovery read.
  }catch{/* A later authenticated control event or ordinary poll can retry. */}
  finally {
    if(held)try {await send(source,'Runtime.releaseObject',{objectId:held});}catch{}
    current.recovering=false;
  }
}
chrome.debugger.onEvent.addListener((source, method, params) => {
  const current=run;
  void event(source, method, params).catch(error => {if(run===current)return stop('Measurement stopped: ' + error.message);});
});
async function event(source, method, params) {
  const current = run;
  if (!current || source.tabId !== current.tabId) return;
  if (method === 'Target.attachedToTarget') {
    if (!allowedFrame(params.targetInfo?.url)) return;
    current.sessions.add(params.sessionId);
    const target = {tabId: current.tabId, sessionId: params.sessionId};
    await send(target, 'Runtime.enable'); await send(target, 'Debugger.enable'); return;
  }
  if (source.sessionId && !current.sessions.has(source.sessionId)) return;
  if (method === 'Debugger.scriptParsed' && params.url === SCRIPT) {
    const key = source.sessionId || 'parent';
    if (current.scripts.has(key)) return;
    // Exact build/offset plus validated field layout. Unsupported builds never
    // get a guessed breakpoint or a best-effort data read.
    current.scripts.set(key, params.scriptId);
    await send(source, 'Debugger.setBreakpoint', {location: {scriptId: params.scriptId,
      lineNumber: 0, columnNumber: LAUNCH_OFFSET}, condition: LAUNCH_CONDITION});
    await ensureRackHook(current,source);
    for(const hook of CONTROL_HOOKS) await send(source,'Debugger.setBreakpoint',{
      location:{scriptId:params.scriptId,lineNumber:0,columnNumber:hook.offset},condition:controlCondition(hook.kind)});
    const luckyHook=await send(source,'Debugger.setBreakpoint',{location:{scriptId:params.scriptId,
      lineNumber:0,columnNumber:LUCKY_OFFSET},condition:LUCKY_CONDITION});
    if(luckyHook?.breakpointId)current.luckyHooks.set(key,luckyHook.breakpointId);
    // A same-process iframe shares the target, not its default JS context.
    // Observe only the actual context that supplied the pinned game script.
    if(!Number.isInteger(params.executionContextId)||params.executionContextId<=0)return;
    try {
      const observed=await send(source,'Runtime.evaluate',{expression:OBSERVE_POINTER,contextId:params.executionContextId,objectGroup:MEMORY_GROUP,returnByValue:false});
      if(!observed.exceptionDetails && observed.result?.objectId) {
        const pointer={target:source,objectId:observed.result.objectId};
        if(run!==current){await disposePointer(pointer);return;}
        current.pointers.set(key,pointer);
        await send(source,'Debugger.setBreakpoint',{location:{scriptId:params.scriptId,lineNumber:0,columnNumber:SPIN_INPUT_OFFSET},condition:SPIN_INPUT_CONDITION});
      }
    }catch{/* Keep ball/shot recording if optional DOM evidence is unavailable. */}
  } else if (method === 'Runtime.consoleAPICalled') {
    const lucky=luckyEvent(params,current.scripts.get(source.sessionId||'parent'));
    if(lucky){void connectLucky(current,source,lucky);return;}
    const rack=rackEvent(params,current.scripts.get(source.sessionId || 'parent'));
    if(rack){void bootstrapRack(current,source,rack);return;}
    const input=spinInputEvent(params,current.scripts.get(source.sessionId || 'parent'));
    if(input) {
      const sequence=++current.spinSequence;
      current.lastSpinInput=null;
      current.spinMismatchAt=null;
      const observer=current.pointers.get(source.sessionId || 'parent');
      if(!observer)return;
      try {
        const read=await send(source,'Runtime.callFunctionOn',{objectId:observer.objectId,functionDeclaration:READ_POINTER,returnByValue:true});
        const pointer=pointerSample(read.result?.value,input.sampledAt);
        if(!pointer)return;
        const layoutRead=await send({tabId:current.tabId},'Runtime.evaluate',{expression:READ_LAYOUT,returnByValue:true});
        let layout=layoutSample(layoutRead.result?.value,input.sampledAt);
        if(layout && layout.size.some((n,i)=>Math.abs(n-pointer.viewport[i])>1))layout=null;
        if(run!==current || sequence!==current.spinSequence)return;
        current.lastSpinInput={...input,pointer,pointerMatchesCursor:pointerMatchesCursor(input,pointer),layout};
      } catch {
        // Optional DOM evidence may disappear on navigation. The ball/shot
        // recorder must remain available without it.
        if(sequence===current.spinSequence)current.lastSpinInput=null;
      }
      return;
    }
    const control=controlEvent(params,current.scripts.get(source.sessionId || 'parent'));
    if(control) {
      const key=source.sessionId||'parent';
      const handles=current.controlContexts.get(key)||{cues:[],spin:null};
      if(control.kind==='cue')handles.cues=rememberCue(handles.cues,control.controller);
      else handles.spin=control.controller;
      current.controlContexts.set(key,handles);
      void recoverMemory(current,source,control.memory);
      void recoverCurrentRack(current,source,control.memory);
      void connectLucky(current,source,control);
      return;
    }
    const parsed = launchEvent(params, current.scripts.get(source.sessionId || 'parent'));
    if (!parsed) return;
    const inputAtLaunch=current.lastSpinInput,launchAt=Date.now()/1000,mismatchAt=current.spinMismatchAt;
    // Console remote objects can expire when a developer client clears its
    // console. Keep our own read-only reference, separate from console lifetime.
    const held=await send(source,'Runtime.callFunctionOn',{objectId:parsed.memory,
      functionDeclaration:HOLD_MEMORY,objectGroup:MEMORY_GROUP,returnByValue:false});
    if(run!==current)return;
    if(held.exceptionDetails || !held.result?.objectId)throw Error('Could not retain game measurement memory');
    const previous=current.memory;
    current.memory = held.result.objectId; current.engine = parsed.launch.engine;
    current.ballIdentity=ballIdentity(parsed.launch.balls);current.generation++;
    current.readFailures=0;current.retryAt=0;
    current.target = source;
    await removeRackHooks(current);
    if(previous)try {await send(source,'Runtime.releaseObject',{objectId:previous});}catch{}
    const launch={...parsed.launch};
    current.lastTabLaunch={...launch,at:launchAt};
    const launchSpin=Number.isFinite(launch.maxSpin)&&launch.maxSpin>0 ? launch.scaledSpin.map(v=>v/launch.maxSpin) : null;
    // Release can reset live controls before asynchronous launch handling ends.
    // Preserve the candidate observed at entry, with a bounded 0.5-second grace
    // for that reset, and require the exact recorded launch spin to match.
    if((mismatchAt===null || launchAt-mismatchAt<.5) && matchingInput(inputAtLaunch,launchSpin,launchAt))launch.spinInput=inputAtLaunch;
    current.spinSequence++;
    current.lastSpinInput=null;
    local({kind: 'launch', launch});
    tell('Reading exact ball states and recording shot outcomes locally.');
  } else if(method==='Runtime.executionContextsCleared' && current.scripts.has(source.sessionId || 'parent')) {
    await stop('Game reloaded. Start measurements again on the loaded table.');
  } else if (method === 'Debugger.paused') {
    // Our logpoint returns false. Never leave the user's game paused if a
    // browser/debugger condition changes unexpectedly.
    await send(source, 'Debugger.resume'); await stop('Stopped after an unexpected debugger pause.');
  }
}
chrome.debugger.onDetach.addListener(source => {if (source.tabId === run?.tabId) void stop('Browser debugging disconnected.');});
chrome.tabs.onRemoved.addListener(tabId => {if (tabId === run?.tabId) void stop('Game tab closed.');});
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (tabId === run?.tabId && change.url && !allowedTab(change.url)) void stop('Selected tab left the pool game.');
});
function startTabProbe(current,request=null,action='probe-tab-input') {
    if(run!==current || current.tabProbeBusy || current.pullProbe?.held || current.tabProbe?.held)return false;
    action=request?.action||action;
    if(request) {
      if(!validProbeRequest(request,current.session) || current.seenProbeIds.has(request.id))return false;
      if(request.issued<=(current.lastProbeIssued||0))return false;
      current.lastProbeIssued=request.issued;
      if(current.seenProbeIds.size>=128)current.seenProbeIds.delete(current.seenProbeIds.values().next().value);
      current.seenProbeIds.add(request.id);
    }
    current.tabProbeBusy=true;
    const generation=current.generation;
    const api={send:(method,params)=>send({tabId:current.tabId},method,params),
      tab:()=>chrome.tabs.get(current.tabId),sample:()=>current.latestSample,launch:()=>current.lastTabLaunch,
      refresh:async()=>{
        if(run!==current || current.generation!==generation)return;
        const observer=current.pointers.get(current.target?.sessionId||'parent');
        if(observer && !current.geometryBusy)await refreshGeometry(current,observer);
        if(run===current && current.generation===generation)await poll(current);
      },
      pointer:async()=>{
        const observer=current.pointers.get(current.target?.sessionId||'parent');
        if(!observer)return null;
        const result=await send(observer.target,'Runtime.callFunctionOn',{objectId:observer.objectId,functionDeclaration:READ_POINTER,returnByValue:true});
        // The probe applies its own post-dispatch 750ms freshness bound.
        return pointerSample(result.result?.value,result.result?.value?.at);
      },
      alive:()=>run===current && current.generation===generation &&
        !(['probe-tab-input','city-menu','nominate-pocket','place-cue'].includes(action) && request && current.cancelProbeId===request.id),
      wait:ms=>new Promise(resolve=>setTimeout(resolve,ms)),
      publish:value=>{if(run===current){current.tabProbe={...value,...(request?{requestId:request.id}:{})};tell('Tab input: '+value.status+(['practice-shot','match-shot','practice-break'].includes(action)?'. One requested shot.':'. No shot will be taken.'));}}};
    let operation;
    if(['city-menu','nominate-pocket','place-cue'].includes(action)){
      current.pullProbe=null;
      current.tabProbe={requestId:request.id,status:'preparing-menu',held:false};
      operation=(action==='place-cue'?placeCue:action==='nominate-pocket'?nominatePocket:cityMenu)({...api,now:()=>Date.now()/1000},request);current.menuOperation=operation;
    }
    else if(['practice-shot','match-shot'].includes(action)){current.pullProbe=new PracticeShot(api,request);operation=current.pullProbe.run();}
    else if(action==='practice-break'){current.pullProbe=new PracticeBreak(api);operation=current.pullProbe.run();}
    else if(action==='probe-pull-cancel'){current.pullProbe=new PullProbe(api);operation=current.pullProbe.run();}
    else operation=probeTabInput(api);
    void operation
      .then(value=>{if(run===current)tell('Tab input test: '+value.status+'. Waiting for the next explicit app request.');})
      .catch(error=>{if(run===current)tell('Tab input test: '+error.message);})
      .finally(()=>{current.tabProbeBusy=false;if(current.menuOperation===operation)current.menuOperation=null;});
    return true;
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || sender.tab) return false;
  if (message?.action === 'status') {reply({status, running: !!run}); return false;}
  if (message?.action === 'stop') {stop().then(() => reply({status})); return true;}
  if (['probe-tab-input','probe-pull-cancel'].includes(message?.action)) {
    const current=run;
    if(!current || current.tabProbeBusy || current.pullProbe?.held){reply({error:'Start measurements on a practice table first; only one test can run.'});return false;}
    startTabProbe(current,null,message.action);
    reply({status:message.action==='probe-pull-cancel'?'Checking the untouched practice rack for a small pull and zero-power cancellation.':'Checking practice state. Close this popup and use another window; test starts in four seconds.'});return false;
  }
  if (message?.action === 'start') {
    if(starting){reply({status:'Connecting measurements…'});return false;}
    starting=true;
    chrome.tabs.query({active: true, currentWindow: true}).then(tabs => start(tabs[0]))
      .then(() => reply({status})).catch(error => reply({error: error.message, status}))
      .finally(()=>{starting=false;});
    return true;
  }
  return false;
});
