"""Plan first, nominate once, then require live cue controls for the same shot."""
import json,time,uuid
from measurement_host import atomic_json
from pocket_prompt import eligible
from pocket_planning import snapshot
from tab_practice_control import read_current,prepare
from tab_shot_bridge import frame_key,shot_balls
from match_control import required_pocket,pocket_rules,pocket_confirmed,nomination_checked
from tab_pocket_bridge import valid


def prompt(data,anchor,group,hud):
    try:
        return (hud['player']==0 and hud['group']==group and hud.get('rings') is not None
            and 0<=time.time()-hud['at']<.5 and eligible(data,anchor,group)
            and frame_key(data['controls']['geometry'])==frame_key(anchor['controls']['geometry']))
    except (KeyError,TypeError):return False


def call_pocket(root,folder,data,anchor,hud,observer,budget,cancel,progress):
    """No input on failure before dispatch; ambiguous dispatch ends the rack."""
    group=hud['group']
    if not prompt(data,anchor,group,hud):raise ValueError('Waiting for the complete pocket prompt and Player 1')
    before=snapshot(data,anchor)
    atomic_json(folder/'nomination-before.json',before)
    progress('Background online: choosing a shot before calling its pocket')
    prepared=prepare(before,group,budget=budget,strategy=True,online=True,cancel=cancel,controlled_inputs=True)
    plan,shot,table,profile=prepared
    pocket=required_pocket(plan,pocket_rules(data))
    if pocket is None or not nomination_checked(plan):
        raise ValueError('Pocket declaration requires a checked pot or safety')
    atomic_json(folder/'nomination-plan.json',plan)
    # Fresh screenshots after planning prove the unchanged six-ring prompt and
    # our turn. Neither a cached timer nor the anchor authorizes this click.
    observations=[]
    for _ in range(2):
        if cancel():raise InterruptedError('Stopped before pocket nomination')
        fresh=read_current(root);view=observer.read(fresh,pocket_prompt=True)
        if (not prompt(fresh,anchor,group,view) or fresh['session']!=before['session'] or
                shot_balls(fresh)!=shot['balls']):raise ValueError('Pocket prompt or scene changed during planning')
        observations.append(view)
        if len(observations)==1:time.sleep(.08)
    a,b=observations
    if any(a[k]!=b[k] for k in ('rings','bounds','content','table','handle')):
        raise ValueError('Pocket prompt moved before nomination')
    point=[b['rings'][pocket][i]+b['bounds'][i]-b['content'][i] for i in (0,1)]
    rules=pocket_rules(fresh)
    value=dict(shot=shot,point=point,slot=(5,4,3,0,1,2)[pocket],group=group,
        regular=rules['regular'],eight=rules['eight'])
    if not valid(value):raise ValueError('Pocket point is outside the selected game')
    input_dir=root/'Tab Input';input_dir.mkdir(exist_ok=True)
    try:
        pending=json.loads((input_dir/'status.json').read_bytes())
        if (pending.get('result') or {}).get('held') or (pending.get('status')=='sent' and time.time()<pending['request']['expires']+10):
            raise InterruptedError('Previous tab input has not finished')
    except FileNotFoundError:pass
    if cancel():raise InterruptedError('Stopped before pocket nomination')
    now=time.time();request=dict(id=str(uuid.uuid4()),session=fresh['session'],action='nominate-pocket',
        pocket=value,issued=now,expires=now+1.5)
    atomic_json(folder/'nomination-request.json',request)
    atomic_json(input_dir/'request.json',request)
    deadline=time.monotonic()+4;ack=False
    while time.monotonic()<deadline:
        # After dispatch, never repeat an uncertain locked declaration.
        if cancel():raise InterruptedError('Stopped after pocket nomination request')
        try:
            status=json.loads((input_dir/'status.json').read_bytes())
            if status.get('request',{}).get('id')==request['id'] and status.get('status')!='sent':
                atomic_json(folder/'nomination-result.json',status)
                result=status.get('result') or {}
                if result.get('held') or result.get('status')!='pocket-clicked':
                    raise InterruptedError('Pocket click was not confirmed; no repeated declaration')
                ack=True
            live=read_current(root)
            if ack and pocket_confirmed(live,pocket):
                from practice_runner import same_shot,same_input_view
                from tab_practice_session import settled
                if not settled(live,allow_spin=True,online=True):time.sleep(.05);continue
                view=observer.read(live)
                if (view['player']!=0 or view['group']!=group or
                        not same_shot(before,live) or not same_input_view(before,live)):
                    raise InterruptedError('Called-pocket turn, cue or geometry changed')
                atomic_json(folder/'nomination-confirmed.json',live)
                return (before,*prepared)
        except InterruptedError:raise
        except (OSError,ValueError,KeyError):pass
        time.sleep(.05)
    raise InterruptedError('Called pocket did not return confirmed live controls; no shot sent')
