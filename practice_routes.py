"""Include measured-contour pocket approaches in bounded pot candidate search."""
import math
from types import SimpleNamespace
from trajectory import pocket_routes,validate_map
from physical_routes import candidates


def pot_routes(table,cue,target,obstacles,*,max_banks=3,verified_positions=()):
    if validate_map(table,[cue,target]+[p for _,p in obstacles],verified_positions):return []
    geometric=pocket_routes(table,cue,target,obstacles,max_banks=max_banks,
                            verified_positions=verified_positions)
    seen={(r.pocket,tuple(round(x,7) for x in r.ghost)) for r in geometric}
    result=list(geometric)
    # These are directions to test, never trusted trajectories. The nominal
    # physics trial below must reach the stated pocket before this is a pot;
    # ordinary advice additionally keeps its full sampled outcome checks.
    key='physical-seed-target'
    for pocket,ghost in candidates(table,cue,target,[(key,target)]+list(obstacles),key,None):
        identity=(pocket,tuple(round(x,7) for x in ghost))
        if identity in seen:continue
        incoming=(ghost[0]-cue[0],ghost[1]-cue[1]);normal=(target[0]-ghost[0],target[1]-ghost[1])
        length=math.hypot(*incoming)*math.hypot(*normal)
        if length<=1e-12:continue
        cosine=sum(a*b for a,b in zip(incoming,normal))/length
        cut=math.degrees(math.acos(max(-1.,min(1.,cosine))))
        if cut>=89.:continue
        seen.add(identity)
        result.append(SimpleNamespace(pocket=pocket,ghost=ghost,cut=cut,
            distance=math.dist(cue,ghost)+math.dist(target,table.pockets[pocket]),
            path=SimpleNamespace(banks=0),physical_seed=True))
    return result
