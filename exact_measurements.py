"""Fresh local companion input, independently bound to the visible table.

Engine array slots identify physics bodies, not printed ball numbers. Optional
explicit numbers are read from the separately verified runtime number field.
"""
import copy
import json
import math
import os
import time
import uuid
from pathlib import Path
from engine_reference import BUILD, stat_multiplier
from measurement_host import LIMIT, balls_valid, controls_valid
from cue_attributes import effective_controls


def read_current(path=None, now=None):
    return read_current_status(path,now)[0]


def read_current_status(path=None, now=None):
    return _read_current_status(path,now,False)


def read_rack_identity_status(path=None,now=None):
    """Fresh rack identity for queued authorization only, never shot input."""
    return _read_current_status(path,now,True)


def _read_current_status(path,now,identity_only):
    path = Path(path or Path(os.environ.get('LOCALAPPDATA', '')) / '8 Ball Pool Aim/Engine Measurements/current.json')
    now = time.time() if now is None else now
    try:
        with path.open('rb') as stream:raw = stream.read(LIMIT + 1)
        if len(raw)>LIMIT:return None,'Measurement file exceeds size limit'
        data=json.loads(raw)
        if (data.get('schema')!=1 or data.get('build')!=BUILD or
                str(uuid.UUID(data['session']))!=data['session']):return None,'Unsupported measurement session'
        # An explicit disconnect remains actionable after its timestamp ages.
        # It never supplies a usable map or relaxes freshness checks.
        if data.get('status')=='stopped':return None,'Companion stopped — open Exact Measurements and click Start on this game tab'
        if type(data.get('at')) not in (int,float) or not 0<=now-data['at']<=.6:
            return None,'Companion measurement is stale'
        if identity_only:
            if data.get('status') not in ('stationary','moving') or not balls_valid(data.get('balls')):
                return None,'No complete rack identity'
            if {b.get('number') for b in data['balls']}!=set(range(16)):
                return None,'No complete numbered rack identity'
            return data,'Fresh rack identity only; not authorization to shoot'
        if data.get('sceneStatus')=='exited':return None,'Game scene closed'
        if data.get('status')!='stationary':return None,'Companion table is not stationary'
        if not balls_valid(data.get('balls')):return None,'Invalid companion ball map'
        if not data.get('controls') or not controls_valid(data['controls']):
            return None,'Game controls unavailable: '+str(data.get('controlStatus','unknown'))[:80]
        if data['controls']['visible']!=1:return None,'Game cue controller is hidden'
        try:data['controls']=effective_controls(data['controls'])
        except ValueError as error:return None,str(error)
        # Tray objects retain irrelevant motion; in-play objects must be at rest.
        if data['balls'][0]['state']!=1:return None,'Cue is not in play'
        if any(b['state'] not in (1,4) or (b['state']==1 and
               (b['velocity']!=[0,0] or b.get('angular')!=[0,0,0])) for b in data['balls']):
            return None,'Balls are moving or in a transitional state'
        return data,'Fresh exact game inputs'
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return None,'Companion measurement unavailable or invalid'


def level(value, stat, base):
    matches = [n for n in range(14) if math.isclose(value, base*stat_multiplier(n, stat), rel_tol=1e-10, abs_tol=1e-10)]
    if len(matches) != 1:raise ValueError('Unrecognized measured cue scale')
    return matches[0]


def project(ball, table):
    scale = (table.right-table.left)/254.
    return table.left+(ball['position'][0]+127)*scale, table.top+(63.5-ball['position'][1])*scale


def scene(data):
    return data['session'], tuple((b['address'], tuple(b['position']) if b['state']==1 else None,
                                  b['state']) for b in data['balls'])


