"""Data-only proposal work reuses the checked search's CPU process pool.

Each worker owns its own route cache and stateless physics helper. No window,
input adapter or arbitrary planner callable is sent to the child process.
"""
import os,time

_routes=None


def warm_one():
    # Pay module/helper startup once, before splitting the small proposal
    # allowance. The caller still charges this to the full search deadline.
    import practice_runner,strategy_choice,strategy_search,fine_aim
    from search_physics import search_session,Kernel
    with search_session() as session:
        if session.kernel is None:session.kernel=Kernel()
        helper_pid=session.kernel.process.pid
    return dict(pid=os.getpid(),helper_pid=helper_pid)


def branch(index,family,spin,args,deadline,allowance,broaden_defense):
    global _routes
    from search_physics import search_session
    from practice_runner import plan
    from proposal_route_cache import RouteCache
    start=time.monotonic();stop=lambda:time.monotonic()>=deadline
    if stop():return index,dict(unavailable=True,reason='Proposal deadline reached',tested=0),{}
    if _routes is None:_routes=RouteCache()
    with search_session() as session:
        before=session.calls;fallbacks=session.fallbacks;prechecks=dict(session.prechecks)
        budget=min(allowance,max(0.,deadline-start))
        contact_trace=None
        if family=='contact-pots':
            from pot_contact_search import search
            from strategy_choice import utility
            values,contact_trace=search(args['data'],args['table'],args['profile'],args['group'],
                budget=budget,cancel=stop,exclude_targets=args.get('exclude_targets',()),
                exclude_trials=args.get('exclude_trials',()))
            values.sort(key=utility,reverse=True)
            value=(dict(values[0],alternative_pots=values[1:],tested=contact_trace['tested']) if values else
                dict(unavailable=True,reason='No contact-angle pot found in proposal allowance',tested=contact_trace['tested']))
        else:
            value=plan(**args,family=family,spin=spin,route_cache=_routes,
                       budget=budget*(.65 if broaden_defense and family=='defense' else 1.),cancel=stop)
        if broaden_defense and value.get('trial_goal')=='defense' and not stop():
            from defense_variants import broaden
            extra,trace=broaden(args['data'],args['table'],args['profile'],[value],
                budget=max(0.,min(deadline-time.monotonic(),budget-(time.monotonic()-start))),cancel=stop)
            value=dict(value,alternative_defenses=value.get('alternative_defenses',[])+extra,defense_proposal_trace=trace)
        stats=dict(pid=os.getpid(),compiled_candidates=session.calls-before,python_fallbacks=session.fallbacks-fallbacks,
            unavailable=session.reason,rejection_prechecks={k:v-prechecks.get(k,0) for k,v in session.prechecks.items()},
            started_seconds=start,finished_seconds=time.monotonic(),
            helper_pid=session.kernel.process.pid if session.kernel else None,route_geometry=_routes.report())
    if contact_trace is not None:stats['contact_proposals']=contact_trace
    return index,value,stats


def run(validator,trials,planner,args,*,budget,cancel=lambda:False,workers=None,broaden_defense=False):
    from practice_runner import plan
    from strategy_proposals import run as threaded
    # Keep custom/test planners in their own process and retain the existing
    # bounded fallback if process startup is unavailable.
    if validator is None or validator.failed or planner is not plan:
        return threaded(trials,planner,args,budget=budget,cancel=cancel,workers=workers,broaden_defense=broaden_defense)
    started=time.monotonic();deadline=started+max(0.,budget)
    workers=min(validator.workers,len(trials) or 1)
    allowance=min(.8,max(0.,budget)*workers/max(1,len(trials))*.9)
    if not trials or cancel() or time.monotonic()>=deadline:return [],dict(workers=workers,branches=[],seconds=0.)
    # Fill an otherwise unused worker in the final wave. Preserve every
    # established branch's allowance and the original absolute deadline.
    # Smaller CPUs and completely filled waves retain their existing work.
    contact_added=workers==4 and len(trials)%workers!=0
    if contact_added:trials=list(trials)+[('contact-pots',(0.,0.))]
    allowed={'data','table','profile','group','exclude_targets','exclude_trials','retain_alternatives','route_cache'}
    if set(args)-allowed:raise ValueError('Unexpected proposal worker arguments')
    payload={k:v for k,v in args.items() if k!='route_cache'}
    try:
        pool=validator.ensure_pool()
        pending=[pool.submit(branch,i,f,s,payload,deadline,allowance,broaden_defense) for i,(f,s) in enumerate(trials)]
        rows=[future.result() for future in pending]
    except Exception:
        validator.failed=True
        return [],dict(workers=workers,branches=[],seconds=time.monotonic()-started,unavailable='Proposal process failed')
    # A cancellation discards the batch; no child can authorize game input.
    if cancel():return [],dict(workers=workers,branches=[],seconds=time.monotonic()-started,cancelled=True)
    stats=[]
    for i,_,s in rows:
        if s:s=dict(s,started_seconds=s['started_seconds']-started,finished_seconds=s['finished_seconds']-started)
        stats.append(dict(index=i,**s))
    return [(trials[i][0],trials[i][1],value) for i,value,_ in rows],dict(workers=workers,branches=stats,
        seconds=time.monotonic()-started,contact_branch_added=contact_added,branch_allowance=allowance,scope='Independent CPU-process proposals; same workers perform full outcome validation before input')
