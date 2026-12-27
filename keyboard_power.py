"""Opt-in keyboard-controlled mouse pull; power remains visually measured."""
import ctypes
from ctypes import wintypes
import math
import time
from PyQt5 import QtCore, QtWidgets
from fine_aim import Input, MouseInput, KeyboardData


def pull_start(table, cue, direction, balls, ray_origin=None):
    """Pick clear cloth on the existing aim ray, away from ball placement."""
    r=table.radius
    origin=ray_origin or cue
    # A distant pointer reduces pixel rounding. The fitted white line's
    # intercept preserves aim even when the scanned cue is slightly off-center.
    for distance in range(int(math.hypot(table.right-table.left,table.bottom-table.top)/r),3,-1):
        point=tuple(origin[i]+distance*r*direction[i] for i in (0,1))
        if table.contains(point) and all(math.dist(point,b)>2*r for b in balls):
            return point
    return None


class KeyboardPower(QtCore.QObject):
    key_requested=QtCore.pyqtSignal(int,bool)
    fault_requested=QtCore.pyqtSignal()

    def __init__(self,planner):
        super().__init__(planner)
        self.p=planner;self.user=planner.fine_control.user
        self.hook=None;self.callback=None;self.consumed=set()
        self.held=False;self.pending=False;self.prepared_at=0.;self.cancelling=False;self.origin=None;self.axis=None
        self.distance=0.;self.limit=0.;self.last_point=None;self.started=0.
        self.last_step=0.;self.release_at=0.;self.generation=0
        self.message='';self.message_until=0.;self.window=None;self.bounds=None
        self.table_rect=None;self.revision=None;self.profile=None
        self.prepared_contact=None
        self.key_requested.connect(self.key,QtCore.Qt.QueuedConnection)
        self.fault_requested.connect(self.stop,QtCore.Qt.QueuedConnection)
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(30)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.stop)

    def feedback(self,text):
        self.message=text;self.message_until=time.monotonic()+5

    def ready_reason(self):
        reason=self.p.fine_control.pause_reason()
        if reason:return reason
        pull=self.p.physics.pull
        if not self.p.physics.enabled.isChecked():return 'enable Power / spin preview for the pull meter'
        if pull.placing or pull.blocked:return 'finish ball placement / wait for the turn'
        if self.p.physics.profiles[self.p.physics.index].get('pull_span',0)<=0:
            return 'measure full pull first'
        return ''

    def snapshot(self):
        return dict(held=self.held,preparing=self.pending,cancelling=self.cancelling,pointer_pull_pixels=self.distance,
                    starting_pointer=self.origin,backward_axis=self.axis,status=self.message)

    def enable(self,checked):
        self.stop()
        if not checked or not self.user:return
        callback_type=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM)
        def callback(code,message,data):
            try:
                if code>=0:
                    event=ctypes.cast(data,ctypes.POINTER(KeyboardData)).contents
                    if event.vk in (0x77,0x26,0x28,0x0d,0x1b):
                        up=message in (0x101,0x105)
                        if up and event.vk in self.consumed:
                            self.consumed.discard(event.vk);return 1
                        focused=self.user.GetForegroundWindow()==self.p.overlay.game_window.handle
                        accepts=self.p.keyboard_power.isChecked() and focused and (self.held or self.pending or event.vk==0x77)
                        if not up and accepts:
                            repeat=event.vk in self.consumed;self.consumed.add(event.vk)
                            if not repeat or event.vk in (0x26,0x28):
                                self.key_requested.emit(event.vk,bool(self.user.GetAsyncKeyState(0x10)&0x8000))
                            return 1
            except Exception:self.fault_requested.emit()
            return self.user.CallNextHookEx(self.hook,code,message,data)
        self.callback=callback_type(callback)
        self.user.SetWindowsHookExW.argtypes=[ctypes.c_int,callback_type,wintypes.HINSTANCE,wintypes.DWORD]
        self.user.SetWindowsHookExW.restype=wintypes.HHOOK
        kernel=ctypes.windll.kernel32
        kernel.GetModuleHandleW.argtypes=[wintypes.LPCWSTR];kernel.GetModuleHandleW.restype=wintypes.HMODULE
        self.hook=self.user.SetWindowsHookExW(13,self.callback,kernel.GetModuleHandleW(None),0)
        if not self.hook:
            self.feedback('Keyboard power could not start. Disable and enable it to retry.')
            self.p.keyboard_power.blockSignals(True);self.p.keyboard_power.setChecked(False);self.p.keyboard_power.blockSignals(False)
        else:self.feedback('Return to the game, aim normally, then F8 to hold. No shot until Enter.')

    def move_event(self,point):
        left,top,width,height=(self.user.GetSystemMetrics(i) for i in (76,77,78,79))
        from mouse_coordinates import absolute
        x,y=absolute(point,(left,top,width,height))
        event=Input();event.mi=MouseInput(x,y,0,0xc001,0,0)
        return event

    def send(self,events):
        array=(Input*len(events))(*events)
        return self.user.SendInput(len(events),array,ctypes.sizeof(Input))==len(events)

    def cursor(self):
        point=wintypes.POINT()
        return (point.x,point.y) if self.user.GetCursorPos(ctypes.byref(point)) else None

    def begin(self):
        if self.held or self.pending or not self.p.keyboard_power.isChecked():return
        reason=self.ready_reason()
        if reason:self.feedback('Keyboard power paused: '+reason);return
        p=self.p;w=p.overlay
        delta=(p.live_aim[0]-p.cue[0],p.live_aim[1]-p.cue[1]);size=math.hypot(*delta)
        if size<1:return
        direction=tuple(v/size for v in delta)
        balls=[b.center for b in p.identities.balls]
        ray_origin=getattr(p,'live_ray_origin',None) or p.cue
        start=pull_start(p.table(),p.cue,direction,balls,ray_origin)
        if start is None:self.feedback('No clear starting point on this aim line. Aim farther from the cushion.');return
        origin=w.game_window.desktop_point(QtCore.QPointF(*start))
        # Keep the user's pointer when it already lies on clear cloth on this
        # ray. Repositioning close to the cue amplifies integer-pixel rounding.
        current=self.cursor();zero=w.game_window.desktop_point(QtCore.QPointF(0,0))
        if current is not None:
            local=tuple((current[i]-zero[i])/w.devicePixelRatioF() for i in (0,1))
            delta=tuple(local[i]-ray_origin[i] for i in (0,1));distance=math.hypot(*delta)
            along=sum(delta[i]*direction[i] for i in (0,1))
            cross=abs(delta[0]*direction[1]-delta[1]*direction[0])
            # Browser scaling and integer input coordinates can put the
            # existing pointer about one pixel beside its rendered ray.
            # Keeping that pointer avoids changing the game's current aim.
            # The fresh-angle/contact check below still runs before hold.
            if (p.table().contains(local) and along>6*p.table().radius and cross*w.devicePixelRatioF()<1.5
                    and all(math.dist(local,b)>2*p.table().radius for b in balls)):
                origin=current
        hit=self.user.GetAncestor(self.user.WindowFromPoint(wintypes.POINT(*origin)),2)
        if hit!=w.game_window.handle:
            self.feedback('Starting point is covered by another window.');return
        # Freeze one axis for the entire pull. Up/down can never reverse aim.
        self.origin=origin;self.axis=tuple(-v for v in direction)
        self.prepared_contact=getattr(p,'live_contact',None)
        self.profile=dict(p.physics.profiles[p.physics.index])
        self.limit=w.table_rect.width()*w.devicePixelRatioF()*self.profile['pull_span']
        left,top,width,height=(self.user.GetSystemMetrics(i) for i in (76,77,78,79))
        for i,(low,high) in enumerate(((left,left+width-1),(top,top+height-1))):
            if abs(self.axis[i])>1e-8:
                self.limit=min(self.limit,((high if self.axis[i]>0 else low)-origin[i])/self.axis[i])
        if self.limit<5:self.feedback('Not enough screen space for this pull direction.');return
        self.window=w.game_window.handle;self.bounds=w.game_window.rect(self.window)
        self.table_rect=QtCore.QRectF(w.table_rect);self.revision=p.revision
        self.cancelling=False;self.distance=0.;self.started=time.monotonic()
        # Let the game render the final aim BEFORE holding. A combined move +
        # down freezes the old contact while the game rounds to a new angle.
        if not self.send([self.move_event(origin)]):
            self.feedback('Pointer placement failed; no keyboard pull started.');return
        self.last_point=self.cursor() or origin
        self.prepared_at=time.monotonic();self.pending=True
        self.feedback('Preparing hold — checking the game aim at the pointer…')

    def finish_prepare(self):
        reason=self.invalid_hold()
        if reason:
            self.pending=False;self.feedback('Keyboard power preparation cancelled: '+reason);return
        if time.monotonic()-self.prepared_at>2:
            self.pending=False;self.feedback('No fresh game aim / cue reference; no mouse button was held. Aim and press F8 again.');return
        # Completion time alone could refer to an image captured before F8.
        if (getattr(self.p,'live_frame_at',0)<=self.prepared_at+.06 or self.p.live_aim is None
                or self.ready_reason()):return
        delta=tuple(self.p.live_aim[i]-self.p.cue[i] for i in (0,1));size=math.hypot(*delta)
        if size<1:return
        fresh_axis=tuple(-v/size for v in delta)
        contact=getattr(self.p,'live_contact',None)
        contact_changed=(self.prepared_contact is not None and
                         (contact is None or math.dist(contact,self.prepared_contact)>self.p.table().radius*.15))
        if contact_changed or sum(a*b for a,b in zip(fresh_axis,self.axis))<math.cos(math.radians(.2)):
            self.pending=False;self.feedback('Game aim changed while preparing; check the line and press F8 again.');return
        if self.profile.get('visual_pull_span',0)>0:
            rest=self.p.physics.pull.visual.rest
            if (rest is None or rest[1]<=self.prepared_at+.06
                    or not 0<=time.monotonic()-rest[1]<=.5
                    or sum(-a*b for a,b in zip(fresh_axis,rest[0].direction))<=.9996):return
        self.axis=fresh_axis
        self.limit=self.table_rect.width()*self.p.overlay.devicePixelRatioF()*self.profile['pull_span']
        left,top,width,height=(self.user.GetSystemMetrics(i) for i in (76,77,78,79))
        for i,(low,high) in enumerate(((left,left+width-1),(top,top+height-1))):
            if abs(self.axis[i])>1e-8:
                self.limit=min(self.limit,((high if self.axis[i]>0 else low)-self.origin[i])/self.axis[i])
        self.pending=False;self.held=True;self.started=time.monotonic()
        down=Input();down.mi.dwFlags=2
        if not self.send([down]):
            self.release(False);self.feedback('Mouse hold failed; no keyboard pull started.');return
        self.feedback('Mouse held — ↑ more / ↓ less · Shift larger · Enter shoot · Esc reset/release')

    def invalid_hold(self):
        p=self.p;w=p.overlay;game=w.game_window
        if self.user.GetForegroundWindow()!=self.window:return 'game lost focus'
        if game.handle!=self.window or game.rect(self.window)!=self.bounds:return 'game window moved'
        if w.table_rect!=self.table_rect or p.revision!=self.revision:return 'table or ball map changed'
        if not w.isVisible() or w.isMinimized() or w.edit_mode or not w.locked or not p.active:return 'Play mode ended'
        if w.scanner.busy or w.alignment.busy or p.stale:return 'table scan changed'
        if p.physics.profiles[p.physics.index]!=self.profile:return 'cue profile changed'
        if p.physics.pull.blocked or p.physics.pull.placing:return 'turn or placement changed'
        if time.monotonic()-self.started>20:return '20-second hold limit'
        cursor=self.cursor()
        if cursor is not None and self.last_point and math.dist(cursor,self.last_point)>3:return 'physical mouse moved'
        return ''

    def key(self,vk,larger=False):
        if vk==0x77:
            if self.pending:self.pending=False;self.feedback('Hold preparation cancelled; no mouse button was held.')
            elif self.held:self.cancel('F8 cancelled the pull')
            else:self.begin()
            return
        if self.pending:
            if vk==0x1b:self.pending=False;self.feedback('Hold preparation cancelled; no mouse button was held.')
            return
        if not self.held or self.cancelling:return
        reason=self.invalid_hold()
        if reason:self.cancel(reason);return
        if vk==0x1b:self.cancel('Escape reset the pull');return
        if vk==0x0d:
            if time.monotonic()-self.started<.2:return
            self.release(False);self.feedback('Mouse released to shoot.');return
        if vk not in (0x26,0x28):return
        now=time.monotonic()
        if now-self.started<.2 or now-self.last_step<.025:return
        if not self.p.physics.pull.active:
            self.cancel('pull meter did not start');return
        distance=max(0.,min(self.limit,self.distance+(5 if larger else 1)*(1 if vk==0x26 else -1)))
        destination=tuple(self.origin[i]+self.axis[i]*distance for i in (0,1))
        if not self.send([self.move_event(destination)]):self.cancel('pointer movement failed');return
        self.distance=distance;self.last_point=self.cursor() or tuple(round(v) for v in destination);self.last_step=now

    def cancel(self,reason):
        if not self.held:return
        if not self.cancelling:
            self.cancelling=True
            self.send([self.move_event(self.origin)])
            self.last_point=self.cursor() or self.origin;self.distance=0.
            # Give the game time to process zero pull before releasing.
            self.release_at=time.monotonic()+.2
            self.feedback('Resetting pull before release: '+reason)

    def release(self,reset):
        if not self.held:return
        events=[self.move_event(self.origin)] if reset and self.origin else []
        up=Input();up.mi.dwFlags=4;events.append(up)
        sent=self.send(events)
        if not sent:self.send([up])
        self.held=False;self.cancelling=False;self.generation+=1

    def tick(self):
        if self.pending:self.finish_prepare()
        if self.held:
            if self.cancelling:
                if time.monotonic()>=self.release_at:
                    self.release(False);self.feedback('Returned to zero pointer pull and released. Check the game before another shot.')
            else:
                reason=self.invalid_hold()
                if reason:self.cancel(reason)
        if self.held:
            pull=self.p.physics.pull;value=pull.percent
            meter='waiting for meter' if value is None else f'{value:.1f}% ({pull.source})'
            text='Resetting pull…' if self.cancelling else f'HOLDING · {meter} · ↑ more / ↓ less · Enter shoots · Esc resets'
        elif time.monotonic()<self.message_until:text=self.message
        elif not self.p.keyboard_power.isChecked():text='Keyboard power off'
        else:
            reason=self.ready_reason()
            text='Keyboard power paused: '+reason if reason else 'Ready · F8 holds · ↑ / ↓ power · Shift larger · Enter shoots · Esc resets'
        self.p.keyboard_power_status.setText(text)

    def stop(self):
        # Closing/disabling must not wait forever on an injected mouse button.
        self.pending=False
        self.release(True)
        if self.hook and self.user:self.user.UnhookWindowsHookEx(self.hook)
        self.hook=None;self.callback=None;self.consumed.clear()
