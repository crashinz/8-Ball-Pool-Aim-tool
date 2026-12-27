"""Calibratable planar billiards with an explicit optional engine reference.

Distances and speeds use table widths, not screen pixels. All balls share one
clock, including later collisions. Sliding friction couples translation to a
rolling velocity; side spin exchanges tangential velocity at cushions. These
Legacy coefficients remain estimates. The optional center-spin branch uses
independently implemented rules from static inspection; see ENGINE_FINDINGS.md.
"""
from dataclasses import dataclass, field
import math
from trajectory import Table, Path, pocket_at_rail
from cushion_response import normal_response


def default_profile(name='Bearpaw Cue'):
    return dict(name=name, force=3, aim=4, spin=5, speed_scale=1.,
                roll_drag=.24, slide_drag=1.3, cushion=.82, spin_scale=1., samples=0,pull_span=0.,
                cushion_roll=.7,cushion_tangent=.16,visual_pull_span=0.)


def clean_profile(value):
    p=default_profile()
    if not isinstance(value,dict):return p
    p['name']=str(value.get('name',p['name']))[:60] or 'Custom cue'
    if isinstance(value.get('reference_model'),bool):p['reference_model']=value['reference_model']
    for key,low,high in [('force',0,13),('aim',0,13),('spin',0,13),
                         ('speed_scale',.2,4),('roll_drag',.005,1),
                         ('slide_drag',.01,4),('cushion',.4,.99),('spin_scale',.1,3),('samples',0,1000),('pull_span',0,4),
                         ('cushion_roll',0,1),('cushion_tangent',0,.4),('visual_pull_span',0,.3)]:
        try:
            v=float(value.get(key,p[key]))
            if math.isfinite(v):
                bounded=max(low,min(high,v))
                p[key]=int(bounded) if key in ('force','aim','spin','samples') else float(bounded)
        except (ValueError,TypeError):pass
    try:
        curve=[list(map(float,pair)) for pair in value.get('speed_curve',[])]
        if (2<=len(curve)<=9 and all(len(pair)==2 and all(math.isfinite(v) for v in pair) for pair in curve)
                and curve[0]==[0.,0.] and curve[-1][0]==100.
                and all(a[0]<b[0] and 0<=a[1]<b[1]<=8 for a,b in zip(curve,curve[1:]))
                and value.get('curve_force')==p['force']):
            p['speed_curve']=curve;p['curve_force']=p['force']
            p['recorded_trial']=bool(value.get('recorded_trial',False))
            p['validation_failed']=bool(value.get('validation_failed',False))
    except (ValueError,TypeError,OverflowError):pass
    # Opt-in measured cushion law; legacy profiles retain their original law.
    if value.get('cushion_model')=='september26':
        try:
            fields={k:float(value[k]) for k in
                    ('cushion_roll_tangent','cushion_friction','side_decay')}
            limits={'cushion_roll_tangent':1,'cushion_friction':.5,'side_decay':8}
            if all(math.isfinite(v) and 0<=v<=limits[k] for k,v in fields.items()):
                p.update(fields);p['cushion_model']='september26'
                names=('cushion_normal_in','cushion_normal_out')
                if any(k in value for k in names):
                    try:
                        transfer={k:float(value[k]) for k in names}
                        if not all(math.isfinite(v) and abs(v)<=.6 for v in transfer.values()):
                            raise ValueError('Invalid normal transfer')
                        p.update(transfer)
                    except (KeyError,TypeError,ValueError,OverflowError):
                        p['validation_failed']=True
        except (KeyError,ValueError,TypeError,OverflowError):pass
    # Import only the identified existing Bearpaw setup. Other cues need their
    # own visible full-pull measurement; mouse calibration remains untouched.
    if (('visual_pull_span' not in value or abs(p['visual_pull_span']-105/660.)<1e-8) and p['name'].startswith('Bearpaw')
            and p['force']==3 and p['spin']==5 and abs(p['pull_span']-.39506128780733013)<1e-6):
        from cue_stick import BEARPAW_VISUAL_SPAN
        p['visual_pull_span']=BEARPAW_VISUAL_SPAN
    return p


def launch_speed(profile,power):
    power=max(0,min(100,power))
    curve=profile.get('speed_curve')
    if curve and profile.get('curve_force')==profile['force']:
        for a,b in zip(curve,curve[1:]):
            if power<=b[0]:
                return (a[1]+(b[1]-a[1])*(power-a[0])/(b[0]-a[0]))*profile['speed_scale']
    # Monotonic initial estimate, deliberately exposed for per-cue calibration.
    return (1.65+.115*profile['force'])*profile['speed_scale']*(power/100)**1.15


