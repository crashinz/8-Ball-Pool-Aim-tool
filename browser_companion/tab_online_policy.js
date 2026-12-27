// Online requests are separate from practice and explicitly restricted to Player 1.
export function validMatch(v) {
  return !!(v && Object.keys(v).sort().join(',')==='eight,group,mode,nominated,player,regular' &&
    v.player===0 && v.mode===5 && ['open','solids','stripes'].includes(v.group) &&
    typeof v.regular==='boolean' && typeof v.eight==='boolean' &&
    Number.isInteger(v.nominated) && v.nominated>=-1 && v.nominated<=5);
}
export function uncalled(s,group) {
  const m=s?.controls?.matchState,r=m?.pocketRules;
  if(m?.status!=='unsupported-nomination-state'||r?.status!=='observed-pocket-rules'||
    r.source!=='authenticated-rule-registry'||r.regular!==false)return false;
  if(m.ruleKind===0&&r.eight===false)return true;
  return m.ruleKind===1&&m.nominatedPocket===9001&&r.eight===true&&
    (group==='open'||s.balls?.some(b=>b.state===1&&(group==='solids'?b.number>=1&&b.number<=7:b.number>=9&&b.number<=15)));
}
export function matchContext(s,v) {
  const c=s?.controls,m=c?.matchState,r=m?.pocketRules;
  const noCall=uncalled(s,v?.group)&&v?.nominated===-1;
  return validMatch(v) && c?.opponentCue?.gameMode===5 &&
    (noCall||(m?.status==='observed-match-state' && m.nominatedPocket===v.nominated)) &&
    r?.status==='observed-pocket-rules' && r.regular===v.regular && r.eight===v.eight;
}
