"""Reuse native measured-angle correction before a background pull."""
import copy,math,time,uuid
from pathlib import Path
from practice_runner import aim_correction,same_shot,same_input_view
from measurement_host import atomic_json


def before_pull(result):
    return (result.get('status')=='stopped' and result.get('held') is False
        and not result.get('releaseAttempted') and not result.get('launch')
        and isinstance(result.get('steps'),list)
        and all(s.get('kind') in ('spin-confirmed','aim') for s in result['steps']))


def correction(before,data,prepared,shot,result,attempts,command_angle,used):
    if not before_pull(result) or result.get('reason')!='No supplied point attained the planned angle':return None
    if not same_shot(before,data) or not same_input_view(before,data):return None
    if data.get('sceneStatus')!='running' or data['controls'].get('visible')!=1 or data['controls'].get('diagnosticOnly'):return None
    delta=aim_correction(prepared,data,attempts)
    if delta is None:return None
    from tab_practice_control import aiming_points
    from spin_target_geometry import geometry
    g=data['controls']['geometry'];l=g['layout'];model=geometry((0,0,*l['viewport']),l,g['canvas'])
    excluded={model.cursor(p) for p in used}
    angle=(command_angle+delta)%math.tau
    points=[p for p in aiming_points(data,angle) if model.cursor(p) not in excluded]
    if not points:return None
    return dict(shot,points=points),angle


def publish(root,previous,shot,deadline,expected):
    """New request, same original deadline; a completed zero-input attempt only."""
    import json
    from tab_practice_control import read_current
    from tab_practice_session import settled
    from tab_probe_bridge import valid_request
    from tab_shot_bridge import shot_balls,frame_key
    root=Path(root);now=time.time();data=read_current(root)
    status=json.loads((root/'Tab Input/status.json').read_bytes())
    if (status.get('request',{}).get('id')!=previous['id'] or not before_pull(status.get('result') or {})
        or status['result'].get('reason')!='No supplied point attained the planned angle'):
        raise ValueError('Aim retry lacks a completed pre-pull failure')
    online=previous['action']=='match-shot'
    if (deadline-now<3 or data['session']!=previous['session'] or not settled(data,allow_spin=True,online=online)
        or not same_shot(expected,data) or not same_input_view(expected,data)
        or shot_balls(data)!=shot['balls'] or frame_key(data['controls']['geometry'])!=shot['frame']):
        raise ValueError('Aim retry scene or original deadline changed')
    if online:
        from tab_online_policy import context
        if context(data,previous['match']['group'])!=previous['match']:raise ValueError('Aim retry turn context changed')
    request=copy.deepcopy(previous)
    request.update(id=str(uuid.uuid4()),issued=now,expires=min(deadline,previous['expires']),shot=shot)
    if not valid_request(request,data['session'],now):raise ValueError('Invalid bounded aim retry')
    atomic_json(root/'Tab Input/request.json',request)
    return request
