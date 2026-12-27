"""Bounded practice cue relocation; no shot or arbitrary pointer commands."""
import math
from tab_shot_bridge import valid_shot, vector


def valid(v):
    try:
        if set(v) != ({'balls','frame','world','tableBounds','respotBounds'}|({'match'} if 'match' in v else set())):
            return False
        if 'match' in v and not __import__('tab_online_policy').valid(v['match']):return False
        if not valid_shot(dict(angle=0.,power=20.,points=[[0.,0.]],balls=v['balls'],frame=v['frame'])):
            return False
        if not vector(v['world'],2,1000):return False
        radius=3.800475
        for key in ('tableBounds','respotBounds'):
            r=v[key]
            if not vector(r,4,1024) or not all(2*radius < n <= 512 for n in r[2:]):return False
            if not all(r[i]+1.025*radius <= v['world'][i] <= r[i]+r[i+2]-1.025*radius for i in (0,1)):return False
        return all(b[2]==4 or math.dist(v['world'],b[3:])>=2.025*radius for b in v['balls'][1:])
    except (KeyError,TypeError,ValueError,IndexError):return False
