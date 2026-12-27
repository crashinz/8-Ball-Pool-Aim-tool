// Verify the trusted iframe mouse position before pressing the spin control.
// Browser/compositor rounding is observed here, never fitted into ball physics.
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export function pointerSpin(pointer,geometry) {
  const c=geometry.canvas;
  if(!pointer||!['canvasRect','canvasSize','viewport','dpr'].every(k=>same(pointer[k],c[k]))||
     !Array.isArray(pointer.client)||pointer.client.length!==2||!pointer.client.every(Number.isFinite))return null;
  const xy=pointer.client.map((v,i)=>Math.trunc(v-c.canvasRect[i]));
  const cursor=[Math.trunc(xy[0]/Math.trunc(c.canvasRect[2])*1154),768-Math.trunc(xy[1]/Math.trunc(c.canvasRect[3])*768)];
  return [Math.fround((cursor[0]-1110)/35),Math.fround((cursor[1]-707)/35)];
}

export async function locateSpinPoint(probe,shot) {
  const g=probe.state.geometry,l=g.layout,c=g.canvas,scale=l.rect[2]/l.size[0];
  const wanted=shot.spin,initial=shot.spinPoint;
  const desired=initial.map((v,i)=>Math.trunc((v-l.rect[i])/scale-c.canvasRect[i]));
  let point=[...initial];
  probe.report.spinTarget={requested:initial,spin:wanted,observations:[]};
  for(let attempt=0;attempt<4;attempt++) {
    await probe.fresh({zero:true});
    if(probe.cancelRequested)throw Error('Cancelled before locating spin');
    const at=await probe.move(point),pointer=probe.lastPointerObservation;
    const spin=pointerSpin(pointer,g);
    if(!spin||pointer.kind!=='mousemove'||pointer.at<at||probe.now()-pointer.at>=.75)
      throw Error('Fresh spin pointer mapping unavailable');
    probe.report.spinTarget.observations.push({point:[...point],client:pointer.client,spin,at:pointer.at});
    if(spin.every((v,i)=>Math.abs(v-wanted[i])<1e-6))return point;
    const delta=desired.map((v,i)=>v-Math.trunc(pointer.client[i]-c.canvasRect[i]));
    if(delta.some(v=>Math.abs(v)>2)||delta.every(v=>v===0))break;
    point=point.map((v,i)=>v+delta[i]*scale);
    if(point.some((v,i)=>Math.abs(v-initial[i])>3*scale))break;
  }
  throw Error('Spin pointer did not reach the planned game input');
}
