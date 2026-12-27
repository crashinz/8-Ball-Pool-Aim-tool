"""Rebind after an explicitly recorded automatic recovery, never a manual start."""
import json
from online_countdown import remaining
from tab_shot_bridge import frame_key


def identity(data):
    return [[b[k] for k in ('index','address','type','number','radius')] for b in data['balls']]


def ready(previous,data,now):
    """False waits for fresh controls; missing provenance stops the old run."""
    c=data.get('controls') or {}
    if not c or data.get('status')!='stationary':return False
    proof=c.get('connectionRecovery') or {}
    if (c.get('tabInputBuild')!='0.10.55' or proof.get('status')!='automatic-same-tab-reconnect'
        or proof.get('source')!='companion-lifecycle'):
        raise InterruptedError('Measurement session changed without automatic recovery proof')
    try:
        ids=identity(previous)
        parents=proof['parents']
        linked=any(p['session']==previous['session'] and previous['at']<=p['at']<=now
            and now-p['at']<=120 and json.loads(p['identity'])==ids for p in parents)
        if (not linked or len(ids)!=16 or identity(data)!=ids
            or data['build']!=previous['build'] or data['build']!='4.4.3_8602f'
            or data['sceneStatus']!='running' or c['opponentCue']['gameMode']!=5
            or frame_key(c['geometry'])!=frame_key(previous['controls']['geometry'])):
            raise InterruptedError('Automatic recovery did not confirm the same rack and frame')
        old_potted={b['number'] for b in previous['balls'] if b['number'] and b['state']==4}
        new_potted={b['number'] for b in data['balls'] if b['number'] and b['state']==4}
        if not old_potted<=new_potted:
            raise InterruptedError('Automatic recovery found a reset rack')
        from practice_break import fresh_rack
        if fresh_rack(data) is not None and fresh_rack(previous) is None:
            raise InterruptedError('Automatic recovery found a new opening rack')
        state=c['turnState'];player={4:0,7:1}.get(state['stateId'])
        if (player is None or state.get('role')!=('local','opponent')[player]
            or state.get('source')!='game-state-stack' or state.get('status')!='observed-turn-state'
            or state.get('stackDepth')!=1 or c.get('visible')!=1 or c.get('phase')!=6
            or c.get('diagnosticOnly') or c.get('power')!=0
            or c.get('tabInputProbe',{}).get('held')):return False
        return remaining(data,player,now) is not None
    except (KeyError,TypeError,ValueError):
        raise InterruptedError('Automatic recovery proof was incomplete')
