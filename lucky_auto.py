"""Explicit one-shot native Lucky controller; never enters or buys another attempt."""
import json,math,time,os
from pathlib import Path
from ctypes import wintypes
from PyQt5 import QtCore
from fine_aim import Input
from trajectory import Table
from lucky_advice import key,read,setup,trial,point,scoring_path


def release_check(data,plan,scene):
    if data is None or key(data)!=scene:return False,'Lucky Shot layout changed'
    m=data['measurement'];c=m['cue']
    if c['visible']!=1:return False,'Cue controls are hidden'
    if m['spin']!=[0,0]:return False,'Centered game spin not confirmed'
    if abs(math.remainder(-c['angle']-plan['angle'],math.tau))>plan['aim_margin']:return False,'Aim outside checked range'
    if abs(c['power']-plan['power'])>plan['power_margin']:return False,'Power outside checked range'
    args=setup(data);result=trial(args,-c['angle'],c['power'])
    if not scoring_path(result,args) or result.first_hit!=plan.get('first_hit','gold'):return False,'Measured shot can miss, scratch or change first contact'
    error=math.dist(result.paths['gold'].points[-1],point(m['target']['position']))
    return (True,'Measured shot remains inside yellow area') if error<plan['yellow_radius']-1 else (False,'Measured stopping point outside yellow margin')


