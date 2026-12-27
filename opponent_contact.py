"""Bounded contact probes can expose a pot through a movable obstruction."""
import math,time
from auto_target import allowed_numbers
from pot_contact_search import contact_inputs
from search_physics import candidate_simulator
from shot_physics import simulate
from strategy_search import safe_pot
from trajectory import circle_hit


def search(args,numbers,group,potted,*,budget=.12,node_limit=36,cancel=lambda:False):
    start=time.monotonic();tested=0;references=0
    stop=lambda:cancel() or time.monotonic()-start>=budget or tested>=node_limit
    def report(sequence=()):
        return dict(sequence=list(sequence),depth=len(sequence),pots=len(sequence),
            rack_complete=bool(sequence and sequence[0]['number']==8),cost=0.,tested=tested,
            reference_checks=references,search_limited=True,seconds=time.monotonic()-start,
            sampled_inputs=False,certified=False,
            scope='Bounded nominal contact-angle opponent pot; independently replayed, not a guaranteed reply')
    if stop() or args.get('guard_pockets'):return report()
    legal=allowed_numbers(group,set(potted));cue=args['cue'];radius=args['table'].radius
    targets=[]
    for key,point in args['balls']:
        distance=math.dist(cue,point)
        if numbers.get(key) in legal and distance>2*radius:
            targets.append((key,point,math.atan2(point[1]-cue[1],point[0]-cue[0]),math.asin(2*radius/distance)))
    propose=candidate_simulator(simulate)
    for fraction,power in contact_inputs():
        for key,point,direction,limit in targets:
            if stop():return report()
            angle=direction+fraction*limit;unit=(math.cos(angle),math.sin(angle))
            hit=circle_hit(cue,unit,point,2*radius)
            if hit is None:continue
            if any((v:=circle_hit(cue,unit,p,2*radius)) is not None and v<hit-1e-7
                   for k,p in args['balls'] if k!=key):continue
            aim=tuple(cue[i]+hit*unit[i] for i in (0,1))
            trial=dict(args,aim=aim,power=power,side=0.,top=0.,spin_trial=True)
            hint=propose(**trial);tested+=1
            if not safe_pot(hint,key,numbers,legal) or cancel() or time.monotonic()-start>=budget:continue
            result=simulate(**trial);references+=1
            if cancel() or not safe_pot(result,key,numbers,legal):continue
            return report([dict(number=numbers[key],pocket=result.pockets[key],power=power,
                spin=[0.,0.],aim=list(aim),cue=list(cue),banks=result.paths[key].banks)])
    return report()
