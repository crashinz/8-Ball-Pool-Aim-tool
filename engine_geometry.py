"""Finite-ball collisions with the inspected 8-ball table's pocket jaws.

Independent implementation from measured constants and collision equations.
Coordinates are table widths, with screen-style positive Y down. The narrow
table class has both ordinary and tight mouths; callers must choose explicitly.
"""
import math
from dataclasses import dataclass

WORLD_WIDTH = 254.
WORLD_HEIGHT = 127.
POCKET_RADIUS = 8. / WORLD_WIDTH
POCKET_PULL = 120.


@dataclass(frozen=True)
class Contact:
    time: float
    normal: tuple
    kind: str
    index: int


def contour(tight=False):
    """46 cushion vertices; no radius expansion is baked into these points."""
    mouth = 7. if tight else 10.
    corner = [(0., -mouth), (-9.9, .6), (-11.2, 5.7), (-9.7, 9.7),
              (-5.7, 11.2), (-.6, 9.9), (mouth, 0.)]
    side = [(x, y) for x, y in [(-(5.8 if tight else 7.8), 0.),
            (-6.1, 5.1), (-5.7, 9.2), (-3.7, 11.9), (0., 13.2),
            (3.7, 11.9), (5.7, 9.2), (6.1, 5.1),
            ((5.8 if tight else 7.8), 0.)]]
    points = ([(x, -y) for x, y in corner] +
              [(127+x, -y) for x, y in side] +
              [(254-x, -y) for x, y in reversed(corner)] +
              [(254-x, 127+y) for x, y in corner] +
              [(127+x, 127+y) for x, y in reversed(side)] +
              [(x, 127+y) for x, y in reversed(corner)])
    return tuple((x/WORLD_WIDTH, y/WORLD_WIDTH) for x, y in points)


def circle_time(position, velocity, center, radius, duration):
    dx, dy = position[0]-center[0], position[1]-center[1]
    vx, vy = velocity
    speed2 = vx*vx+vy*vy
    along = dx*vx+dy*vy
    if speed2 < 1e-20 or along >= 0:
        return None
    distance2 = dx*dx+dy*dy-radius*radius
    if distance2 < -1e-12:
        return None
    disc = along*along-speed2*distance2
    if disc < 0:
        return None
    time = (-along-math.sqrt(disc))/speed2
    return max(0., time) if -1e-10 <= time <= duration+1e-10 else None


