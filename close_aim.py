"""Bounded shaft evidence for short contact guides; no physics calibration."""
import math
import numpy as np
from cue_stick import read_stick, stick_strip, shaft_direction
from trajectory import aimed_shot as original_shot, trace, Path, unit, sub, dot, mul, length


def refine(rgb, cue, width, radius, reading):
    if (reading is None or reading.contact is None or reading.object_direction is None
            or reading.span >= 8*radius or reading.placement_hand):
        return False
    initial=np.asarray(reading.direction,dtype=float)
    if read_stick(rgb,cue,initial,width) is None:return False
    direction=initial
    # Recenter the strip once: a tilted shaft can leave its initial narrow
    # sampling band before the far end, biasing a single fitted slope.
    for _ in range(2):
        direction=shaft_direction(stick_strip(rgb,cue,direction,width),direction)
    angle=math.degrees(math.atan2(initial[0]*direction[1]-initial[1]*direction[0],np.dot(initial,direction)))
    if not .05<abs(angle)<3.5:return False
    if read_stick(rgb,cue,direction,width) is None:return False
    reading.direction=tuple(float(v) for v in direction)
    return True


def aimed_shot(table, cue, aim, balls=(), max_banks=3, contact=None, precise=False):
    balls=list(balls)
    first,obj,rest=original_shot(table,cue,aim,balls,max_banks,contact)
    if (not precise or contact is None or first.end!='ball' or len(first.points)!=2
            or obj is None or length(sub(first.points[-1],contact))>1e-7):
        return first,obj,rest
    target=next((p for key,p in balls if key==first.index),None)
    if target is None:return first,obj,rest
    incoming=unit(sub(aim,cue));normal=unit(sub(target,contact))
    distance=dot(sub(contact,cue),incoming)
    point=tuple(cue[i]+distance*incoming[i] for i in (0,1))
    # A measured incoming ray and outgoing normal are independent evidence.
    # Do not tilt the incoming ray to compensate for rounded map centers.
    if distance<=0 or length(sub(point,contact))>table.radius*.35 or not table.contains(point):
        return first,obj,rest
    residual=sub(incoming,mul(normal,dot(incoming,normal)))
    obstacles=[(key,p) for key,p in balls if key!=first.index]
    rest=trace(table,point,residual,obstacles,max_banks) if length(residual)>1e-5 else Path([point],'head-on')
    obj.relative_speed=max(0.,dot(incoming,normal));rest.relative_speed=length(residual)
    return Path([cue,point],'ball',first.index),obj,rest
