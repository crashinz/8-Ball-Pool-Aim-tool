"""Read-only mouse-to-angle model for the verified desktop web layout.

Build 4.4.3_8602f: getAngleFromPoint 40007, device conversion 40010,
visualTableOrigin 45518, aspect ratio 379 and web vertical scale 6515.
The rendered ball sprites have a different scale. Do not use their centers
as the input pivot. Actual game-angle and release checks remain mandatory.
"""
from dataclasses import dataclass
import math
from spin_target_geometry import f32, bound_geometry


@dataclass(frozen=True)
class AimInput:
    geometry: object
    cue: tuple

    @property
    def transform(self):
        # Pinned 1154x768 desktop canvas. Origin construction retains its
        # double intermediate; conversion uses an f32 reciprocal.
        scale = f32(f32(f32(1154/768)-f32(1.3333))*f32(1.32)) + float.fromhex('0x1.8f1e3c78f1e37p+1')
        return (577., f32(100.+f32(63.5*scale))), f32(1./f32(scale))

    def angle(self, point):
        origin, inverse = self.transform
        x,y = self.geometry.cursor(point)
        return math.atan2((y-origin[1])*inverse-self.cue[1],
                          (x-origin[0])*inverse-self.cue[0]) % math.tau

    @property
    def center(self):
        origin,inverse = self.transform
        x,y = (origin[i]+self.cue[i]/inverse for i in (0,1))
        g=self.geometry
        return (g.frame_x+(g.canvas_x+x/g.width*int(g.css_width))*g.frame_scale,
                g.frame_y+(g.canvas_y+(g.height-y)/g.height*int(g.css_height))*g.frame_scale)

    def pixel(self, table, angle, offset=(0,0), scale=1., avoid=(), exclude=()):
        """Choose by attainable game angle, preserving cloth/ball clearance."""
        center=self.center;direction=(math.cos(angle),math.sin(angle))
        axis=0 if abs(direction[0])>=abs(direction[1]) else 1;other=1-axis
        bounds=tuple(offset[i%2]+v*scale for i,v in enumerate(table.bounds))
        distances=[((bounds[2+i] if direction[i]>0 else bounds[i])-center[i])/direction[i]
                   for i in (0,1) if abs(direction[i])>1e-8]
        distance=min(distances)-3*scale
        if distance<20*scale:return None
        excluded={self.geometry.cursor(p) for p in exclude}
        for start in (max(20*scale,distance*.55),20*scale):
            best=None
            low,high=sorted((center[axis]+start*direction[axis],center[axis]+distance*direction[axis]))
            for primary in range(math.ceil(low),math.floor(high)+1):
                along=(primary-center[axis])/direction[axis]
                ideal=center[other]+along*direction[other]
                # Both input stages truncate. Adjacent desktop pixels can
                # collapse to one engine pixel; examine both sides of the ray.
                for secondary in range(math.floor(ideal)-2,math.ceil(ideal)+3):
                    point=[0,0];point[axis]=primary;point[other]=secondary
                    if self.geometry.cursor(point) in excluded:continue
                    local=tuple((point[i]-offset[i])/scale for i in (0,1))
                    if not table.contains(local):continue
                    if any(math.dist(local,b)<table.radius*2.2 for b in avoid):continue
                    error=abs(math.remainder(self.angle(point)+angle,math.tau))
                    candidate=(error,-along,tuple(point))
                    if best is None or candidate<best:best=candidate
            if best is not None:return best[2]
        return None


def bind(content, data, visible_center, visible_radius, now=None):
    """Decline other builds, canvases, transforms, moving or relocated cues."""
    try:
        if data['build']!='4.4.3_8602f' or data['status']!='stationary':return None
        controls=data['controls'];cue=data['balls'][0]
        # The retained mouse-angle corpus is from standard online tables.
        # Other modes keep visual aiming plus measured correction until their
        # input origin is independently exercised (especially Lucky Shot).
        if controls['opponentCue'].get('gameMode')!=5:return None
        if controls['visible']!=1 or controls['power']!=0:return None
        if controls['renderFrame']['matrix']!=[1,0,0,1,0,0]:return None
        if cue['number']!=0 or cue['state']!=1 or cue['placement']['movable']:return None
        if cue['placement']['tableBounds']!=[-127,-63.5,254,127]:return None
        position=tuple(cue['position'])
        if len(position)!=2 or not all(math.isfinite(v) for v in position):return None
        if abs(position[0])>127 or abs(position[1])>63.5:return None
        geometry=bound_geometry(content,controls['geometry'],visible_center,visible_radius,now)
        return AimInput(geometry,position) if geometry else None
    except (KeyError,TypeError,ValueError,IndexError):return None


def current(planner, table, cue, offset):
    """Bind to the selected HWND and the same independently visible spin HUD."""
    try:
        physics=planner.physics;reading=physics.spin_guide.current();exact=physics.exact_current()
        if not reading or exact is None:return None
        from exact_measurements import project
        if math.dist(project(exact[0]['balls'][0],table),cue)>1:return None
        from spin_target_geometry import content_rect
        center=tuple(reading['center'][i]+offset[i] for i in (0,1))
        return bind(content_rect(planner.overlay.game_window.handle),exact[0],center,reading['radius'])
    except (AttributeError,KeyError,TypeError,ValueError):return None
