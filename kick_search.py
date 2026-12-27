"""Bounded one/two-cushion cue proposals; final input checks remain mandatory."""
import itertools,math,time
from dataclasses import asdict
from auto_target import allowed_numbers
from exact_measurements import physics_args
from fine_aim import pixel_pointer_on_ray
from pot_contact_search import contact_fractions
from practice_runner import legal_contact,rejected_trial
from practice_position import prediction as position_prediction
from practice_defense import prediction as defense_prediction
from search_physics import candidate_simulator
from shot_physics import simulate


def images(table,point):
    l,t,r,b=table.bounds
    def reflect(p,rail):
        x,y=p
        return ((2*l-x,y),(2*r-x,y),(x,2*t-y),(x,2*b-y))[rail]
    seen=set()
    for count in (1,2):
        for rails in itertools.product(range(4),repeat=count):
            if count==2 and rails[0]==rails[1]:continue
            p=point
            for rail in reversed(rails):p=reflect(p,rail)
            if p in seen:continue
            seen.add(p);yield count,p


def cue_banks(result):
    count=0
    for event in result.events:
        if event[0]=='ball' and 'cue' in event[2:4]:return count
        if event[0]=='rail' and event[2]=='cue':count+=1
    return None


def inputs():
    # Cover moderate cuts on both sides before spending all early nodes on
    # full-ball contacts at every power. Retain every former input afterward.
    early=[(0.,p) for p in (35.,55.,75.)]+[(-.5,55.),(.5,55.)]
    seen=set()
    for pair in itertools.chain(early,itertools.product(contact_fractions(),(35.,55.,75.,25.,45.,65.,85.))):
        if pair not in seen:seen.add(pair);yield pair


def search(data,table,profile,group,*,budget=.5,node_limit=240,cancel=lambda:False,exclude_targets=(),exclude_trials=()):
    start=time.monotonic();tested=0;found=[]
    report=lambda:dict(tested=tested,candidates=len(found),seconds=time.monotonic()-start)
    stop=lambda:cancel() or time.monotonic()-start>=budget or tested>=node_limit
    if stop():return found,report()
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return found,report()
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    legal=allowed_numbers(group,missing);cue=args['cue'];width=table.right-table.left
    rays={1:[],2:[]}
    for key,point in args['balls']:
        if numbers[key] not in legal or key in exclude_targets:continue
        for count,image in images(table,point):
            distance=math.dist(cue,image)
            if distance<=2*table.radius:continue
            rays[count].append((key,math.atan2(image[1]-cue[1],image[0]-cue[0]),math.asin(2*table.radius/distance),distance))
    # A two-rail escape must not wait behind all cuts of every one-rail ray.
    rays=list(itertools.chain.from_iterable(zip_longest_rows(rays[1],rays[2])))
    propose=candidate_simulator(simulate);seen=set()
    for fraction,power in inputs():
        for key,base,span,distance in rays:
            if stop():return found,report()
            angle=-(base+fraction*span);identity=(key,round(angle,12),power)
            if identity in seen or rejected_trial(key,angle,power,(0.,0.),exclude_trials):continue
            seen.add(identity)
            if pixel_pointer_on_ray(table,cue,-angle,avoid=[p for _,p in args['balls']]) is None:continue
            aim=(cue[0]+width*math.cos(angle),cue[1]-width*math.sin(angle))
            result=propose(**dict(args,aim=aim,power=power,side=0.,top=0.,spin_trial=True));tested+=1
            banks=cue_banks(result)
            if (banks not in (1,2) or not result.complete or result.geometry_limited or result.pocket_sensitive
                    or result.first_hit!=key or 'cue' in result.pockets or not legal_contact(result)
                    or any(numbers.get(k)==8 and numbers[key]!=8 for k in result.pockets)):continue
            pot=key in result.pockets
            if not pot and (result.pockets or group not in ('solids','stripes')):continue
            position=position_prediction(result,args,numbers,group,missing,numbers[key])
            defense=None if pot else defense_prediction(result,args,numbers,group,missing)
            if not pot and defense is None:continue
            found.append(dict(number=numbers[key],target=key,pocket=result.pockets[key] if pot else None,
                power=power,spin=[0.,0.],angle=angle,direction=[math.cos(angle),-math.sin(angle)],cue=list(cue),aim=list(aim),
                banks=result.paths[key].banks,cue_banks=banks,kick_search=True,group=group,trial_goal='pot' if pot else 'defense',
                position=position,defense=defense,continuation=None,strategy_base_rank=banks*35+result.paths[key].banks*25+distance/width*5+position['penalty'],
                expected_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
                paths={k:asdict(v) for k,v in result.paths.items()},events=result.events,
                experimental=True,outcome_checked=False,uncertainty_certified=False,allow_contact_fallback=True))
    return found,report()


def zip_longest_rows(first,second):
    for i in range(max(len(first),len(second))):
        yield [rows[i] for rows in (first,second) if i<len(rows)]


def shortlist(candidates,utility):
    groups={}
    for c in sorted(candidates,key=utility,reverse=True):
        groups.setdefault((c['trial_goal'],c['cue_banks'],c['target'],c['power']),[]).append(c)
    # Keep one/two-rail alternatives and pots before repeated near-identical
    # nominal safeties consume reference-check time.
    ordered=[group[i] for i in range(max(map(len,groups.values()),default=0))
             for group in groups.values() if i<len(group)]
    return ordered[:6]
