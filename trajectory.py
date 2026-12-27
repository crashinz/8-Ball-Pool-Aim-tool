"""Finite-radius, stationary-ball geometry. No speed, spin or stopping model."""
from dataclasses import dataclass
import math
from itertools import product

EPS = 1e-7


def add(a, b): return (a[0]+b[0], a[1]+b[1])
def sub(a, b): return (a[0]-b[0], a[1]-b[1])
def mul(a, k): return (a[0]*k, a[1]*k)
def dot(a, b): return a[0]*b[0]+a[1]*b[1]
def length(a): return math.hypot(*a)
def unit(a): return mul(a, 1/length(a)) if length(a) > EPS else (0., 0.)


@dataclass
class Table:
    left: float
    top: float
    right: float
    bottom: float
    radius: float

    @property
    def bounds(self):
        r = self.radius
        return self.left+r, self.top+r, self.right-r, self.bottom-r

    @property
    def pockets(self):
        mid = (self.left+self.right)/2
        return [(x, y) for y in (self.top, self.bottom)
                for x in (self.left, mid, self.right)]

    def contains(self, p):
        l, t, r, b = self.bounds
        return (l-EPS <= p[0] <= r+EPS and t-EPS <= p[1] <= b+EPS) or self.on_pocket_lip(p)

    def on_pocket_lip(self, p):
        l,t,r,b=self.bounds
        if l-EPS<=p[0]<=r+EPS and t-EPS<=p[1]<=b+EPS:return False
        return (self.left<=p[0]<=self.right and self.top<=p[1]<=self.bottom
                and min(length(sub(p,q)) for q in self.pockets)<=2.2*self.radius)


@dataclass
class Path:
    points: list
    end: str
    index: int = -1
    banks: int = 0
    relative_speed: object = None


@dataclass
class RecontactRisk:
    object_distance: float
    cue_distance: float
    point: tuple


def closest_segments(a, b, c, d):
    """Closest points on finite 2D segments, including zero-length segments."""
    ab,cd=sub(b,a),sub(d,c)
    cross=ab[0]*cd[1]-ab[1]*cd[0]
    if abs(cross)>EPS:
        ca=sub(c,a)
        u=(ca[0]*cd[1]-ca[1]*cd[0])/cross
        v=(ca[0]*ab[1]-ca[1]*ab[0])/cross
        if 0<=u<=1 and 0<=v<=1:
            p=add(a,mul(ab,u));return p,p
    def project(p,start,leg):
        size=dot(leg,leg)
        return add(start,mul(leg,max(0.,min(1.,dot(sub(p,start),leg)/size)))) if size>EPS else start
    pairs=[(a,project(a,c,cd)),(b,project(b,c,cd)),
           (project(c,a,ab),c),(project(d,a,ab),d)]
    return min(pairs,key=lambda pair:length(sub(*pair)))


def recontact_risk(object_path, cue_path, radius):
    """Flag spatial re-encounters, not a timed collision prediction.

    The initial separating legs are exempt. Later legs can come within a
    ball diameter after a bank. Speed, spin and stopping are deliberately
    unknown, so the downstream pocket cannot be presented as dependable.
    """
    if object_path is None or cue_path is None:return None
    if object_path.relative_speed is not None and cue_path.relative_speed is not None:
        if object_path.relative_speed<=EPS:return None
        # Bound the cue's reach by the target's travel time in the existing
        # ideal, no-spin model. Otherwise a return long after a direct pot
        # would incorrectly flag nearly every easy shot. This is not a
        # calibrated power/friction/spin simulation or proof of a collision.
        travel=sum(length(sub(b,a)) for a,b in zip(object_path.points,object_path.points[1:]))
        cue_path=split_uncertain_path(cue_path,travel*cue_path.relative_speed/object_path.relative_speed)[0]
    def legs(path):
        return list(zip(path.points,path.points[1:])) or [(path.points[0],path.points[0])]
    candidates=[];object_distance=0.
    for i,(a,b) in enumerate(legs(object_path)):
        cue_distance=0.
        for j,(c,d) in enumerate(legs(cue_path)):
            if i or j:
                p,q=closest_segments(a,b,c,d)
                if length(sub(p,q))<2*radius-EPS:
                    candidates.append(RecontactRisk(max(0.,object_distance+length(sub(p,a))-2*radius),
                                                    max(0.,cue_distance+length(sub(q,c))-2*radius),
                                                    mul(add(p,q),.5)))
            cue_distance+=length(sub(d,c))
        object_distance+=length(sub(b,a))
    return min(candidates,key=lambda r:(r.object_distance,r.cue_distance)) if candidates else None


