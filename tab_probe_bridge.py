"""Local session-bound input checks and one practice break; no arbitrary commands."""
import ctypes
from ctypes import wintypes
import json
import math
import os
from pathlib import Path
import time
import uuid
from measurement_host import atomic_json
from tab_shot_bridge import valid_shot,valid_decision
from tab_pocket_bridge import valid as valid_pocket
from tab_placement_bridge import valid as valid_placement


def valid_request(value, session, now):
    if not isinstance(value, dict) or set(value) != ({'id','session','action','issued','expires'}|({'shot'} if value.get('action') in ('practice-shot','match-shot') else set())|({'match'} if value.get('action')=='match-shot' else set())|({'menu'} if value.get('action')=='city-menu' else set())|({'pocket'} if value.get('action')=='nominate-pocket' else set())|({'placement'} if value.get('action')=='place-cue' else set())):
        return False
    try:
        identifier=uuid.UUID(value['id'])
        return (identifier.version==4 and str(identifier)==value['id'] and value['session']==session and
            value['action'] in ('probe-tab-input','probe-pull-cancel','practice-break','practice-shot','match-shot','city-menu','nominate-pocket','place-cue') and
            (value['action'] not in ('practice-shot','match-shot') or valid_shot(value['shot'])) and
            (value['action']!='match-shot' or __import__('tab_online_policy').valid(value['match'])) and
            (value['action']!='city-menu' or (__import__('tab_menu_bridge').valid_menu(value['menu']) and value['expires']-value['issued']<=3)) and
            (value['action']!='nominate-pocket' or (valid_pocket(value['pocket']) and value['expires']-value['issued']<=1.5)) and
            (value['action']!='place-cue' or (valid_placement(value['placement']) and value['expires']-value['issued']<=1.5)) and
            all(type(value[k]) in (int,float) and math.isfinite(value[k]) for k in ('issued','expires')) and
            value['issued']<=now<value['expires'] and 0<value['expires']-value['issued']<=30)
    except (ValueError,TypeError,AttributeError,KeyError):
        return False


def desktop_sample():
    """Observe real OS focus/cursor; never activate windows or inject desktop input."""
    if os.name!='nt':return None
    user=ctypes.windll.user32
    user.GetForegroundWindow.restype=wintypes.HWND
    user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    handle=user.GetForegroundWindow()
    title=ctypes.create_unicode_buffer(256);user.GetWindowTextW(handle,title,256)
    point=wintypes.POINT()
    if not user.GetCursorPos(ctypes.byref(point)):return None
    return dict(at=time.time(),handle=handle,title=title.value,cursor=[point.x,point.y],
                escape=bool(user.GetAsyncKeyState(0x1b)&0x8000))


