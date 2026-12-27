"""Retune attainable spin and power on already found potting directions."""
import math,time
from dataclasses import asdict
from exact_measurements import physics_args
from shot_physics import simulate
from practice_position import prediction
from strategy_search import safe_pot
from auto_target import allowed_numbers
from spin_route_power import supported_spin


def diverse_spins(options):
    """Visit each signed spin direction before stronger variants of it."""
    groups={}
    for value in options:
        s=tuple(value)
        if len(s)!=2 or not supported_spin(*s) or not any(s):continue
        sign=tuple(0 if abs(x)<1e-8 else (1 if x>0 else -1) for x in s)
        if s not in groups.setdefault(sign,[]):groups[sign].append(s)
    for values in groups.values():values.sort(key=lambda s:math.hypot(*s))
    order=((0,-1),(0,1),(1,0),(-1,0),(1,-1),(-1,-1),(1,1),(-1,1))
    return [groups[k][level] for level in range(max(map(len,groups.values()),default=0))
            for k in order if k in groups and level<len(groups[k])]


def input_rounds(spins, *, controller=False):
    """Generate separated powers before multiplying the seed by every spin."""
    # Strong axial spin can retain position on a long pot. Only propose
    # attainable supplied settings; the ordinary validator still decides.
    if controller:
        axial=[s for s in spins if s[0]==0 and abs(s[1])>=.9]
        if axial:yield 90.,axial
    levels=('seed',45.,75.,25.,55.,65.,35.,'lower','higher')
    for level in levels:yield level,[(0.,0.)]
    for level in levels:
        if len(spins)>1:yield level,spins[1:]


def retune(data,table,profile,candidates,options,*,budget=.5,cancel=lambda:False):
    from shot_goal import pot_key,pot_number
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    started=time.monotonic();tested=0;found=[];seeds=[];seen=set()
    for candidate in sorted(candidates,key=lambda c:c.get('strategy_base_rank',math.inf)):
        key=(candidate['target'],pot_key(candidate),candidate['pocket'])
        if candidate.get('trial_goal')=='pot' and key not in seen:
            seeds.append(candidate);seen.add(key)
        if len(seeds)==3:break
    spins=[(0.,0.)]+diverse_spins(options)
    if not seeds:return found,dict(tested=0,seconds=0.,spins=[])
    args=physics_args(data,table,profile);args.pop('input_source')
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    visited=[];attempted=set()
    # The main search tries only some power/spin pairs on each pocket ray.
    # Include its 35/55/75% levels here too: finding a 65% draw seed does not
    # mean 75% full draw was tested. That gap can hide a much better next shot.
    # Visit separated powers early, under the same time budget, before offsets.
    from controller_input_margins import enabled
    rounds=input_rounds(spins,controller=True) if enabled(profile) else input_rounds(spins)
    for level,settings in rounds:
        for side,top in settings:
            for seed in seeds:
                if cancel() or time.monotonic()-started>=budget:
                    return found,dict(tested=tested,seconds=time.monotonic()-started,spins=visited)
                power=(seed['power'] if level=='seed' else seed['power']-15 if level=='lower'
                       else seed['power']+15 if level=='higher' else level)
                if not 3<power<97:continue
                identity=(seed['target'],pot_key(seed),seed['pocket'],power,side,top)
                if identity in attempted:continue
                attempted.add(identity)
                if power==seed['power'] and math.dist(seed['spin'],(side,top))<1e-7:continue
                trial=dict(args,aim=seed['aim'],power=power,side=side,top=top)
                result=propose(**trial);tested+=1
                if [side,top] not in visited:visited.append([side,top])
                if not safe_pot(result,seed['target'],numbers,allowed_numbers(seed['group'],missing),pot_key(seed)):continue
                if result.pockets[pot_key(seed)]!=seed['pocket']:continue
                position=prediction(result,args,numbers,seed['group'],missing,pot_number(seed))
                rank=seed['strategy_base_rank']-seed['position']['penalty']+position['penalty']
                found.append(dict(seed,power=power,spin=[side,top],position=position,
                    strategy_base_rank=rank,continuation=None,
                    expected_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
                    paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,
                    retuned=True,outcome_checked=False))
    return found,dict(tested=tested,seconds=time.monotonic()-started,spins=visited)