def split_uncertain_path(path, distance):
    """Split the drawable path without carrying a pocket claim into its tail."""
    prefix=[path.points[0]]
    for i,(a,b) in enumerate(zip(path.points,path.points[1:])):
        size=length(sub(b,a))
        if distance<=size+EPS:
            cut=add(a,mul(unit(sub(b,a)),max(0.,distance)))
            return Path(prefix+[cut],'risk'),Path([cut]+path.points[i+1:],'uncertain')
        prefix.append(b);distance-=size
    return Path(prefix,'risk'),Path([prefix[-1]],'uncertain')


def pocket_at_rail(table, point, direction):
    """Openings interrupt the cushion; a pocket is not a disk behind a wall.

    Widths are conservative geometric approximations of the visible mouths.
    Requiring travel into the corner prevents a nearby departing ray capturing.
    """
    x, y = point; dx, dy = direction
    l, t, r, b = table.bounds
    for row, edge in enumerate((t, b)):
        if abs(y-edge) > 1e-5: continue
        if abs(x-(table.left+table.right)/2) <= 1.25*table.radius:
            return row*3+1
    for row, py in enumerate((table.top, table.bottom)):
        for col, px in ((0, table.left), (2, table.right)):
            if (abs(x-px) <= 2.2*table.radius and abs(y-py) <= 2.2*table.radius
                    and dx*(1 if col == 0 else -1) <= EPS
                    and dy*(1 if row == 0 else -1) <= EPS):
                return row*3+col
    return None


def circle_hit(start, direction, center, radius):
    offset = sub(start, center)
    c = dot(offset, offset)-radius*radius
    if c < -EPS:
        return 0.
    b = dot(offset, direction)
    disc = b*b-c
    if disc < -EPS:
        return None
    t = -b-math.sqrt(max(0., disc))
    return max(0., t) if t >= -EPS and b < EPS else None


def trace(table, start, direction, balls=(), max_banks=3):
    """Stop at the first ball/pocket or at the rail after the bounce budget.

    Pocket mouths are bounded openings in the finite-radius cushion boundary.
    Each ball obstacle is (identifier, center). Directions are normalized here.
    """
    direction = unit(direction)
    if not table.contains(start) or length(direction) < EPS:
        return Path([start], 'invalid')
    current = start
    points = [start]
    l, t, r, b = table.bounds
    if table.on_pocket_lip(start):
        # Join the normal playing area along the actual ray, without moving
        # its origin or inventing a reflection from an open pocket mouth.
        entry,exit_time=0.,float('inf')
        for position,component,lo,hi in zip(start,direction,(l,t),(r,b)):
            if abs(component)<EPS:
                if not lo<=position<=hi:return Path([start],'jaw')
            else:
                a,z=sorted(((lo-position)/component,(hi-position)/component))
                entry=max(entry,a);exit_time=min(exit_time,z)
        if entry>exit_time or exit_time<0:return Path([start],'jaw')
        hits=[(hit,key) for key,center in balls
              if (hit:=circle_hit(start,direction,center,2*table.radius)) is not None and hit<=entry]
        if hits:
            distance,key=min(hits,key=lambda item:item[0])
            return Path(points+[add(start,mul(direction,distance))],'ball',key)
        current=add(start,mul(direction,entry));points.append(current)
    for banks in range(max_banks+1):
        dx, dy = direction
        walls = []
        if abs(dx) > EPS:
            walls.append((((r if dx > 0 else l)-current[0])/dx, 'x'))
        if abs(dy) > EPS:
            walls.append((((b if dy > 0 else t)-current[1])/dy, 'y'))
        wall_distance = max(0., min(v[0] for v in walls))
        distance, kind, index = wall_distance, 'limit', -1
        pocket = pocket_at_rail(table, add(current, mul(direction, distance)), direction)
        if pocket is not None: kind, index = 'pocket', pocket
        for identifier, center in balls:
            hit = circle_hit(current, direction, center, 2*table.radius)
            if hit is not None and hit <= distance+EPS:
                distance, kind, index = hit, 'ball', identifier
        current = add(current, mul(direction, distance))
        points.append(current)
        if kind != 'limit' or banks == max_banks:
            return Path(points, kind, index, banks)
        # Both axes reflect at a simultaneous corner impact.
        reflect_x = any(axis == 'x' and abs(d-wall_distance) < EPS for d, axis in walls)
        reflect_y = any(axis == 'y' and abs(d-wall_distance) < EPS for d, axis in walls)
        direction = (-dx if reflect_x else dx, -dy if reflect_y else dy)
    raise AssertionError('unreachable')