class ProbeRelay:
    def __init__(self,directory,clock=time.time,desktop=desktop_sample):
        self.directory=Path(directory)/'Tab Input'
        self.clock=clock;self.desktop=desktop;self.active=None;self.observations=[]
        self.last_observation=0.;self.finished=False
        self.cancel_pending=False;self.cancel_sent=False
        self.decision_sent=False;self.release_pending=None;self.decision_revisions=set()

    def take_release(self):
        value=self.release_pending;self.release_pending=None;return value

    def observe(self,value):
        if value:
            self.observations.append(value)
            if value.get('escape') and not self.cancel_sent:self.cancel_pending=True

    def take_cancel(self):
        if not self.cancel_pending or self.finished:return None
        self.cancel_pending=False;self.cancel_sent=True
        return dict(id=self.active['id'],session=self.active['session'])

    def save(self,**fields):
        self.directory.mkdir(parents=True,exist_ok=True)
        atomic_json(self.directory/'status.json',dict(schema=1,at=self.clock(),
            request=self.active,desktop=self.observations,**fields))

    def accept(self,message):
        # A cancellation can finish after the first terminal report was saved.
        # A reconnect also carries that exact proof into its fresh host; neither
        # path dispatches input or treats a new session alone as mouse-up.
        from tab_release_recovery import recovered
        proof=message.get('inputRecovery') if message.get('kind')=='hello' else None
        report=(proof.get('report') if isinstance(proof,dict) else
                message.get('tabInputProbe') or (message.get('controls') or {}).get('tabInputProbe'))
        session=proof.get('session') if isinstance(proof,dict) else message.get('session')
        if (message.get('kind') in ('hello','snapshot','tab-heartbeat') and isinstance(report,dict)
                and report.get('status')=='cancelled' and report.get('held') is False):
            try:
                path=self.directory/'status.json'
                previous=json.loads(path.read_bytes())
                replacement=recovered(previous,session,report,self.clock())
                if replacement is not None:atomic_json(path,replacement)
            except (OSError,ValueError):pass
        if message.get('kind') not in ('snapshot','tab-heartbeat'):return None
        now=self.clock()
        if self.active and not self.finished:
            if now-self.last_observation>=.05 and len(self.observations)<600:
                value=self.desktop()
                self.observe(value)
                self.last_observation=now
            report=message.get('tabInputProbe') or (message.get('controls') or {}).get('tabInputProbe')
            if (self.active['action'] in ('practice-shot','match-shot') and isinstance(report,dict)
                    and report.get('requestId')==self.active['id'] and report.get('status')=='awaiting-release-check'):
                try:
                    path=self.directory/'decision.json'
                    if path.stat().st_size<=1024:
                        decision=json.loads(path.read_text())
                        revision=report.get('checked',{}).get('revision',0)
                        if (type(revision) is int and 0<=revision<=2 and revision not in self.decision_revisions
                                and decision.get('revision',0)==revision and valid_decision(decision,self.active,now)):
                            self.release_pending=decision;self.decision_sent=True;self.decision_revisions.add(revision)
                except (OSError,ValueError,TypeError):pass
            if isinstance(report,dict) and report.get('requestId')==self.active['id'] and report.get('finished'):
                self.finished=True;self.save(status='complete',result=report)
            elif message.get('session')!=self.active['session'] or now>self.active['expires']+10:
                self.finished=True;self.save(status='stopped',reason='Session changed or diagnostic timed out')
            return None
        try:
            path=self.directory/'request.json'
            if path.stat().st_size>8192:return None
            request=json.loads(path.read_text(encoding='utf-8'))
            if not valid_request(request,message.get('session'),now):return None
            if self.active and request['id']==self.active['id']:return None
            # Persist before dispatch so a host restart cannot replay this request.
            try:
                previous=json.loads((self.directory/'status.json').read_text(encoding='utf-8'))
                prior=previous.get('request') or {}
                if prior.get('id')==request['id'] or prior.get('issued',0)>=request['issued']:return None
            except (OSError,ValueError,AttributeError):pass
            self.active=request;self.finished=False;self.observations=[];self.last_observation=now
            self.cancel_pending=False;self.cancel_sent=False
            self.decision_sent=False;self.release_pending=None;self.decision_revisions=set()
            value=self.desktop()
            self.observe(value)
            self.save(status='sent')
            return request
        except (OSError,ValueError,TypeError):return None

    def close(self):
        if self.active and not self.finished:
            self.finished=True;self.save(status='stopped',reason='Measurement host disconnected')


def request_probe(directory,action='probe-tab-input',shot=None,match=None):
    if action not in ('probe-tab-input','probe-pull-cancel','practice-break','practice-shot','match-shot'):raise ValueError('Unsupported diagnostic')
    if action in ('practice-shot','match-shot') and not valid_shot(shot):raise ValueError('Invalid shot plan')
    # Retry Windows atomic replacement just as planning does. Waiting never
    # makes an old snapshot fresh; read_current checks its capture timestamp.
    from tab_practice_control import read_current
    directory=Path(directory)
    sample=read_current(directory);now=time.time()
    controls=sample.get('controls') or {}
    if controls.get('tabInputBridge') not in (1,2,3,4,5,6):raise ValueError('Start the measurement companion first')
    if action=='probe-pull-cancel' and controls.get('tabInputBridge',0)<2:raise ValueError('Reload the companion for the pull diagnostic')
    if action=='practice-break' and controls.get('tabInputBridge',0)<3:raise ValueError('Reload companion for a background practice break')
    if action=='practice-shot' and controls.get('tabInputBridge',0)<4:raise ValueError('Reload companion for planned background practice shots')
    if action=='practice-shot' and 'spin' in shot and controls.get('tabInputBridge',0)<5:raise ValueError('Reload companion 0.10.29 for background spin shots')
    if action=='match-shot':
        from tab_online_policy import valid,context
        if controls.get('tabInputBridge',0)<6 or not valid(match) or context(sample,match['group'])!=match:
            raise ValueError('Confirmed online context and companion 0.10.34 required')
    elif controls.get('opponentCue',{}).get('gameMode')!=7:
        raise ValueError('Use ordinary practice at zero power')
    if controls.get('power')!=0:raise ValueError('Zero power required before a new request')
    folder=directory/'Tab Input';folder.mkdir(parents=True,exist_ok=True)
    try:
        pending=json.loads((folder/'status.json').read_text(encoding='utf-8'))
        if pending.get('status')=='sent' and now<pending['request']['expires']+10:
            raise ValueError('A diagnostic is already running')
    except FileNotFoundError:pass
    request=dict(id=str(uuid.uuid4()),session=sample['session'],action=action,issued=now,expires=now+20)
    if action in ('practice-shot','match-shot'):request['shot']=shot
    if action=='match-shot':request['match']=match
    atomic_json(folder/'request.json',request)
    return request