class Geometry:
    STRAIGHT_SEGMENTS=frozenset((6,15,22,29,38,45))

    def expanded(self,margin):
        from copy import copy
        expanded=copy(self);expanded.radius=self.radius+margin
        l,t,r,b=self.interior
        expanded.interior=(l+margin,t+margin,r-margin,b-margin)
        return expanded

    def __init__(self, radius, height=.5, tight=False, rail_inset=None):
        if not all(math.isfinite(v) and v > 0 for v in (radius, height)):
            raise ValueError('Finite positive table dimensions are required')
        self.radius = radius
        # Preserve independently fitted straight-cushion center bounds when
        # provided. Visual outline radius is not the physical collision radius.
        inset = radius if rail_inset is None else rail_inset
        if not math.isfinite(inset) or not 0 < inset < min(.25, height/2):
            raise ValueError('Invalid fitted rail inset')
        delta = inset-radius
        def transform(p):
            return delta+p[0]*(1-2*delta), delta+p[1]*2*(height-2*delta)
        self.vertices = tuple(transform(p) for p in contour(tight))
        self.pockets = tuple(transform(((x+127)/254, (y+63.5)/254))
            for x, y in [(-130.8,-67.3), (0,-72), (130.8,-67.3),
                         (-130.8,67.3), (0,72), (130.8,67.3)])
        # All pocket force discs lie outside this horizontal band. This exact
        # exclusion avoids six distance checks on every interior ball/search.
        self.pocket_band = (max(p[1] for p in self.pockets[:3])+POCKET_RADIUS,
                            min(p[1] for p in self.pockets[3:])-POCKET_RADIUS)
        self.segments = []
        for i, a in enumerate(self.vertices):
            b = self.vertices[(i+1) % len(self.vertices)]
            dx, dy = b[0]-a[0], b[1]-a[1]
            length = math.hypot(dx, dy)
            tangent = (dx/length, dy/length)
            normal = (-tangent[1], tangent[0])
            self.segments.append((a, tangent, normal, length, i))
        self.interior = (inset, inset, 1-inset, height-inset)

    def contact(self, position, velocity, duration):
        """Earliest swept contact with finite segments or their round ends."""
        x, y = position; vx, vy = velocity
        l, t, r, b = self.interior
        ex, ey = x+vx*duration, y+vy*duration
        if min(x,ex)>l and max(x,ex)<r and min(y,ey)>t and max(y,ey)<b:
            return None
        hit = None
        limit = duration
        for a, tangent, normal, length, index in self.segments:
            vn = vx*normal[0]+vy*normal[1]
            if vn >= -1e-12:
                continue
            distance = (x-a[0])*normal[0]+(y-a[1])*normal[1]
            time = (self.radius-distance)/vn
            if not -1e-10 <= time <= limit+1e-10:
                continue
            along = ((x+vx*time-a[0])*tangent[0] +
                     (y+vy*time-a[1])*tangent[1])
            if -1e-10 <= along <= length+1e-10:
                limit = max(0., time)
                hit = Contact(limit, normal, 'line', index)
        for index, point in enumerate(self.vertices):
            time = circle_time(position, velocity, point, self.radius, limit)
            if time is None:
                continue
            dx, dy = x+vx*time-point[0], y+vy*time-point[1]
            size = math.hypot(dx,dy)
            if size < 1e-12:
                continue
            limit = time
            hit = Contact(time, (dx/size,dy/size), 'point', index)
        return hit

    def pocket_step(self, position, velocity, dt):
        """The engine attracts within radius 8, captures within a ball radius."""
        if self.pocket_band[0] <= position[1] <= self.pocket_band[1]:
            return None
        for index, center in enumerate(self.pockets):
            dx, dy = center[0]-position[0], center[1]-position[1]
            distance2 = dx*dx+dy*dy
            if distance2 < POCKET_RADIUS**2:
                velocity[0] += dx*POCKET_PULL*dt
                velocity[1] += dy*POCKET_PULL*dt
                if distance2 < self.radius**2:
                    return index
        return None

    def clear_entry(self, position, velocity, margin):
        """A straight corridor into a pocket core, with clearance from jaws.

        This is a conservative geometric gate, not a prediction of jaw bounce.
        The caller checks both mouth variants. Inflate the moving ball rather
        than shifting the contour, and shrink the capture core by the same
        uncertainty, so a marginal edge cannot pass as a clean entry.
        """
        speed=math.hypot(*velocity)
        core=self.radius-margin
        if speed<1e-12 or core<=0:return False
        direction=(velocity[0]/speed,velocity[1]/speed)
        for center in self.pockets:
            if math.dist(position,center)<=core:return True
            distance=circle_time(position,direction,center,core,.15)
            if distance is None:continue
            # Reuse exactly the same vertices: changing rail_inset here would
            # move the table and cancel the intended clearance expansion.
            expanded=self.expanded(margin)
            overlapping=False
            for a,tangent,normal,size,index in self.segments:
                along=max(0.,min(size,(position[0]-a[0])*tangent[0]+(position[1]-a[1])*tangent[1]))
                nearest=(a[0]+along*tangent[0],a[1]+along*tangent[1])
                if math.dist(position,nearest)<expanded.radius-1e-10:
                    overlapping=True;break
            if overlapping:continue
            if expanded.contact(position,direction,distance) is None:return True
        return False


def reflect(velocity, rolling, side, normal):
    """Apply the same cushion law in the jaw's local normal/tangent frame."""
    from engine_reference import cushion_step
    nx, ny = normal
    tangent = (-ny, nx)
    v = [velocity[0]*nx+velocity[1]*ny,
         velocity[0]*tangent[0]+velocity[1]*tangent[1]]
    q = [rolling[0]*nx+rolling[1]*ny,
         rolling[0]*tangent[0]+rolling[1]*tangent[1]]
    side = cushion_step(v,q,side,0,1)
    velocity[:] = [v[0]*nx+v[1]*tangent[0], v[0]*ny+v[1]*tangent[1]]
    rolling[:] = [q[0]*nx+q[1]*tangent[0], q[0]*ny+q[1]*tangent[1]]
    return side
