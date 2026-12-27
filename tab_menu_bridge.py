"""Bounded, explicit city navigation through the selected game tab."""
import json,math,time,uuid
from pathlib import Path
from measurement_host import atomic_json


def layout_key(layout):return [layout[k] for k in ('rect','size','viewport','dpr')]


def selected_tab(root,now=None):
    # The native host replaces this heartbeat frequently. A Windows sharing
    # conflict before dispatch is an unavailable sample, not a failed input.
    # Recheck on the next poll; never reuse old geometry or retry publication.
    try:state=json.loads((Path(root)/'tab.json').read_bytes())
    except (OSError,ValueError):
        raise ValueError('Fresh selected-tab geometry required') from None
    if not 0<=(time.time() if now is None else now)-state['at']<1:
        raise ValueError('Fresh selected-tab geometry required')
    return state


def valid_menu(m):
    try:
        frame=m['layout'];rect,size,viewport,dpr=frame
        return (set(m)=={'city','kind','point','layout'} and m['city'] in ('London','Sydney','Moscow')
            and m['kind'] in ('home','left','right','entry','back') and dpr==1
            and all(isinstance(v,list) and len(v)==n and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<16384 for x in v)
                    for v,n in ((rect,4),(size,2),(viewport,2),(m['point'],2)))
            and all(x>0 for x in rect[2:]+size+viewport)
            and all(0<=m['point'][i]<viewport[i] and rect[i]+2<m['point'][i]<rect[i]+rect[i+2]-2 for i in (0,1)))
    except (KeyError,TypeError,ValueError):return False


def heartbeat(message,session,now):
    from measurement_host import BUILD
    try:
        layout=message['layout']
        assert message['schema']==1 and message['build']==BUILD and message['session']==session
        assert str(uuid.UUID(session))==session and 0<=now-message['sampledAt']<1
        rect=layout['rect'];point=[rect[0]+rect[2]/2,rect[1]+rect[3]/2]
        assert valid_menu(dict(city='London',kind='home',point=point,layout=layout_key(layout)))
        return dict(session=session,at=message['sampledAt'],layout=layout,build=message['companion'])
    except (KeyError,ValueError,TypeError,AssertionError):raise ValueError('Invalid tab heartbeat') from None


def request(root,handle,bounds,point,city,kind,*,before_send=None):
    from spin_target_geometry import content_rect
    state=selected_tab(root);now=time.time()
    rect=content_rect(handle);layout=state['layout']
    if rect is None or max(abs(rect[i+2]-rect[i]-layout['viewport'][i]) for i in (0,1))>2:
        raise ValueError('Selected tab does not match the captured Chrome window')
    p=[point[i]+bounds[i]-rect[i] for i in (0,1)]
    menu=dict(city=city,kind=kind,point=p,layout=layout_key(layout))
    if not valid_menu(menu):raise ValueError('City input lies outside the selected game')
    value=dict(id=str(uuid.uuid4()),session=state['session'],action='city-menu',menu=menu,issued=now,expires=now+3)
    folder=Path(root)/'Tab Input';folder.mkdir(exist_ok=True)
    try:
        pending=json.loads((folder/'status.json').read_bytes())
        if pending.get('status')=='sent' and now<pending['request']['expires']+10:
            raise ValueError('Another tab input is still active')
        if (pending.get('result') or {}).get('held') and not exited_release_confirmed(root,pending,state,now):
            if exited_input_pending(root,pending,state,now):
                raise ValueError('Waiting for exited-scene input recovery')
            raise ValueError('A previous input may still be held')
    except FileNotFoundError:pass
    # Finish every preflight before reserving a paid entry. Once this callback
    # runs, a failed/ambiguous publication must retain that reservation.
    if before_send is not None:before_send()
    atomic_json(folder/'request.json',value);return value


def exited_release_confirmed(root,pending,tab,now):
    """A later verified mouse-up may supersede the relay's completed hold report."""
    try:
        s=json.loads((Path(root)/'current.json').read_bytes());c=s['controls'];p=c['tabInputProbe']
        q=pending['request']
        return bool(s['session']==tab['session']==q['session'] and q['action']=='match-shot' and
            0<=now-s['at']<.75 and s['sceneStatus']=='exited' and c.get('visible')==0 and
            c.get('diagnosticOnly') is True and c.get('turnState',{}).get('stateId')==1 and
            p.get('requestId')==q['id'] and p.get('held') is False and p.get('status')=='cancelled' and
            any(x.get('kind')=='exited-scene-release' and x.get('confirmed') is True and
                x.get('shotsAllowed') is False and pending['at']<x.get('at',0)<=s['at']
                for x in p.get('steps',[])))
    except (OSError,ValueError,KeyError,TypeError):return False


def exited_input_pending(root,pending,tab,now):
    try:
        s=json.loads((Path(root)/'current.json').read_bytes());c=s['controls'];p=c['tabInputProbe'];q=pending['request']
        return bool(tab.get('build')=='0.10.45' and s['session']==tab['session']==q['session'] and
            q['action']=='match-shot' and 0<=now-s['at']<.75 and s['sceneStatus']=='exited' and
            c.get('visible')==0 and c.get('diagnosticOnly') is True and
            c.get('turnState',{}).get('stateId')==1 and p.get('requestId')==q['id'] and p.get('held') is True)
    except (OSError,ValueError,KeyError,TypeError):return False
