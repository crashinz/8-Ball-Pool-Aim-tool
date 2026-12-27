"""Bounded centered-spin power search for one explicitly selected route."""
import math
import time
from engine_preview import preview
from position_uncertainty import assess


def recommend(table,cue,aim,balls,profile,target,pocket,route_points,route_banks,
              cancel=lambda:False,budget=6.,pocket_geometry='compare',guard_pockets=True,
              input_source=None,**unused):
    start=time.monotonic();tested=0
    exact=(input_source=='exact-route' and pocket_geometry in ('ordinary','tight') and not guard_pockets)
    args=dict(table=table,cue=cue,aim=aim,balls=balls,profile=profile,
              side=0.,top=0.,engine_reference=True,
              pocket_geometry=pocket_geometry if exact else 'compare',guard_pockets=not exact)

    def matches(result,positions=False):
        if (not result.complete or result.geometry_limited or result.pocket_sensitive
                or (positions and result.outcome_status!='checked')
                or result.first_hit!=target or result.pockets!={target:pocket}):return False
        path=result.paths[target]
        if path.banks!=route_banks:return False
        # Do not call an unrelated detour into the same pocket a match.
        return all(min(math.dist(vertex,p) for p in path.points)<table.radius*2
                   for vertex in route_points[1:-1])

    def interrupted():return cancel() or time.monotonic()-start>=budget

    for power in range(10,101,5):
        if interrupted():break
        result=preview(dict(args,power=power),cancel=interrupted,check_positions=False);tested+=1
        if not matches(result):continue
        # Require a usable power interval, not a lucky single sample. Keep
        # center spin fixed and never alter the user's game or preview spin.
        if power-3<1 or power+3>100:continue
        assess(dict(args,power=power),result,interrupted,min(2.,max(0.,budget-(time.monotonic()-start))))
        if not matches(result,True):continue
        robust=True;position_sensitive=result.position_status=='sensitive'
        for candidate in (power-3,power+3):
            if interrupted():robust=False;break
            tested+=1
            check=preview(dict(args,power=candidate),cancel=interrupted,check_positions=False)
            if not matches(check):robust=False;break
            assess(dict(args,power=candidate),check,interrupted,min(2.,max(0.,budget-(time.monotonic()-start))))
            if not matches(check,True):robust=False;break
            position_sensitive=position_sensitive or check.position_status=='sensitive'
        if robust:
            return dict(power=power,top=0.,side=0.,result=result,margin=True,position_sensitive=position_sensitive,
                        engine=True,tested=tested,seconds=time.monotonic()-start)
    return dict(unavailable=True,tested=tested,seconds=time.monotonic()-start,
                reason='No checked power range for this green route. It is a direction guide; choose another route or use the live red estimate.')
