"""Bounded two-object pot proposals; independent acceptance remains mandatory."""
import math,time
from dataclasses import asdict
from auto_target import allowed_numbers
from exact_measurements import physics_args
from fine_aim import pixel_pointer_on_ray
from trajectory import pocket_routes,unit,sub
from shot_physics import simulate
from search_physics import candidate_simulator
from practice_position import prediction
from practice_runner import rejected_trial


def eligible(data,group):
    if group not in ('solids','stripes'):return False
    missing={b['number'] for b in data['balls'] if b['state']==4}
    legal=allowed_numbers(group,missing)
    return 2<=sum(b['state']==1 and b['number'] in legal for b in data['balls'])<=4


def seeds(args,numbers,legal,*,stop=lambda:False,exclude_targets=()):
    table=args['table'];cue=args['cue'];found=[]
    for first,a in args['balls']:
        if stop():break
        if numbers[first] not in legal or numbers[first]==8 or first in exclude_targets:continue
        for pot,b in args['balls']:
            if stop():break
            if first==pot or numbers[pot] not in legal or numbers[pot]==8:continue
            obstacles=[(k,p) for k,p in args['balls'] if k not in (first,pot)]
            for route in pocket_routes(table,a,b,obstacles,max_banks=1,
                    verified_positions=[cue]+[p for _,p in args['balls']]):
                direction=unit(sub(route.ghost,a));ghost=tuple(a[i]-2*table.radius*direction[i] for i in (0,1))
                incoming=unit(sub(ghost,cue));cosine=sum(incoming[i]*direction[i] for i in (0,1))
                if cosine<=.15:continue
                angle=math.atan2(cue[1]-ghost[1],ghost[0]-cue[0])
                if pixel_pointer_on_ray(table,cue,-angle,avoid=[p for _,p in args['balls']]) is None:continue
                found.append(dict(target=first,number=numbers[first],pot_target=pot,pot_number=numbers[pot],
                    pocket=route.pocket,aim=list(ghost),angle=angle,
                    difficulty=route.cut+math.degrees(math.acos(min(1.,cosine)))+30*route.path.banks))
    groups={}
    for row in sorted(found,key=lambda r:r['difficulty']):
        groups.setdefault((row['target'],row['pot_target'],row['pocket']),[]).append(row)
    return [rows[i] for i in range(max(map(len,groups.values()),default=0)) for rows in groups.values() if i<len(rows)]


def search(data,table,profile,group,*,budget=.2,node_limit=180,cancel=lambda:False,exclude_targets=(),exclude_trials=()):
    started=time.monotonic();tested=0;found=[]
    stop=lambda:cancel() or time.monotonic()-started>=budget or tested>=node_limit
    report=lambda:dict(tested=tested,candidates=len(found),seconds=time.monotonic()-started)
    if stop() or group not in ('solids','stripes'):return found,report()
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return found,report()
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4};legal=allowed_numbers(group,missing)
    routes=seeds(args,numbers,legal,stop=stop,exclude_targets=exclude_targets);propose=candidate_simulator(simulate)
    for power in (35.,55.,45.,65.,25.,75.,15.):
        for seed in routes:
            if stop():return found,report()
            if rejected_trial(seed['target'],seed['angle'],power,(0.,0.),exclude_trials):continue
            case=dict(args,aim=seed['aim'],power=power,side=0.,top=0.,spin_trial=True)
            result=propose(**case);tested+=1
            if (not result.complete or result.geometry_limited or result.pocket_sensitive
                    or result.first_hit!=seed['target'] or result.pockets.get(seed['pot_target'])!=seed['pocket']
                    or 'cue' in result.pockets or any(numbers.get(k)==8 for k in result.pockets)):continue
            position=prediction(result,case,numbers,group,missing,seed['pot_number'])
            angle=seed['angle']
            found.append(dict(seed,group=group,trial_goal='pot',combination=True,power=power,spin=[0.,0.],
                cue=list(args['cue']),direction=[math.cos(angle),-math.sin(angle)],
                banks=result.paths[seed['pot_target']].banks,position=position,continuation=None,
                strategy_base_rank=seed['difficulty']+position['penalty'],
                expected_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
                paths={k:asdict(v) for k,v in result.paths.items()},events=result.events,
                experimental=True,outcome_checked=False,uncertainty_certified=False,allow_contact_fallback=True))
    return found,report()
