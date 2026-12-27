"""Bounded position/aim perturbations; samples are not a probability of success."""
import math
import time
from shot_physics import simulate
from collision_sequence import signature
from trajectory import trace


def leave_change(nominal, sample, radius):
    """Compare complete leaves across any input perturbation, not only aim."""
    spread=max((math.dist(path.points[-1],sample.paths[key].points[-1])
                for key,path in nominal.paths.items() if key in sample.paths and path.end!='pocket'),default=0.)
    changed=(spread>.1*radius or nominal.pockets!=sample.pockets or
             nominal.paths.keys()!=sample.paths.keys() or signature(nominal.events)!=signature(sample.events))
    return spread,changed


def aim_distance(args,result):
    """Reference aim error to first contact/stop, not a render sample."""
    cue=args['cue'];delta=tuple(args['aim'][i]-cue[i] for i in (0,1))
    ray=trace(args['table'],cue,delta,args['balls'],max_banks=0)
    distance=math.dist(cue,ray.points[-1]) if len(ray.points)>1 else 0.
    # Before the first collision a center-spin cue travels straight. A weak
    # shot can stop before the geometric contact, so use that shorter reach.
    cue_events=[e for e in result.events if e[2]=='cue' or (e[0]=='ball' and e[3]=='cue')]
    if not cue_events and result.complete:
        distance=min(distance,math.dist(cue,result.paths['cue'].points[-1]))
    return max(6*args['table'].radius,distance)


def segment_distance(point,a,b):
    delta=tuple(b[i]-a[i] for i in (0,1));size=sum(v*v for v in delta)
    along=max(0.,min(1.,sum((point[i]-a[i])*delta[i] for i in (0,1))/size)) if size else 0.
    return math.dist(point,tuple(a[i]+along*delta[i] for i in (0,1)))


def variants(args,result):
    """Vary cue depth, line direction, contacted balls and nearby blockers."""
    radius=args['table'].radius;margin=.025*radius
    cue=args['cue'];delta=tuple(args['aim'][i]-cue[i] for i in (0,1))
    size=math.hypot(*delta)
    if size<1e-9:return
    direction=tuple(v/size for v in delta);normal=(-direction[1],direction[0])
    # Keep the measured ray for cue depth uncertainty. Independently vary its
    # angle by one small pixel interval at the first contact/stop distance.
    distance=aim_distance(args,result)
    for sign in (-1,1):
        shift=tuple(sign*margin*v for v in direction)
        yield dict(args,cue=tuple(cue[i]+shift[i] for i in (0,1)),
                   aim=tuple(args['aim'][i]+shift[i] for i in (0,1)))
        yield dict(args,aim=tuple(cue[i]+delta[i]+sign*margin*size/distance*normal[i] for i in (0,1)))
    segments=[(a,b) for p in result.paths.values() for a,b in zip(p.points,p.points[1:])]
    for index,(key,point) in enumerate(args['balls']):
        # Moving/contacted balls always matter. A stationary ball farther than
        # three radii from every nominal segment cannot be a quarter-pixel
        # near miss in these samples; the full map still participates in each.
        if key not in result.paths and not any(segment_distance(point,a,b)<3*radius for a,b in segments):continue
        for axis in (0,1):
            for sign in (-1,1):
                balls=list(args['balls'])
                balls[index]=(key,tuple(v+(sign*margin if i==axis else 0.) for i,v in enumerate(point)))
                yield dict(args,balls=balls)


def assess(args,result,cancel=lambda:False,budget=1.5):
    if not result.complete or result.geometry_limited or result.pocket_sensitive:return result
    start=time.monotonic();result.position_status='incomplete';result.outcome_status='incomplete';result.position_cases=0
    limit=.1*args['table'].radius
    sequence=signature(result.events)
    sample_args=dict(args,guard_pockets=False) if result.jaw_checked else args
    for case in variants(sample_args,result):
        if cancel() or time.monotonic()-start>=budget:return result
        check=simulate(**case);result.position_cases+=1
        same=(check.complete and not check.geometry_limited and not check.pocket_sensitive
              and check.pockets==result.pockets and check.first_hit==result.first_hit
              and check.paths.keys()==result.paths.keys()
              and signature(check.events)==sequence)
        spread=max((math.dist(path.points[-1],check.paths[key].points[-1])
                    for key,path in result.paths.items() if key in check.paths and path.end!='pocket'),default=0.)
        result.position_spread=max(result.position_spread,spread)
        if spread>limit:result.position_status='sensitive'
        if not same:
            result.position_status='sensitive';result.outcome_status='sensitive';return result
    if result.position_cases and not cancel() and time.monotonic()-start<budget:
        result.outcome_status='checked'
        if result.position_status!='sensitive':result.position_status='checked'
    return result