def numbered_map(data,table):
    """An all-or-nothing explicit identity set; never infer a number from index."""
    balls=data.get('balls',[])
    if len(balls)!=16:return None
    numbers=[b.get('number') for b in balls]
    if any(type(n) is not int for n in numbers) or set(numbers)!=set(range(16)) or numbers[0]!=0:return None
    for b in balls:
        n=b['number'];kind=0 if n==0 else 4 if n==8 else 1 if n<8 else 2
        if b.get('type')!=kind or b.get('state') not in (1,4):return None
    if balls[0]['state']!=1:return None
    return [(project(b,table),b['number']) for b in balls if b['state']==1]


def spread_out(points,width):
    """Require two-dimensional spread, independent of its orientation."""
    if len(points)<2:return False
    a,b=max(((a,b) for a in points for b in points),key=lambda pair:math.dist(*pair))
    span=math.dist(a,b)
    if span<width*.35:return False
    normal=(-(b[1]-a[1])/span,(b[0]-a[0])/span)
    across=[p[0]*normal[0]+p[1]*normal[1] for p in points]
    return max(across)-min(across)>=width*.15


class Binding:
    def __init__(self):
        self.bound = None
        self.reason = 'Waiting for companion and a visible table match'
        self.last_observation=None
        self.identity_signature=None

    def observe(self, data, table, centers, cue_index, frame_key, now=None, artwork_frame=None,frame_source='rails'):
        now = time.monotonic() if now is None else now
        # An obscured cue or a missed visual frame does not invalidate the last
        # independent match. current() still rejects movement, window changes
        # and its strict eight-second expiry; failed reads never refresh it.
        if data is None:return False
        cue_visible=cue_index is not None and 0 <= cue_index < len(centers)
        width = table.right-table.left
        if width <= 0 or abs((table.bottom-table.top)/width-.5) > 1e-6:return False
        projected = {b['index']:project(b, table) for b in data['balls'] if b['state']==1}
        if 0 not in projected:return False
        tolerance = min(2., table.radius*.3)
        cue_matches=cue_visible and math.dist(projected[0],centers[cue_index])<=tolerance
        pairs = []
        used = {cue_index} if cue_matches else set()
        for i, point in projected.items():
            if i==0:continue
            choices = [(math.dist(point, c), j) for j,c in enumerate(centers) if j not in used]
            if choices:
                distance, j = min(choices)
                if distance <= tolerance:used.add(j);pairs.append((i,j,distance))
        # Require several independent balls plus spatial separation. A single
        # hand/cue-like sprite or a different table cannot bind the whole map.
        points = [projected[i] for i,_,_ in pairs]
        self.last_observation=dict(projected=projected,centers=centers,cue_index=cue_index,
            cue_matches=cue_matches,pairs=pairs,table=vars(table),
            artwork_frame=vars(artwork_frame) if artwork_frame else None)
        # An already independently bound table can continue through a cue
        # shaft covering one object after a shot. This never initializes a
        # new session/window from fewer objects, nor substitutes old rails.
        same_frame=(self.bound is not None and self.bound[0]==frame_key
            and self.bound[1][0]==data['session']
            and max(abs(a-b) for a,b in zip(table.bounds,self.bound[2].bounds))<.1
            and abs(table.radius-self.bound[2].radius)<.1)
        continued=same_frame and 0<=now-self.bound[3]<=60
        from rack_identity import signature
        # A long opponent turn can expire the binding in a sparse endgame.
        # Fresh body-fit evidence may reacquire the SAME frame/rack; this is
        # distinct from the ID-only rail shortcut and never extends current().
        reacquired=(same_frame and frame_source=='bodies' and cue_matches
                    and self.identity_signature is not None and signature(data)==self.identity_signature
                    and len(pairs)>=min(2,len(projected)-1)>0)
        # Only the dedicated retained-ID path omits visual centers. If a
        # detector did supply positions, contradictory evidence must retain
        # the ordinary matching gates rather than silently ignore them.
        same_identities=(continued and not centers and cue_index is None and self.identity_signature is not None
                         and signature(data)==self.identity_signature)
        # A fresh four-rail fit from this SAME captured image supplies the
        # missing wide geometric baseline for a compact endgame constellation.
        # It must agree with the separately accepted two-observation frame.
        # An old accepted frame alone never enables this alternate binding.
        anchored = (artwork_frame is not None and
                    max(abs(a-b) for a,b in zip(table.bounds,artwork_frame.bounds)) < .1 and
                    abs(table.radius-artwork_frame.radius) < .1 and
                    numbered_map(data,table) is not None and
                    (same_identities or len(pairs)>=3 or (cue_matches and (len(projected)<=4 or continued or reacquired)
                                      and len(pairs)>=min(2,len(projected)-1)>0)))
        if anchored:
            pass
        elif not cue_matches:
            # A false visual cue or the placement hand may hide the cue. A larger explicit-number
            # object constellation can bind the table without treating the
            # hand as a cue; no inferred visual identity is admitted here.
            if (numbered_map(data,table) is None or len(pairs)<6 or not spread_out(points,width)):
                self.reason='Waiting for six spread-out visible objects while cue is obscured';return False
        elif len(pairs) < 3 or max(math.dist(a,b) for a in [projected[0]]+points
                                  for b in [projected[0]]+points) < width*.25:
            self.reason = 'Waiting for enough matching visible balls';return False
        self.bound = (frame_key, scene(data), table, now)
        self.identity_signature=signature(data)
        self.reason = ('Exact game identities retained · fresh four-rail position mapping' if anchored and same_identities
                       else 'Exact game inputs · visible ball bodies matched' if anchored and frame_source=='bodies'
                       else 'Exact game inputs · four rails and visible objects matched' if anchored
                       else 'Exact game inputs · visible table matched')
        return True

    def current(self, data, frame_key, now=None):
        now = time.monotonic() if now is None else now
        if data is None or self.bound is None:return None
        key, identity, table, at = self.bound
        if key != frame_key or scene(data) != identity or now-at > 8:return None
        return data, table


