"""Read-only Lucky Shot planning; no game input or automatic release."""
import json,math,os,time
from pathlib import Path
from lucky_measurements import valid
from engine_reference import BUILD
from exact_measurements import level,pocket_model
from shot_physics import default_profile,simulate
from trajectory import Table


def read(path=None,now=None):
    path=Path(path or Path(os.environ.get('LOCALAPPDATA',''))/'8 Ball Pool Aim/Engine Measurements/lucky.json')
    try:
        if path.stat().st_size>65536:return None
        data=json.loads(path.read_bytes());m=data.get('measurement')
        if (data.get('build')!=BUILD or data.get('status')!='diagnostic' or
                not 0<=(time.time() if now is None else now)-data['at']<.75 or not valid(m)):return None
        if m['cue']['visible']!=1:return None
        if any(b['state']!=1 or b['velocity']!=[0,0] or b['angular']!=[0,0,0] for b in m['balls']):return None
        return data
    except (OSError,ValueError,KeyError,TypeError):return None


def point(p):return (p[0]+127,63.5-p[1])


def key(data):
    m=data['measurement']
    return (data['session'],m['engine'],m['maxStrength'],m['maxSpin'],
        tuple((b['address'],b['type'],tuple(b['position'])) for b in m['balls']),
        tuple(m['target']['position']),m['target']['scale'],
        tuple((r['id'],r['baseRadius']) for r in m['target']['rings']))


def binding(data,visible):
    """Fit from widely separated cue/target, then independently check all objects."""
    try:
        m=data['measurement'];centers=visible['balls'];index=visible['cue']
        if index is None or len(centers)!=len(m['balls']):return None
        a=point(m['balls'][0]['position']);b=point(m['target']['position'])
        x=centers[index];y=visible['target'][:2]
        d=[b[i]-a[i] for i in (0,1)];v=[y[i]-x[i] for i in (0,1)]
        size=sum(t*t for t in d)
        if size<20**2:return None
        scale=sum(d[i]*v[i] for i in (0,1))/size
        if not .5<scale<15:return None
        origin=tuple(x[i]-a[i]*scale for i in (0,1))
        project=lambda p:tuple(origin[i]+p[i]*scale for i in (0,1))
        if math.dist(project(b),y)>1.5:return None
        remaining=[c for i,c in enumerate(centers) if i!=index]
        for ball in m['balls'][1:]:
            projected=project(point(ball['position']));match=min(remaining,key=lambda p:math.dist(p,projected))
            if math.dist(match,projected)>1.5:return None
            remaining.remove(match)
        outer=max(r['baseRadius'] for r in m['target']['rings'])*m['target']['scale']*scale
        if abs(outer-visible['target'][2])>max(3.,outer*.06):return None
        return origin,scale
    except (KeyError,TypeError,ValueError,IndexError):return None


def setup(data):
    m=data['measurement'];profile=default_profile()
    profile.update(reference_model=True,force=level(m['maxStrength'],'force',685.),spin=level(m['maxSpin'],'spin',20/29))
    geometry=pocket_model(m['tablePhysics'])
    if geometry is None:raise ValueError('Lucky Shot contour is unsupported')
    balls=[('gold' if b['type']==6 else 'obstacle-'+str(b['index']),point(b['position'])) for b in m['balls'][1:]]
    return dict(table=Table(0,0,254,127,3.800475),cue=point(m['balls'][0]['position']),
        balls=balls,profile=profile,engine_reference=True,pocket_geometry=geometry)


def trial(args,angle,power):
    cue=args['cue'];aim=tuple(cue[i]+100*(math.cos(angle),math.sin(angle))[i] for i in (0,1))
    return simulate(**args,aim=aim,power=power)


def contact_seeds(args,target):
    """Work backward from the scoring ball, including one intermediate object."""
    gold=next(p for k,p in args['balls'] if k=='gold');cue=args['cue']
    def behind(ball,destination):
        d=math.dist(ball,destination)
        if d<1e-6:return None
        return tuple(ball[i]+(ball[i]-destination[i])/d*2*args['table'].radius for i in (0,1))
    ghost=behind(gold,target)
    if ghost is None:raise ValueError('Gold ball is already centered')
    points=[ghost]
    for name,ball in args['balls']:
        if name!='gold':
            contact=behind(ball,ghost)
            if contact is not None:points.append(contact)
    return [math.atan2(p[1]-cue[1],p[0]-cue[0]) for p in points]


def scoring_path(result,args):
    return (result.complete and not result.pockets and
            result.first_hit in {name for name,_ in args['balls']} and
            'gold' in result.paths and len(result.paths['gold'].points)>1)


