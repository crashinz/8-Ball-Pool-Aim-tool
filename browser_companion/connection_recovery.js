// Only the existing automatic same-tab reconnect path may carry this proof.
// Explicit Start/Stop discards it. It grants no input or release permission.
export function recoveryConnection(previous,tabId,now) {
  if(!previous || previous.tabId!==tabId || !previous.session ||
      previous.pullProbe?.held || previous.tabProbeBusy || previous.menuOperation)return null;
  const parents=(previous.connection?.parents||[]).filter(p=>
    Number.isFinite(p.at)&&now>=p.at&&now-p.at<=120).slice(-2);
  if(previous.ballIdentity)parents.push({session:previous.session,at:now,identity:previous.ballIdentity});
  return parents.length?{status:'automatic-same-tab-reconnect',source:'companion-lifecycle',parents}:null;
}
