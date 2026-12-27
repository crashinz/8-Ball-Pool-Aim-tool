"""Opt-in fine aiming with a stationary, zero-drag click on the cloth."""
import ctypes
from ctypes import wintypes
import math
import os
import time
from PyQt5 import QtCore, QtWidgets


def pointer_on_ray(table, cue, angle):
    dx,dy = math.cos(angle),math.sin(angle)
    l,t,r,b = table.bounds
    distances=[]
    if abs(dx)>1e-8: distances.append(((r if dx>0 else l)-cue[0])/dx)
    if abs(dy)>1e-8: distances.append(((b if dy>0 else t)-cue[1])/dy)
    distance=min(distances)-3
    if distance < 20: return None
    return cue[0]+dx*distance, cue[1]+dy*distance


def pixel_pointer_on_ray(table,cue,angle,offset=(0,0),scale=1.,avoid=(),exclude=()):
    """Prefer a precise far-ray pixel, then try clear space nearer the cue.

    Always using its cushion endpoint can quantize an arrow step to the same
    pixel repeatedly. Searching along the ray retains the requested direction
    with much less angular error, without moving outside the cloth.
    """
    end=pointer_on_ray(table,cue,angle)
    if end is None:return None
    center=tuple(offset[i]+cue[i]*scale for i in (0,1))
    distance=math.dist(end,cue)*scale
    direction=(math.cos(angle),math.sin(angle))
    axis=0 if abs(direction[0])>=abs(direction[1]) else 1;other=1-axis
    excluded={tuple(point) for point in exclude}
    best=None
    for start in (max(20*scale,distance*.55),20*scale):
        low,high=sorted((center[axis]+start*direction[axis],center[axis]+distance*direction[axis]))
        for primary in range(math.ceil(low),math.floor(high)+1):
            along=(primary-center[axis])/direction[axis]
            point=[0,0];point[axis]=primary;point[other]=round(center[other]+along*direction[other])
            if tuple(point) in excluded:continue
            local=tuple((point[i]-offset[i])/scale for i in (0,1))
            if not table.contains(local):continue
            if any(math.dist(local,ball)<table.radius*2.2 for ball in avoid):continue
            error=abs(math.remainder(math.atan2(point[1]-center[1],point[0]-center[0])-angle,2*math.pi))
            candidate=(error,-along,tuple(point))
            if best is None or candidate<best:best=candidate
        # Preserve existing far-ray choices. The shorter fallback still avoids
        # balls and cushions; practice must verify its measured game angle and
        # simulate the actual pull before releasing anything.
        if best is not None:break
    if best:return best[2]
    fallback=tuple(round(offset[i]+end[i]*scale) for i in (0,1))
    return None if avoid or fallback in excluded else fallback


class MouseInput(ctypes.Structure):
    _fields_=[('dx',wintypes.LONG),('dy',wintypes.LONG),('mouseData',wintypes.DWORD),
              ('dwFlags',wintypes.DWORD),('time',wintypes.DWORD),('extra',ctypes.c_size_t)]


class InputUnion(ctypes.Union):
    _fields_=[('mi',MouseInput)]


class Input(ctypes.Structure):
    _anonymous_=('data',)
    _fields_=[('type',wintypes.DWORD),('data',InputUnion)]


class KeyboardData(ctypes.Structure):
    _fields_=[('vk',wintypes.DWORD),('scan',wintypes.DWORD),('flags',wintypes.DWORD),
              ('time',wintypes.DWORD),('extra',ctypes.c_size_t)]


