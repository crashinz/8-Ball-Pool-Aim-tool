"""Direct object visibility including thin edges, not only center rays."""
import math
from trajectory import trace,unit,sub


def visible_aim(table,cue,number,center,balls):
    """Partition the silhouette at tangent, disk and cushion intersections.

    Within each angular interval, which inflated disk is hit first is constant.
    The final trace also checks rails/pockets. Exact tangencies are not treated
    as usable direct hits. All disks use the cue-plus-object collision radius.
    """
    radius=2*table.radius;distance=math.dist(cue,center)
    if distance<=radius+1e-7:
        direction=unit(sub(center,cue));path=trace(table,cue,direction,balls,max_banks=0)
        return center if path.end=='ball' and path.index==number else None
    base=math.atan2(center[1]-cue[1],center[0]-cue[0]);half=math.asin(radius/distance)
    edges=[-half,half,0.]
    def add(angle):
        delta=math.remainder(angle-base,2*math.pi)
        if -half<delta<half:edges.append(delta)
    for other,point in balls:
        if other==number:continue
        d=math.dist(cue,point);a=math.atan2(point[1]-cue[1],point[0]-cue[0])
        if d>radius:
            width=math.asin(radius/d);add(a-width);add(a+width)
        # Entry ordering can change at overlapping inflated-circle crossings.
        gap=math.dist(center,point)
        if 1e-8<gap<2*radius:
            mid=((center[0]+point[0])/2,(center[1]+point[1])/2)
            h=math.sqrt(max(0.,radius*radius-gap*gap/4))
            normal=(-(point[1]-center[1])/gap,(point[0]-center[0])/gap)
            for sign in (-1,1):
                cross=(mid[0]+sign*h*normal[0],mid[1]+sign*h*normal[1])
                add(math.atan2(cross[1]-cue[1],cross[0]-cue[0]))
    # A target's inflated disk can meet a cushion inside an angular interval.
    # Partition those crossings too; a midpoint beyond the rail is not proof
    # that the narrow playable part of the same silhouette is occluded.
    l,t,r,b=table.bounds
    for axis,limits,other_limits in ((0,(l,r),(t,b)),(1,(t,b),(l,r))):
        for edge in limits:
            offset=edge-center[axis]
            if abs(offset)>=radius:continue
            delta=math.sqrt(max(0.,radius*radius-offset*offset))
            for sign in (-1,1):
                cross=[0.,0.];cross[axis]=edge;cross[1-axis]=center[1-axis]+sign*delta
                if other_limits[0]-1e-7<=cross[1-axis]<=other_limits[1]+1e-7:
                    add(math.atan2(cross[1]-cue[1],cross[0]-cue[0]))
    edges=sorted(set(edges))
    intervals=sorted(zip(edges,edges[1:]),key=lambda p:-(p[1]-p[0]))
    for left,right in intervals:
        if right-left<1e-7:continue
        angle=base+(left+right)/2;direction=(math.cos(angle),math.sin(angle))
        path=trace(table,cue,direction,balls,max_banks=0)
        if path.end=='ball' and path.index==number:
            return (cue[0]+distance*direction[0],cue[1]+distance*direction[1])
    return None
