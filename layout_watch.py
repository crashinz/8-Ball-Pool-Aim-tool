"""Follow browser content reflow without rescanning or clearing the ball map."""
import time
import copy
import json
from PyQt5 import QtCore, QtWidgets
from alignment import logical_rect
from window_capture import capture_window
from table_detection import detect_tables
from aim_detection import detect_aim, detect_table_aim
from ball_detection import detect_balls_at_table, mapped_balls_departed, retain_occluded_cue
from ball_identity import SettleWatch
from ball_inventory import remaining_rows
from turn_detection import turn_border,active_turn,PlayerTurnWatch
from cue_stick import read_stick
from cue_visibility import white_occlusion


class LayoutWorker(QtCore.QThread):
    result = QtCore.pyqtSignal(object)
    guide = QtCore.pyqtSignal(object)
    balls = QtCore.pyqtSignal(object)
    inventory = QtCore.pyqtSignal(object)
    motion = QtCore.pyqtSignal(object)
    turn = QtCore.pyqtSignal(object)
    stick = QtCore.pyqtSignal(object)
    spin = QtCore.pyqtSignal(object)

    def __init__(self, rgb, parent, guide=None, fit=True, scan=None, capture=None, watch=None, turn=None, hud=None, stick=None, cue_hint=None,known_identity=None):
        super().__init__(parent)
        self.rgb = rgb
        self.guide_input, self.fit = guide, fit
        self.scan = scan
        self.capture = capture
        self.watch = watch
        self.turn_input = turn
        self.hud = hud
        self.stick_input=stick
        self.cue_hint=cue_hint
        self.physical_frame=None
        self.exact_frame=None
        self.known_identity=known_identity
        self.prior_identity=None
        self.prior_frame=None
        self.frame_source='rails'
        self.error=None
        self.lucky_reading=None
        self.lucky_checked=False

    def run(self):
        try:
            if self.capture:
                self.rgb = capture_window(*self.capture)
            if self.rgb is None:
                self.spin.emit(None)
                self.turn.emit(None)
                self.motion.emit(None)
                self.balls.emit(None); self.guide.emit(None); self.result.emit(None)
                return
            from lucky_shot import detect as detect_lucky
            self.lucky_reading=detect_lucky(self.rgb)
            self.lucky_checked=True
            if self.lucky_reading is not None:
                from spin_guide import read_spin
                self.spin.emit(read_spin(self.rgb,self.lucky_reading.rect))
                self.result.emit(self.lucky_reading.rect)
                return
            from spin_guide import read_spin
            spin_rect=(self.turn_input or self.hud or self.scan or
                       (self.watch[0] if self.watch else None) or
                       (self.guide_input[0] if isinstance(self.guide_input,tuple) else None))
            if isinstance(spin_rect,(list,tuple)) and len(spin_rect)==4:
                self.spin.emit(read_spin(self.rgb,spin_rect))
            if self.turn_input is not None:
                if self.stick_input is not None:self.stick.emit(read_stick(self.rgb,*self.stick_input))
                self.turn.emit(turn_border(self.rgb,self.turn_input))
                return  # Held pulls read the cue shaft and HUD; no map changes.
            # Scanning needs the current owner even after bottom progress has
            # emptied. Held-pull reset detection above deliberately retains
            # the bottom-only signal so ordinary depletion is not a new turn.
            if self.hud is not None:self.turn.emit(active_turn(self.rgb,self.hud))
            found = detect_tables(self.rgb) if self.fit or self.scan or self.watch else []
            if len(found)==1 and (self.scan or self.guide_input):
                self.inventory.emit(remaining_rows(self.rgb,found[0].rect))
            if self.scan and self.known_identity is None:
                x,y,w,h = self.scan
                # Never interpret an obscured table or a content resize as a shot.
                visible = len(found) == 1 and max(abs(a-b) for a,b in zip(found[0].rect,self.scan)) < max(6,w*.025)
                reading=detect_balls_at_table(self.rgb,(x,y,w,h)) if visible else None
                if reading is not None and self.cue_hint is not None:
                    reading=retain_occluded_cue(self.rgb[y:y+h,x:x+w],reading,self.cue_hint)
                self.balls.emit(reading)
            if self.watch:
                rect,centers,radius,cue=self.watch
                x,y,w,h=rect
                visible=len(found)==1 and max(abs(a-b) for a,b in zip(found[0].rect,rect))<max(6,w*.025)
                self.motion.emit(mapped_balls_departed(self.rgb[y:y+h,x:x+w],centers,radius,cue) if visible else None)
            if self.guide_input:
                rect, cue, radius, balls = self.guide_input
                x,y,w,h = rect
                crop = self.rgb[y:y+h,x:x+w]
                reading=detect_table_aim(self.rgb,rect,cue,radius,balls,known_cue=True)
                if reading is not None:
                    reading.placement_hand=white_occlusion(crop,reading.cue or cue,radius)
                    from close_aim import refine
                    center=reading.cue or cue
                    reading.precise_direction=refine(self.rgb,(x+center[0],y+center[1]),w,radius,reading)
                if reading is None or (reading.span<8*radius and not reading.precise_direction):
                    from straight_contact import detect as straight_contact
                    straight=straight_contact(self.rgb,rect,cue,radius,balls)
                    if straight is not None:
                        straight.placement_hand=white_occlusion(crop,cue,radius)
                        reading=straight
                self.guide.emit(reading)
                center=reading.cue or cue if reading else cue
                self.stick.emit(read_stick(self.rgb,(x+center[0],y+center[1]),reading.direction,w) if reading else None)
            if self.fit:
                if len(found)==1:
                    from rail_artwork import fit
                    from trajectory import Table
                    x,y,width,height=found[0].rect
                    refined=fit(self.rgb,Table(x,y,x+width,y+height,width/74))
                    if refined is None:
                        from exact_measurements import read_current
                        from ball_frame import fit as fit_bodies
                        from rack_identity import signature
                        exact=read_current()
                        # An expired binding cannot supply current positions,
                        # but its same-rack frame can seed a NEW body fit. Every
                        # accepted fit still needs fresh contours and occupancy.
                        identity=self.known_identity or self.prior_identity
                        prior=(self.prior_frame if exact is not None and identity is not None
                               and signature(exact)==identity else None)
                        bodies=fit_bodies(self.rgb,Table(x,y,x+width,y+height,width/74),exact,prior)
                        if bodies is not None:
                            self.physical_frame,centers,cue,self.frame_quality=bodies
                            self.frame_source='bodies'
                            self.exact_frame=(exact,centers,cue)
                            self.result.emit(found[0].rect)
                            return
                    if refined is not None:
                        self.physical_frame=refined[0]
                        from exact_measurements import read_current
                        exact=read_current()
                        if exact is not None:
                            from rack_identity import signature
                            if self.known_identity is not None and signature(exact)==self.known_identity:
                                # Stable IDs plus newly fitted rails update the
                                # world-to-screen map without rereading badges.
                                # Binding still enforces same window/frame,
                                # initial independent match and freshness.
                                self.exact_frame=(exact,[],None)
                                self.result.emit(found[0].rect)
                                return
                            # Binding can independently match six spread-out
                            # objects when the cue is hidden. Do not spend the
                            # turn recovering a hand-covered cue just to discard
                            # that guess in favor of the verified numbered map.
                            visible_balls=detect_balls_at_table(self.rgb,found[0].rect,recover_cue=False)
                            if (visible_balls is not None and visible_balls.cue is None
                                    and sum(b['state']==1 for b in exact['balls'])<=4):
                                visible_balls=detect_balls_at_table(self.rgb,found[0].rect,recover_cue=True)
                            if visible_balls is not None:
                                # The independent rail fit supplies the physical
                                # ball radius. A shadow-biased Hough radius can
                                # otherwise reject a valid isolated black body.
                                from black_center import refine_known,recover_isolated
                                # A cushion-adjacent black ball needs pixels
                                # beyond the cloth crop for its contour fit.
                                # Cropping here rejected its independent center
                                # correction and stalled sparse endgames.
                                visible_centers=[(x+a,y+b) for a,b in visible_balls.centers]
                                from ball_detection import refine_pigment_centers
                                visible_centers=refine_pigment_centers(self.rgb,visible_centers,
                                    visible_balls.identities,self.physical_frame.radius,(4,12),(128,165))
                                identities=recover_isolated(self.rgb,visible_centers,visible_balls.identities,
                                    self.physical_frame.radius,allow_colored=True)
                                centers=refine_known(self.rgb,visible_centers,identities,self.physical_frame.radius)
                                self.exact_frame=(exact,centers,visible_balls.cue)
                self.result.emit(found[0].rect if len(found) == 1 else None)
        except Exception as error:
            self.error=type(error).__name__+': '+str(error)
            self.turn.emit(None)
            self.motion.emit(None)
            self.guide.emit(None)
            self.result.emit(None)


