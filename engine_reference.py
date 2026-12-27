"""Independent arithmetic implementation of the inspected web-build rules.

No downloaded game code or runtime memory is needed. Distances use table widths.
The model uses effective cue stats and observed spin; table/pocket rendering and
image measurements still introduce uncertainty. See ENGINE_FINDINGS.md.
"""
import math

BUILD = '4.4.3_8602f'
WORLD_WIDTH = 254.
WORLD_HEIGHT = 127.
BALL_RADIUS = 3.800475 / WORLD_WIDTH
SLIDE_DRAG = 196. / WORLD_WIDTH
ROLL_DRAG = 10.878 / WORLD_WIDTH
STEP = .005


def eligible_profile(profile):
    """Use explicitly selected game stats, or recognize the old measured setup.

    Names never affect physics. Preserve custom legacy calibration unless the
    user selects the stat model. Once selected it survives any cue upgrade.
    """
    if 'reference_model' in profile:return profile['reference_model'] is True
    from recorded_calibration import CUSHION_TRIAL, migrate_fractional_power, migrate_rebound_trial
    reference=migrate_rebound_trial(migrate_fractional_power(dict(CUSHION_TRIAL,
        name='Bearpaw',force=3,spin=5,pull_span=.39506128780733013)))
    return (profile.get('spin_scale')==1. and
            all(profile.get(k)==v for k,v in reference.items() if k!='name'))


def stat_multiplier(level,stat):
    """Build defaults: high/low percentage increments about stat level 3."""
    if not math.isfinite(level) or level!=int(level) or not 0<=level<=13:
        raise ValueError('Cue stats must be whole levels from 0 to 13')
    high,low={'force':(.03,.08),'spin':(.04,.15),'aim':(.14,.08)}[stat]
    # The engine converts this intermediate multiplier to a 32-bit float.
    import struct
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    return f32(1.+f32((level-3)*(low if level<3 else high)))


def spin_launch(velocity,side,top,level):
    """Engine angular initialization expressed as rolling/surface velocity.

    Inputs are normalized control coordinates, not visible pixel offsets.
    This arithmetic does not establish the control's rendered usable radius.
    """
    if not all(math.isfinite(v) for v in (*velocity,side,top)):
        raise ValueError('Finite spin and velocity are required')
    gain=(20./29.)*stat_multiplier(level,'spin')/max(1.,math.hypot(side,top))
    # cushion_step stores -omega_z * radius, as independently checked against
    # the extracted cushion routine. UI handedness still needs live validation.
    return [v*top*gain for v in velocity],-side*math.hypot(*velocity)*gain


def simulate_spin_trial(table,cue,aim,balls,profile,power=40,side=0.,top=0.,**kwargs):
    """Explicit spin-model entry point used by retained validation tools."""
    stat_multiplier(profile.get('force'),'force')
    stat_multiplier(profile.get('spin'),'spin')
    if not math.isfinite(side) or not math.isfinite(top):raise ValueError('Finite spin is required')
    from shot_physics import simulate as integrate
    return integrate(table,cue,aim,balls,profile,power,side,top,
                     engine_reference=True,spin_trial=True,**kwargs)


def launch_speed(power,force=3):
    if not math.isfinite(power):raise ValueError('Power must be finite')
    return 685. * stat_multiplier(force,'force') / WORLD_WIDTH * (1. - math.sqrt(1. - max(0.,min(100.,power))/100.))


def cloth_step(velocity, rolling, dt):
    """Sliding exhausts only its share of the step; rolling uses the rest."""
    # Most bodies in a full-table prediction are completely at rest. A
    # stationary but still rotating body must retain the full cloth update.
    if not (velocity[0] or velocity[1] or rolling[0] or rolling[1]):return
    sx,sy=velocity[0]-rolling[0],velocity[1]-rolling[1]
    slip=math.hypot(sx,sy)
    sliding=min(dt,slip/(3.5*SLIDE_DRAG))
    if slip>1e-12:
        impulse=SLIDE_DRAG*sliding
        ax,ay=impulse*sx/slip,impulse*sy/slip
        velocity[0]-=ax;velocity[1]-=ay
        rolling[0]+=2.5*ax;rolling[1]+=2.5*ay
    remaining=dt-sliding
    if remaining>0:
        speed=math.hypot(*velocity)
        factor=max(0.,1.-ROLL_DRAG*remaining/max(speed,1e-12))
        velocity[0]*=factor;velocity[1]*=factor;rolling[:]=velocity