def direction_args(data, table):
    """Current geometric ray in the same physical frame used by shot physics."""
    controls = data['controls']
    cue = project(data['balls'][0], table)
    # Engine angles use positive Y up; painter coordinates use positive Y down.
    aim = (cue[0]+1000*math.cos(controls['angle']), cue[1]-1000*math.sin(controls['angle']))
    return dict(table=table, cue=cue, aim=aim,
                balls=[('engine-'+str(b['index']), project(b, table)) for b in data['balls'][1:] if b['state']==1])


def physics_args(data, table, profile):
    controls = effective_controls(data['controls'])
    profile = copy.deepcopy(profile)
    profile.update(reference_model=True, force=level(controls['maxStrength'], 'force', 685.),
                   spin=level(controls['maxSpin'], 'spin', 20/29))
    from online_leave import context
    profile.pop('_online_rest',None)
    saved_context=context(data)
    if saved_context is not None:profile['_online_rest']=saved_context
    geometry=pocket_model(controls.get('tablePhysics'))
    return dict(**direction_args(data, table),
                profile=profile, power=controls['power'], side=controls['spin'][0], top=controls['spin'][1],
                engine_reference=True, spin_trial=True, pocket_geometry=geometry or 'compare', guard_pockets=geometry is None,
                input_source='exact-companion')


def pocket_model(value):
    """Require the active rule and every measured vertex to match the model.

    The world map and actual contour share one transform. Moving only rails
    relative to these balls invents image-registration error. Missing/changed
    contours keep the existing guarded comparison instead.
    """
    if not isinstance(value,dict):return None
    flags=value.get('flags');vertices=value.get('vertices')
    if type(flags) is not int or not 0<=flags<2**32 or not isinstance(vertices,list) or len(vertices)!=46:return None
    from engine_geometry import contour
    tight=bool(flags&128)
    for point,expected in zip(vertices,contour(tight)):
        if (not isinstance(point,list) or len(point)!=2 or
                any(type(v) not in (int,float) or not math.isfinite(v) for v in point) or
                abs((point[0]+127)/254-expected[0])>1e-12 or
                abs((63.5-point[1])/254-expected[1])>1e-12):return None
    return 'tight' if tight else 'ordinary'
