"""Use a checked next pot only to break equal opening-break rankings."""
import time


def probe(args,result,numbers,*,deadline,cancel):
    from strategy_search import settled,search
    remaining=deadline-time.monotonic()
    if cancel() or remaining<.05:return None
    child,_,captured=settled(args,result,numbers,'open',set())
    # Break pots do not assign a group. Search both groups from the resulting
    # positions, including every ball moved by secondary collisions.
    value=search(child,numbers,'open',captured,budget=min(.6,remaining),depth=1,
        node_limit=120,sampled_inputs=True,contour_routes=True,first_success=True,
        cancel=cancel,power_options=(25.,45.,65.,75.,35.,55.,85.,95.))
    return value if value.get('sequence') and value.get('sampled_inputs') else None


def compare(seeds,args,numbers,*,deadline,cancel):
    from practice_break import consistency_rank
    from search_physics import search_session
    if not seeds:return
    best=max(consistency_rank(s) for s in seeds)
    tied=[s for s in seeds if consistency_rank(s)==best]
    if len(tied)<2:return
    with search_session():
        for seed in tied[:6]:
            if cancel() or time.monotonic()>=deadline:break
            seed['followup']=probe(dict(args,aim=seed['aim'],power=100.,side=0.,top=0.),
                seed['result'],numbers,deadline=deadline,cancel=cancel)


def rank(seed):
    from practice_break import consistency_rank
    follow=seed.get('followup') or {}
    return consistency_rank(seed)+(int(bool(follow.get('sequence'))),)


def at_input(data,table,profile,*,deadline,cancel):
    """Recheck the continuation after browser-pixel aim changed the break."""
    from exact_measurements import physics_args
    from shot_physics import simulate
    from practice_break import legal_break
    if cancel() or time.monotonic()>=deadline:return None
    args=physics_args(data,table,profile);args.pop('input_source')
    numbers={'engine-'+str(b['index']):b['number'] for b in data['balls']}
    result=simulate(**args)
    if (not result.complete or result.geometry_limited or not legal_break(result) or
            'cue' in result.pockets or any(numbers.get(k)==8 for k in result.pockets)):return None
    value=probe(args,result,numbers,deadline=deadline,cancel=cancel)
    if value:value['attainable_break_rechecked']=True
    return value