def shot(table, cue, target, aim, obstacles=(), max_banks=3):
    incoming = unit(sub(aim, cue))
    first = trace(table, cue, incoming, [('target', target)]+list(obstacles), max_banks)
    if first.end != 'ball' or first.index != 'target':
        return first, None, None
    # The incoming direction may have reflected before reaching the target.
    final_leg = sub(first.points[-1], first.points[-2])
    if length(final_leg) > EPS:
        incoming = unit(final_leg)
    normal = unit(sub(target, first.points[-1]))
    transferred = dot(incoming, normal)
    object_path = trace(table, target, normal, obstacles, max_banks)
    residual = sub(incoming, mul(normal, transferred))
    cue_path = (trace(table, first.points[-1], residual, obstacles, max_banks)
                if length(residual) > 1e-5 else Path([first.points[-1]], 'head-on'))
    object_path.relative_speed=max(0.,transferred)
    cue_path.relative_speed=length(residual)
    return first, object_path, cue_path


def validate_map(table, balls, verified_positions=()):
    # A subpixel cushion-edge fit must not suppress routes for every other
    # ball. Tolerate one image pixel, still rejecting genuinely misplaced maps.
    l,t,r,b=table.bounds
    tolerance=min(1.,table.radius*.12)
    if any(not (l-tolerance<=p[0]<=r+tolerance and t-tolerance<=p[1]<=b+tolerance)
           and not table.on_pocket_lip(p)
           and not any(length(sub(p,q))<1e-7 for q in verified_positions) for p in balls):
        return 'Move every ball center inside the table, at least one radius from a rail.'
    for i, a in enumerate(balls):
        if any(length(sub(a, b)) < 2*table.radius-0.25 for b in balls[i+1:]):
            return 'Some ball circles overlap. Correct their centers or the ball radius.'
    return None


def aimed_shot(table, cue, aim, balls=(), max_banks=3, contact=None):
    """Preview the actual ray's first contact, independent of a chosen target."""
    balls = list(balls)
    first = trace(table, cue, sub(aim, cue), balls, max_banks)
    if contact is not None and table.contains(contact):
        direction=unit(sub(contact,cue))
        nearby=[(abs(length(sub(p,contact))-2*table.radius),key,p) for key,p in balls
                if dot(unit(sub(p,contact)),direction) > .015]
        nearby.sort(key=lambda v:v[0])
        # Accept only an unambiguous adjacent ball and no substantially earlier
        # blocker. A ring with no nearby mapped ball cannot establish a hit.
        if (nearby and nearby[0][0] < table.radius*.65
                and (len(nearby)==1 or nearby[1][0]-nearby[0][0] > table.radius*.25)
                and (first.end!='ball' or length(sub(first.points[-1],cue)) > length(sub(contact,cue))-3*table.radius)):
            _,key,target=nearby[0]
            obstacles=[(k,p) for k,p in balls if k!=key]
            normal=unit(sub(target,contact))
            residual=sub(direction,mul(normal,dot(direction,normal)))
            obj=trace(table,target,normal,obstacles,max_banks)
            rest=trace(table,contact,residual,obstacles,max_banks) if length(residual)>1e-5 else Path([contact],'head-on')
            obj.relative_speed=max(0.,dot(direction,normal));rest.relative_speed=length(residual)
            return Path([cue,contact],'ball',key),obj,rest
        # A visible cushion contact ring also anchors the incoming ray. Only
        # use one next to the first predicted cushion crossing; never skip a
        # nearer ball or steer toward an unrelated ring elsewhere on the table.
        l,t,r,b=table.bounds
        rail_gap=min(abs(contact[0]-l),abs(contact[0]-r),abs(contact[1]-t),abs(contact[1]-b))
        if (len(first.points)>1 and rail_gap<table.radius*.25
                and length(sub(contact,first.points[1]))<table.radius*.75
                and length(sub(contact,cue))>table.radius*4
                and (first.banks>0 or first.end in ('limit','pocket'))):
            aim=contact
            first=trace(table,cue,sub(aim,cue),balls,max_banks)
    if first.end != 'ball': return first, None, None
    target = next(p for key,p in balls if key == first.index)
    obstacles = [(key,p) for key,p in balls if key != first.index]
    return shot(table, cue, target, aim, obstacles, max_banks)


