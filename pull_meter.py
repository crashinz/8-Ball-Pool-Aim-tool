"""Visible cue pull with an explicitly labeled mouse estimate fallback.

Never injects input. Percent measures the fraction of a calibrated full pull;
it is not a direct reading of the game engine or a validated launch speed.
"""
import math
import time
import copy
from PyQt5 import QtCore,QtGui,QtWidgets
from turn_detection import TurnResetWatch
from cue_stick import VisiblePull
from trajectory import aim_error
from power_spin import power_text


def green_alignment(cue, aim, ghost, radius):
    """Direction agreement, not a claim that power, spin or the pot is safe."""
    if any(p is None or len(p)!=2 or not all(math.isfinite(v) for v in p)
           for p in (cue,aim,ghost)) or not math.isfinite(radius) or radius<=0:
        return 'Aim unconfirmed',False
    distance=math.dist(cue,ghost)
    if distance<radius or math.dist(cue,aim)<radius:return 'Aim unconfirmed',False
    error=aim_error(cue,aim,ghost)
    # Limit both angular error and sideways displacement at first contact.
    # Scaling this tolerance with ball size preserves it across displays.
    tolerance=min(.18,math.degrees(math.atan2(.04*radius,distance)))
    if abs(error)<=tolerance:return 'Aim matched · green direction',True
    direction='clockwise' if error>0 else 'counterclockwise'
    return f'Aim off · {direction} {abs(error):.2f}°',False


class PullTracker:
    def __init__(self):self.reset()
    def reset(self):
        self.active=False;self.start=None;self.distance=0.;self.peak=0.;self.width=1.
        self.axis=None;self.raw_distance=0.;self.previous_projection=0.;self.limit=None
        self.last_motion_at=0.
    def begin(self,point,width,backward=None,span=0):
        self.active=True;self.start=point;self.distance=0.;self.peak=0.;self.width=width
        self.raw_distance=0.;self.previous_projection=0.;self.limit=width*span if span>0 else None
        self.last_motion_at=time.monotonic()
        magnitude=math.hypot(*backward) if backward is not None else 0
        self.axis=tuple(v/magnitude for v in backward) if magnitude else None
    def move(self,point):
        if self.active:
            delta=(point[0]-self.start[0],point[1]-self.start[1])
            if self.axis is None:
                # Without a readable aim, establish the pull direction once,
                # after a small dead zone. Never reverse it on return travel.
                magnitude=math.hypot(*delta)
                if magnitude<4:return
                self.axis=tuple(v/magnitude for v in delta)
            projection=sum(d*a for d,a in zip(delta,self.axis))
            if abs(projection-self.previous_projection)>.5:self.last_motion_at=time.monotonic()
            self.raw_distance=max(0.,projection)
            if self.limit is None:
                self.distance=self.raw_distance
            else:
                # The game acts like a slider clamped at BOTH endpoints.
                # Extra travel beyond full pull is discarded: reversing must
                # reduce power immediately, without unwinding that overshoot.
                self.distance=max(0.,min(self.limit,self.distance+projection-self.previous_projection))
            self.previous_projection=projection
            self.peak=max(self.peak,self.raw_distance)
    def percent(self,span):
        return max(0.,min(100.,100*self.distance/(self.width*span))) if span>0 else None


