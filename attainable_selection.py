"""Keep a legal fallback while comparing strategy at executable browser pixels."""
import time


def key(candidate):
    return tuple(candidate.get(k) for k in ('target','pot_target','pocket','trial_goal','angle','power'))+(tuple(candidate['spin']),)


def alternatives(best,checked):
    from strategy_priority import rank
    from strategy_choice import utility
    seen={key(best)};families=set();result=[]
    for c in sorted(checked,key=lambda v:rank(v,utility),reverse=True):
        identity=key(c)
        family=(c['trial_goal'],c['target'],c.get('pot_target'),c.get('pocket'),c['power'],tuple(c['spin']))
        if identity in seen or family in families:continue
        seen.add(identity);families.add(family)
        # No simulation object or recursive shortlist in persisted plans.
        result.append({k:v for k,v in c.items() if k not in
            ('checked_result','attainable_alternatives','search_trace','decision_summary')})
        if len(result)==4:break
    return result


def select(data,prepared,table,profile,quantize,*,deadline,cancel,secured_deadline=None):
    from strategy_priority import better,exposed,rank
    from strategy_choice import utility
    queue=[prepared]+prepared.get('attainable_alternatives',[])
    best=None;trace=[];selected_index=None
    for index,candidate in enumerate(queue):
        if cancel():raise InterruptedError('Background practice cancelled during planning')
        # The caller reserves recovery time while no executable shot exists.
        # Once one is secured, that reserve can check a stronger alternative;
        # failed alternatives cannot discard the already checked fallback.
        until_limit=max(deadline,secured_deadline or deadline) if best is not None else deadline
        remaining=until_limit-time.monotonic()
        if remaining<=0:break
        # Secure one fully checked executable choice before splitting time
        # among comparisons. Fragmenting the first check can reject every
        # valid candidate and force a weaker contact fallback.
        portion=remaining if best is None else max(.5,remaining/(len(queue)-index))
        until=min(until_limit,time.monotonic()+portion) if len(queue)>1 else until_limit
        clean={k:v for k,v in candidate.items() if k!='attainable_alternatives'}
        actual=quantize(data,clean,table,profile,strategy=True,deadline=until,cancel=cancel)
        row=dict(number=candidate['number'],goal=candidate['trial_goal'],
                 pocket=candidate.get('pocket'),accepted=bool(actual))
        if actual:
            current=actual[0]
            # Evaluate the real browser-pixel inputs after quantization. A
            # next-shot claim from an earlier ray must never survive retuning.
            from sampled_next import assess as assess_next
            # Quantization has already secured an executable shot, including
            # on the first iteration. The existing recovery reserve can now
            # check its future leaves instead of being withheld until the
            # next candidate. Keep the original overall release deadline.
            remaining=max(0.,max(deadline,secured_deadline or deadline)-time.monotonic())
            current['sampled_next']=assess_next(data,table,profile,current,
                budget=min(2.4,remaining*.6),cancel=cancel)
            if cancel():raise InterruptedError('Background practice cancelled during next-shot comparison')
            row.update(utility=utility(current),exposed=exposed(current),rank=list(rank(current,utility)))
            row['next_pot_all_samples']=bool((current.get('sampled_next') or {}).get('all_checked'))
            if best is None or better(current,best[0],utility):best=actual;selected_index=index
        trace.append(row)
        # A changed leave or exposed safety merits comparison. A retained
        # original ranking needs no additional work. Unknown is never a win.
        if (index==0 and actual and not exposed(actual[0]) and
                rank(actual[0],utility)>=rank(prepared,utility)):
            from sampled_next import BONUS
            proof=actual[0].get('sampled_next')
            # Even a completed proof cannot rule out a stronger alternative
            # after pixel quantization changed the first candidate's leave.
            competitive=bool(proof is not None and any(
                c.get('trial_goal')=='pot' and
                (rank(c,utility)[0],round(utility(c)+BONUS,6))>
                rank(actual[0],utility)[:2] for c in queue[1:]))
            if not competitive:break
    if best:
        from strategy_decision import explain
        chosen=best[0]
        chosen['search_trace']=prepared.get('search_trace',[])
        chosen['nominal_decision']=prepared.get('decision_summary')
        chosen['attainable_comparisons']=trace
        chosen['attainable_reselected']=selected_index!=0
        chosen['strategy_utility']=utility(chosen)
        chosen['decision_summary']=explain(chosen,prepared.get('search_trace',[]))
    return best