class LuckyAuto:
    def __init__(self,guide):
        self.g=guide;self.p=guide.p;self.active=False;self.held=False;self.used=False;self.phase='off';self.message=''
        self.folder=None;self.sent=0.;self.last_point=None;self.spin_held=False

    @property
    def io(self):return self.p.keyboard_power_control

    def log(self,event,**values):
        if self.folder:
            with (self.folder/'events.jsonl').open('a') as f:f.write(json.dumps(dict(at=time.time(),event=event,**values))+'\n')

    def start(self,checked=False,dry=False):
        g=self.g;p=self.p;runner=p.practice_runner;game=p.overlay.game_window
        if (self.active or self.used or not g.plan or not g.data or not g.transform or
                runner.running or runner.background.active or runner.city_session.active or
                self.io.held or self.io.pending or p.overlay.edit_mode):return
        if g.data['measurement']['cue']['power']!=0:return
        if not dry and g.data['measurement']['spin']!=[0,0]:
            self.message='Lucky Shot: center the game spin dot before starting';return
        self.scene=key(g.data);self.plan=dict(g.plan);self.transform=g.transform
        self.handle=game.handle;self.bounds=game.rect(self.handle)
        if not self.io.user or not self.handle:return
        self.folder=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Lucky Shots'/str(time.time_ns());self.folder.mkdir(parents=True)
        (self.folder/'before.json').write_text(json.dumps(g.data));(self.folder/'plan.json').write_text(json.dumps(self.plan))
        if dry:
            m=g.data['measurement'];error=math.remainder(-m['cue']['angle']-self.plan['angle'],math.tau)
            self.message='Read-only Lucky check: scene matched; no mouse input or shot sent.'
            self.log('read-only-check',aim_error=error,power=m['cue']['power'],spin=m['spin'])
            return
        self.active=True;self.dry=False;self.phase='focus';self.started=time.monotonic();self.sent=time.time()
        self.message='Lucky Shot: preparing one checked attempt';self.aim_angle=self.plan['angle'];self.tried=[];self.spin_tries=0
        self.io.user.SetForegroundWindow(self.handle);self.log('start',dry=dry)

    def event(self,flag):
        self.log('mouse-event',phase=self.phase,flag=flag,cursor=self.io.cursor())
        e=Input();e.mi.dwFlags=flag
        if not self.io.send([e]):raise ValueError('Mouse event failed')
        self.sent=time.time()

    def move(self,point):
        value=tuple(map(round,point));user=self.io.user
        if user.GetAncestor(user.WindowFromPoint(wintypes.POINT(*value)),2)!=self.handle:raise ValueError('Input point covered by another window')
        if not self.io.send([self.io.move_event(value)]):raise ValueError('Pointer movement failed')
        actual=self.io.cursor()
        self.log('pointer-move',phase=self.phase,requested=value,observed=actual)
        if actual!=value:raise ValueError('Pointer did not reach the requested position')
        self.last_point=actual;self.sent=time.time()

    def local(self,p):return self.p.overlay.game_window.desktop_point(QtCore.QPointF(*p))

    def stop(self,reason):
        if not self.active:return
        self.message='Lucky Shot: '+reason;self.log('stop-request',reason=reason)
        if self.held:
            self.message='Cancelling Lucky Shot at measured zero: '+reason;self.phase='cancel';return
        self.active=False;self.phase='off'

    def aim(self):
        if len(self.tried)>=24:raise ValueError('No sufficiently accurate aiming pixel; shot not taken')
        origin,scale=self.transform
        project=lambda p:tuple(origin[i]+p[i]*scale for i in (0,1))
        table=Table(*origin,origin[0]+254*scale,origin[1]+127*scale,3.800475*scale)
        avoid=[project(point(b['position'])) for b in self.g.data['measurement']['balls'][1:]]
        self.origin=self.p.fine_control.aim_at(self.aim_angle,table,project(self.plan['cue']),click=False,avoid=avoid,exclude=self.tried)
        if self.origin is None:raise ValueError('Aiming point unavailable')
        self.last_point=self.origin;self.tried.append(self.origin);self.phase='aim_move';self.sent=time.time()

    def tick(self):
        if not self.active:return
        try:self.advance()
        except (ValueError,OSError,KeyError,TypeError) as error:self.stop(str(error))

    def advance(self):
        user=self.io.user;game=self.p.overlay.game_window;now=time.time();data=self.g.data
        if user.GetAsyncKeyState(0x1b)&0x8000:self.stop('Escape pressed')
        if self.phase=='cancel':
            # Never turn cancellation into an accidental nonzero-power release.
            fresh=read()
            if fresh is not None and key(fresh)==self.scene and fresh['measurement']['cue']['power']==0 and fresh['at']>self.sent+.05:
                self.event(4);self.held=False;self.active=False;self.phase='off';self.log('cancelled-at-zero');return
            if now-self.sent>.25 and user.GetForegroundWindow()==self.handle and game.rect(self.handle)==self.bounds:
                self.move(tuple(self.origin[i]-self.axis[i]*12 for i in (0,1)))
            return
        if time.monotonic()-self.started>45:raise ValueError('Preparation timed out; no unchecked release')
        if (user.GetForegroundWindow()!=self.handle or game.rect(self.handle)!=self.bounds):raise ValueError('Game focus or window position changed')
        if data is None or not self.g.transform:
            if now-self.sent<1.:return
            raise ValueError('Fresh matching Lucky Shot measurements unavailable')
        if key(data)!=self.scene:raise ValueError('Lucky Shot scene changed')
        m=data['measurement'];c=m['cue']
        if now-self.sent<.20 or data['at']<=self.sent+.05:return
        if self.phase not in ('focus','spin_check') and self.last_point is not None and self.io.cursor()!=self.last_point:
            raise ValueError('Pointer moved during Lucky Shot preparation')
        if self.phase=='focus':
            if m['spin']!=[0,0]:raise ValueError('Center spin changed before aim')
            self.aim()
        elif self.phase=='aim_move':
            self.axis=(-math.cos(self.plan['angle']),-math.sin(self.plan['angle']))
            self.event(2);self.held=True;self.phase='aim_down'
        elif self.phase=='aim_down':
            if c['power']!=0:raise ValueError('Power changed during aiming; cancelling at zero')
            self.event(4);self.held=False;self.phase='aim_check'
        elif self.phase=='aim_check':
            if c['power']!=0:raise ValueError('Power changed during stationary aiming')
            error=math.remainder(-c['angle']-self.plan['angle'],math.tau)
            self.log('aim',angle=c['angle'],error=error,point=self.origin)
            if abs(error)>self.plan['aim_margin']:
                self.aim_angle-=error;self.aim();return
            (self.folder/'aim-confirmed.json').write_text(json.dumps(data))
            self.axis=(-math.cos(self.plan['angle']),-math.sin(self.plan['angle']))
            self.distance=0.;self.event(2);self.held=True;self.phase='pull'
        elif self.phase=='pull':
            if m['spin']!=[0,0] or abs(math.remainder(-c['angle']-self.plan['angle'],math.tau))>self.plan['aim_margin']:
                raise ValueError('Aim or spin changed during pull')
            power=c['power'];target=self.plan['power'];self.message=f'Lucky Shot: power {power:.1f}% / {target:.1f}%; aligning and checking'
            if abs(power-target)<=self.plan['power_margin']:
                ok,why=release_check(data,self.plan,self.scene);self.log('release-check',accepted=ok,reason=why,power=power,angle=c['angle'],spin=m['spin'])
                if not ok:raise ValueError(why)
                self.checked=(c['angle'],power,tuple(m['spin']));self.checked_at=data['at'];self.phase='release';return
            if power>target+self.plan['power_margin']:raise ValueError('Power overshot; cancelling at zero')
            from practice_pull_control import step
            span=(self.p.table().right-self.p.table().left)*self.p.overlay.devicePixelRatioF()*.42
            self.distance+=step(self.distance,power,target,span)
            self.move(tuple(self.origin[i]+self.axis[i]*self.distance for i in (0,1)))
        elif self.phase=='release':
            if data['at']<=self.checked_at:return
            if (c['angle'],c['power'],tuple(m['spin'] or []))!=self.checked:raise ValueError('Input changed after final check')
            self.used=True;self.log('release-attempt',inputs=self.checked)
            self.event(4);self.held=False;self.active=False;self.phase='off'
            self.message='Lucky Shot released once. No retry or purchase will be made.'

    def shutdown(self):
        self.stop('Application closing')
        deadline=time.monotonic()+2
        while self.held and time.monotonic()<deadline:self.advance();time.sleep(.08)