class LayoutWatch(QtCore.QObject):
    def __init__(self, tracker):
        super().__init__(tracker)
        self.tracker = tracker
        self.worker = None
        self.last = 0
        self.last_fit = 0
        self.last_recording_map = -1.
        self.requested = False
        self.pending = None
        self.settle = SettleWatch()
        self.ball_ids = None
        self.departure_frames = 0
        self.cue_recovery = None
        self.recent_scan_cue = None
        self.last_aim_state = 'Waiting for a readable game guideline'
        self.last_check = 0.
        self.last_completed = 0.
        self.last_gate = 'Starting'
        self.last_frame_check=None
        self.player_turn=PlayerTurnWatch()
        from cue_ray_center import CueRayCenter
        self.cue_ray_center=CueRayCenter()

    def mouse_busy(self):
        # Qt can retain a pressed button after focus moves to Chrome. Use
        # current native button state, not that cached event state, on Windows.
        user=self.tracker.user
        if user is not None:
            return any(user.GetAsyncKeyState(key)&0x8000 for key in (1,2,4,5,6))
        return bool(QtWidgets.QApplication.mouseButtons())

    def current_result(self):
        return self.sender() is None or self.sender() is self.worker

    def health(self):
        now=time.monotonic()
        return dict(gate=self.last_gate,last_check_age=now-self.last_check,
                    last_completed_age=now-self.last_completed if self.last_completed else None,
                    worker_present=self.worker is not None,
                    worker_running=bool(self.worker and self.worker.isRunning()),
                    timer_active=self.tracker.timer.isActive(),hidden=self.tracker.hidden,
                    native_mouse_down=self.mouse_busy(),qt_mouse_buttons=int(QtWidgets.QApplication.mouseButtons()),
                    turn_readable=self.player_turn.readable,turn_player=self.player_turn.player,
                    turn_active_player=self.player_turn.active_player,frame_check=self.last_frame_check)

    def scan_allowed(self):
        p=self.tracker.overlay.planner
        if getattr(p,'lucky',None) is not None:return True
        runner=getattr(p,'practice_runner',None)
        # A queued rack must establish its table geometry before the timer
        # coordinates are trustworthy. This enables observation only; the
        # runner still requires the fresh Player 1 timer before sending input.
        if runner and (getattr(runner,'pending_next_match',None) is not None or
                       getattr(runner,'pending_match',None) is not None):return True
        # Finish observing our released shot even if its outcome gives the
        # opponent the turn. Waiting until our next turn mixes their movement
        # into our outcome and can exhaust the settling timeout. This only
        # permits image measurement; the controller still gates every input.
        if (runner and runner.running and getattr(runner,'match_mode',False)
                and runner.phase=='settling'):
            return True
        return p.scan_scope.currentIndex()==0 or (self.player_turn.player==0 and self.player_turn.readable)

    def check(self):
        self.last_check=time.monotonic()
        w = self.tracker.overlay
        p = w.planner
        pull=p.physics.pull
        recorder=getattr(p,'recorder',None)
        recording=bool(recorder and recorder.worker and recorder.worker.isRunning())
        if pull.blocked or pull.placing:
            self.cue_ray_center.reset()
            self.last_gate='Waiting for cue placement or interrupted pull';return
        pulling=pull.active
        preparing=bool(getattr(getattr(p,'keyboard_power_control',None),'pending',False))
        track_aim = p.active and p.cue is not None and not p.stale and (p.follow.isChecked() or self.requested)
        automatic = (p.active and p.auto_scan.isChecked() and not w.edit_mode
                and not self.tracker.hidden and not QtWidgets.QApplication.activeModalWidget())
        auto=automatic and self.scan_allowed()
        if not auto and not pulling: self.reset_balls()
        # A delayed finished signal must not pin a completed job indefinitely.
        if self.worker is not None and not self.worker.isRunning():self.worker=None
        guards=((not self.tracker.timer.isActive(),'Tracker paused'),(self.worker is not None,'Vision worker busy'),
                (not self.tracker.handle,'Waiting for game window'),(not w.locked,'Table unlocked'),
                (w.scanner.busy or w.alignment.busy,'Manual scan or alignment busy'),
                (not pulling and self.mouse_busy(),'Mouse held'))
        for blocked,reason in guards:
            if blocked:
                if reason!='Vision worker busy':self.cue_ray_center.reset()
                self.last_gate=reason;return
        if time.monotonic()-self.last < (.2 if track_aim or automatic or pulling else 1):return
        self.last = time.monotonic()
        if recording and not pulling:
            motion=getattr(recorder.worker,'motion_state',None)
            if motion and motion[1] and 0<=self.last-motion[0]<.6:
                self.last_gate='Recorded balls moving'
                if auto and not p.stale:
                    if p.last_preview and self.last-p.last_preview['at']<2:
                        print('SHOT_PREVIEW '+json.dumps(p.last_preview))
                    p.invalidate()
                    p.info.setText('Balls moving — recording the shot; scan resumes when they settle.')
                return
        screen = w.screen()
        self.geometry = screen.geometry()
        ratio = screen.devicePixelRatio()
        self.size = QtCore.QSize(round(self.geometry.width()*ratio),round(self.geometry.height()*ratio))
        native = self.tracker.rect(int(w.winId()))
        if native is None: return
        capture = (self.tracker.handle, (native[0],native[1],self.size.width(),self.size.height()))
        self.start_rect = QtCore.QRectF(w.table_rect)
        self.start_handle = self.tracker.handle
        self.start_cue, self.start_revision = p.cue, p.revision
        self.start_time = time.monotonic()
        self.start_session=pull.session if pulling else None
        guide = None
        scan = None
        watch = None
        turn = None
        hud = None
        stick = None
        if track_aim or automatic or pulling:
            sx, sy = self.size.width()/self.geometry.width(), self.size.height()/self.geometry.height()
            r = w.table_rect
            x,y = max(0,round(r.x()*sx)), max(0,round(r.y()*sy))
            width,height = min(self.size.width()-x,round(r.width()*sx)), min(self.size.height()-y,round(r.height()*sy))
            def local(v): return (v[0]*sx-x,v[1]*sy-y)
            balls = p.obstacles+([p.target] if p.target is not None else [])
            if pulling:
                turn=(x,y,width,height)
                aim=pull.frozen_aim
                if aim is not None:
                    dx,dy=(aim[0]-p.cue[0])*sx,(aim[1]-p.cue[1])*sy
                    length=(dx*dx+dy*dy)**.5
                    if length:stick=((p.cue[0]*sx,p.cue[1]*sy),(dx/length,dy/length),width)
            elif automatic:hud=(x,y,width,height)
            if track_aim and not pulling:
                guide = ((x,y,width,height),local(p.cue),p.radius.value()*(sx+sy)/2,[local(v) for v in balls])
            if auto and not pulling:
                if p.stale or not p.scanned or p.cue is None:scan=(x,y,width,height)
                else:
                    mapped=([p.cue] if p.cue is not None else [])+balls
                    watch=((x,y,width,height),[local(v) for v in mapped],p.radius.value()*(sx+sy)/2,0 if p.cue is not None else None)
            self.guide_scale = (sx,sy)
            self.guide_origin = (x,y)
        fit = not pulling and (not automatic or self.scan_allowed()) and time.monotonic()-self.last_fit >= 1
        if preparing:
            # F8 needs a fresh rest shaft before it presses the mouse. Table
            # fitting and inventory/motion work can age that frame past the
            # power reader's deadline. Keep aim, spin and turn observation.
            scan=None;watch=None;fit=False
        frame=None
        if recording:
            # Use the recorder's video frame instead of a second PrintWindow
            # redraw. Finish alignment against these same pixels before the
            # shot. Once motion starts, keep the shot's coordinate system fixed.
            recent=getattr(recorder.worker,'latest_capture',None)
            if recent is None or time.monotonic()-recent[0]>.25:
                # No vision job ran. Do not spend the 200 ms job interval on
                # a missing frame: accept the next fresh capture immediately.
                # Otherwise repeated capture gaps can expire the rest-cue
                # reference just before a pull, leaving only mouse power.
                self.last=0
                self.last_gate='Waiting for fresh recording frame';return
            from window_capture import place_on_screen
            _,pixels,box,bounds=recent
            # Confidence must age from the captured pixels, not from a later
            # analysis request that happens to reuse the same cached frame.
            self.start_time=recent[0]
            frame=place_on_screen(pixels,(box[0]+bounds[0],box[1]+bounds[1],box[2],box[3]),bounds)
            capture=None
            if getattr(recorder.worker,'shot_started',False):fit=False
            down=bool(self.tracker.user and self.tracker.user.GetAsyncKeyState(1)&0x8000)
            if pulling or down or time.monotonic()-self.last_recording_map<.5:
                scan=None;watch=None
            elif scan is not None or watch is not None:
                self.last_recording_map=time.monotonic()
        if fit: self.last_fit = time.monotonic()
        self.requested = False
        hint=self.recent_scan_cue
        cue_hint=(hint[0] if hint and self.start_time-hint[1]<=2.5
                  and hint[2]==self.start_rect and hint[3]==self.start_handle else None)
        bound=p.physics.exact_binding.bound
        reference=(p.rack_identity.key if bound is not None and bound[0]==p.physics.frame_key() else None)
        known=reference if reference is not None and 0<=time.monotonic()-bound[3]<=60 else None
        self.worker = LayoutWorker(frame, self, guide, fit, scan, capture,watch,turn,hud,stick,cue_hint)
        self.worker.known_identity=known
        self.worker.prior_identity=reference
        from ball_frame import native_prior
        self.worker.prior_frame=native_prior(p.physics.precision_frame.get(p.physics.frame_key()) if reference else None,
            self.size.width()/self.geometry.width(),self.size.height()/self.geometry.height())
        self.last_gate='Reading cue pull' if pulling else 'Scanning balls' if scan else 'Reading aim and watching ball positions'
        self.worker.stick.connect(self.stick_finished)
        self.worker.spin.connect(self.spin_finished)
        self.worker.turn.connect(self.turn_finished)
        self.worker.result.connect(self.finished)
        self.worker.guide.connect(self.aim_finished)
        self.worker.balls.connect(self.balls_finished)
        self.worker.motion.connect(self.motion_finished)
        self.worker.inventory.connect(self.inventory_finished)
        self.worker.finished.connect(self.released)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.start()

    def spin_finished(self,reading):
        if not self.current_result():return
        w=self.tracker.overlay
        if (self.tracker.handle!=self.start_handle or w.table_rect!=self.start_rect
                or time.monotonic()-self.start_time>.8):return
        w.planner.physics.spin_guide.observe(reading,self.guide_scale,
            (self.start_handle,tuple(self.start_rect.getRect())))

    def stick_finished(self,reading):
        if not self.current_result():return
        w=self.tracker.overlay;p=w.planner
        if (self.tracker.hidden or w.scanner.busy or w.alignment.busy or w.edit_mode
                or self.tracker.handle!=self.start_handle or w.table_rect!=self.start_rect
                or p.revision!=self.start_revision or p.stale or time.monotonic()-self.start_time>.5):return
        p.physics.pull.observe_stick(reading,self.start_time,self.start_session)

    def turn_finished(self,reading):
        if not self.current_result():return
        w=self.tracker.overlay;p=w.planner
        if (self.tracker.hidden or w.scanner.busy or w.alignment.busy
                or w.edit_mode or self.tracker.handle!=self.start_handle or w.table_rect!=self.start_rect
                or p.revision!=self.start_revision or time.monotonic()-self.start_time>.8):return
        if self.start_session is not None:
            p.physics.pull.observe_turn(reading,self.start_session,self.start_time)
        elif p.auto_scan.isChecked():
            previous=self.player_turn.player
            fresh=self.player_turn.observe(reading,self.start_time)
            practice=p.scan_scope.currentIndex()==0
            practice_turn=(practice and self.player_turn.readable and self.player_turn.player in (0,1)
                           and previous!=self.player_turn.player)
            if (fresh and not practice) or practice_turn:
                keep_map=practice_turn and p.scanned and not p.stale and p.cue is not None
                live=(p.live_aim,p.live_contact,p.live_at,p.live_once,p.live_measurement,p.live_ray_origin)
                p.auto_target.turn_changed();p.inventory_pending=None
                if keep_map:p.live_aim,p.live_contact,p.live_at,p.live_once,p.live_measurement,p.live_ray_origin=live
                else:p.invalidate()
                self.reset_balls();self.last_fit=0
                p.info.setText(f'Player {self.player_turn.player+1} turn — '+
                              ('positions kept; checking the player’s ball group.' if keep_map else
                               'checking alignment and waiting for stationary balls…'))
            elif not self.scan_allowed():
                self.reset_balls()
                if self.player_turn.player==1 and self.player_turn.readable and not p.stale:p.invalidate()
                p.info.setText('Waiting for Player 1’s timer before refreshing.' if reading is not None else 'Player timer unreadable — automatic refresh is waiting.')

    def reset_balls(self):
        self.settle.reset(); self.ball_ids = None;self.departure_frames=0
        self.recent_scan_cue=None

    def motion_finished(self, departed):
        if not self.current_result():return
        w,tracker=self.tracker.overlay,self.tracker;p=w.planner
        if (departed is None or p.physics.pull.active or p.physics.pull.placing or w.scanner.busy or w.alignment.busy or w.edit_mode or tracker.hidden
                or p.stale or not p.auto_scan.isChecked() or not self.scan_allowed() or tracker.handle!=self.start_handle
                or w.table_rect!=self.start_rect or time.monotonic()-self.start_time>1.5):
            self.departure_frames=0;return
        self.departure_frames=self.departure_frames+1 if departed else 0
        if self.departure_frames>=2:
            if p.last_preview and time.monotonic()-p.last_preview['at']<2:
                print('SHOT_PREVIEW '+json.dumps(p.last_preview))
            p.invalidate();self.reset_balls()
            p.info.setText('Ball left its mapped position — waiting for the shot to settle…')

    def inventory_finished(self, rows):
        if not self.current_result():return
        w=self.tracker.overlay
        if (not rows or w.planner.physics.pull.active or w.planner.physics.pull.blocked or w.planner.physics.pull.placing or self.tracker.hidden or w.scanner.busy or w.alignment.busy
                or self.tracker.handle!=self.start_handle or w.table_rect!=self.start_rect):return
        w.planner.accept_inventory(rows)
        if self.ball_ids is not None:
            self.ball_ids.resolve_inventory(w.planner.missing_numbers)

    def balls_finished(self, reading):
        if not self.current_result():return
        w,tracker = self.tracker.overlay,self.tracker
        p = w.planner
        if (p.physics.pull.active or p.physics.pull.blocked or p.physics.pull.placing or w.scanner.busy or w.alignment.busy or w.edit_mode or tracker.hidden
                or not p.auto_scan.isChecked() or not self.scan_allowed() or QtWidgets.QApplication.activeModalWidget() or tracker.handle != self.start_handle
                or w.table_rect != self.start_rect or time.monotonic()-self.start_time > 1.5):
            self.reset_balls(); return
        if reading is None or not reading.centers or len(reading.centers) > 16:
            self.settle.stable = 0; self.settle.anchor = None
            return
        # Diagnostics must reflect automatic scans too. An old manual
        # scan cannot explain a current hand/identity failure.
        worker=self.worker
        if worker is not None and getattr(worker,'rgb',None) is not None and worker.scan:
            xx,yy,ww,hh=worker.scan
            w.scanner.last_scan_pixels=worker.rgb[yy:yy+hh,xx:xx+ww].copy()
            w.scanner.last_scan_map=dict(centers=reading.centers,radius=reading.radius,cue=reading.cue,
                identities=[dict(candidates=v.candidates,number=v.number,confidence=v.confidence) for v in reading.identities],
                source='automatic',at=time.time())
        if reading.cue is not None and not getattr(reading,'cue_from_hint',False):
            self.recent_scan_cue=(reading.centers[reading.cue],self.start_time,
                                  QtCore.QRectF(self.start_rect),self.start_handle)
        sx,sy = self.guide_scale; x,y = self.guide_origin
        centers = [((x+a)/sx,(y+b)/sy) for a,b in reading.centers]
        radius = reading.radius*(1/sx+1/sy)/2
        if self.ball_ids is None: self.ball_ids = copy.deepcopy(p.identities)
        if self.settle.baseline is None:
            # The shot may finish while another app covers the table, or before
            # the first Play capture. Compare with the map the user last saw.
            self.settle.baseline = ([p.cue] if p.cue else [])+([p.target] if p.target else [])+list(p.obstacles)
        # Losing focus resets the watcher, but may leave the map awaiting a
        # scan. Recheck stability even if the balls match the old map again.
        if (p.stale or not p.scanned) and not self.settle.active:
            self.settle.active=True; self.settle.anchor=None; self.settle.stable=0
        state = self.settle.observe(centers,radius,time.monotonic(),allow_additions=p.cue is None)
        if state is not None:
            self.ball_ids.update(centers,reading.identities,radius)
        if state == 'moving' and not p.stale:
            if p.last_preview and time.monotonic()-p.last_preview['at']<2:
                print('SHOT_PREVIEW '+json.dumps(p.last_preview))
            p.invalidate()
            p.info.setText('Balls moving — waiting for them to settle…')
        elif state in ('settled','added'):
            # Reuse the calibrated rectangle and the user's radius. Background
            # scanning cannot rebind the window, steal focus or enter Edit.
            auto_radius = p.auto_radius.isChecked()
            live = (p.live_aim,p.live_contact,p.live_at,p.live_once,p.live_measurement,p.live_ray_origin)
            p.auto_radius.setChecked(False)
            p.accept_scan(centers,reading.cue,p.radius.value(),time.monotonic()-self.start_time,
                          [b.identity for b in self.ball_ids.balls],automatic=True)
            p.auto_radius.setChecked(auto_radius)
            if state == 'added':
                p.live_aim,p.live_contact,p.live_at,p.live_once,p.live_measurement,p.live_ray_origin=live
                p.update_match();w.update()
            print('SHOT_SETTLED '+json.dumps({'balls':[(b.center,b.identity.number) for b in p.identities.balls]}))

    def request_aim(self):
        p = self.tracker.overlay.planner
        if p.cue is None or p.stale:
            p.aim_status.setText('Scan the stationary balls first, then read the game aim.')
            return
        self.requested = True
        self.last = 0
        p.aim_status.setText('Reading the game’s white guideline…')

    def aim_finished(self, reading):
        if not self.current_result():return
        w, tracker = self.tracker.overlay, self.tracker
        p = w.planner
        guards=((p.physics.pull.active or p.physics.pull.blocked,'Pull in progress'),
                (p.physics.pull.placing,'Cue placement in progress'),
                (w.scanner.busy or w.alignment.busy,'Scan or alignment in progress'),
                (tracker.hidden or not w.locked,'Game hidden or table unlocked'),
                (tracker.handle!=self.start_handle or w.table_rect!=self.start_rect,'Game/table changed'),
                (p.cue!=self.start_cue or p.revision!=self.start_revision or p.stale,'Ball map changed'),
                (time.monotonic()-self.start_time>.8,'Aim reading expired'))
        for blocked,reason in guards:
            if blocked:self.cue_ray_center.reset();self.last_aim_state=reason;return
        p.physics.pull.observe_hand(reading.placement_hand if reading is not None else None,
                                    p.cue,self.start_time)
        aim = None
        if reading is not None and reading.cue is not None:
            sx,sy=self.guide_scale;x,y=self.guide_origin
            corrected=((reading.cue[0]+x)/sx,(reading.cue[1]+y)/sy)
            tracked=p.identities.nearest(p.cue,p.radius.value())
            previous=self.cue_recovery
            matches=(previous is not None and previous[2]==p.cue and time.monotonic()-previous[1]<=1
                    and ((previous[0][0]-corrected[0])**2+(previous[0][1]-corrected[1])**2)**.5<=p.radius.value()*.3)
            count=previous[3]+1 if matches else 1
            self.cue_recovery=(corrected,time.monotonic(),p.cue,count)
            # A manual number assignment is not a permanent position lock.
            # Require one extra matching body + connected-line observation
            # before recentering it; retain its manually chosen identity.
            needed=3 if tracked and tracked.manual else 2
            if count<needed:
                p.accept_aim(None)
                self.last_aim_state=f'Confirming visible cue center ({count}/{needed})'
                p.aim_status.setText(self.last_aim_state)
                if not p.follow.isChecked():self.requested=True
                return
            self.cue_recovery=None
            if tracked:tracked.center=corrected
            p.cue=corrected;p.changed()
            if p.target is not None:p.find_routes()
        else:self.cue_recovery=None
        if reading is not None:
            dx,dy = reading.direction
            sx,sy = self.guide_scale
            aim = (p.cue[0]+dx*1000/sx,p.cue[1]+dy*1000/sy)
        contact=None
        measurement=None
        if reading is not None:
            x,y=self.guide_origin
            measurement=dict(direction=(reading.direction[0]/sx,reading.direction[1]/sy),
                origin=None,contact=None,object_direction=None)
        if reading is not None and reading.contact is not None:
            x,y=self.guide_origin
            contact=((reading.contact[0]+x)/sx,(reading.contact[1]+y)/sy)
            measurement['contact']=contact
            if getattr(reading,'object_direction',None) is not None:
                measurement['object_direction']=(reading.object_direction[0]/sx,reading.object_direction[1]/sy)
            if getattr(reading,'object_center',None) is not None and getattr(reading,'object_direction',None) is not None:
                center=((reading.object_center[0]+x)/sx,(reading.object_center[1]+y)/sy)
                direction=(reading.object_direction[0]/sx,reading.object_direction[1]/sy)
                size=(direction[0]**2+direction[1]**2)**.5
                corrected=tuple(center[i]-2*p.radius.value()*direction[i]/size for i in (0,1))
                if ((corrected[0]-contact[0])**2+(corrected[1]-contact[1])**2)**.5<=p.radius.value()*.5:
                    contact=corrected  # Match mapped radius to the measured outgoing normal.
        p.live_frame_at=self.start_time
        ray_origin=None
        if reading is not None and getattr(reading,'ray_origin',None) is not None:
            x,y=self.guide_origin
            ray_origin=((reading.ray_origin[0]+x)/sx,(reading.ray_origin[1]+y)/sy)
        if measurement is not None:measurement['origin']=ray_origin
        center=self.cue_ray_center.observe(
            (tracker.handle,tuple(w.table_rect.getRect()),p.revision,self.player_turn.player),
            self.start_time,p.cue,p.radius.value(),ray_origin,
            measurement['direction'] if measurement else None,
            bool(reading and reading.ray_refined))
        if measurement is not None:
            measurement.update(ray_refined=reading.ray_refined,
                               cue_center_ray_count=len(self.cue_ray_center.samples))
        if center is not None and ((center[0]-p.cue[0])**2+(center[1]-p.cue[1])**2)**.5<=p.radius.value()*.005:
            self.cue_ray_center.reset();center=None
        if center is not None:
            tracked=p.identities.nearest(p.cue,p.radius.value())
            if tracked:tracked.center=center
            p.cue=center;p.changed();self.cue_ray_center.reset()
            if p.target is not None:p.find_routes()
            aim=(center[0]+reading.direction[0]*1000/sx,center[1]+reading.direction[1]*1000/sy)
            # Keep the independently measured line intercept, using the
            # intersection only to locate its starting point along that ray.
            dx,dy=measurement['direction'];length=dx*dx+dy*dy
            step=((center[0]-ray_origin[0])*dx+(center[1]-ray_origin[1])*dy)/length
            ray_origin=(ray_origin[0]+step*dx,ray_origin[1]+step*dy)
            measurement.update(origin=ray_origin,cue_center_from_distinct_rays=center)
        p.accept_aim(aim,contact,precise=bool(reading and reading.precise_direction),ray_origin=ray_origin,measurement=measurement)
        self.last_aim_state='Ready' if aim is not None else 'No connected guideline found at the cue'

    def released(self):
        # An older job's queued finish must not erase a newer active worker.
        if self.sender() is self.worker:
            self.last_completed=time.monotonic()
            if self.worker.fit:
                self.last_frame_check=dict(at=time.time(),error=self.worker.error,
                    prior_supplied=self.worker.prior_frame is not None,
                    identities_supplied=self.worker.known_identity is not None,
                    physical_found=self.worker.physical_frame is not None,
                    exact_found=self.worker.exact_frame is not None,
                    source=self.worker.frame_source,quality=getattr(self.worker,'frame_quality',None))
            self.worker = None

    def finished(self, raw):
        if not self.current_result():return
        w, tracker = self.tracker.overlay, self.tracker
        lucky=getattr(self.worker,'lucky_reading',None)
        if lucky is not None:
            if (tracker.hidden or tracker.handle!=self.start_handle or w.scanner.busy
                    or w.alignment.busy or w.edit_mode or self.mouse_busy()
                    or time.monotonic()-self.start_time>1.5):return
            from lucky_shot_ui import accept
            detected=logical_rect(raw,self.size,self.geometry)
            previous=getattr(self,'lucky_pending',None)
            points=lucky.balls.centers
            self.lucky_pending=(raw,points,time.monotonic())
            if (previous is None or time.monotonic()-previous[2]>2
                    or max(abs(a-b) for a,b in zip(previous[0],raw))>2
                    or len(previous[1])!=len(points)
                    or any(min((sum((a-b)**2 for a,b in zip(point,old)) for old in previous[1]),default=1e9)>1.5**2 for point in points)):
                if w.planner.lucky is not None:
                    w.planner.lucky['balls']=[];w.planner.cue=None;w.planner.obstacles=[]
                    w.planner.info.setText('Lucky Shot: waiting for stationary balls.');w.update()
                return
            if max(abs(a-b) for a,b in zip(detected.getRect(),w.table_rect.getRect()))>=1:
                origin=w.pos()
                tracker.remap(detected,detected)
                if w.pos()!=origin:
                    self.lucky_pending=None
                    return  # Fresh pixels must use the expanded overlay origin.
            accept(w.planner,lucky,self.geometry.width()/self.size.width(),self.geometry.height()/self.size.height())
            return
        if getattr(self.worker,'lucky_checked',False) and w.planner.lucky is not None:
            from lucky_shot_ui import leave
            leave(w.planner);self.lucky_pending=None
        if (raw is None or w.planner.physics.pull.active or w.planner.physics.pull.blocked or w.planner.physics.pull.placing or w.scanner.busy or w.alignment.busy or not w.locked
                or (w.planner.auto_scan.isChecked() and not self.scan_allowed())
                or tracker.hidden or tracker.handle != self.start_handle
                or w.table_rect != self.start_rect or self.mouse_busy()):
            self.pending = None
            return
        detected = logical_rect(raw, self.size, self.geometry)
        # A different table/window must never replace the bound game.
        center = tracker.desktop_point(detected.center())
        bounds = tracker.rect(tracker.handle)
        if not bounds or not (bounds[0] <= center[0] <= bounds[0]+bounds[2] and
                              bounds[1] <= center[1] <= bounds[1]+bounds[3]): return
        fitted = w.alignment.corrected(detected)
        difference = max(abs(a-b) for a,b in zip(fitted.getRect(), w.table_rect.getRect()))
        if difference < 3:
            physical=getattr(self.worker,'physical_frame',None)
            if physical is not None:
                from trajectory import Table
                sx=self.geometry.width()/self.size.width();sy=self.geometry.height()/self.size.height()
                if abs(sx/sy-1)<.001:
                    artwork_frame=Table(physical.left*sx,physical.top*sy,
                        physical.right*sx,physical.bottom*sy,physical.radius*(sx+sy)/2)
                    w.planner.physics.observe_frame(artwork_frame)
                    exact=getattr(self.worker,'exact_frame',None)
                    if exact is not None:
                        data,centers,cue=exact
                        w.planner.physics.observe_exact(data,[(a*sx,b*sy) for a,b in centers],cue,
                                                        artwork_frame=artwork_frame,
                                                        frame_source=getattr(self.worker,'frame_source','rails'))
            self.pending = None
            return
        # Require two stable observations; a transient/partially covered table
        # cannot move the map. No ball positions are inferred in this watcher.
        if self.pending is None or max(abs(a-b) for a,b in zip(fitted.getRect(), self.pending.getRect())) > 2:
            self.pending = fitted
            return
        self.pending = None
        tracker.remap(fitted, detected)