def cushion_step(velocity, rolling, side, axis, inward):
    """Reflect one axis; side is a signed linear surface speed, not RPM."""
    other=1-axis
    sign=inward if axis==0 else -inward
    slip=velocity[other]-sign*side
    friction=math.copysign(min(abs(slip)/6.25,.16*abs(velocity[axis])),slip)
    rolling[axis]-=.54*velocity[axis]
    velocity[axis]*=-.804
    velocity[other]-=friction
    return side+sign*6.25*friction


def side_step(side,dt):
    if side==0:return side
    return math.copysign(max(0.,abs(side)-9.8*BALL_RADIUS*dt),side)


def reconcile_guide(table,cue,aim,balls,measurement):
    """Make a bounded local input correction, never mutate the saved ball map.

    The incoming ray and outgoing surface normal are independent observations.
    Moving the aim toward a radius-derived ghost point incorrectly rotates that
    incoming ray. Invalid or ambiguous measurements raise instead of guessing.
    """
    from trajectory import unit,sub,dot
    def point(value):
        if value is None or len(value)!=2 or not all(math.isfinite(v) for v in value):
            raise ValueError('A finite measured guide is required')
        return tuple(value)
    cue=point(cue)
    origin=point(measurement.get('origin') or cue)
    direction=unit(point(measurement.get('direction')))
    if math.hypot(*direction)<.99 or math.dist(origin,cue)>.6*table.radius:
        raise ValueError('Measured incoming ray is inconsistent with the cue')
    corrected_aim=tuple(origin[i]+1000*direction[i] for i in (0,1))
    if measurement.get('contact') is None:return origin,corrected_aim,list(balls)
    ring=point(measurement['contact'])
    along=dot(sub(ring,origin),direction)
    contact=tuple(origin[i]+along*direction[i] for i in (0,1))
    if along<2*table.radius or math.dist(contact,ring)>.6*table.radius:
        raise ValueError('Contact ring does not match the incoming ray')
    diameter=2*BALL_RADIUS*(table.right-table.left)
    candidates=[(key,point(center)) for key,center in balls
                if abs(math.dist(center,ring)-diameter)<table.radius*.8]
    if not candidates:
        # The game's terminal ring can mark the cushion instead of a ball.
        # Accept only the first forward rail intersection, with a clear ray.
        l,t,r,b=table.bounds
        distances=[(edge-origin[axis])/direction[axis]
                   for axis,edge in ((0,l),(0,r),(1,t),(1,b))
                   if abs(direction[axis])>1e-9 and
                   (edge-origin[axis])/direction[axis]>0]
        rail=min(distances) if distances else float('inf')
        blocked=False
        for _,center in balls:
            offset=sub(point(center),origin);forward=dot(offset,direction)
            perpendicular=math.hypot(*(offset[i]-forward*direction[i] for i in (0,1)))
            if 0<forward<rail+diameter and perpendicular<diameter:
                first=forward-math.sqrt(max(0.,diameter**2-perpendicular**2))
                blocked|=first<rail
        if abs(along-rail)<=.6*table.radius and not blocked:
            return origin,corrected_aim,list(balls)
        raise ValueError('Contact ring has no mapped target')
    if len(candidates)!=1:
        raise ValueError('Contact ring has multiple possible targets')
    key,center=candidates[0]
    normal=unit(point(measurement.get('object_direction') or sub(center,ring)))
    if math.hypot(*normal)<.99 or dot(direction,normal)<=0:
        raise ValueError('Outgoing guide points away from the first contact')
    corrected=tuple(contact[i]+diameter*normal[i] for i in (0,1))
    if math.dist(corrected,center)>.55*table.radius:
        raise ValueError('Guide and target center disagree; refresh the scan')
    if any(k!=key and math.dist(c,corrected)<diameter*.95 for k,c in balls):
        raise ValueError('The first target is too close to another ball to reconcile')
    return origin,corrected_aim,[(k,corrected if k==key else tuple(c)) for k,c in balls]


def simulate(table,cue,aim,balls,profile,power=40,side=0.,top=0.,**kwargs):
    """Use the shared collision integrator with explicit reference rules."""
    stat_multiplier(profile.get('force'),'force')
    if not math.isfinite(side) or not math.isfinite(top) or abs(side)+abs(top)>1e-9:
        raise ValueError('Engine reference currently supports centered spin only')
    from shot_physics import simulate as integrate
    return integrate(table,cue,aim,balls,profile,power,side,top,
                     engine_reference=True,**kwargs)