def solve(data,cancel=lambda:False):
    """Direct/combination center-spin search; no guaranteed reward."""
    args=setup(data);m=data['measurement'];cue=args['cue']
    gold=next(p for k,p in args['balls'] if k=='gold');target=point(m['target']['position'])
    yellow=min(r['baseRadius'] for r in m['target']['rings'])*m['target']['scale']
    distance=math.dist(gold,target)
    if distance<1e-6:raise ValueError('Gold ball is already centered')
    seeds=contact_seeds(args,target);best=None;tested=0;start=time.monotonic();found=[]
    def evaluate(angle,power):
        nonlocal best,tested
        if cancel():raise InterruptedError('Lucky search cancelled')
        result=trial(args,angle,power);tested+=1
        if not scoring_path(result,args):return None
        error=math.dist(result.paths['gold'].points[-1],target)
        item=(error,angle,power,result)
        found.append(item)
        if best is None or error<best[0]:best=item
        return item
    # The geometric gold-to-center line supplies the initial cut, not a guessed power.
    for seed in seeds:
        for power in range(10,101,5):
            for shift in (-.15,-.12,-.09,-.06,-.03,0.,.03,.06,.09,.12,.15):evaluate(seed+shift,power)
    # Discrete collision steps can create separated good-power bands at close cuts.
    # Search the geometric contact ray's neighborhood before local refinement.
    for seed in seeds:
        for power in range(15,86):
            for offset in range(-8,9):evaluate(seed+offset*.001,power)
    if best is None:raise ValueError('No direct or combination center-spin route found')
    for da,dp in ((.012,2.5),(.004,1.),(.001,.25),(.00025,.1)):
        for repeat in range(8):
            base=best
            for a in (-1,0,1):
                for p in (-1,0,1):
                    power=base[2]+p*dp
                    if 1<=power<=100:evaluate(base[1]+a*da,power)
            if best is base:break
    # Coupled angle/power corrections avoid coordinate-search stalls at thin cuts.
    seeds=[]
    for item in sorted(found,key=lambda v:v[0]):
        if all(abs(item[1]-s[1])>.008 or abs(item[2]-s[2])>4 for s in seeds):seeds.append(item)
        if len(seeds)==10:break
    for base in seeds:
        for repeat in range(10):
            a,p=base[1:3];end=base[3].paths['gold'].points[-1]
            da=evaluate(a+.0001,p);dp=evaluate(a,min(100.,p+.05))
            if da is None or dp is None or p>=99.95:break
            u=[(da[3].paths['gold'].points[-1][i]-end[i])/.0001 for i in (0,1)]
            v=[(dp[3].paths['gold'].points[-1][i]-end[i])/.05 for i in (0,1)]
            e=[target[i]-end[i] for i in (0,1)];det=u[0]*v[1]-u[1]*v[0]
            if abs(det)<1e-9:break
            sa=max(-.03,min(.03,(e[0]*v[1]-e[1]*v[0])/det))
            sp=max(-5.,min(5.,(u[0]*e[1]-u[1]*e[0])/det))
            trial_p=max(1.,min(100.,p+sp));candidate=evaluate(a+sa,trial_p)
            if candidate is None or candidate[0]>=base[0]:break
            base=candidate
            if base[0]<.01:break
    # Compare the actual sampled envelope, not only the closest nominal stop.
    robust=[];checked_inputs=[]
    for candidate in sorted(found,key=lambda v:v[0]):
        if candidate[0]>yellow-1:break
        if any(abs(candidate[1]-a)<.0005 and abs(candidate[2]-p)<.5 for a,p in checked_inputs):continue
        checked_inputs.append(candidate[1:3]);worst=0.;ok=True
        for da in (-.0005,0.,.0005):
            for dp in (-.5,0.,.5):
                if cancel():raise InterruptedError('Lucky search cancelled')
                if not 0<candidate[2]+dp<=100:ok=False;break
                check=trial(args,candidate[1]+da,candidate[2]+dp)
                if not scoring_path(check,args) or check.first_hit!=candidate[3].first_hit:ok=False;break
                worst=max(worst,math.dist(check.paths['gold'].points[-1],target))
            if not ok:break
        if ok:robust.append((worst,candidate[0],candidate))
        if len(checked_inputs)>=20:break
    if robust:best=min(robust,key=lambda v:v[:2])[2]
    error,angle,power,result=best;worst=0.;checks=0
    # Lucky Shot has an explicit precision target, displayed in live feedback.
    # Ordinary pool advice/input margins are unchanged.
    for da in (-.0005,0.,.0005):
        for dp in (-.5,0.,.5):
            if cancel():raise InterruptedError('Lucky search cancelled')
            if not 0<power+dp<=100:raise ValueError('No checked power margin')
            sample=trial(args,angle+da,power+dp);checks+=1
            if not scoring_path(sample,args) or sample.first_hit!=result.first_hit:
                raise ValueError('Nearby input can scratch or miss; no checked Lucky Shot advice')
            worst=max(worst,math.dist(sample.paths['gold'].points[-1],target))
    if worst>yellow-1.:raise ValueError(f'No yellow-center route with a checked input margin (center error {error:.2f}, sampled {worst:.2f}, radius {yellow:.2f}; angle {angle:.8f}, power {power:.2f})')
    return dict(key=key(data),angle=angle,power=power,spin=[0.,0.],error=error,worst_error=worst,
        yellow_radius=yellow,aim_margin=.0005,power_margin=.5,tested=tested,checks=checks,
        seconds=time.monotonic()-start,cue=cue,target=target,first_hit=result.first_hit,
        paths={k:list(path.points) for k,path in result.paths.items()},
        scope='Estimated center-spin route; sampled aim and power margins, not a guaranteed reward')
