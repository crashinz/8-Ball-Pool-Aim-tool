"""Bounded opponent pot-and-follow-up probes; absence is never safety proof."""
import time
from strategy_search import settled,search


def assess(cases,replies,numbers,group,missing,*,budget=.4,cancel=lambda:False,
           opponent_profile=None,profile_source='active cue attributes; opponent cue not independently read'):
    started=time.monotonic();rows=[]
    opponent='stripes' if group=='solids' else 'solids'
    # Include dangerous perturbed leaves, not just the intended cue position.
    ordered=sorted(range(len(cases)),key=lambda i:replies[i]['threat_score'],reverse=True)
    # Geometric ranking can miss a shallow jaw route. Always include the
    # nominal leave as well as dangerous perturbed leaves in physics probes.
    if ordered:ordered=list(dict.fromkeys([0,*ordered]))
    selected=[];seen=set()
    for index in ordered:
        result,args=cases[index]
        leave,_,captured=settled(args,result,numbers,group,missing)
        if opponent_profile is not None:leave=dict(leave,profile=opponent_profile)
        identity=(tuple(leave['cue']),tuple((k,tuple(p)) for k,p in leave['balls']))
        if identity in seen:continue
        seen.add(identity);selected.append((index,leave,captured))
        if len(selected)==3:break
    for slot,(index,leave,captured) in enumerate(selected):
        remaining=budget-(time.monotonic()-started)
        if cancel() or remaining<=0:break
        # The nominal board is where the opponent actually starts. Give its
        # first probe enough of the existing budget to survive helper startup;
        # split the remainder between the worst perturbed leaves.
        allowance=remaining*(.75 if slot==0 and len(selected)>1 else 1/(len(selected)-slot));begin=time.monotonic()
        from auto_target import allowed_numbers
        legal=allowed_numbers(opponent,captured)
        endgame=sum(numbers.get(k) in legal for k,_ in leave['balls'])<=3
        contact_reserve=min(.12,allowance*.35)
        value=search(leave,numbers,opponent,captured,
            budget=max(0.,allowance-contact_reserve),depth=2,node_limit=120 if endgame else 36,width=4 if endgame else 2,
            spin_options=((0.,0.),(0.,.6),(0.,-.6)),cancel=cancel,contour_routes=endgame,
            max_banks=2 if endgame else 1,power_options=(35.,65.,95.) if endgame else (25.,45.,65.))
        extra_time=allowance-contact_reserve-(time.monotonic()-begin)
        # Do not crowd established pots out of the small beam with many jaw
        # seeds. If ordinary routes found no reply, use remaining time for a
        # separate contour search, still under this leaf's original deadline.
        if not endgame and not value['depth'] and extra_time>0 and not cancel():
            extra=search(leave,numbers,opponent,captured,budget=extra_time,
                depth=2,node_limit=36,width=2,contour_routes=True,
                spin_options=((0.,0.),(0.,.6),(0.,-.6)),cancel=cancel)
            total=value['tested']+extra['tested'] if 'tested' in value and 'tested' in extra else None
            limited=value.get('search_limited',True) or extra.get('search_limited',True)
            seconds=value.get('seconds',0.)+extra.get('seconds',0.)
            if extra['depth']:value=extra
            value=dict(value,contour_probe=extra,total_tested=total,
                       search_limited=limited,seconds=seconds)
        extra_time=allowance-(time.monotonic()-begin)
        if not value['depth'] and extra_time>0 and not cancel():
            from opponent_contact import search as contact_search
            extra=contact_search(leave,numbers,opponent,captured,budget=extra_time,cancel=cancel)
            total=value.get('total_tested',value.get('tested',0))+extra['tested']
            seconds=value.get('seconds',0.)+extra['seconds']
            if extra['depth']:value=extra
            value=dict(value,contact_probe=extra,total_tested=total,search_limited=True,seconds=seconds)
        rows.append(dict(sample=index,**value))
    best=max(rows,key=lambda r:(r['rack_complete'],r['depth'],-r['cost']),default=None)
    # Only evidence of a reply lowers safety credit. An exhausted or empty
    # search cannot improve a safety or erase its geometric pot threats.
    penalty=(240. if best and best['rack_complete'] else
             80. if best and best['depth']>=2 else 35. if best and best['depth'] else 0.)
    return dict(replies=rows,best=best,penalty=penalty,leaves_considered=len(cases),
        leaves_searched=len(rows),seconds=time.monotonic()-started,certified=False,
        opponent_profile_assumption=profile_source,
        scope='bounded nominal opponent pots and continuations on up to three sampled leaves; absence is not evidence of safety')
