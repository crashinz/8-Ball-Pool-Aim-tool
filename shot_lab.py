"""Editable local shot scenarios. Simulation results are never live verification."""
import copy,json,math,time,uuid
from pathlib import Path
from dataclasses import asdict
from trajectory import Table
from engine_reference import BUILD,simulate_spin_trial
from shot_physics import default_profile

RADIUS=3.800475
PRESETS=('Straight pot','One-rail object bank','Two-rail kick experiment','Combination','Pocket-jaw experiment','Side-spin leave')

def validate(value):
    s=copy.deepcopy(value)
    if s.get('schema')!=1:raise ValueError('Unsupported shot-test file')
    if not isinstance(s.get('name'),str) or not s['name'].strip() or len(s['name'])>100:raise ValueError('Name the shot test')
    def number(v):return type(v) in (int,float) and math.isfinite(v)
    if not number(s.get('angle')) or abs(s['angle'])>360:raise ValueError('Angle must be between -360 and 360 degrees')
    if not number(s.get('power')) or not 10<=s['power']<=100:raise ValueError('Power must be 10 to 100 percent')
    if not isinstance(s.get('spin'),list) or len(s['spin'])!=2 or not all(number(v) for v in s['spin']) or math.hypot(*s['spin'])>1.000001:raise ValueError('Spin must stay inside the circle')
    if any(type(s.get(k)) is not int or not 0<=s[k]<=13 for k in ('force','spin_level')):raise ValueError('Cue levels must be 0 to 13')
    if s.get('pockets') not in ('ordinary','tight'):raise ValueError('Unknown pocket geometry')
    balls=s.get('balls')
    if not isinstance(balls,list) or not 2<=len(balls)<=16:raise ValueError('Include the cue and at least one object ball')
    ids=[b.get('number') for b in balls]
    if len(set(ids))!=len(ids) or 0 not in ids or any(type(n) is not int or not 0<=n<=15 for n in ids):raise ValueError('Ball numbers must be unique')
    for i,b in enumerate(balls):
        p=b.get('point')
        if not isinstance(p,list) or len(p)!=2 or not all(number(v) for v in p) or not RADIUS<=p[0]<=254-RADIUS or not RADIUS<=p[1]<=127-RADIUS:raise ValueError('Keep ball centers inside the cloth')
        if any(math.dist(p,a['point'])<2*RADIUS-1e-6 for a in balls[:i]):raise ValueError('Balls cannot overlap')
    s.setdefault('first',s.get('target'))
    if any(s.get(k) not in ids or s[k]==0 for k in ('first','target')):raise ValueError('Choose an object ball to test')
    return s

def preset(name):
    if name not in PRESETS:raise ValueError('Unknown shot preset')
    cue=[50.,100.];target=[170.,41.1764705882];others=[];angle=math.degrees(math.atan2(target[1]-cue[1],target[0]-cue[0]));spin=[0.,0.];power=50.
    if name=='One-rail object bank':
        target=[160.,75.];direction=(94.,-202.);d=math.hypot(*direction)
        cue=[target[i]-50*direction[i]/d for i in (0,1)];angle=-69.845249425421;power=35.
    elif name=='Two-rail kick experiment':
        cue=[55.,95.];target=[175.,90.];angle=-37.26743355988408;power=65.
    elif name=='Combination':others=[{'number':9,'point':[205.,24.0196078431]}]
    elif name=='Pocket-jaw experiment':cue=[110.,70.];target=[235.,13.];angle=math.degrees(math.atan2(-57,125))
    elif name=='Side-spin leave':cue=[60.,65.];target=[160.,65.];angle=0.;spin=[.6,.3]
    return validate(dict(schema=1,name=name,balls=[dict(number=0,point=cue),dict(number=1,point=target)]+others,
        angle=angle,power=power,spin=spin,force=3,spin_level=3,pockets='ordinary',first=1,target=9 if name=='Combination' else 1,origin='editable preset'))

def from_measurement(data):
    from cue_attributes import effective_controls
    from exact_measurements import level,pocket_model
    if data.get('build')!=BUILD or data.get('status')!='stationary':raise ValueError('A stationary measured table is required')
    c=effective_controls(data['controls']);pockets=pocket_model(c.get('tablePhysics'))
    if not pockets:raise ValueError('Measured pocket geometry is unavailable')
    balls=[dict(number=b['number'],point=[b['position'][0]+127,63.5-b['position'][1]]) for b in data['balls'] if b['state']==1]
    target=next((b['number'] for b in balls if b['number'] not in (0,8)),8)
    return validate(dict(schema=1,name='Captured table',balls=balls,angle=-math.degrees(c['angle']),
        power=c['power'] if c['power']>=10 else 50.,spin=list(c['spin']),force=level(c['maxStrength'],'force',685.),
        spin_level=level(c['maxSpin'],'spin',20/29),pockets=pockets,target=target,origin='measured table; power defaults to 50% if no pull'))

def simulate(s,angle_offset=0.,power_offset=0.):
    s=validate(s);cue=next(b['point'] for b in s['balls'] if b['number']==0)
    angle=math.radians(s['angle']+angle_offset);aim=[cue[0]+1000*math.cos(angle),cue[1]+1000*math.sin(angle)]
    profile=dict(default_profile('Shot test'),force=s['force'],spin=s['spin_level'],reference_model=True)
    balls=[(str(b['number']),b['point']) for b in s['balls'] if b['number']]
    return simulate_spin_trial(Table(0,0,254,127,RADIUS),cue,aim,balls,profile,
        power=max(10,min(100,s['power']+power_offset)),side=s['spin'][0],top=s['spin'][1],pocket_geometry=s['pockets'])

def evaluate(value,cancel=lambda:False):
    s=validate(value);rows=[];base=None
    for da,dp in ((0,0),(-.15,-1),(-.15,0),(-.15,1),(0,-1),(0,1),(.15,-1),(.15,0),(.15,1)):
        if cancel():raise InterruptedError('Shot test stopped')
        r=simulate(s,da,dp)
        if base is None:base=r
        rows.append(dict(angle_offset=da,power_offset=dp,complete=r.complete,first_hit=r.first_hit,
            potted=list(r.pockets),target_potted=str(s['target']) in r.pockets,scratch='cue' in r.pockets))
    return dict(schema=1,at=time.time(),scope='simulation only',live_verified=False,
        scenario=s,samples=rows,paths={str(k):asdict(v) for k,v in base.paths.items()},
        target_pots=sum(r['target_potted'] for r in rows),scratches=sum(r['scratch'] for r in rows),
        complete=sum(r['complete'] for r in rows),count=len(rows),first_hit=base.first_hit,
        cue_banks=base.paths['cue'].banks)

def save(folder,scenario):
    scenario=validate(scenario);folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    path=folder/(str(uuid.uuid4())+'.json');path.write_text(json.dumps(scenario,indent=2),encoding='utf-8');return path

def matches_practice(s,data):
    from tab_practice_session import settled
    if not settled(data,allow_spin=True) or not any(b['number']==8 and b['state']==1 for b in data.get('balls',[])):return False
    try:
        current=from_measurement(data);s=validate(s)
        return (s['force']==current['force'] and s['spin_level']==current['spin_level'] and s['pockets']==current['pockets'] and
            {b['number'] for b in s['balls']}=={b['number'] for b in current['balls']} and
            all(math.dist(b['point'],next(a['point'] for a in current['balls'] if a['number']==b['number']))<1e-6 for b in s['balls']))
    except (ValueError,KeyError,TypeError):return False
