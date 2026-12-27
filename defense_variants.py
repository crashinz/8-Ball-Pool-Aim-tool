"""Broaden safety contact angles within the caller's existing deadline."""
import math,time
from dataclasses import asdict
from exact_measurements import physics_args
from auto_target import allowed_numbers
from practice_runner import legal_contact
from practice_defense import prediction
from practice_position import prediction as position_prediction
from shot_physics import simulate
from fine_aim import pixel_pointer_on_ray


def contact_angles(cue,center,radius):
    distance=math.dist(cue,center)
    if distance<=2*radius:return
    angle=math.atan2(cue[1]-center[1],center[0]-cue[0])
    span=math.asin(min(.99,2*radius/distance))
    # Thick and thin cuts on both sides before repeating full-ball hits.
    for fraction in (.55,-.55,.85,-.85,.25,-.25,0.,.95,-.95):
        yield angle+fraction*span


def input_order(levels,powers,spins):
    """Round-robin the three input dimensions before exhausting one cut."""
    for depth in range(levels+powers+spins-2):
        for level in range(min(levels,depth+1)):
            for power in range(min(powers,depth-level+1)):
                spin=depth-level-power
                if 0<=spin<spins:
                    yield level,power,spin


def _angles(data,table,profile,candidates,*,budget=.5,cancel=lambda:False,cover=False,spin_options=()):
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    started=time.monotonic();tested=0;found=[]
    seeds=sorted((c for c in candidates if c.get('trial_goal')=='defense'),
                 key=lambda c:c['defense']['threat_score'])
    if not seeds:return found,dict(tested=0,seconds=0.)
    seed=dict(seeds[0]);seed.pop('alternative_defenses',None);group=seed['group']
    if group not in ('solids','stripes'):return found,dict(tested=0,seconds=0.)
    cover_trace=None
    if cover:
        from defense_cover import search
        found,cover_trace=search(data,table,profile,seed,budget=max(0.,budget*.5-(time.monotonic()-started)),cancel=cancel)
        tested=cover_trace['tested']
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return found,dict(tested=0,seconds=0.)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    legal=allowed_numbers(group,missing);width=table.right-table.left
    targets=sorted(((k,p) for k,p in args['balls'] if numbers[k] in legal),
                   key=lambda pair:math.dist(args['cue'],pair[1]))
    rays=[(k,list(contact_angles(args['cue'],p,table.radius))) for k,p in targets]
    from strategy_variants import diverse_spins
    spins=list(dict.fromkeys([tuple(c['spin']) for c in seeds]+[(0.,0.)]+diverse_spins(spin_options)))
    # A 20-percent nominal seed previously omitted 45/65 entirely. Retain a
    # mid-power option before nearby powers of the same seed monopolize time.
    powers=list(dict.fromkeys([seed['power'],45.,max(5.,seed['power']-10),min(95.,seed['power']+10),20.,35.,10.,55.,65.]))
    if seed['defense'].get('clear_pots',0)>=2:
        # A badly exposed leave needs a different travel distance early.
        # Adjacent medium/high powers used to hide low-power cuts behind
        # hundreds of spin variants of the same unsuccessful contact.
        powers=list(dict.fromkeys([seed['power'],20.,30.,35.,10.,45.]+powers))
    best=seed['defense']['threat_score']
    for level,power_index,spin_index in input_order(9,len(powers),len(spins)):
        power=powers[power_index];spin=spins[spin_index]
        for key,angles in rays:
            if level>=len(angles):continue
            angle=angles[level]
            aim=(args['cue'][0]+width*math.cos(angle),args['cue'][1]-width*math.sin(angle))
            if pixel_pointer_on_ray(table,args['cue'],-angle,avoid=[p for _,p in args['balls']]) is None:continue
            if cancel() or time.monotonic()-started>=budget:
                return found,dict(tested=tested,seconds=time.monotonic()-started,cover=cover_trace)
            result=propose(**dict(args,aim=aim,power=power,side=spin[0],top=spin[1]));tested+=1
            if (not result.complete or result.geometry_limited or result.pocket_sensitive or result.pockets
                    or result.first_hit!=key or not legal_contact(result)):continue
            defense=prediction(result,args,numbers,group,missing)
            if defense is None or defense['threat_score']>=best:continue
            # A lower nominal score can be fragile under input checks.
            # Keep alternatives below the checked seed's score until
            # ordinary validation compares their actual sampled leaves.
            found.append(dict(seed,target=key,number=numbers[key],angle=angle,
                    cue=list(args['cue']),aim=list(aim),direction=[math.cos(angle),-math.sin(angle)],
                    power=power,spin=list(spin),pocket=None,banks=0,defense=defense,
                    position=position_prediction(result,args,numbers,group,missing,numbers[key]),
                    continuation=None,expected_pockets={},paths={str(k):asdict(v) for k,v in result.paths.items()},
                    events=result.events,broadened_defense=True,outcome_checked=False,
                    uncertainty_certified=False))
    return found,dict(tested=tested,seconds=time.monotonic()-started,cover=cover_trace)


def broaden(data,table,profile,candidates,*,budget=.5,cancel=lambda:False,cover=False,spin_options=()):
    """Retune a found ray before broader cuts, within the same time allowance."""
    from defense_input_tuning import tune
    started=time.monotonic();extra=[];tested=0
    seeds=[c for c in candidates if c.get('trial_goal')=='defense']
    if seeds and budget>.05:
        seed=min(seeds,key=lambda c:c['defense']['threat_score'])
        extra,tested=tune(data,table,profile,seed,budget=min(.13,budget*.65),cancel=cancel)
    values,trace=_angles(data,table,profile,candidates,budget=max(0.,budget-(time.monotonic()-started)),
        cancel=cancel,cover=cover,spin_options=spin_options)
    return extra+values,dict(trace,tuning_tested=tested,tuning_found=len(extra),tested=trace['tested']+tested,
        seconds=time.monotonic()-started)
