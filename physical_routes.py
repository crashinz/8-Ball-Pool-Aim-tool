"""Bounded exact-input physical alternatives for an already-selected target."""
import math,time
from engine_preview import preview
from position_uncertainty import assess
from trajectory import sub,mul,unit,circle_hit,trace


def candidates(table,cue,center,balls,target,preferred):
    pockets=([preferred] if preferred is not None else [])+[p for p in range(6) if p!=preferred]
    l,t,r,b=table.bounds
    virtual=[(p,table.pockets[p]) for p in pockets]
    for p in pockets:
        x,y=table.pockets[p]
        virtual.extend((p,q) for q in ((2*l-x,y),(2*r-x,y),(x,2*t-y),(x,2*b-y)))
    seen=set()
    for pocket,point in virtual:
        normal=unit(sub(point,center))
        intended=sub(center,mul(normal,2*table.radius))
        direction=unit(sub(intended,cue))
        hit=circle_hit(cue,direction,center,2*table.radius)
        if hit is None:continue
        ghost=tuple(cue[i]+hit*direction[i] for i in (0,1))
        key=(pocket,round(ghost[0],7),round(ghost[1],7))
        if key in seen:continue
        seen.add(key)
        approach=trace(table,cue,direction,balls,0)
        if approach.end!='ball' or approach.index!=target or math.dist(approach.points[-1],ghost)>.01:continue
        yield pocket,ghost


def search(args,target,preferred=None,budget=6.,cancel=lambda:False):
    started=time.monotonic();tested=0
    unavailable=lambda reason:dict(unavailable=True,reason=reason,tested=tested,seconds=time.monotonic()-started)
    if (args.get('input_source')!='exact-route' or args.get('pocket_geometry') not in ('ordinary','tight')
            or args.get('guard_pockets') or not args.get('engine_reference')):
        return unavailable('Fresh bound exact measurements are required')
    base={k:v for k,v in args.items() if k not in ('input_source','power','side','top','capture_trace','capture_motion')}
    base.update(side=0.,top=0.)
    table=args['table'];cue=args['cue'];balls=args['balls']
    center=next((p for k,p in balls if k==target),None)
    if center is None:return unavailable('Target is absent')
    stop=lambda:cancel() or time.monotonic()-started>=budget
    for pocket,ghost in candidates(table,cue,center,balls,target,preferred):
        for power in (35,45,55,25,65,15,75,85,95):
            if stop():return unavailable('Search time limit')
            results=[];stable=True
            for value in (power,power-3,power+3):
                if stop():stable=False;break
                case=dict(base,aim=ghost,power=value)
                result=preview(case,cancel=stop,check_positions=False);tested+=1
                if (not result.complete or result.geometry_limited or result.pocket_sensitive
                        or result.first_hit!=target or result.pockets!={target:pocket}
                        or result.paths[target].banks>3):stable=False;break
                if results and result.paths[target].banks!=results[0].paths[target].banks:stable=False;break
                assess(case,result,stop,max(0.,budget-(time.monotonic()-started)))
                if result.outcome_status!='checked':stable=False;break
                results.append(result)
            if stable and not stop():
                result=results[0]
                return dict(aim=ghost,pocket=pocket,power=power,side=0.,top=0.,result=result,
                            engine=True,margin=True,physical=True,
                            position_sensitive=any(r.position_status=='sensitive' for r in results),
                            tested=tested,seconds=time.monotonic()-started)
    return unavailable('No checked physical candidate')
