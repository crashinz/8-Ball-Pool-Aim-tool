"""Bounded contact-angle proposals when reflected-pocket seeds find no pot.

These are nominal candidates only. The ordinary strategy validator still checks
power and aim margins before advice or practice can select one.
"""
import math,time
from dataclasses import asdict
from auto_target import allowed_numbers
from exact_measurements import physics_args
from practice_position import prediction
from practice_runner import rejected_trial
from search_physics import candidate_simulator
from shot_physics import simulate
from strategy_search import safe_pot
from trajectory import circle_hit


def contact_fractions():
    """Cover both sides coarsely first, then fill the gaps without repeats."""
    yield 0.
    for denominator in (2,4,8,16,32,64):
        for numerator in range(1,denominator,2):
            fraction=numerator/denominator
            if fraction>.97:continue
            for sign in (-1,1):yield sign*fraction


def contact_inputs():
    """Cover both cut sides at low/mid/high power before secondary powers."""
    fractions=list(contact_fractions())
    for cuts in (fractions[:15],fractions[15:]):
        for powers in ((35.,55.,75.),(25.,45.,65.)):
            for fraction in cuts:
                for power in powers:yield fraction,power


def search(data,table,profile,group,*,budget=.5,node_limit=180,cancel=lambda:False,
           exclude_targets=(),exclude_trials=()):
    started=time.monotonic();tested=0;found=[]
    trace=lambda:dict(tested=tested,seconds=time.monotonic()-started,candidates=len(found))
    stop=lambda:cancel() or time.monotonic()-started>=budget or tested>=node_limit
    if stop():return found,trace()
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return found,trace()
    args['spin_trial']=True;propose=candidate_simulator(simulate)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    legal=allowed_numbers(group,missing);cue=args['cue'];targets=[]
    eligible=[(key,p) for key,p in args['balls'] if numbers[key] in legal]
    for key,point in eligible:
        if key in exclude_targets and len(eligible)>1:continue
        distance=math.dist(cue,point)
        if distance<=2*table.radius:continue
        targets.append((key,point,math.atan2(point[1]-cue[1],point[0]-cue[0]),math.asin(2*table.radius/distance)))
    # Visit every legal target at each cut before thin variants of one target.
    # Center spin finds object-ball banks without multiplying cue-leave options;
    # ordinary retuning may subsequently explore attainable spin on these rays.
    # Compare low/mid/high power at each cut. Exhausting every cut at35%
    # first missed useful higher-power banks inside the same node allowance.
    for fraction,power in contact_inputs():
        for key,point,direction,limit in targets:
            if stop():return found,trace()
            angle=direction+fraction*limit;unit=(math.cos(angle),math.sin(angle))
            hit=circle_hit(cue,unit,point,2*table.radius)
            if hit is None or rejected_trial(key,-angle,power,(0.,0.),exclude_trials):continue
            # Skip known earlier object contacts cheaply; the actual model
            # still verifies the first hit, every later contact and pocket.
            if any((value:=circle_hit(cue,unit,other,2*table.radius)) is not None and value<hit-1e-7
                   for other_key,other in args['balls'] if other_key!=key):continue
            aim=tuple(cue[i]+hit*unit[i] for i in (0,1))
            result=propose(**dict(args,aim=aim,power=power,side=0.,top=0.));tested+=1
            if not safe_pot(result,key,numbers,legal):continue
            position=prediction(result,args,numbers,group,missing,numbers[key])
            normal=tuple((point[i]-aim[i])/(2*table.radius) for i in (0,1))
            cut=math.degrees(math.acos(max(-1.,min(1.,sum(unit[i]*normal[i] for i in (0,1))))))
            banks=result.paths[key].banks
            found.append(dict(number=numbers[key],target=key,pocket=result.pockets[key],power=power,spin=[0.,0.],
                angle=-angle,direction=unit,cue=cue,aim=aim,banks=banks,group=group,trial_goal='pot',
                position=position,strategy_base_rank=cut+banks*25+position['penalty'],contact_search=True,
                expected_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
                paths={k:asdict(v) for k,v in result.paths.items()},events=result.events,
                experimental=True,uncertainty_certified=False,allow_contact_fallback=True,
                planning_seconds=time.monotonic()-started,tested=tested))
    return found,trace()
