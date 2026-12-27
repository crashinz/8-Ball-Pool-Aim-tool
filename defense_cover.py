"""Bounded cue-cover endpoint refinement; final shots need full validation."""
import math,time
from dataclasses import asdict
from auto_target import allowed_numbers
from direct_contacts import visible_aim
from exact_measurements import physics_args
from shot_physics import simulate
from practice_runner import legal_contact
from practice_defense import prediction
from practice_position import prediction as position_prediction
from fine_aim import pixel_pointer_on_ray


def regions(table,balls,group,captured,cue,stop):
    enemy=allowed_numbers('stripes' if group=='solids' else 'solids',captured)
    friendly=allowed_numbers(group,captured);targets=[(n,p) for n,p in balls if n in enemy]
    result=[];seen=set();radius=table.radius
    def selected():
        result.sort(key=lambda p:math.dist(cue,p))
        diverse=[]
        for point in result:
            if all(math.dist(point,q)>radius for q in diverse):diverse.append(point)
            if len(diverse)>=3:break
        return diverse
    for n,blocker in balls:
        # The eight can shield the cue even before it becomes a legal target.
        # It remains an obstacle; the shot's first-contact rules do not change.
        if n not in friendly and n!=8:continue
        for _,other in targets:
            base=math.atan2(blocker[1]-other[1],blocker[0]-other[0])
            for offset in (0,-10,10,-20,20):
                angle=base+math.radians(offset)
                for distance in (2.1,3.,5.,8.):
                    if stop():return selected()
                    point=(blocker[0]+distance*radius*math.cos(angle),blocker[1]+distance*radius*math.sin(angle))
                    key=tuple(round(v,4) for v in point)
                    if key in seen:continue
                    seen.add(key)
                    if not (table.left+radius<point[0]<table.right-radius and table.top+radius<point[1]<table.bottom-radius):continue
                    if any(math.dist(point,p)<=2.05*radius for _,p in balls):continue
                    if all(visible_aim(table,point,k,p,balls) is None for k,p in targets):result.append(point)
    return selected()


def search(data,table,profile,seed,*,budget=1.2,cancel=lambda:False):
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    start=time.monotonic();stop=lambda:cancel() or time.monotonic()-start>=budget
    if stop() or seed.get('trial_goal')!='defense' or seed.get('group') not in ('solids','stripes'):
        return [],dict(tested=0,seconds=0.)
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return [],dict(tested=0,seconds=time.monotonic()-start)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    tested=0;found=[];width=table.right-table.left;group=seed['group']
    def trial(angle,power):
        nonlocal tested
        if stop():return None
        aim=(args['cue'][0]+width*math.cos(angle),args['cue'][1]-width*math.sin(angle))
        result=propose(**dict(args,aim=aim,power=power,side=seed['spin'][0],top=seed['spin'][1]));tested+=1
        if not result.complete or result.geometry_limited or result.pocket_sensitive or 'cue' in result.pockets:return None
        return result,aim
    base=trial(seed['angle'],seed['power'])
    if base is None:return [],dict(tested=tested,seconds=time.monotonic()-start)
    outcome,_=base;origin=outcome.paths['cue'].points[-1]
    balls=[(numbers[k],outcome.paths[k].points[-1] if k in outcome.paths else p) for k,p in args['balls'] if k not in outcome.pockets]
    # Finding hiding spots must leave time to calculate a legal shot to one.
    # The enclosing deadline still governs every proposed physics trial.
    region_deadline=time.monotonic()+max(0.,budget-(time.monotonic()-start))*.3
    targets=regions(table,balls,group,missing,origin,
                    lambda:stop() or time.monotonic()>=region_deadline)
    for target in targets:
        angle=seed['angle'];power=seed['power'];base_result=base
        for iteration in range(2):
            if stop():break
            outcome,_=base_result;origin=outcome.paths['cue'].points[-1]
            plus_power=trial(angle,min(97.,power+2.));plus_angle=trial(angle+.0015,power)
            if not plus_power or not plus_angle:break
            u=plus_power[0].paths['cue'].points[-1];v=plus_angle[0].paths['cue'].points[-1]
            ux,uy=(u[0]-origin[0])/2,(u[1]-origin[1])/2
            vx,vy=(v[0]-origin[0])/.0015,(v[1]-origin[1])/.0015
            dx,dy=target[0]-origin[0],target[1]-origin[1];det=ux*vy-uy*vx
            if abs(det)<1e-8:break
            power=max(5.,min(95.,power+max(-12.,min(12.,(dx*vy-dy*vx)/det))))
            angle+=max(-.025,min(.025,(ux*dy-uy*dx)/det))
            base_result=trial(angle,power)
            if base_result is None:break
            result,aim=base_result
            if (result.pockets or result.first_hit!=seed['target'] or not legal_contact(result)
                    or pixel_pointer_on_ray(table,args['cue'],-angle,avoid=[p for _,p in args['balls']]) is None):continue
            defense=prediction(result,args,numbers,group,missing)
            if defense is None or defense['threat_score']>=seed['defense']['threat_score']:continue
            found.append(dict(seed,power=power,angle=angle,aim=aim,direction=[math.cos(angle),-math.sin(angle)],
                defense=defense,position=position_prediction(result,args,numbers,group,missing,seed['number']),
                continuation=None,expected_pockets={},paths={str(k):asdict(v) for k,v in result.paths.items()},
                events=result.events,outcome_checked=False,uncertainty_certified=False,
                broadened_defense=True,cover_target=list(target)))
    return found,dict(tested=tested,targets=len(targets),seconds=time.monotonic()-start)