class FineAim(QtCore.QObject):
    step_requested=QtCore.pyqtSignal(int,bool)
    disable_requested=QtCore.pyqtSignal()

    def __init__(self,planner):
        super().__init__(planner)
        self.p=planner; self.hook=None; self.callback=None
        self.angle=None; self.last_point=None; self.revision=None; self.last_step=0
        self.consumed=set()
        self.error=''; self.feedback=''; self.feedback_until=0
        self.setup_pending=False
        self.user=ctypes.windll.user32 if os.name=='nt' else None
        self.step_requested.connect(self.step,QtCore.Qt.QueuedConnection)
        self.disable_requested.connect(lambda:self.p.fine.setChecked(False),QtCore.Qt.QueuedConnection)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.stop)
        self.status_timer=QtCore.QTimer(self)
        self.status_timer.timeout.connect(self.refresh_status)
        self.status_timer.start(150)
        if self.user:
            self.user.SendInput.argtypes=[wintypes.UINT,ctypes.POINTER(Input),ctypes.c_int]
            self.user.SendInput.restype=wintypes.UINT
            self.user.GetForegroundWindow.restype=wintypes.HWND
            self.user.WindowFromPoint.argtypes=[wintypes.POINT]; self.user.WindowFromPoint.restype=wintypes.HWND
            self.user.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]; self.user.GetAncestor.restype=wintypes.HWND
            self.user.CallNextHookEx.argtypes=[wintypes.HHOOK,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM]
            self.user.CallNextHookEx.restype=ctypes.c_ssize_t
            self.user.UnhookWindowsHookEx.argtypes=[wintypes.HHOOK]
            self.user.SetForegroundWindow.argtypes=[wintypes.HWND]

    def pause_reason(self):
        p=self.p; w=p.overlay
        if not self.user: return 'Windows input unavailable'
        if not p.active or w.edit_mode: return 'switch to Play'
        if not w.locked: return 'finish adjusting the table'
        if w.scanner.busy or w.alignment.busy: return 'scanning'
        if p.stale: return 'waiting for stationary balls / rescan'
        if p.cue is None or not w.game_window.handle: return 'scan the balls first'
        if not w.isVisible() or self.user.GetForegroundWindow()!=w.game_window.handle:
            return 'return to the game window'
        if any(self.user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4)):
            return 'release the mouse button'
        if (p.live_aim is None or time.monotonic()-p.live_at >= .8 or p.live_once):
            return 'aim with the mouse until the white line is readable'
        return ''

    def allowed(self):
        return self.p.fine.isChecked() and not self.pause_reason()

    def refresh_status(self):
        if not hasattr(self.p,'fine_status'): return
        if (self.error.startswith('Fine aim paused:') and self.p.cue is not None
                and not self.p.stale and self.p.overlay.game_window.handle):
            self.error=''
        if self.error: message=self.error
        elif not self.p.fine.isChecked(): message='Fine aim off'
        else:
            reason=self.pause_reason()
            message=('Fine aim paused: '+reason) if reason else (
                self.feedback if time.monotonic()<self.feedback_until else
                'Fine aim READY: small steps; Shift = larger; Esc = off')
        self.p.fine_status.setText(message)

    def prepare(self):
        """One setup attempt per enable; never retry scans in the background."""
        p=self.p; w=p.overlay
        if not p.fine.isChecked(): return
        if p.cue is None or not w.game_window.handle:
            if self.setup_pending: return
            self.setup_pending=True
            if not w.scanner.busy and not w.alignment.busy:
                w.scanner.begin()
            elif w.alignment.busy:
                self.setup_pending=False
                self.error='Fine aim paused: finish alignment, then enable again.'
        else:
            w.set_edit_mode(False)
            QtCore.QTimer.singleShot(180,self.focus_game)
        self.refresh_status()

    def scan_finished(self,success):
        pending=self.setup_pending; self.setup_pending=False
        if success: self.error=''
        if not pending or not self.p.fine.isChecked(): return
        if success and self.p.cue is not None and self.p.overlay.game_window.handle:
            self.prepare()
        else:
            self.error=('Fine aim paused: cue not identified. Use Set cue ball.' if success else
                        'Fine aim paused: scan failed. Check the scan message and retry Scan balls.')
        self.refresh_status()

    def focus_game(self):
        # Only the explicit enable action returns focus. Background status
        # polling must never steal focus from another application or dialog.
        p=self.p; w=p.overlay
        if not self.user or not p.fine.isChecked() or QtWidgets.QApplication.activeModalWidget(): return
        foreground=self.user.GetForegroundWindow()
        if (w.game_window.handle and not w.edit_mode and
                foreground in (int(w.winId()),int(w.alignment.bar.winId()))):
            self.user.SetForegroundWindow(w.game_window.handle)
        self.refresh_status()

    def enable(self,checked):
        self.stop()
        self.error=''; self.feedback=''
        if not checked or not self.user:
            self.refresh_status(); return
        self.p.follow.setChecked(True)
        callback_type=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM)
        def callback(code,message,data):
            try:
                if code >= 0:
                    event=ctypes.cast(data,ctypes.POINTER(KeyboardData)).contents
                    if event.vk in (0x25,0x27,0x1b):
                        up=message in (0x101,0x105)
                        if up and event.vk in self.consumed:
                            self.consumed.discard(event.vk); return 1
                        power_held=bool(getattr(self.p,'keyboard_power_control',None) and self.p.keyboard_power_control.held)
                        escape = (event.vk==0x1b and self.p.fine.isChecked() and not power_held
                                  and self.user.GetForegroundWindow()==self.p.overlay.game_window.handle)
                        if not up and not power_held and (escape or self.allowed()):
                            self.consumed.add(event.vk)
                            if event.vk==0x1b: self.disable_requested.emit()
                            else: self.step_requested.emit(-1 if event.vk==0x25 else 1,bool(self.user.GetAsyncKeyState(0x10)&0x8000))
                            return 1
            except Exception:
                self.disable_requested.emit()
            return self.user.CallNextHookEx(self.hook,code,message,data)
        self.callback=callback_type(callback)
        self.user.SetWindowsHookExW.argtypes=[ctypes.c_int,callback_type,wintypes.HINSTANCE,wintypes.DWORD]
        self.user.SetWindowsHookExW.restype=wintypes.HHOOK
        kernel=ctypes.windll.kernel32
        kernel.GetModuleHandleW.argtypes=[wintypes.LPCWSTR]; kernel.GetModuleHandleW.restype=wintypes.HMODULE
        self.hook=self.user.SetWindowsHookExW(13,self.callback,kernel.GetModuleHandleW(None),0)
        if not self.hook:
            self.p.fine.setChecked(False)
            self.error='Fine aim could not start. Toggle it to retry.'
        else:
            # Run after the enable click is released, so scanning does not
            # capture the menu or forward that click to the game.
            QtCore.QTimer.singleShot(180,self.prepare)
        self.refresh_status()

    def stop(self):
        if self.hook and self.user: self.user.UnhookWindowsHookEx(self.hook)
        self.hook=None; self.callback=None; self.consumed.clear()
        self.setup_pending=False
        self.angle=None; self.last_point=None

    def step(self,sign,larger):
        if not self.allowed(): return
        now=time.monotonic()
        if now-self.last_step < .035: return
        p=self.p; w=p.overlay
        cursor=wintypes.POINT(); self.user.GetCursorPos(ctypes.byref(cursor))
        current=(cursor.x,cursor.y)
        if self.angle is None or self.last_point != current or self.revision != p.revision:
            self.angle=math.atan2(p.live_aim[1]-p.cue[1],p.live_aim[0]-p.cue[0])
        self.angle += math.radians(sign*(.25 if larger else .05))
        try:
            point=self.aim_at(self.angle,p.table(),p.cue,accumulate=True)
        except ValueError as error:
            self.feedback='Fine aim paused: '+str(error); self.feedback_until=2+now
            self.refresh_status(); return
        if point is None:
            self.feedback='Fine aim: accumulating smaller steps'; self.feedback_until=1+now
            self.refresh_status(); return
        self.feedback='Fine aim: '+('left' if sign<0 else 'right')+(' 0.25\u00b0' if larger else ' 0.05\u00b0')
        self.feedback_until=now+1; self.refresh_status()

    def aim_at(self,angle,table,cue,accumulate=False,click=True,avoid=(),exclude=(),preferred=None):
        """Shared zero-drag aiming for arrows and explicitly armed practice.

        Callers supply their own fresh guide/scene checks. This method always
        verifies focus, Play mode, released buttons and point coverage itself.
        It never installs a keyboard hook or brings a window to the front.
        """
        p=self.p; w=p.overlay
        if (not self.user or not w.locked or w.edit_mode or not w.isVisible()
                or self.user.GetForegroundWindow()!=w.game_window.handle):
            raise ValueError('return to the aligned game in Play mode')
        if any(self.user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4)):
            raise ValueError('release the mouse button')
        offset=w.game_window.desktop_point(QtCore.QPointF(0,0))
        from aim_input_geometry import current as current_input_geometry
        mapping=current_input_geometry(p,table,cue,offset) if w.devicePixelRatioF()==1 else None
        point=(mapping.pixel(table,angle,offset,1.,avoid,exclude) if mapping else
               pixel_pointer_on_ray(table,cue,angle,offset,w.devicePixelRatioF(),avoid,exclude))
        if preferred is not None:
            if len(preferred)!=2 or any(type(v) is not int for v in preferred):
                raise ValueError('invalid previously measured aiming point')
            local=tuple((preferred[i]-offset[i])/w.devicePixelRatioF() for i in (0,1))
            if not table.contains(local) or any(math.dist(local,b)<table.radius*2.2 for b in avoid):
                raise ValueError('previous aiming point is no longer clear')
            point=tuple(preferred)
        if point is None:
            raise ValueError('cue too close to this cushion')
        x,y=point
        hit=self.user.GetAncestor(self.user.WindowFromPoint(wintypes.POINT(x,y)),2)
        if hit not in (w.game_window.handle, int(w.winId())):
            raise ValueError('another window covers the aiming point')
        if accumulate and (x,y)==self.last_point:return None
        left,top,width,height=(self.user.GetSystemMetrics(i) for i in (76,77,78,79))
        from mouse_coordinates import absolute
        absolute_x,absolute_y=absolute((x,y),(left,top,width,height))
        events=(Input*3)()
        events[0].mi=MouseInput(absolute_x,absolute_y,0,0x0001|0x8000|0x4000,0,0)
        # This game ignores hover-only motion. A stationary click selects aim;
        # motion is completed BEFORE down/up, so no power drag is generated.
        events[1].mi.dwFlags=0x0002
        events[2].mi.dwFlags=0x0004
        count=3 if click else 1
        sent=self.user.SendInput(count,events,ctypes.sizeof(Input))
        if sent != count:
            if sent == 2:
                release=Input(); release.mi.dwFlags=0x0004
                self.user.SendInput(1,ctypes.byref(release),ctypes.sizeof(Input))
            raise ValueError('mouse movement failed')
        # Windows absolute-coordinate rounding can differ by one pixel from
        # the requested point. Preserve fractional steps against the real point.
        actual=wintypes.POINT()
        self.last_point=(actual.x,actual.y) if self.user.GetCursorPos(ctypes.byref(actual)) else (x,y)
        self.last_command=dict(requested=[x,y],normalized=[absolute_x,absolute_y],
            observed=list(self.last_point),desktop=[left,top,width,height],
            aim_mapping='engine-input' if mapping else 'visual-ray',
            predicted_angle=mapping.angle(self.last_point) if mapping else None)
        self.angle=angle; self.revision=p.revision; self.last_step=time.monotonic()
        w.game_window.layout.last=0
        return self.last_point
