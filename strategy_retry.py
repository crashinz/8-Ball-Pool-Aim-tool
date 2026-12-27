"""Use remaining strategy time after the initial candidates fail validation."""
import time
from practice_runner import plan,rejected_trial


def expand(data,table,profile,group,spins,previous,*,budget,cancel=lambda:False,
           exclude_targets=(),exclude_trials=()):
    from strategy_choice import validate
    started=time.monotonic();stop=lambda:cancel() or time.monotonic()-started>=budget
    fields=('target','angle','power','spin')
    rejected=list(exclude_trials)+[{k:c[k] for k in fields} for c in previous]
    trace=[];tested=0;count=0
    # Every retry changes input or target. Stay inside the caller's remaining
    # deadline, with a fixed attempt cap even if a planner returns immediately.
    for index in range(8):
        remaining=budget-(time.monotonic()-started)
        if stop() or remaining<=.25:break
        family='pots' if index%2==0 else 'defense'
        spin=spins[(index//2)%len(spins)]
        candidate=plan(data,table,profile,group,family,spin,
            budget=min(.6,remaining*.35),cancel=stop,
            exclude_targets=exclude_targets,exclude_trials=rejected)
        tested+=candidate.get('tested',0)
        row=dict(family=family,spin=spin,number=candidate.get('number'),
                 goal=candidate.get('trial_goal'),passed=False)
        trace.append(row)
        if candidate.get('unavailable') or candidate.get('trial_goal') not in ('pot','defense'):continue
        if rejected_trial(candidate['target'],candidate['angle'],candidate['power'],candidate['spin'],rejected):
            row['duplicate']=True;continue
        count+=1;rejected.append({k:candidate[k] for k in fields})
        remaining=budget-(time.monotonic()-started)
        if stop() or remaining<=0:break
        checked=validate(data,table,profile,candidate,budget=remaining,cancel=cancel)
        row['passed']=bool(checked)
        if checked:
            return checked,dict(tested=tested,candidates=count,attempts=trace,seconds=time.monotonic()-started)
    return None,dict(tested=tested,candidates=count,attempts=trace,seconds=time.monotonic()-started)