class PullMeter(QtCore.QObject):
    def __init__(self,physics,layout):
        super().__init__(physics);self.physics=physics;self.p=physics.planner;self.w=physics.overlay
        self.tracker=PullTracker();self.was_down=False;self.armed=False;self.sample=None
        self.visual=VisiblePull();self.visual_sample=None
        self.frozen_aim=None;self.frozen_contact=None;self.start_table=None;self.start_revision=None
        self.frozen_match=None;self.frozen_route_key=None
        self.frozen_spin_reading=None
        self.last_percent=None;self.last_until=0
        self.turn_watch=TurnResetWatch();self.session=0;self.blocked=False;self.interruption=''
        self.placing=False;self.placement_start=None;self.placement_distance=0.;self.hand_observation=None
        self.label=QtWidgets.QLabel('Live pull: switch to Play, then hold and pull back in the game.')
        self.label.setWordWrap(True);layout.addWidget(self.label)
        self.setup=QtWidgets.QGroupBox('One-time full-pull calibration')
        setup=QtWidgets.QVBoxLayout(self.setup)
        row=QtWidgets.QHBoxLayout();self.arm_button=QtWidgets.QPushButton('Measure full pull')
        self.use_button=QtWidgets.QPushButton('Use measured 100%');self.use_button.setEnabled(False)
        row.addWidget(self.arm_button);row.addWidget(self.use_button);setup.addLayout(row)
        self.hint=QtWidgets.QLabel('First time: Measure full pull. In practice, stop pulling as soon as the cue stops moving backward, then return until PULL reads 0 before releasing. Forward overshoot stays at 0; only backward travel sets the measured maximum. Use measured 100% after reaching the limit. A readable wooden cue also saves its visible full-pull range.')
        self.hint.setWordWrap(True);setup.addWidget(self.hint)
        self.arm_button.clicked.connect(self.arm);self.use_button.clicked.connect(self.use_sample)
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(30)

    @property
    def active(self):return self.tracker.active
    @property
    def shown(self):
        return not self.w.edit_mode and (self.practice_state() is not None or self.active or self.blocked or self.exact_percent is not None or
            (self.p.active and self.p.selected_route is not None and self.p.cue is not None))
    @property
    def exact_percent(self):
        reader=getattr(self.physics,'exact_power',None)
        return reader() if reader else None
    @property
    def mouse_percent(self):return self.tracker.percent(self.physics.profiles[self.physics.index].get('pull_span',0)) if self.active else None
    @property
    def visual_percent(self):
        span=self.physics.profiles[self.physics.index].get('visual_pull_span',0)
        return self.visual.percent(span,time.monotonic()) if self.active else None
    @property
    def percent(self):
        exact=self.exact_percent
        if exact is not None:return exact
        visual=self.visual_percent
        return visual if visual is not None else self.mouse_percent
    @property
    def source(self):return 'game companion' if self.exact_percent is not None else 'visible cue' if self.visual_percent is not None else 'mouse estimate'

    @property
    def target_ready(self):
        target,_=self.display_target()
        if target is None:return False
        exact=self.exact_percent
        if exact is not None:return abs(exact-target)<=.6
        value=self.visual_percent;now=time.monotonic()
        return (value is not None and abs(value-target)<=.6 and
                now-self.tracker.last_motion_at>=.18 and self.visual.stable(now))

    def target_percent(self):
        practice=self.practice_state()
        if practice is not None and practice['target'] is not None:return practice['target']
        recommended=getattr(self.physics,'recommended_power',lambda:None)()
        return self.physics.power.value() if recommended is None else recommended

    def display_target(self):
        practice=self.practice_state()
        if practice is not None:return practice['target'],'Target'
        recommended=getattr(self.physics,'recommended_power',lambda:None)()
        if recommended is not None:return recommended,'Recommended'
        if self.physics.source.currentIndex()==1:return self.physics.power.value(),'Manual preview'
        return None,None

    def practice_state(self):
        runner=getattr(self.p,'practice_runner',None)
        if runner is None:return None
        city=getattr(runner,'city_session',None)
        if city is not None and city.active and city.use_background:
            from background_meter import state
            return state(city.tab.meter_state,time.time())
        if not runner.running:return None
        from practice_meter import state
        return state(runner,self.exact_percent)

    def display_state(self):
        """Keep actual pull, requested target and uncertain fallback distinct."""
        value=self.visual_percent;target,label=self.display_target()
        exact=self.exact_percent
        if target is None:
            title=(f'Game power {exact:.1f}%' if exact is not None else
                   f'Measured pull {value:.1f}% · cue' if value is not None else
                   f'Mouse estimate ≈ {self.mouse_percent:.0f}%' if self.mouse_percent is not None else 'Power unmeasured')
            return title,'No checked power recommendation',False
        if exact is not None:
            ready=abs(exact-target)<=.6
            return f'Game power {exact:.1f}%',f'{label} {power_text(target)}% · '+('Power matched' if ready else 'Actual game value'),ready
        now=time.monotonic()
        ready=(value is not None and abs(value-target)<=.6 and
               now-self.tracker.last_motion_at>=.18 and self.visual.stable(now))
        if value is not None:
            title=f'Measured pull {value:.1f}% · cue'
            delta=target-value
            detail=('Power matched' if ready else
                    'Hold briefly for confirmation' if abs(delta)<=.6 else
                    f'Pull back {delta:.1f}% more' if delta>0 else f'Ease forward {-delta:.1f}%')
        elif self.mouse_percent is not None:
            title=f'Mouse estimate ≈ {self.mouse_percent:.0f}%'
            detail='Cue unreadable — target unconfirmed'
        else:
            title=f'Pull {self.tracker.distance:.0f} px · unmeasured'
            detail='Measure the full-pull range first'
        return title,f'{label} {power_text(target)}% · {detail}',ready

    def aim_state(self):
        if self.p.selected_route is None:return 'Aim: select a green route',False
        if getattr(self,'placing',False):return 'Place the cue ball before aiming',False
        if self.p.stale or self.p.cue is None:return 'Aim unconfirmed · refresh ball map',False
        if self.active:
            if self.frozen_route_key!=self.physics.route_key():return 'Aim unconfirmed · route changed',False
            return self.frozen_match or ('Aim unconfirmed · read game aim first',False)
        inputs=self.p.direction_inputs()
        if inputs is not None and inputs['source']=='exact-companion':
            return green_alignment(inputs['cue'],inputs['aim'],*self.p.route_contact(self.p.selected_route))
        if (self.p.live_aim is None or self.p.live_once
                or time.monotonic()-self.p.live_at>.9):
            return 'Aim unconfirmed · waiting for game line',False
        # live_precise marks the short-contact shaft refinement, not all
        # readable guides. Long white lines instead supply a fitted ray origin.
        # Requiring that short-shot flag rejected every ordinary long guide.
        origin=getattr(self.p,'live_ray_origin',None)
        fitted=(origin is not None and len(origin)==2 and
                all(math.isfinite(v) for v in origin))
        if not self.p.live_precise and not fitted:
            return 'Aim unclear · waiting for a fitted line',False
        ghost,radius=self.p.route_contact(self.p.selected_route)
        return green_alignment(self.p.cue,self.p.live_aim,ghost,radius)

    def observe_stick(self,reading,at,session=None):
        if session is not None:
            if self.active and session==self.session:self.visual.observe(reading,at)
        elif not self.active and not self.placing:
            self.visual.rest=(reading,at) if reading is not None else None

    def observe_hand(self,hand,center,at):
        self.hand_observation=(hand,center,at) if hand is not None else None

    def placement_press(self,xy):
        if math.dist(xy,self.p.cue)>max(14,self.p.radius.value()*2.5):return False
        hint=self.hand_observation
        # A press on the cue/hand is ambiguous without a recent clear body.
        # Latch placement for the whole drag, even after leaving the cue.
        return not (hint and hint[0] is False and 0<=time.monotonic()-hint[2]<.8
                    and math.dist(hint[1],self.p.cue)<self.p.radius.value()*.5)

    def pull_press_area(self):
        # The game also accepts pulls starting on a cushion. The fitted table
        # is the inner cloth boundary, not the complete mouse interaction area.
        # Keep this narrow so HUD controls and browser chrome remain excluded.
        margin=self.w.table_rect.width()*.055
        return self.w.table_rect.adjusted(-margin,-margin,margin,margin)

    def arm(self):
        if self.p.cue is None or self.p.stale:
            self.label.setText('Scan the stationary table first, then measure full pull.');return
        self.physics.enabled.setChecked(True)
        self.w.set_edit_mode(False)
        self.armed=True;self.sample=None;self.use_button.setEnabled(False)
        self.label.setText('Full-pull measurement armed. Enter Play and make one full pull in the game. Return forward before release to avoid a strong shot.')

    def use_sample(self):
        if self.sample is None:return
        index,span=self.sample
        if index!=self.physics.index:
            self.label.setText('Cue changed. Measure its full pull separately.');return
        self.physics.profiles[index]['pull_span']=span
        if self.visual_sample is not None:
            self.physics.profiles[index]['visual_pull_span']=self.visual_sample
        self.visual_sample=None
        self.sample=None;self.use_button.setEnabled(False)
        self.label.setText('Full-pull range saved. Next pull shows an estimated percentage and target mark.')
        self.physics.changed();self.w.save_config()

    def cancel(self):
        self.frozen_spin_reading=None
        self.tracker.reset();self.frozen_aim=None;self.frozen_contact=None;self.last_until=0
        self.frozen_match=None;self.frozen_route_key=None
        self.visual.reset();self.visual.rest=None
        self.turn_watch.reset()
        self.placing=False;self.placement_start=None;self.hand_observation=None

    def observe_turn(self,reading,session,at):
        if not self.active or session!=self.session:return
        if self.turn_watch.observe(reading,at):
            self.cancel();self.blocked=True;self.armed=False;self.sample=None
            self.use_button.setEnabled(False)
            self.interruption='Turn changed — release the mouse before pulling again.'
            self.label.setText(self.interruption)
            self.p.live_aim=None;self.p.live_contact=None;self.p.live_once=False
            self.p.last_preview=None
            self.physics.result=None;self.physics.result_key=None
            self.w.update()

    def tick(self):
        # Refresh idle agreement too, including expiry without a new reading.
        display=(self.shown,self.active,self.blocked,self.aim_state())
        if display!=getattr(self,'_last_display',None):
            self._last_display=display
            self.w.update_input_region();self.w.update()
        if not hasattr(self.w,'game_window'):return
        game=self.w.game_window;user=game.user
        if not user:return
        down=bool(user.GetAsyncKeyState(1)&0x8000)
        point=self.w.mapFromGlobal(QtGui.QCursor.pos());xy=(point.x(),point.y())
        if self.placing:
            self.placement_distance=max(self.placement_distance,math.dist(xy,self.placement_start))
            if not down:
                self.placing=False;self.hand_observation=None
                if self.placement_distance>self.p.radius.value():self.p.invalidate()
                self.label.setText('Cue placed — waiting for a readable aim.')
                self.w.update()
            self.was_down=down;return
        if self.blocked:
            if not down:
                self.blocked=False;self.w.update()
            self.was_down=down;return
        foreground=user.GetForegroundWindow()==game.handle
        valid=(foreground and not game.hidden and self.w.isVisible() and not self.w.edit_mode and
               self.w.locked and self.p.active and not self.p.stale and self.p.cue is not None and
               not self.w.scanner.busy and not self.w.alignment.busy and
               self.physics.enabled.isChecked())
        if not valid:
            if self.active:self.cancel();self.w.update()
            self.was_down=down;return
        if down and not self.was_down and self.pull_press_area().contains(QtCore.QPointF(*xy)):
            if self.placement_press(xy):
                self.cancel();self.placing=True;self.placement_start=xy;self.placement_distance=0.
                self.label.setText('Moving cue ball — power is not measured during placement.')
                self.was_down=True;self.w.update();return
            self.session+=1;self.turn_watch.reset();self.interruption=''
            self.frozen_aim=self.p.live_aim if self.p.live_aim is not None else self.p.aim
            self.frozen_contact=self.p.live_contact
            self.frozen_spin_reading=copy.deepcopy(self.physics.spin_guide.current())
            self.frozen_match=self.aim_state();self.frozen_route_key=self.physics.route_key()
            backward=(self.p.cue[0]-self.frozen_aim[0],self.p.cue[1]-self.frozen_aim[1]) if self.frozen_aim is not None else None
            span=self.physics.profiles[self.physics.index].get('pull_span',0)
            self.tracker.begin(xy,self.w.table_rect.width(),backward,span)
            direction=tuple(-v for v in self.tracker.axis) if self.tracker.axis is not None else (0.,0.)
            self.visual.begin(direction,time.monotonic());self.visual_sample=None
            self.start_table=QtCore.QRectF(self.w.table_rect);self.start_revision=self.p.revision
            self.start_index=self.physics.index
        if self.active:
            if self.start_table!=self.w.table_rect or self.start_revision!=self.p.revision or self.start_index!=self.physics.index:
                self.cancel();self.was_down=down;return
            self.tracker.move(xy)
            value=self.percent;target=self.target_percent()
            title,detail,_=self.display_state()
            self.label.setText(title+'\n'+detail)
            if not down:
                if self.armed:
                    if self.tracker.peak>=max(30,self.tracker.width*.04):
                        self.sample=(self.physics.index,self.tracker.peak/self.tracker.width)
                        if self.visual.baseline is not None and self.visual.peak>.04:self.visual_sample=self.visual.peak
                        self.use_button.setEnabled(True)
                        self.label.setText(f'Measured maximum drag: {self.tracker.peak:.0f} px. Use measured 100% only if that reached the game’s full power.')
                    else:self.label.setText('Pull was too short to establish full power. Measure again in practice.')
                    self.armed=False
                self.last_percent=value;self.last_until=time.monotonic()+2
                if self.p.last_preview:
                    self.p.last_preview['at']=time.monotonic()
                    self.p.last_preview['measured_pull_percent']=value
                    self.p.last_preview['measured_pull_pixels']=self.tracker.distance
                    self.p.last_preview['power_source']=self.source
                    self.p.last_preview['mouse_pull_percent']=self.mouse_percent
                    self.p.last_preview['visible_pull_widths']=self.visual.delta
                self.tracker.active=False;self.frozen_aim=None;self.frozen_contact=None
                self.frozen_spin_reading=None
                self.frozen_match=None;self.frozen_route_key=None
            self.w.update()
        self.was_down=down

    def display_rect(self):
        table=self.w.table_rect
        # Keep the whole meter below the pockets and outer bottom rail. Do not
        # clamp it back onto the cloth when the table is near the screen edge.
        width=min(440,table.width()-24)
        gap=max(self.w.pocket_radius+12,table.width()*.055)
        height=94 if self.practice_state() is not None or self.active or self.blocked or self.exact_percent is not None else 58
        return QtCore.QRectF(table.center().x()-width/2,table.bottom()+gap,width,height)

    def paint(self,painter):
        if not self.shown:return
        value=self.percent;target,_=self.display_target()
        painter.save();font=painter.font();font.setPixelSize(16);font.setBold(True);painter.setFont(font)
        box=self.display_rect()
        painter.fillRect(box,QtGui.QColor(15,25,34,238));painter.setPen(QtGui.QColor('#fff2ab'))
        practice=self.practice_state()
        if practice is not None:
            for i,key in enumerate(('title','detail','status')):
                font.setPixelSize(16 if i==0 else 13);font.setBold(i==0);painter.setFont(font)
                painter.drawText(QtCore.QRectF(box.left()+7,box.top()+2+24*i,box.width()-14,24),QtCore.Qt.AlignVCenter,
                    painter.fontMetrics().elidedText(practice[key],QtCore.Qt.ElideRight,int(box.width()-14)))
            bar=QtCore.QRectF(box.left()+8,box.bottom()-15,box.width()-16,8)
            painter.fillRect(bar,QtGui.QColor('#536270'))
            if practice['power'] is not None:
                fill=QtCore.QRectF(bar);fill.setWidth(bar.width()*max(0,min(100,practice['power']))/100)
                painter.fillRect(fill,QtGui.QColor('#68e2ff'))
            if practice['target'] is not None:
                painter.setPen(QtGui.QPen(QtGui.QColor('#ff5264'),3))
                x=bar.left()+bar.width()*practice['target']/100
                painter.drawLine(QtCore.QPointF(x,bar.top()-3),QtCore.QPointF(x,bar.bottom()+3))
            painter.restore();return
        if self.blocked:
            painter.drawText(box.adjusted(7,1,-7,-1),QtCore.Qt.AlignVCenter|QtCore.Qt.TextWordWrap,self.interruption)
            painter.restore();return
        if not self.active and self.exact_percent is None:
            aim_text,matched=self.aim_state()
            painter.setPen(QtGui.QColor('#76ff91' if matched else '#ffd078'))
            painter.drawText(QtCore.QRectF(box.left()+7,box.top()+3,box.width()-14,25),QtCore.Qt.AlignVCenter,
                             painter.fontMetrics().elidedText(aim_text,QtCore.Qt.ElideRight,int(box.width()-14)))
            font.setPixelSize(13);font.setBold(False);painter.setFont(font)
            painter.setPen(QtGui.QColor('#ffffff'))
            painter.drawText(QtCore.QRectF(box.left()+7,box.top()+29,box.width()-14,24),QtCore.Qt.AlignVCenter,
                             'Match the green direction first. Power appears during pull.')
            painter.restore();return
        title,detail,ready=self.display_state()
        painter.setPen(QtGui.QColor('#76ff91' if ready else '#68e2ff' if self.visual_percent is not None else '#ffd078'))
        painter.drawText(QtCore.QRectF(box.left()+7,box.top()+2,box.width()-14,25),QtCore.Qt.AlignVCenter,title)
        font.setPixelSize(13);font.setBold(False);painter.setFont(font)
        painter.setPen(QtGui.QColor('#ffffff'))
        painter.drawText(QtCore.QRectF(box.left()+7,box.top()+27,box.width()-14,22),QtCore.Qt.AlignVCenter,detail)
        aim_text,matched=self.aim_state()
        painter.setPen(QtGui.QColor('#76ff91' if matched else '#ffd078'))
        painter.drawText(QtCore.QRectF(box.left()+7,box.top()+49,box.width()-14,23),QtCore.Qt.AlignVCenter,
                         painter.fontMetrics().elidedText(aim_text,QtCore.Qt.ElideRight,int(box.width()-14)))
        bar=QtCore.QRectF(box.left()+8,box.bottom()-15,box.width()-16,8)
        painter.fillRect(bar,QtGui.QColor('#536270'))
        if value is not None:
            fill=QtCore.QRectF(bar);fill.setWidth(bar.width()*value/100)
            painter.fillRect(fill,QtGui.QColor('#76ff91' if ready else '#68e2ff' if self.visual_percent is not None else '#ffd078'))
        if target is not None:
            painter.setPen(QtGui.QPen(QtGui.QColor('#ff5264'),3))
            x=bar.left()+bar.width()*target/100;painter.drawLine(QtCore.QPointF(x,bar.top()-3),QtCore.QPointF(x,bar.bottom()+3))
        painter.restore()

    def shutdown(self):self.timer.stop();self.cancel()
