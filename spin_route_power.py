"""Bounded spin advice using attainable game-control inputs."""
import math,time
from shot_physics import simulate
from position_uncertainty import assess,leave_change


def supported_spin(side,top):
    return (math.isfinite(side) and math.isfinite(top) and
            ((side==0 and .2<=abs(top)<=1) or (top==0 and .2<=abs(side)<=.9)
             or (.2<=abs(side)<=.600001 and .2<=abs(top)<=.600001)))


def spin_neighbors(side,top):
    """One HUD input unit in each axis around any nonzero spin setting.

    The supported HUD input radius is 35 game pixels. These are sensitivity
    samples, not a probability or a claim of independently measured aim error.
    """
    if side or top:
        for dx,dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
            x,y=side+dx/35,top+dy/35
            length=max(1.,math.hypot(x,y))
            yield x/length,y/length


def recommend(args,target,pocket,route_points,route_banks,options,budget=2.,cancel=lambda:False):
    started=time.monotonic();tested=0
    unavailable=lambda:dict(unavailable=True,reason='No checked spin alternative within the search time.',tested=tested)
    if (args.get('input_source')!='exact-route' or args.get('pocket_geometry') not in ('ordinary','tight')
            or args.get('guard_pockets') or not args.get('engine_reference')):return unavailable()
    base={k:v for k,v in args.items() if k not in ('input_source','power','side','top')}
    stop=lambda:cancel() or time.monotonic()-started>=budget
    def matches(r):
        return (r.complete and not r.geometry_limited and not r.pocket_sensitive and r.first_hit==target
                and r.pockets=={target:pocket} and r.paths[target].banks==route_banks
                and all(min(math.dist(v,p) for p in r.paths[target].points)<args['table'].radius*2 for v in route_points[1:-1]))
    for power in (35,25,45,55,15,65,75,85,95):
        for side,top in options:
            if not supported_spin(side,top):continue
            if stop():return unavailable()
            result=None;position_sensitive=False;good=True
            for value in (power,power-3,power+3):
                if stop():good=False;break
                case=dict(base,power=value,side=side,top=top,spin_trial=True)
                r=simulate(**case);tested+=1
                if not matches(r):good=False;break
                assess(case,r,stop,max(0.,budget-(time.monotonic()-started)))
                if r.outcome_status!='checked':good=False;break
                if result is None:result=r
                else:
                    spread,changed=leave_change(result,r,args['table'].radius)
                    result.position_spread=max(result.position_spread,spread)
                    position_sensitive=position_sensitive or changed
                position_sensitive=position_sensitive or r.position_status=='sensitive'
            if good:
                for near_side,near_top in spin_neighbors(side,top):
                    if stop():good=False;break
                    check=simulate(**dict(base,power=power,side=near_side,top=near_top,spin_trial=True));tested+=1
                    if not matches(check):good=False;break
                    spread,changed=leave_change(result,check,args['table'].radius)
                    result.position_spread=max(result.position_spread,spread)
                    position_sensitive=position_sensitive or changed
            if good and not stop():
                if position_sensitive:result.position_status='sensitive'
                return dict(power=power,side=side,top=top,result=result,engine=True,margin=True,
                            spin_checked=True,physical=True,aim=args['aim'],pocket=pocket,
                            spin_input_margin=1/35 if side or top else 0.,
                            position_sensitive=position_sensitive,tested=tested)
    return unavailable()
