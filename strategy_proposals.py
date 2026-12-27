"""Parallel read-only candidate branches, each with its own physics process."""
import os,time
from concurrent.futures import ThreadPoolExecutor
from search_physics import search_session


def worker_count():
    # Leave ample capacity for Chrome, recognition and final validation.
    return min(4,max(1,(os.cpu_count() or 1)//4))


def run(trials,planner,args,*,budget,cancel=lambda:False,workers=None,broaden_defense=False):
    started=time.monotonic();deadline=started+max(0.,budget)
    workers=max(1,min(workers or worker_count(),len(trials) or 1,3))
    stop=lambda:cancel() or time.monotonic()>=deadline
    allowance=min(.8,max(0.,budget)*workers/max(1,len(trials))*.9)
    def branch(index,family,spin):
        if stop():return index,dict(unavailable=True,reason='Proposal deadline reached',tested=0),{}
        branch_started=time.monotonic()
        with search_session() as session:
            branch_budget=min(allowance,max(0.,deadline-time.monotonic()))
            value=planner(**args,family=family,spin=spin,
                budget=branch_budget*(.65 if broaden_defense and family=='defense' else 1.),cancel=stop)
            if broaden_defense and value.get('trial_goal')=='defense' and not stop():
                from defense_variants import broaden
                extra,trace=broaden(args['data'],args['table'],args['profile'],[value],
                    budget=max(0.,min(deadline-time.monotonic(),branch_budget-(time.monotonic()-branch_started))),cancel=stop)
                value=dict(value,alternative_defenses=value.get('alternative_defenses',[])+extra,defense_proposal_trace=trace)
            stats=session.report()
            stats.update(started_seconds=branch_started-started,finished_seconds=time.monotonic()-started,
                         helper_pid=session.kernel.process.pid if session.kernel else None)
        return index,value,stats
    if not trials or stop():return [],dict(workers=workers,branches=[],seconds=0.)
    # Join bounded branches before returning. No abandoned worker may keep
    # calculating against a stale table or compete with cue input.
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='pool-candidates') as pool:
        futures=[pool.submit(branch,i,f,s) for i,(f,s) in enumerate(trials)]
        rows=[f.result() for f in futures]
    rows.sort(key=lambda row:row[0])
    return [(trials[i][0],trials[i][1],value) for i,value,_ in rows],dict(
        workers=workers,branches=[dict(index=i,**stats) for i,_,stats in rows],
        seconds=time.monotonic()-started,scope='Independent candidate proposals; selection and input remain coordinated')