@dataclass
class Result:
    paths: dict
    pockets: dict
    events: list
    seconds: float
    complete: bool
    first_hit: object = None
    cue_trace: list = field(default_factory=list)
    pocket_sensitive: tuple = ()
    alternate_paths: object = None
    geometry_limited: bool = False
    uncertain_paths: object = None
    uncertain_first_hit: object = None
    jaw_checked: bool = False
    lip_limited: bool = False
    position_status: str = ''
    outcome_status: str = ''
    position_cases: int = 0
    position_spread: float = 0.
    motion_traces: dict = field(default_factory=dict)


def resolve_contact(a,b,va,vb,radius,dt,restitution=.97):
    """Resolve a pair at first surface contact, then finish its drift.

    Inputs are positions after a drift at constant velocity. Rewind only
    within that drift; an existing overlap uses separation instead. Callers
    pass dt=0 after a rail or another collision changed either velocity.
    """
    dx,dy=b[0]-a[0],b[1]-a[1]
    distance=math.hypot(dx,dy)
    if distance>=2*radius or distance<1e-10:return None
    ux,uy=va[0]-vb[0],va[1]-vb[1]
    projection=dx*ux+dy*uy;speed2=ux*ux+uy*uy;rollback=0.
    if projection>0 and speed2>1e-12 and dt>0:
        # Stable positive root of |delta + relative_velocity*t| = diameter.
        gap=4*radius*radius-distance*distance
        candidate=gap/(projection+math.sqrt(projection*projection+speed2*gap))
        if candidate<=dt+1e-10:rollback=min(dt,candidate)
    if rollback:
        for axis in (0,1):a[axis]-=va[axis]*rollback;b[axis]-=vb[axis]*rollback
        dx,dy=b[0]-a[0],b[1]-a[1];distance=math.hypot(dx,dy)
    nx,ny=dx/distance,dy/distance
    overlap=max(0.,2*radius-distance)/2+1e-9
    a[0]-=nx*overlap;a[1]-=ny*overlap
    b[0]+=nx*overlap;b[1]+=ny*overlap
    approach=(va[0]-vb[0])*nx+(va[1]-vb[1])*ny
    if approach<=0:return None
    impact=(tuple(a),tuple(b),rollback)
    impulse=(1.+restitution)/2*approach  # Equal masses.
    va[0]-=nx*impulse;va[1]-=ny*impulse
    vb[0]+=nx*impulse;vb[1]+=ny*impulse
    if rollback:
        for axis in (0,1):a[axis]+=va[axis]*rollback;b[axis]+=vb[axis]*rollback
    return impact


def advance_to_cushion(position,velocity,bounds,dt):
    """Advance only to the first rail, preserving the unspent drift time.

    Clamping an overshot position discards time and also shifts an oblique
    impact along the rail. Return the impact axes so callers can reflect and
    finish the remaining drift with the outgoing velocity.
    """
    l,t,r,b=bounds
    # Pair separation can nudge a center outside a cushion. Restore the
    # constraint before computing a time; a negative time would stall drift.
    position[0]=max(l,min(r,position[0]));position[1]=max(t,min(b,position[1]))
    vx,vy=velocity
    tx=((r if vx>0 else l)-position[0])/vx if abs(vx)>1e-12 else math.inf
    ty=((b if vy>0 else t)-position[1])/vy if abs(vy)>1e-12 else math.inf
    elapsed=max(0.,min(dt,tx,ty))
    hitx=tx<=dt and abs(tx-elapsed)<1e-10
    hity=ty<=dt and abs(ty-elapsed)<1e-10
    position[0]+=vx*elapsed;position[1]+=vy*elapsed
    if hitx:position[0]=r if vx>0 else l
    if hity:position[1]=b if vy>0 else t
    return elapsed,hitx,hity


