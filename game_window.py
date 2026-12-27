"""Read-only foreground/window tracking for the application's own overlay."""
import os
import ctypes
import time
from ctypes import wintypes
from PyQt5 import QtCore


class GameWindow(QtCore.QObject):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.handle = None
        self.bounds = None
        self.hidden = False
        self.discovery_at=0.;self.discovery_candidate=None
        self.user = ctypes.windll.user32 if os.name == 'nt' else None
        if self.user:
            self.user.GetForegroundWindow.restype = wintypes.HWND
            self.user.WindowFromPoint.argtypes = [wintypes.POINT]
            self.user.WindowFromPoint.restype = wintypes.HWND
            self.user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            self.user.GetAncestor.restype = wintypes.HWND
            self.user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            self.user.IsWindow.argtypes = self.user.IsIconic.argtypes = [wintypes.HWND]
        self.timer = QtCore.QTimer(self)
        from layout_watch import LayoutWatch
        self.layout = LayoutWatch(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(200)

    def pid(self, handle):
        value = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(handle, ctypes.byref(value))
        return value.value

    def rect(self, handle):
        value = wintypes.RECT()
        if not self.user.GetWindowRect(handle, ctypes.byref(value)): return None
        return (value.left, value.top, value.right-value.left, value.bottom-value.top)

    def find_recording_window(self):
        """An explicit record request may bind one unambiguous open game window."""
        if not self.user or self.handle:return bool(self.handle)
        candidates=[]
        callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        def visit(handle,_):
            if self.pid(handle)==os.getpid() or not self.user.IsWindowVisible(handle):return True
            size=self.user.GetWindowTextLengthW(handle)
            title=ctypes.create_unicode_buffer(size+1)
            self.user.GetWindowTextW(handle,title,size+1)
            text=title.value.casefold()
            if '8 ball pool' in text and any(browser in text for browser in ('chrome','firefox','edge')):
                candidates.append(handle)
            return True
        self.user.EnumWindows(callback_type(visit),0)
        if len(candidates)!=1:return False
        self.handle=candidates[0];self.bounds=self.rect(self.handle)
        return True

    def bind(self, desktop_point):
        # Called only while all our windows are hidden and a table was found.
        if not self.user: return
        handle = self.user.GetAncestor(self.user.WindowFromPoint(wintypes.POINT(*desktop_point)), 2)
        if handle and self.pid(handle) != os.getpid():
            self.handle, self.bounds = handle, self.rect(handle)

    def desktop_point(self, local):
        if self.user:
            bounds = self.rect(int(self.overlay.winId()))
            if bounds:
                scale = self.overlay.devicePixelRatioF()
                return (round(bounds[0]+local.x()*scale), round(bounds[1]+local.y()*scale))
        p = self.overlay.mapToGlobal(local.toPoint())
        return p.x(), p.y()

    def remap(self, rect, detected=None):
        """Move an existing map with the cloth; never start a new shot."""
        w = self.overlay
        old = QtCore.QRectF(w.table_rect)
        # Automatic discovery can start with the default 1200x800 canvas.
        # Expand the transparent surface before placing a table beyond it.
        # Preserve desktop positions by shifting all local coordinates through
        # the same map below; the independent control window stays in place.
        rect=QtCore.QRectF(rect)
        needed=rect.adjusted(-24,-rect.width()*.4,rect.width()*.35,150).toAlignedRect()
        # Decorative HUD margins alone must not move an already usable
        # canvas origin (and invalidate a recording's coordinate system).
        if rect.left()>=0:needed.setLeft(max(0,needed.left()))
        if rect.top()>=0:needed.setTop(max(0,needed.top()))
        from PyQt5 import QtWidgets
        available=QtWidgets.QApplication.primaryScreen().virtualGeometry().translated(-w.pos())
        needed=needed.intersected(available)
        expanded=w.rect().united(needed)
        if expanded!=w.rect():
            origin=expanded.topLeft();geometry=w.geometry()
            geometry.translate(origin);geometry.setSize(expanded.size())
            w.setGeometry(geometry)
            rect.translate(-origin)
            if detected is not None:detected=QtCore.QRectF(detected).translated(-origin)
        sx, sy = rect.width()/old.width(), rect.height()/old.height()
        def mapped(p):
            return (rect.x()+(p[0]-old.x())*sx, rect.y()+(p[1]-old.y())*sy)
        for key in ('p1', 'p2', 'marker'):
            p = getattr(w, key)
            setattr(w, key, QtCore.QPointF(*mapped((p.x(),p.y()))))
        p = w.planner
        for key in ('cue', 'target', 'aim'):
            value = getattr(p, key)
            if value is not None: setattr(p, key, mapped(value))
        p.obstacles = [mapped(value) for value in p.obstacles]
        p.identities.remap(mapped)
        self.layout.reset_balls()
        p.undo_map = None; p.undo_button.setEnabled(False)
        w.table_rect = QtCore.QRectF(rect)
        p.setting_radius = True
        p.radius.setValue(round(p.radius.value()*(sx+sy)/2, 1))
        p.setting_radius = False
        p.changed()
        if detected is None:
            raw = w.calibration.get('detected')
            if raw:
                detected = QtCore.QRectF(*raw)
                detected.translate(rect.topLeft()-old.topLeft())
        if detected is not None: w.calibration['detected'] = list(detected.getRect())
        w.update_input_region(); w.update(); w.save_config()
        w.alignment.status.setText('Followed game layout. Ball markers and target kept; check before shooting.')

    def tick(self):
        w = self.overlay
        if not self.user or w.alignment.busy or w.scanner.busy or w.isMinimized(): return
        if not w.isVisible() and not self.hidden: return
        foreground = self.user.GetForegroundWindow()
        # Windows briefly reports no foreground during activation changes.
        # Hiding the owner here also hides its controls and can restart focus.
        if not foreground: return
        own = foreground and self.pid(foreground) == os.getpid()
        game = self.handle and foreground == self.handle and not self.user.IsIconic(self.handle)
        if self.handle and not self.user.IsWindow(self.handle):
            self.handle = self.bounds = None
        if not self.handle and not own:
            self.discover(foreground)
        if self.handle:
            bounds = self.rect(self.handle)
            if bounds and self.bounds and bounds != self.bounds and not self.user.IsIconic(self.handle):
                dx, dy = bounds[0]-self.bounds[0], bounds[1]-self.bounds[1]
                scale = w.devicePixelRatioF()
                # Same-size window moves translate the entire calibrated surface.
                if bounds[2:] == self.bounds[2:]:
                    delta = QtCore.QPointF(dx/scale, dy/scale)
                    self.remap(w.table_rect.translated(delta))
                else:
                    w.alignment.status.setText('Game size changed. Checking table layout; markers are kept.')
                self.bounds = bounds
        allowed = own or game or (not self.handle and not w.edit_mode)
        if not allowed and not self.hidden:
            if w.mouseGrabber() is w: return  # Keep the release paired with its press.
            self.physics_visible=w.planner.physics.dialog.isVisible()
            w.cancel_input(); self.hidden = True; w.hide()
            w.alignment.bar.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
            w.alignment.bar.show()
            w.alignment.status.setText('Overlay hidden over another app; markers kept. Return to the game to show them.')
        elif allowed and self.hidden:
            self.hidden = False
            w.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
            w.show()  # Do not steal focus from the game.
            w.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, False)
            if getattr(self,'physics_visible',False):
                dialog=w.planner.physics.dialog
                dialog.setAttribute(QtCore.Qt.WA_ShowWithoutActivating,True)
                dialog.show()
                dialog.setAttribute(QtCore.Qt.WA_ShowWithoutActivating,False)
            w.alignment.status.setText('Overlay restored; markers kept. Checking game layout.')
        if allowed and self.handle:
            self.layout.check()

    def discover(self,foreground):
        """Bind only a foreground browser with a repeatedly visible pool table."""
        w=self.overlay;p=w.planner
        if (not foreground or not p.active or not p.auto_scan.isChecked() or w.edit_mode
                or not w.locked or self.layout.worker or p.physics.pull.active
                or time.monotonic()-self.discovery_at<.7):return
        name=ctypes.create_unicode_buffer(256)
        self.user.GetClassNameW(wintypes.HWND(foreground),name,len(name))
        if name.value not in ('Chrome_WidgetWin_1','MozillaWindowClass'):return
        native=self.rect(int(w.winId()))
        if native is None:return
        self.discovery_at=time.monotonic()
        screen=w.screen();geometry=screen.geometry();ratio=screen.devicePixelRatio()
        size=QtCore.QSize(round(geometry.width()*ratio),round(geometry.height()*ratio))
        from layout_watch import LayoutWorker
        worker=LayoutWorker(None,self.layout,capture=(foreground,(native[0],native[1],size.width(),size.height())))
        self.layout.worker=worker
        worker.result.connect(lambda raw:self.discovered(raw,foreground,size,geometry))
        worker.finished.connect(self.layout.released);worker.finished.connect(worker.deleteLater)
        worker.start()

    def discovered(self,raw,handle,size,geometry):
        w=self.overlay;p=w.planner
        if (raw is None or self.handle or not p.auto_scan.isChecked() or w.edit_mode
                or w.alignment.busy or w.scanner.busy or not w.locked or w.isMinimized()
                or self.user.GetForegroundWindow()!=handle):
            self.discovery_candidate=None;return
        previous=self.discovery_candidate
        self.discovery_candidate=(handle,raw,time.monotonic())
        if (previous is None or previous[0]!=handle or time.monotonic()-previous[2]>2
                or max(abs(a-b) for a,b in zip(raw,previous[1]))>2):return
        from alignment import logical_rect
        detected=logical_rect(raw,size,geometry)
        bounds=self.rect(handle);center=self.desktop_point(detected.center())
        if not bounds or not (bounds[0]<=center[0]<=bounds[0]+bounds[2] and bounds[1]<=center[1]<=bounds[1]+bounds[3]):return
        self.handle=handle;self.bounds=bounds;self.discovery_candidate=None
        fitted=w.alignment.corrected(detected)
        if (max(abs(a-b) for a,b in zip(fitted.getRect(),w.table_rect.getRect()))>=3
                or not w.rect().contains(fitted.toAlignedRect())):
            self.remap(fitted,detected)
        self.layout.player_turn.reset();p.invalidate();self.layout.reset_balls()
        w.alignment.status.setText('Game found automatically. Checking turn and stationary balls…')
