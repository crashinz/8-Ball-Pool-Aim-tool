"""Reuse resumed contact rays for fully checked defensive fallback candidates."""
import time


def improve(data,table,profile,group,chosen,*,deadline,cancel,excluded):
    from practice_runner import plan
    from tab_practice_control import quantized_plan
    from strategy_choice import utility,validate
    from strategy_priority import better
    # Keep the already attainable contact if bounded refinement cannot finish.
    end=min(deadline-.1,time.monotonic()+1.8)
    cursor=chosen[0].get('contact_cursor')
    trace=[];best=None
    if group not in ('solids','stripes') or cursor is None:return chosen,trace
    if cancel():raise InterruptedError('Background practice cancelled during contact refinement')
    if time.monotonic()+.2>=end:return chosen,trace
    from exact_measurements import physics_args
    from shot_physics import simulate
    from practice_defense import prediction
    args=physics_args(data,table,profile);args.pop('input_source')
    seed=chosen[0]
    result=simulate(**dict(args,aim=seed['aim'],power=seed['power'],side=seed['spin'][0],top=seed['spin'][1],spin_trial=True))
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    reply=prediction(result,args,numbers,group,{b['number'] for b in data['balls'] if b['state']==4})
    if reply is None:return chosen,trace
    candidate=chosen[0]
    while time.monotonic()+.2<end:
        if cancel():raise InterruptedError('Background practice cancelled during contact refinement')
        proposed=dict(candidate,trial_goal='defense',pocket=None)
        nominal=validate(data,table,profile,proposed,budget=max(0.,end-time.monotonic()),cancel=cancel)
        checked=(quantized_plan(data,nominal,table,profile,strategy=True,deadline=end,cancel=cancel)
                 if nominal else None)
        trace.append(dict(number=candidate['number'],power=candidate['power'],cursor=cursor,
                          checked=bool(checked)))
        if (checked and checked[0]['defense']['threat_score']<reply['threat_score']
                and better(checked[0],best[0] if best else None,utility)):best=checked
        if time.monotonic()+.35>=end:break
        candidate=plan(data,table,profile,group,_contact=True,spin=chosen[0]['spin'],
            budget=end-time.monotonic()-.2,cancel=cancel,exclude_trials=excluded,contact_start=cursor)
        next_cursor=candidate.get('contact_cursor',cursor)
        if candidate.get('unavailable') or next_cursor<=cursor:break
        cursor=next_cursor
    if best:
        best[0]['contact_recovery_refined']=True
        return best,trace
    return chosen,trace
