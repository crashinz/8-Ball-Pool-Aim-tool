"""Resolve supported jaw rebounds, retain visible candidates when sensitive."""
import math
import time
from shot_physics import simulate
from trajectory import Table
from collision_sequence import signature


def agrees(a,b,radius):
    if (not b.complete or b.pocket_sensitive or a.pockets!=b.pockets
            or a.first_hit!=b.first_hit or a.paths.keys()!=b.paths.keys()):return False
    # Equal endpoints alone do not prove the same collision sequence.
    if signature(a.events)!=signature(b.events):return False
    for key,path in a.paths.items():
        other=b.paths[key]
        if (path.end!=other.end or path.index!=other.index or path.banks!=other.banks
                or (path.end!='pocket' and math.dist(path.points[-1],other.points[-1])>radius)):return False
    return True


def jaw_preview(args,cancel=lambda:False,budget=2.):
    started=time.monotonic()
    guarded=simulate(**args)
    if not guarded.geometry_limited:return guarded
    if guarded.lip_limited:return guarded
    unguarded=dict(args,guard_pockets=False)
    nominal=simulate(**unguarded)
    guarded.uncertain_paths=nominal.paths
    guarded.uncertain_first_hit=nominal.first_hit
    guarded.alternate_paths=nominal.alternate_paths
    if not nominal.complete or nominal.pocket_sensitive:return guarded
    t=args['table'];margin=.2*t.radius
    for dx,dy in ((margin,0),(-margin,0),(0,margin),(0,-margin)):
        if cancel() or time.monotonic()-started>budget:return guarded
        moved=Table(t.left+dx,t.top+dy,t.right+dx,t.bottom+dy,t.radius)
        check=simulate(**dict(unguarded,table=moved))
        if not agrees(nominal,check,t.radius):return guarded
    nominal.jaw_checked=True
    return nominal


def preview(args,cancel=lambda:False,budget=2.,check_positions=True):
    from position_uncertainty import assess
    # Bound companion inputs already supply world positions and angle. Moving
    # individual balls to model image-detection error invents uncertainty here.
    # Screen registration and pocket/jaw-model uncertainty remain separate.
    args=dict(args)
    exact=args.pop('input_source',None)=='exact-companion'
    started=time.monotonic()
    result=jaw_preview(args,cancel,budget)
    if exact and args.get('engine_reference'):
        result.position_status='exact-inputs'
        result.outcome_status='exact-inputs'
        return result
    if not args.get('engine_reference') or not check_positions:return result
    return assess(args,result,cancel,max(0.,budget-(time.monotonic()-started)))