def simulate(table, cue, aim, balls, profile, power=40, side=0., top=0., max_seconds=24., capture_trace=False, engine_reference=False, pocket_geometry=None, guard_pockets=False, spin_trial=False, capture_motion=False):
    """Swept fixed-frame reference physics, or adaptive custom-profile physics.

    Ball identifiers may be any hashable value except 'cue'. Pockets remove a
    ball immediately. Spin inputs use a unit disk, positive top = follow.
    """
    if pocket_geometry=='compare':
        kwargs=dict(power=power,side=side,top=top,max_seconds=max_seconds,
                    capture_trace=capture_trace,engine_reference=engine_reference,guard_pockets=guard_pockets,spin_trial=spin_trial,capture_motion=capture_motion)
        ordinary=simulate(table,cue,aim,balls,profile,pocket_geometry='ordinary',**kwargs)
        tight=simulate(table,cue,aim,balls,profile,pocket_geometry='tight',**kwargs)
        from collision_sequence import signature
        ordinary_order,tight_order=signature(ordinary.events),signature(tight.events)
        sensitive=[]
        for key in ordinary.paths.keys()|tight.paths.keys():
            a,b=ordinary.paths.get(key),tight.paths.get(key)
            if (a is None or b is None or a.end!=b.end or a.index!=b.index or
                    a.banks!=b.banks or ordinary_order.get(key)!=tight_order.get(key) or
                    (a.end!='pocket' and math.dist(a.points[-1],b.points[-1])>table.radius*.25)):
                sensitive.append(key)
        ordinary.pocket_sensitive=tuple(sorted(sensitive,key=str))
        ordinary.alternate_paths=tight.paths if sensitive else None
        return ordinary
    profile=clean_profile(profile)
    if engine_reference:
        import engine_reference as reference
        if not all(math.isfinite(v) for v in (side,top)) or (not spin_trial and abs(side)+abs(top)>1e-9):
            raise ValueError('Engine reference needs centered spin')
    width=table.right-table.left
    if width<=0 or table.radius<=0:raise ValueError('Invalid table')
    ox,oy=table.left,table.top
    local=Table(0,0,1,(table.bottom-table.top)/width,table.radius/width)
    r=local.radius;l,t,rr,b=local.bounds
    contact_r=reference.BALL_RADIUS if engine_reference else r
    geometry=None;entry_geometries=()
    if pocket_geometry is not None:
        if not engine_reference or pocket_geometry not in ('ordinary','tight'):
            raise ValueError('Pocket geometry requires a known reference table variant')
        from engine_geometry import Geometry,reflect
        geometry=Geometry(contact_r,local.bottom,tight=pocket_geometry=='tight',rail_inset=r)
        if guard_pockets:
            entry_geometries=tuple(g.expanded(.2*r) for g in (geometry,Geometry(contact_r,local.bottom,tight=pocket_geometry!='tight',rail_inset=r)))
    ids=['cue']+[key for key,_ in balls]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate ball identifiers')
    pos=[[(x-ox)/width,(y-oy)/width] for x,y in [cue]+[p for _,p in balls]]
    # The real pocket mouths extend beyond the cloth rectangle. An active ball
    # resting there must keep its measured center; clamping it onto the cushion
    # invents later collisions. Caller map validation remains strict for manual
    # markers, and guarded simulations still stop at encounters with these balls.
    lip_blockers={i for i,p in enumerate(pos) if geometry and
                  not (l<=p[0]<=rr and t<=p[1]<=b) and
                  min(math.dist(p,q) for q in local.pockets)<=3*r}
    for i,p in enumerate(pos):
        if i in lip_blockers:continue
        p[0]=max(l,min(rr,p[0]));p[1]=max(t,min(b,p[1]))
    n=len(pos);vel=[[0.,0.] for _ in ids];roll=[[0.,0.] for _ in ids]
    z=[0.]*n;active=[True]*n
    dx,dy=aim[0]-cue[0],aim[1]-cue[1];mag=math.hypot(dx,dy)
    speed=reference.launch_speed(power,profile['force']) if engine_reference else launch_speed(profile,power)
    if mag:vel[0]=[speed*dx/mag,speed*dy/mag]
    norm=max(1,math.hypot(side,top));side/=norm;top/=norm
    spin_gain=(.45+.065*profile['spin'])*profile['spin_scale']
    roll[0]=[v*top*spin_gain for v in vel[0]];z[0]=side*speed*spin_gain
    if engine_reference and spin_trial:
        roll[0],z[0]=reference.spin_launch(vel[0],side,top,profile['spin'])
    points={key:[tuple(p)] for key,p in zip(ids,pos)}
    ends={key:'stop' for key in ids};banks={key:0 for key in ids}
    pockets={};events=[];first_hit=None;clock=0.;sample=0.;steps=0
    cue_trace=[(0.,*cue)] if capture_trace else []
    motion_traces={key:[(ox+p[0]*width,oy+p[1]*width)] for key,p in zip(ids,pos)} if capture_motion else {}
    measured_cushion=profile.get('cushion_model')=='september26'
    geometry_limited=False;lip_limited=False
    # Reference cloth drag reaches exactly zero. A visual speed cutoff loses
    # the final few frames and disagrees with independently read live stops.
    stop_speed=0. if engine_reference else .0008
    while clock<max_seconds and steps<16000:
        moving=[i for i in range(n) if active[i] and
                (math.hypot(*vel[i])>stop_speed or math.hypot(*roll[i])>stop_speed)]
        if not moving:break
        # Screen-level uncertainty can change a grazing jaw encounter into a
        # different rebound. Live estimates stop the whole simulation before
        # that encounter, including later effects on other balls. Offline
        # comparisons can explicitly retain the unguarded candidate.
        # Inspect the actual swept edge/vertex, not a circular exclusion zone
        # around the pocket. Clear entries and nearby straight-rail rebounds
        # remain usable; expanded jaw tips catch marginal contacts even when
        # they lie outside the old three-radius region.
        jaw_ahead=False
        if guard_pockets:
            for i in moving:
                horizon=min(.15,3*r/max(math.hypot(*vel[i]),.001))
                from engine_geometry import circle_time
                if i in lip_blockers or any(active[j] and (
                        math.dist(pos[i],pos[j])<=2*contact_r+.2*r or
                        circle_time(pos[i],vel[i],pos[j],2*contact_r+.2*r,horizon) is not None)
                        for j in lip_blockers if j!=i):
                    jaw_ahead=True;lip_limited=True;break
                for g in entry_geometries:
                    hit=g.contact(pos[i],vel[i],horizon)
                    if hit and (hit.kind=='point' or hit.index not in g.STRAIGHT_SEGMENTS):
                        from engine_geometry import circle_time
                        core=contact_r-.2*r
                        # A ball captured before reaching a back wall cannot
                        # rebound off that wall. Keep the capture core smaller
                        # than nominal while expanding the collision radius.
                        captured=any(math.dist(pos[i],pocket)<core or
                            circle_time(pos[i],vel[i],pocket,core,hit.time) is not None
                            for pocket in g.pockets)
                        if captured:continue
                        jaw_ahead=True;break
                if jaw_ahead:break
        if jaw_ahead:
            geometry_limited=True
            break
        vmax=max(math.hypot(*vel[i]) for i in moving)
        # The reference engine uses fixed 5 ms logical frames even at full
        # power. Subdividing them changes cloth/contact ordering and friction.
        # Keep the historical speed-dependent integration for custom profiles.
        dt=(min(reference.STEP,max_seconds-clock) if engine_reference else
            min(1/600 if measured_cushion else 1/90,.28*r/max(vmax,.001),max_seconds-clock))
        clock+=dt;steps+=1
        redirected=set()
        if engine_reference:
            from engine_frame import advance
            first_hit=advance(pos,vel,roll,z,active,ids,points,ends,banks,pockets,events,
                contact_r,local,geometry,dt,clock,first_hit)
        for i in (() if engine_reference else moving):
            p=pos[i];v=vel[i];q=roll[i]
            if geometry is not None:
                pocket=geometry.pocket_step(p,v,dt)
                if pocket is not None:
                    pockets[ids[i]]=pocket;ends[ids[i]]='pocket';active[i]=False
                    vel[i]=[0.,0.];roll[i]=[0.,0.]
                    points[ids[i]].append(tuple(p))
                    events.append(('pocket',clock-dt,ids[i],pocket));continue
                remaining=dt
                for _ in range(6):
                    hit=geometry.contact(p,v,remaining)
                    elapsed=remaining if hit is None else hit.time
                    p[0]+=v[0]*elapsed;p[1]+=v[1]*elapsed
                    remaining-=elapsed
                    if hit is None:break
                    redirected.add(i);points[ids[i]].append(tuple(p))
                    z[i]=reflect(v,q,z[i],hit.normal)
                    banks[ids[i]]+=1
                    events.append(('rail',clock-remaining,ids[i],None))
                    if remaining<1e-12:break
                else:
                    raise ValueError('Unresolved pocket-jaw contacts')
                continue
            if not engine_reference:
                sx,sy=v[0]-q[0],v[1]-q[1];slip=math.hypot(sx,sy)
                if slip>.0001:
                    impulse=min(profile['slide_drag']*dt,slip/3.5)
                    ax,ay=impulse*sx/slip,impulse*sy/slip
                    v[0]-=ax;v[1]-=ay;q[0]+=2.5*ax;q[1]+=2.5*ay
                else:
                    s=math.hypot(*v);factor=max(0,1-profile['roll_drag']*dt/max(s,1e-12))
                    v[0]*=factor;v[1]*=factor;q[:]=v
            elapsed,hitx,hity=advance_to_cushion(p,v,local.bounds,dt)
            if not engine_reference:z[i]*=max(0,1-profile.get('side_decay',.4)*dt)
            if hitx or hity:
                redirected.add(i)
                points[ids[i]].append(tuple(p))
                pocket=pocket_at_rail(local,p,v)
                if pocket is not None:
                    pockets[ids[i]]=pocket;ends[ids[i]]='pocket';active[i]=False
                    vel[i]=[0.,0.];roll[i]=[0.,0.]
                    events.append(('pocket',clock-dt+elapsed,ids[i],pocket));continue
                if engine_reference:
                    for axis,hit in ((0,hitx),(1,hity)):
                        if hit:
                            inward=1 if p[axis]==(l if axis==0 else t) else -1
                            z[i]=reference.cushion_step(v,q,z[i],axis,inward)
                else:
                    e=profile['cushion']
                    if hitx:
                        normal=1 if p[0]==l else -1
                        tangent=(v[1]-normal*z[i])*profile['cushion_tangent']
                        if measured_cushion:
                            tangent=math.copysign(min(abs(tangent),profile['cushion_friction']*(1+e)*abs(v[0])),tangent)
                        if measured_cushion and 'cushion_normal_in' in profile:
                            v[0],q[0]=normal_response(v[0],q[0],e,profile['cushion_roll'],
                                profile['cushion_normal_in'],profile['cushion_normal_out'])
                        else:
                            v[0]=-v[0]*e
                            if measured_cushion:q[0]*=profile['cushion_roll']
                        v[1]-=tangent;z[i]+=normal*tangent*2.5
                        if measured_cushion:q[1]*=profile['cushion_roll_tangent']
                    if hity:
                        normal=1 if p[1]==t else -1
                        tangent=(v[0]+normal*z[i])*profile['cushion_tangent']
                        if measured_cushion:
                            tangent=math.copysign(min(abs(tangent),profile['cushion_friction']*(1+e)*abs(v[1])),tangent)
                        if measured_cushion and 'cushion_normal_in' in profile:
                            v[1],q[1]=normal_response(v[1],q[1],e,profile['cushion_roll'],
                                profile['cushion_normal_in'],profile['cushion_normal_out'])
                        else:
                            v[1]=-v[1]*e
                            if measured_cushion:q[1]*=profile['cushion_roll']
                        v[0]-=tangent;z[i]-=normal*tangent*2.5
                        if measured_cushion:q[0]*=profile['cushion_roll_tangent']
                    # Spin is partly lost at a cushion, rather than reset to roll.
                    if not measured_cushion:q[0]*=profile['cushion_roll'];q[1]*=profile['cushion_roll']
                banks[ids[i]]+=1
                events.append(('rail',clock-dt+elapsed,ids[i],None))
                remaining=dt-elapsed
                p[0]+=v[0]*remaining;p[1]+=v[1]*remaining
        # Pairs with at least one moving ball; newly moving balls participate
        # on the next step, before they can travel through another sphere.
        moving_set=set(moving)
        for i in range(0 if engine_reference else n):
            if not active[i]:continue
            for j in range(i+1,n):
                if not active[j] or (i not in moving_set and j not in moving_set):continue
                dx=pos[j][0]-pos[i][0];dy=pos[j][1]-pos[i][1]
                if abs(dx)>=2*contact_r or abs(dy)>=2*contact_r:continue
                impact=resolve_contact(pos[i],pos[j],vel[i],vel[j],contact_r,
                                       0. if i in redirected or j in redirected else dt,
                                       restitution=1. if engine_reference else .97)
                if impact is None:continue
                contact_a,contact_b,rollback=impact;redirected.update((i,j))
                events.append(('ball',clock-rollback,ids[i],ids[j]))
                if first_hit is None and i==0:first_hit=ids[j]
                points[ids[i]].append(contact_a);points[ids[j]].append(contact_b)
        if engine_reference:
            # The engine rotates every in-play ball after contacts. A target
            # first struck in this frame already needs cloth drag this frame.
            for i in range(n):
                if active[i]:
                    # The inspected frame resolves contacts before cloth drag,
                    # including angular-Z decay. A cushion sees incoming spin.
                    reference.cloth_step(vel[i],roll[i],dt)
                    z[i]=reference.side_step(z[i],dt)
        if capture_trace:cue_trace.append((clock,ox+pos[0][0]*width,oy+pos[0][1]*width))
        if capture_motion:
            # Validation uses integration steps, not the 40ms drawing polyline:
            # an object can curve through a jaw between drawing samples.
            for i,key in enumerate(ids):
                if active[i]:
                    current=(ox+pos[i][0]*width,oy+pos[i][1]*width)
                    if current!=motion_traces[key][-1]:motion_traces[key].append(current)
        if clock>=sample:
            for i in moving:
                if active[i]:points[ids[i]].append(tuple(pos[i]))
            sample=clock+.04
    complete_speed=0. if engine_reference else .001
    complete=not any(active[i] and (math.hypot(*vel[i])>complete_speed or math.hypot(*roll[i])>complete_speed) for i in range(n))
    paths={}
    for i,key in enumerate(ids):
        if active[i]:points[key].append(tuple(pos[i]))
        if key!='cue' and len(points[key])<=2 and math.dist(points[key][0],points[key][-1])<1e-7:continue
        converted=[(ox+x*width,oy+y*width) for x,y in points[key]]
        paths[key]=Path(converted,'uncertain' if geometry_limited and active[i] else
                        ends[key] if complete or not active[i] else 'limit',pockets.get(key,-1),banks[key])
    return Result(paths,pockets,events,clock,complete,first_hit,cue_trace,geometry_limited=geometry_limited,lip_limited=lip_limited,motion_traces=motion_traces)


