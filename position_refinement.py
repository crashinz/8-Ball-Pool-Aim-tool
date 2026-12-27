"""Nearby proposals for a checked pot; callers retain and validate the fallback."""
from pot_input_refinement import refine


def candidates(data,table,profile,checked,previous,*,budget,cancel=lambda:False,exclude_trials=()):
    if (budget<=0 or cancel() or checked.get('trial_goal')!='pot' or checked.get('number')==8
            or not checked.get('outcome_checked') or checked.get('checked_result') is None):
        return [],dict(tested=0,candidates=0,seconds=0.)
    # Scoring a new input starts from its nominal difficulty, not previously
    # awarded breakout credit or a miss/continuation assessment of another ray.
    seed=dict(checked,position=checked.get('nominal_position',checked['position']),
        strategy_base_rank=checked.get('nominal_strategy_base_rank',checked['strategy_base_rank']),continuation=None)
    for key in ('nominal_position','nominal_strategy_base_rank','position_plan','checked_result','miss_outcomes','opening_hint'):
        seed.pop(key,None)
    values,trace=refine(data,table,profile,seed,budget=budget,cancel=cancel,exclude_trials=exclude_trials)
    def identity(c):return c['target'],c.get('pot_target',c['target']),c['pocket'],c['angle'],c['power'],tuple(c['spin'])
    seen={identity(c) for c in previous};result=[]
    for value in values:
        key=identity(value)
        if key in seen:continue
        seen.add(key);result.append(value)
    return result,dict(trace,candidates=len(result))
