"""Prioritize nominal pot-and-open proposals without awarding checked credit."""
import math,time
from types import SimpleNamespace
from exact_measurements import physics_args
from position_plan import assess,MAX_BREAKOUT_BONUS


def annotate(data,table,profile,candidates,*,budget=.08,cancel=lambda:False):
    start=time.monotonic();tested=0;found=0
    stop=lambda:cancel() or time.monotonic()-start>=budget
    if stop():return candidates,dict(tested=0,found=0,seconds=0.)
    args=physics_args(data,table,profile);args.pop('input_source')
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    keys={n:k for k,n in numbers.items()};eligible=[]
    for index,c in enumerate(candidates):
        if c.get('trial_goal')!='pot' or c.get('number')==8 or c.get('outcome_checked'):continue
        paths=c.get('paths',{})
        # Moving an opponent blocker may open our retained balls too. The
        # shared assessment still subtracts access given to the opponent.
        if not any(k!=c['target'] and k in paths and
                   math.dist(p,paths[k]['points'][-1])>.25*table.radius for k,p in args['balls']):continue
        eligible.append((index,c))
    result=list(candidates)
    for index,c in sorted(eligible,key=lambda pair:pair[1].get('strategy_base_rank',math.inf)):
        if stop():break
        outcome=SimpleNamespace(first_hit=c['target'],
            pockets={keys[int(n)]:p for n,p in c['expected_pockets'].items() if int(n) in keys},
            paths={k:SimpleNamespace(points=v['points']) for k,v in c['paths'].items()})
        value=assess([(outcome,args)],numbers,c['group'],missing,stop=stop);tested+=1
        if value and value['breakout_bonus']>0:
            found+=1
            result[index]=dict(c,opening_hint=dict(bonus=min(MAX_BREAKOUT_BONUS,value['breakout_bonus']),
                opened_balls=value['opened_balls'],certified=False,
                scope='nominal proposal ordering only; requires full sampled leave checks'))
    return result,dict(tested=tested,found=found,seconds=time.monotonic()-start)


def priority(candidate,utility):
    hint=candidate.get('opening_hint') or {}
    bonus=min(MAX_BREAKOUT_BONUS,max(0.,hint.get('bonus',0.))) if candidate.get('trial_goal')=='pot' else 0.
    return utility(candidate)+bonus