def clear_roll_distance(profile,power):
    """Unbounded centre-ball roll using the same friction integration."""
    v=launch_speed(profile,power);q=0.;distance=0.;dt=1/600
    for _ in range(36000):
        slip=v-q
        if abs(slip)>.0001:
            impulse=math.copysign(min(profile['slide_drag']*dt,abs(slip)/3.5),slip)
            v-=impulse;q+=2.5*impulse
        else:
            v=max(0,v-profile['roll_drag']*dt);q=v
        distance+=v*dt
        if abs(v)+abs(q)<.0001:break
    return distance


def calibrate_distance(profile,power,observed_widths):
    if not 10<=power<=60 or not .035<=observed_widths<=.8:
        raise ValueError('Use 10–60% power and a clear roll of 0.035–0.8 table widths.')
    p=clean_profile(profile);low,high=.2,4.
    for _ in range(26):
        p['speed_scale']=(low+high)/2
        if clear_roll_distance(p,power)<observed_widths:low=p['speed_scale']
        else:high=p['speed_scale']
    if min(abs(p['speed_scale']-.2),abs(p['speed_scale']-4))<.001:
        raise ValueError('This measurement is outside the model range; check power and scan.')
    p['samples']=profile.get('samples',0)+1
    if 'recorded_trial' in p:p['recorded_trial']=False
    return p


def recommend(table,cue,aim,balls,profile,target,pocket,cancel=lambda:False):
    """Bounded search; suggestions are model estimates, never guaranteed pots."""
    best=None
    for top in (0.,-.45,.45):
        for power in range(15,96,10):
            if cancel():return None
            result=simulate(table,cue,aim,balls,profile,power,0,top)
            if not result.complete or result.first_hit!=target or result.pockets.get(target)!=pocket or 'cue' in result.pockets:continue
            hits=sum(e[0]=='ball' and 'cue' in e[2:] and target in e[2:] for e in result.events)
            # Never recommend a setting that also pots an unselected ball,
            # which could be the 8 or an opponent's ball.
            if any(k!=target for k in result.pockets):continue
            score=power+abs(top)*12+max(0,hits-1)*80
            if best is None or score<best[0]:best=(score,power,top,result)
    if best is None:return None
    _,power,top,result=best
    stable=0
    for offset in (-3,3):
        if cancel():return None
        check=simulate(table,cue,aim,balls,profile,power+offset,0,top)
        stable+=check.complete and check.pockets.get(target)==pocket and 'cue' not in check.pockets
    return dict(power=power,top=top,side=0.,result=result,margin=stable==2)
