"""Optional fast candidate proposals; accepted shots still use shot_physics.

One bounded, local helper per worker search. Unsupported inputs, missing runtime,
bad output or a stalled helper fall back to the existing Python model. No game
access, network or native mouse input is present in this helper.
"""
import contextlib,hashlib,json,math,os,queue,subprocess,sys,threading
from pathlib import Path
from shot_physics import Result,clean_profile,simulate as ORIGINAL
from trajectory import Table,Path as BallPath
from engine_geometry import Geometry
from engine_reference import BALL_RADIUS,launch_speed,spin_launch

_local=threading.local()

def executable():
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
    path=root/'search_kernel/ReferenceSearch.exe'
    from search_kernel_stamp import SHA256
    if os.name!='nt' or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=SHA256:
        raise OSError('Candidate helper unavailable')
    return path

class Kernel:
    def __init__(self):
        self.replies=queue.Queue(maxsize=2)
        self.process=subprocess.Popen([str(executable())],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def read():
            try:
                for line in self.process.stdout:
                    self.replies.put_nowait(line)
            except (OSError,ValueError,queue.Full):pass
            finally:
                try:self.replies.put_nowait(None)
                except queue.Full:pass
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start()
    def close(self):
        try:self.process.stdin.close()
        except (OSError,ValueError):pass
        try:self.process.wait(timeout=.15)
        except subprocess.TimeoutExpired:
            self.process.kill();self.process.wait(timeout=1)
        self.reader.join(timeout=.2)
        self.process.stdout.close()
    def request(self,value):
        self.process.stdin.write(json.dumps(value,allow_nan=False)+'\n');self.process.stdin.flush()
        raw=self.replies.get(timeout=.5)
        if raw is None:raise OSError('Candidate helper stopped')
        def finite(value):
            number=float(value)
            if not math.isfinite(number):raise ValueError('Nonfinite helper output')
            return number
        data=json.loads(raw,parse_float=finite,parse_constant=finite)
        if not isinstance(data,dict) or 'error' in data:raise ValueError('Candidate helper rejected input')
        return data
    def simulate(self,table,cue,aim,balls,profile,power=40,side=0.,top=0.,max_seconds=24.,
                 capture_trace=False,engine_reference=False,pocket_geometry=None,guard_pockets=False,
                 spin_trial=False,capture_motion=False):
        width=table.right-table.left;ox,oy=table.left,table.top
        if width<=0 or table.radius<=0 or len(balls)>15:raise ValueError('Invalid candidate table')
        local=Table(0,0,1,(table.bottom-table.top)/width,table.radius/width)
        geometry=Geometry(BALL_RADIUS,local.bottom,tight=pocket_geometry=='tight',rail_inset=local.radius)
        ids=['cue']+[key for key,point in balls]
        if len(set(ids))!=len(ids):raise ValueError('Duplicate candidate body')
        positions=[[(p[0]-ox)/width,(p[1]-oy)/width] for p in [cue]+[p for key,p in balls]]
        l,t,r,b=local.bounds
        for p in positions:
            lip=not(l<=p[0]<=r and t<=p[1]<=b) and min(math.dist(p,q) for q in local.pockets)<=3*local.radius
            if not lip:p[:]=[max(l,min(r,p[0])),max(t,min(b,p[1]))]
        profile=clean_profile(profile);dx,dy=aim[0]-cue[0],aim[1]-cue[1];mag=math.hypot(dx,dy)
        speed=launch_speed(power,profile['force']);velocity=[speed*dx/mag,speed*dy/mag] if mag else [0.,0.]
        norm=max(1,math.hypot(side,top));rolling,z=spin_launch(velocity,side/norm,top/norm,profile['spin'])
        raw=self.request(dict(Positions=positions,Vertices=geometry.vertices,Pockets=geometry.pockets,
            Velocity=velocity,Rolling=rolling,Side=z,Bounds=geometry.interior,Radius=BALL_RADIUS,
            MaxSeconds=max_seconds,CaptureMotion=capture_motion))
        n=len(ids)
        if any(len(raw[k])!=n for k in ('Paths','Motion','Pockets','Banks')):raise ValueError('Incomplete candidate output')
        if type(raw['Complete']) is not bool or not 0<=raw['Clock']<=max_seconds+1e-8:raise ValueError('Invalid candidate clock')
        if type(raw['FirstHit']) is not int or not -1<=raw['FirstHit']<n:raise ValueError('Invalid candidate first contact')
        def convert(p):
            if len(p)!=2 or not all(math.isfinite(v) for v in p):raise ValueError('Invalid candidate point')
            return ox+p[0]*width,oy+p[1]*width
        paths={};pockets={};motion={}
        for i,key in enumerate(ids):
            points=raw['Paths'][i];pocket=raw['Pockets'][i]
            if not points or type(pocket) is not int or not -1<=pocket<6:raise ValueError('Invalid candidate path')
            if type(raw['Banks'][i]) is not int or raw['Banks'][i]<0:raise ValueError('Invalid candidate bank count')
            if pocket>=0:pockets[key]=pocket
            if capture_motion:motion[key]=[convert(p) for p in raw['Motion'][i]]
            if key!='cue' and len(points)<=2 and math.dist(points[0],points[-1])<1e-7:continue
            end='pocket' if pocket>=0 else 'stop' if raw['Complete'] else 'limit'
            paths[key]=BallPath([convert(p) for p in points],end,pocket,raw['Banks'][i])
        events=[]
        for kind,at,i,j in raw['Events']:
            if kind not in ('ball','rail','pocket') or not 0<=at<=raw['Clock']+1e-8 or type(i) is not int or not 0<=i<n:
                raise ValueError('Invalid candidate event')
            if kind=='ball' and (type(j) is not int or not 0<=j<n):raise ValueError('Invalid candidate collision')
            events.append((kind,at,ids[i],ids[j] if kind=='ball' else j))
        return Result(paths,pockets,events,raw['Clock'],raw['Complete'],
            None if raw['FirstHit']<0 else ids[raw['FirstHit']],motion_traces=motion)

class Session:
    def __init__(self):self.kernel=None;self.disabled=False;self.calls=0;self.fallbacks=0;self.reason='';self.prechecks={}
    def close(self):
        if self.kernel:
            try:self.kernel.close()
            except (OSError,ValueError,subprocess.SubprocessError):pass
            self.kernel=None
    def report(self):return dict(compiled_candidates=self.calls,python_fallbacks=self.fallbacks,unavailable=self.reason,
                                 rejection_prechecks=dict(self.prechecks))

@contextlib.contextmanager
def search_session():
    previous=getattr(_local,'session',None)
    if previous is not None:
        yield previous;return
    state=Session();_local.session=state
    try:yield state
    finally:
        state.close();_local.session=previous

def candidate_simulator(fallback):
    state=getattr(_local,'session',None)
    # Preserve explicit test/custom simulators and all calls outside a search.
    if state is None or fallback is not ORIGINAL:return fallback
    def proposed(*args,**kwargs):
        supported=(kwargs.get('engine_reference') and kwargs.get('spin_trial') and
            kwargs.get('pocket_geometry') in ('ordinary','tight') and not kwargs.get('guard_pockets') and
            not kwargs.get('capture_trace') and 0<kwargs.get('max_seconds',24.)<=80)
        if supported and not state.disabled:
            try:
                if state.kernel is None:state.kernel=Kernel()
                result=state.kernel.simulate(*args,**kwargs);state.calls+=1;return result
            except (OSError,ValueError,TypeError,KeyError,IndexError,OverflowError,queue.Empty,subprocess.SubprocessError) as error:
                state.disabled=True;state.reason=type(error).__name__;state.close()
        state.fallbacks+=1;return fallback(*args,**kwargs)
    return proposed


def parallel_available():
    """Only parallelize within the explicitly enabled candidate search."""
    return getattr(_local,'session',None) is not None


def rejection_probe(reference):
    """Optional compiled hint; unavailable/fallback output must not reject."""
    state=getattr(_local,'session',None)
    if state is None or state.disabled or reference is not ORIGINAL:return None
    propose=candidate_simulator(reference)
    def probe(**case):
        if state.disabled:return None
        before=state.calls
        result=propose(**case)
        return result if state.calls>before else None
    return probe


def record_precheck(report):
    state=getattr(_local,'session',None)
    if state is not None:
        for key,value in report.items():state.prechecks[key]=state.prechecks.get(key,0)+value


def merge_parallel_reports(reports):
    state=getattr(_local,'session',None)
    if state is not None:
        state.calls+=sum(r.get('compiled_candidates',0) for r in reports)
        state.fallbacks+=sum(r.get('python_fallbacks',0) for r in reports)
