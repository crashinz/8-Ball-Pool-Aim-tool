"""Observed practice cue relocation; every later shot must be replanned."""
import json,time,uuid
from pathlib import Path
from measurement_host import atomic_json
from tab_practice_control import read_current
from tab_shot_bridge import frame_key,shot_balls
from tab_placement_bridge import valid
from cue_placement import legal,metadata,verify
from placement_recovery import PlacementRecovered,can_replan
from companion_compatibility import PLACEMENT_BUILDS

def relocate(root,folder,point,*,cancel=lambda:False,authorize=None,online=False,group=None):
    root=Path(root);folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    before=read_current(root);c=before.get('controls') or {}
    if online and authorize is None:raise ValueError('Online placement requires fresh Player 1 authority')
    authorize=authorize or (lambda _:True)
    if (c.get('tabInputBuild') not in PLACEMENT_BUILDS or c.get('opponentCue',{}).get('gameMode')!=(5 if online else 7)
            or c.get('power')!=0 or not legal(before,point) or cancel() or not authorize(before)):
        raise ValueError('Fresh authorized ball-in-hand and companion 0.10.46 required')
    bounds=metadata(before)
    value=dict(balls=shot_balls(before),frame=frame_key(c['geometry']),world=list(point),
               tableBounds=bounds['tableBounds'],respotBounds=bounds['respotBounds'])
    if online:
        from tab_online_policy import context
        if c.get('turnState',{}).get('stateId')!=4:raise ValueError('Player 1 turn required for placement')
        value['match']=context(before,group)
    if not valid(value):raise ValueError('Illegal placement request')
    input_dir=root/'Tab Input';input_dir.mkdir(exist_ok=True)
    try:
        pending=json.loads((input_dir/'status.json').read_bytes())
        if ((pending.get('result') or {}).get('held') or
                pending.get('status')=='sent' and time.time()<pending['request']['expires']+10):
            raise InterruptedError('Previous tab input has not finished')
    except FileNotFoundError:pass
    fresh=read_current(root)
    if (cancel() or not authorize(fresh) or fresh['session']!=before['session'] or
            shot_balls(fresh)!=value['balls'] or frame_key(fresh['controls']['geometry'])!=value['frame']):
        raise ValueError('Placement scene changed before dispatch')
    now=time.time();request=dict(id=str(uuid.uuid4()),session=before['session'],action='place-cue',
        placement=value,issued=now,expires=now+1.5)
    atomic_json(folder/'placement-before.json',fresh)
    atomic_json(folder/'placement-request.json',request)
    atomic_json(input_dir/'request.json',request)
    deadline=time.monotonic()+4
    while time.monotonic()<deadline:
        if cancel():raise InterruptedError('Stopped after placement request; no repeated placement')
        try:
            status=json.loads((input_dir/'status.json').read_bytes())
            if status.get('request',{}).get('id')!=request['id'] or status.get('status')=='sent':
                time.sleep(.05);continue
            atomic_json(folder/'placement-result.json',status)
            result=status.get('result') or {}
            if result.get('held') or result.get('status')!='cue-placed':
                after=read_current(root)
                if can_replan(before,after,result) and authorize(after):
                    time.sleep(.1);second=read_current(root)
                    if (can_replan(before,second,result) and shot_balls(second)==shot_balls(after) and
                            authorize(second) and not cancel()):
                        atomic_json(folder/'placement-recovered.json',second)
                        raise PlacementRecovered('Placement released at an observed position; replan without repeating the drag')
                raise InterruptedError('Placement unconfirmed; no repeated drag or shot')
            after=read_current(root)
            if (after['at']<=request['issued'] or not verify(before,after,point)
                    or not authorize(after)):
                raise InterruptedError('Observed placement did not match; no shot')
            atomic_json(folder/'placement-confirmed.json',after)
            return after
        except (InterruptedError,PlacementRecovered):raise
        except (OSError,ValueError,KeyError):pass
        time.sleep(.05)
    raise InterruptedError('Placement timed out; no repeated drag or shot')
