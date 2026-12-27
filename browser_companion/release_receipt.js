// Carry only a confirmed cancellation across the same-tab host reconnect.
export function releaseReceipt(current) {
  const report=current?.tabProbe;
  if(!current?.session||report?.status!=='cancelled'||report.held!==false||
      !report.requestId||report.launch||report.releaseAttempted)return null;
  if(!report.steps?.some(s=>s.confirmed===true&&Number.isFinite(s.at)&&
      ((s.kind==='zero-release'&&s.power===0)||
       (s.kind==='exited-scene-release'&&s.shotsAllowed===false))))return null;
  return {session:current.session,report:JSON.parse(JSON.stringify(report))};
}