@dataclass
class Route:
    pocket: int
    rail: str
    ghost: tuple
    path: Path
    distance: float
    cut: float = 0.
    clearance: float = 999.
    recontact: object = None


def segment_clearance(a, b, obstacles, radius):
    leg = sub(b,a); size = dot(leg,leg)
    return min((length(sub(p,add(a,mul(leg,max(0.,min(1.,dot(sub(p,a),leg)/size))))))-2*radius
                for _,p in obstacles), default=999.) if size > EPS else 999.


def pocket_routes(table, cue, target, obstacles=(), rejected=None, max_banks=3, verified_positions=()):
    """Unfold up to three cushions, then verify every real leg and pocket."""
    if validate_map(table, [cue, target]+[p for _, p in obstacles], verified_positions):
        return []
    routes = []
    l, t, r, b = table.bounds
    for pocket_index, pocket in enumerate(table.pockets):
        x, y = pocket
        candidates = [('Direct', pocket, 0)]
        seen = set()
        for count in range(1, min(3, max_banks)+1):
            for rails in product(range(4), repeat=count):
                if any(a == b for a,b in zip(rails, rails[1:])): continue
                vx, vy = pocket
                for rail in reversed(rails):
                    if rail == 0: vx = 2*l-vx
                    elif rail == 1: vx = 2*r-vx
                    elif rail == 2: vy = 2*t-vy
                    else: vy = 2*b-vy
                key = (round(vx,6),round(vy,6),count)
                if key in seen: continue
                seen.add(key)
                label = ('Left', 'Right', 'Top', 'Bottom')[rails[0]]+' bank' if count == 1 else f'{count} banks'
                candidates.append((label, (vx,vy), count))
        accepted = set()
        for label, virtual, expected in candidates:
            direction = unit(sub(virtual, target))
            ghost = sub(target, mul(direction, 2*table.radius))
            if not table.contains(ghost) or dot(unit(sub(ghost, cue)), direction) < .03:
                if rejected is not None and label == 'Direct': rejected[pocket_index] = ('Cue cannot reach the required contact side', None)
                continue
            approach = trace(table, cue, sub(ghost, cue), [('target', target)]+list(obstacles), 0)
            if (approach.end != 'ball' or approach.index != 'target'
                    or length(sub(approach.points[-1], ghost)) > .01):
                if rejected is not None and label == 'Direct':
                    rejected[pocket_index] = ('Cue approach blocked' if approach.end == 'ball' and approach.index != 'target' else 'Cue approach meets a cushion', approach.index if approach.index != 'target' and approach.end == 'ball' else None)
                continue
            path = trace(table, target, direction, obstacles, expected)
            if path.end != 'pocket' or path.index != pocket_index or path.banks != expected:
                if rejected is not None and label == 'Direct': rejected[pocket_index] = ('Object path blocked' if path.end == 'ball' else 'Approach misses the pocket opening', path.index if path.end == 'ball' else None)
                continue
            key = (round(direction[0],7),round(direction[1],7))
            if key in accepted: continue
            accepted.add(key)
            distance = length(sub(ghost, cue))+sum(length(sub(q, p)) for p, q in zip(path.points, path.points[1:]))
            cut = math.degrees(math.acos(max(-1.,min(1.,dot(unit(sub(ghost,cue)),direction)))))
            clearance = min(segment_clearance(cue,ghost,obstacles,table.radius),
                            *(segment_clearance(a,b,obstacles,table.radius) for a,b in zip(path.points,path.points[1:])))
            _,moving_target,cue_path=shot(table,cue,target,ghost,obstacles,max_banks)
            path.relative_speed=moving_target.relative_speed if moving_target else None
            risk=recontact_risk(path,cue_path,table.radius)
            routes.append(Route(pocket_index, label, ghost, path, distance, cut, clearance,risk))
    # Penalize banks, thin cuts, narrow clearance and long travel together.
    return sorted(routes, key=lambda route: (route.recontact is not None, route.path.banks*50+route.cut+
                  15*table.radius/(max(0.,route.clearance)+table.radius)+route.distance/(table.right-table.left)*5))


def aim_error(cue, actual, ghost):
    a, b = unit(sub(actual,cue)), unit(sub(ghost,cue))
    return math.degrees(math.atan2(a[0]*b[1]-a[1]*b[0],dot(a,b)))
