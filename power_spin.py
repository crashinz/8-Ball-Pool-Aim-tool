"""Fast shot controls and persistent per-cue calibration, in a movable window."""
import copy
import math
import time
from PyQt5 import QtCore, QtGui, QtWidgets
from shot_physics import default_profile, clean_profile, simulate, recommend, calibrate_distance
from trajectory import trace, sub, unit, length, dot


def power_text(value):
    """Display tenths without changing the power used by the shot calculation."""
    return f'{value:.1f}'.rstrip('0').rstrip('.')


def spin_description(side,top):
    parts=[]
    if side:parts.append(f'{abs(side)*100:.0f}% '+('right spin' if side>0 else 'left spin'))
    if top:parts.append(f'{abs(top)*100:.0f}% '+('topspin' if top>0 else 'backspin'))
    return ' / '.join(parts) or 'center / no spin'


class SpinDisk(QtWidgets.QWidget):
    changed=QtCore.pyqtSignal()
    def __init__(self):
        super().__init__();self.side=0.;self.top=0.;self.setFixedSize(150,150)
        self.setToolTip('Click or drag the red dot. Top = follow; bottom = backspin. Match this dot in the game.')
    def set_spin(self,side,top):
        n=max(1,math.hypot(side,top));self.side=side/n;self.top=top/n
        self.update();self.changed.emit()
    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:self.set_spin((event.x()-75)/58,(75-event.y())/58)
    def mouseMoveEvent(self,event):
        if event.buttons()&QtCore.Qt.LeftButton:self.mousePressEventProxy(event)
    def mousePressEventProxy(self,event):self.set_spin((event.x()-75)/58,(75-event.y())/58)
    def paintEvent(self,event):
        p=QtGui.QPainter(self);p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setBrush(QtGui.QColor('#eeeeea'));p.setPen(QtGui.QPen(QtGui.QColor('#9caab5'),2));p.drawEllipse(12,12,126,126)
        p.setPen(QtGui.QPen(QtGui.QColor('#aab1b5'),1,QtCore.Qt.DashLine));p.drawLine(17,75,133,75);p.drawLine(75,17,75,133)
        p.setPen(QtCore.Qt.NoPen);p.setBrush(QtGui.QColor('#ed3a42'))
        p.drawEllipse(QtCore.QPointF(75+58*self.side,75-58*self.top),9,9)


class PhysicsWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,object)
    def __init__(self,key,args,search=False,parent=None):
        super().__init__(parent);self.key=key;self.args=args;self.search=search
    def run(self):
        try:
            if self.search:
                if self.args.get('legal_targets'):
                    from physical_target import search
                    result=search(self.args,self.args['legal_targets'],cancel=self.isInterruptionRequested)
                elif self.args.get('engine_reference'):
                    from route_power import recommend as engine_recommend
                    started=time.monotonic()
                    fallback=self.args.get('physical_fallback',False) and self.args.get('input_source')=='exact-route'
                    spin_options=self.args.get('spin_options',())
                    result=engine_recommend(**self.args,cancel=self.isInterruptionRequested,budget=2. if spin_options else 3. if fallback else 6.)
                    if fallback and result.get('unavailable') and not self.isInterruptionRequested():
                        from physical_routes import search
                        candidate=search({k:v for k,v in self.args.items() if k not in ('target','pocket','route_points','route_banks','physical_fallback','spin_options')},
                            self.args['target'],preferred=self.args['pocket'],cancel=self.isInterruptionRequested,
                            budget=max(0.,(4. if spin_options else 6.)-(time.monotonic()-started)))
                        if not candidate.get('unavailable'):result=candidate
                    if spin_options and result.get('unavailable') and not self.isInterruptionRequested():
                        from spin_route_power import recommend as spin_recommend
                        candidate=spin_recommend({k:v for k,v in self.args.items() if k not in ('target','pocket','route_points','route_banks','physical_fallback','spin_options')},
                            self.args['target'],self.args['pocket'],self.args['route_points'],self.args['route_banks'],spin_options,
                            budget=max(0.,6.-(time.monotonic()-started)),cancel=self.isInterruptionRequested)
                        if not candidate.get('unavailable'):result=candidate
                else:result=recommend(**self.args,cancel=self.isInterruptionRequested)
            elif self.args.get('clear_roll_only'):
                from clear_roll_preview import preview
                result=preview({k:v for k,v in self.args.items() if k!='clear_roll_only'})
            elif self.args.get('engine_reference'):
                from engine_preview import preview
                result=preview(self.args,cancel=self.isInterruptionRequested)
            elif self.args['profile'].get('cushion_model')=='september26':
                from clear_roll_preview import preview
                result=preview(self.args)
            else:result=simulate(**self.args)
        except Exception as ex:result=str(ex)
        self.ready.emit(self.key,result)


class PowerSpin(QtCore.QObject):
    def __init__(self,planner,layout):
        super().__init__(planner);self.planner=planner;self.overlay=planner.overlay
        from rail_artwork import StableFrame
        self.precision_frame=StableFrame()
        from exact_measurements import Binding
        self.exact_binding=Binding();self.exact_record=None;self.exact_read_at=0.;self.exact_read_reason="Waiting for companion"
        self.profiles=[default_profile()];self.index=0;self.result=None;self.result_key=None
        self.result_args=None;self.result_context=None;self.result_at=0.;self.result_session=None
        self.worker=None;self.search_worker=None;self.loading=False;self.calibration=None
        self.auto_key=None;self.applying_suggestion=False;self.search_automatic=False
        self.spin_retry_key=None
        self.manual_override=None;self.restoring=False
        row=QtWidgets.QHBoxLayout()
        self.enabled=QtWidgets.QCheckBox('Power / spin preview (estimate)')
        self.button=QtWidgets.QPushButton('Power, spin & cue…')
        row.addWidget(self.enabled);row.addWidget(self.button);layout.addLayout(row)
        self.summary=QtWidgets.QLabel('Power preview off — geometric lines only')
        self.summary.setWordWrap(True);layout.addWidget(self.summary)
        self.route_power=QtWidgets.QLabel('Green route: direction only; no checked power yet.')
        self.route_power.setWordWrap(True);layout.addWidget(self.route_power)
        from aim import CONFIG_FILE
        from pathlib import Path
        from shot_review_ui import ShotReview
        self.shot_review=ShotReview(self,layout,Path(CONFIG_FILE).parent)
        self.dialog=QtWidgets.QDialog(self.overlay,QtCore.Qt.Tool|QtCore.Qt.WindowTitleHint|
                                     QtCore.Qt.WindowCloseButtonHint|QtCore.Qt.WindowStaysOnTopHint)
        self.dialog.setWindowTitle('Power, spin & cue — estimated physics');self.dialog.setModal(False)
        self.dialog.setAttribute(QtCore.Qt.WA_QuitOnClose,False)
        self.dialog.setMinimumWidth(780)
        outer=QtWidgets.QHBoxLayout(self.dialog)
        content=QtWidgets.QWidget();content.setMinimumWidth(420)
        body=QtWidgets.QVBoxLayout(content);outer.addWidget(content,3)
        row=QtWidgets.QHBoxLayout();self.cues=QtWidgets.QComboBox();row.addWidget(self.cues,1)
        new=QtWidgets.QPushButton('Add cue');body.addLayout(row)
        form=QtWidgets.QFormLayout();self.name=QtWidgets.QLineEdit();form.addRow('Cue name',self.name)
        self.stats={}
        row=QtWidgets.QHBoxLayout()
        for key in ('force','aim','spin'):
            row.addWidget(QtWidgets.QLabel(key.title()));s=QtWidgets.QSpinBox();s.setRange(0,13)
            self.stats[key]=s;row.addWidget(s);s.valueChanged.connect(self.profile_changed)
        form.addRow('Current stat bars',row)
        note=QtWidgets.QLabel('Enter the effective stat bars, including bonuses. Equal stats use equal physics regardless of cue name. Upgrades update the estimate immediately. Center spin only in the game-stat model.')
        note.setWordWrap(True)
        self.source=QtWidgets.QComboBox();self.source.addItems(['Current game aim','Selected green route'])
        body.addWidget(self.source)
        row=QtWidgets.QHBoxLayout();row.addWidget(QtWidgets.QLabel('Shot power'))
        self.power=QtWidgets.QSlider(QtCore.Qt.Horizontal);self.power.setRange(1,100);self.power.setValue(40)
        self.percent=QtWidgets.QSpinBox();self.percent.setRange(1,100);self.percent.setSuffix('%');self.percent.setValue(40)
        row.addWidget(self.power);row.addWidget(self.percent);body.addLayout(row)
        from pull_meter import PullMeter
        self.pull=PullMeter(self,body)
        row=QtWidgets.QHBoxLayout();self.disk=SpinDisk();row.addWidget(self.disk)
        col=QtWidgets.QVBoxLayout();self.spin_text=QtWidgets.QLabel();self.spin_text.setWordWrap(True);col.addWidget(self.spin_text)
        reset=QtWidgets.QPushButton('Centre / no spin');col.addWidget(reset)
        self.show_spin_target=QtWidgets.QCheckBox('Show this spin setting on the game')
        self.show_spin_target.setToolTip('Drag the game spin control to the pink dot; green confirms the nearest attainable setting. Requires fresh companion measurements and a visible supported control.')
        col.addWidget(self.show_spin_target)
        match=QtWidgets.QLabel('Match the power and red dot in the game. These controls preview your shot; they do not set the game controls.')
        match.setWordWrap(True);col.addWidget(match);row.addLayout(col);body.addLayout(row)
        self.suggest=QtWidgets.QPushButton('Preview recommended power / spin')
        self.suggest.setToolTip('Explicitly apply a recommendation to the selected-route preview. This does not change the game controls.')
        self.auto_suggest=QtWidgets.QCheckBox('Automatically suggest power / spin')
        self.auto_suggest.setToolTip('Find checked power and spin for the selected route. Recommendations do not change the game controls.')
        self.auto_suggest.setChecked(True);layout.addWidget(self.auto_suggest)
        self.auto_suggest.toggled.connect(lambda enabled:setattr(self,'manual_override',None) if enabled else None)
        self.recommendation=QtWidgets.QLabel();self.recommendation.setWordWrap(True);body.addWidget(self.recommendation)
        self.status=QtWidgets.QLabel('Select a target and green route to estimate a shot.');self.status.setWordWrap(True);body.addWidget(self.status)
        body.addStretch(1)
        body.addWidget(self.suggest)
        body.addWidget(self.pull.setup)
        self.advanced=QtWidgets.QGroupBox('Manual cue setup / calibration');advanced=QtWidgets.QFormLayout(self.advanced)
        advanced.addRow(form);advanced.addRow(note);advanced.addRow(new)
        self.use_stats=QtWidgets.QPushButton('Use game stats for this cue')
        advanced.addRow(self.use_stats)
        self.use_stats.clicked.connect(self.enable_game_stats)
        self.tuning={}
        for key,title,low,high in [('speed_scale','Power scale',.2,4),('spin_scale','Spin strength',.1,3),
                                   ('cushion','Cushion speed retained',.4,.99),('roll_drag','Rolling resistance',.005,1),
                                   ('slide_drag','Sliding resistance',.3,4)]:
            s=QtWidgets.QDoubleSpinBox();s.setRange(low,high);s.setDecimals(3);s.setSingleStep(.05)
            self.tuning[key]=s;advanced.addRow(title,s);s.valueChanged.connect(self.profile_changed)
        self.cal_status=QtWidgets.QLabel();self.cal_status.setWordWrap(True);advanced.addRow(self.cal_status)
        self.start_cal=QtWidgets.QPushButton('1. Record clear-roll start (no spin)')
        self.finish_cal=QtWidgets.QPushButton('2. Use scanned stopping position')
        self.clear_check=QtWidgets.QCheckBox('It rolled straight with no rail or ball contact')
        self.clear_check.setToolTip('Use a low-power practice shot. Only confirm after watching the entire roll.')
        advanced.addRow(self.start_cal);advanced.addRow(self.clear_check);advanced.addRow(self.finish_cal)
        self.finish_cal.setEnabled(False)
        outer.addWidget(self.advanced,2)
        close=QtWidgets.QPushButton('Close settings — keep preview');body.addWidget(close)
        close.clicked.connect(self.dialog.hide);self.button.clicked.connect(self.show)
        self.enabled.toggled.connect(self.changed);self.source.currentIndexChanged.connect(self.changed)
        self.power.valueChanged.connect(self.percent.setValue);self.percent.valueChanged.connect(self.power.setValue)
        self.power.valueChanged.connect(self.changed);self.disk.changed.connect(self.changed)
        reset.clicked.connect(lambda:self.disk.set_spin(0,0));self.suggest.clicked.connect(self.search)
        self.name.editingFinished.connect(self.profile_changed);new.clicked.connect(self.add_cue)
        self.cues.currentIndexChanged.connect(self.choose_cue)
        self.start_cal.clicked.connect(self.begin_calibration);self.finish_cal.clicked.connect(self.finish_calibration)
        from spin_guide import SpinGuide
        self.spin_guide=SpinGuide(self)
        self.show_spin_target.toggled.connect(self.spin_guide.refresh)
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(160)
        self.refresh_profiles();self.changed()

    def show(self):
        if not self.dialog.isVisible():
            screen=QtWidgets.QApplication.screenAt(self.overlay.alignment.bar.pos()) or QtWidgets.QApplication.primaryScreen()
            area=screen.availableGeometry()
            self.dialog.resize(800,min(700,area.height()-50))
            self.dialog.move(max(area.left(),min(self.dialog.x(),area.right()-self.dialog.width())),
                             max(area.top(),min(self.dialog.y(),area.bottom()-self.dialog.height())))
        self.dialog.show();self.dialog.raise_();self.dialog.activateWindow()

    def refresh_profiles(self):
        self.loading=True;self.cues.clear();self.cues.addItems([p['name'] for p in self.profiles])
        self.cues.setCurrentIndex(self.index);self.loading=False;self.choose_cue(self.index)

    def choose_cue(self,index):
        if self.loading or index<0:return
        self.pull.cancel()
        self.index=index;self.loading=True;p=self.profiles[index];self.name.setText(p['name'])
        for key,s in self.stats.items():s.setValue(int(p[key]))
        for key,s in self.tuning.items():s.setValue(p[key])
        self.loading=False;self.calibration=None;self.finish_cal.setEnabled(False);self.changed()

    def add_cue(self):
        self.profiles.append(dict(default_profile('Custom cue '+str(len(self.profiles)+1)),reference_model=True))
        self.index=len(self.profiles)-1;self.refresh_profiles();self.name.selectAll();self.name.setFocus()

    def enable_game_stats(self):
        self.profiles[self.index]['reference_model']=True
        self.changed()

    def profile_changed(self):
        if self.loading:return
        previous=self.profiles[self.index];p=copy.deepcopy(previous);p['name']=self.name.text().strip() or 'Custom cue'
        if self.engine_trial():p['reference_model']=True
        for key,s in {**self.stats,**self.tuning}.items():
            # A name focus change must not round fitted coefficients back to
            # the spinbox display precision and erase distance calibration.
            if key in self.stats or self.sender() is s or round(p[key],s.decimals())!=s.value():p[key]=s.value()
        if any(p[k]!=previous[k] for k in ('force','speed_scale','roll_drag','slide_drag')):p['samples']=0
        if any(p[k]!=previous[k] for k in ('force','spin','speed_scale','roll_drag','slide_drag','cushion','spin_scale')):
            p['recorded_trial']=False
        self.profiles[self.index]=clean_profile(p);self.cues.setItemText(self.index,p['name']);self.changed()

    def dump(self):
        return dict(profiles=copy.deepcopy(self.profiles),index=self.index,enabled=self.enabled.isChecked(),
                    power=self.power.value(),side=self.disk.side,top=self.disk.top,source=self.source.currentIndex(),
                    auto_suggest=self.auto_suggest.isChecked(),
                    position=[self.dialog.x(),self.dialog.y()])

    def load(self,data):
        if not isinstance(data,dict):return
        self.restoring=True
        profiles=data.get('profiles')
        if isinstance(profiles,list) and profiles:
            from recorded_calibration import migrate_cushion_trial,migrate_fractional_power,migrate_rebound_trial
            self.profiles=[clean_profile(migrate_rebound_trial(migrate_fractional_power(migrate_cushion_trial(p)))) for p in profiles[:40]]
            from engine_reference import eligible_profile
            for p in self.profiles:
                if eligible_profile(p):p['reference_model']=True
        try:
            self.index=max(0,min(len(self.profiles)-1,int(data.get('index',0))));self.refresh_profiles()
            self.power.setValue(int(data.get('power',40)))
            side=float(data.get('side',0));top=float(data.get('top',0))
            if math.isfinite(side) and math.isfinite(top):self.disk.set_spin(side,top)
            self.source.setCurrentIndex(1 if data.get('source')==1 else 0)
            self.enabled.setChecked(bool(data.get('enabled',False)))
            self.auto_suggest.setChecked(bool(data.get('auto_suggest',True)))
            pos=data.get('position')
            if isinstance(pos,list) and len(pos)==2:self.dialog.move(int(pos[0]),int(pos[1]))
        except (ValueError,TypeError,OverflowError):pass
        finally:self.restoring=False

    def route_key(self):
        p=self.planner;r=p.selected_route
        return (p.revision,(r.pocket,r.ghost) if r else None)

    def frame_key(self):
        table=self.planner.table()
        return (getattr(getattr(self.overlay,'game_window',None),'handle',None),
                table.left,table.top,table.right,table.bottom)

    def model_table(self):
        from engine_screen import calibrated_table
        return self.precision_frame.get(self.frame_key()) or calibrated_table(self.planner.table())

    def observe_frame(self,physical):
        if self.pull.active:return
        if self.precision_frame.observe(self.frame_key(),physical):
            self.result=None;self.result_key=None;self.auto_key=None
            self.planner.find_routes()
            self.planner.auto_target.request()
            self.overlay.update()

    def observe_exact(self,data,centers,cue,artwork_frame=None,frame_source='rails'):
        table=self.precision_frame.get(self.frame_key())
        if table is not None:
            matched=self.exact_binding.observe(data,table,centers,cue,self.frame_key(),
                                               artwork_frame=artwork_frame,frame_source=frame_source)
            p=self.planner
            if (matched and p.auto_scan.isChecked() and self.exact_current() is not None):
                # A fresh stationary exact map plus an independent visual binding
                # can initialize/recover the map without a prior visual settle.
                # Use the freshly bound observation, not a later read with a
                # potentially different scene. Array indexes are not numbers.
                if self.exact_binding.current(data,self.frame_key()) is not None:
                    p.accept_exact_map(data,table)

    def exact_current(self):
        if getattr(self.planner,'lucky',None) is not None:return None
        # Cache only within one UI frame; never turn a stale file into a fresh
        # observation. The host writes atomically, without locking the UI.
        from exact_measurements import read_current_status
        now=time.monotonic()
        if now-self.exact_read_at>.025:
            self.exact_record,self.exact_read_reason=read_current_status();self.exact_read_at=now
        game=getattr(self.overlay,'game_window',None)
        if (game is None or game.hidden or not self.overlay.locked or self.overlay.edit_mode
                or self.overlay.scanner.busy or self.overlay.alignment.busy
                or self.pull.placing or self.pull.blocked):return None
        if self.planner.rack_identity.active and not self.planner.rack_identity.compatible(self.exact_record):return None
        return self.exact_binding.current(self.exact_record,self.frame_key())

    def exact_power(self):
        current=self.exact_current()
        return current[0]['controls']['power'] if current else None

    def live_power_active(self):
        power=self.exact_power()
        return power>0 if power is not None else self.pull.active

    def changed(self,*args):
        if self.loading:return
        if self.sender() in (self.power,self.disk) and not self.applying_suggestion and not self.restoring:
            self.manual_override=self.route_key()
        self.result=None;self.result_key=None
        self.recommendation.clear()
        if self.search_worker and self.search_worker.isRunning():self.search_worker.requestInterruption()
        side=self.disk.side;top=self.disk.top
        self.spin_text.setText(f'{abs(side)*100:.0f}% '+('right' if side>0 else 'left')+f' / {abs(top)*100:.0f}% '+('top' if top>0 else 'back') if side or top else 'Centre / no spin')
        p=self.profiles[self.index]
        using_stats=self.engine_trial()
        self.use_stats.setEnabled(not using_stats)
        for control in self.tuning.values():control.setEnabled(not using_stats)
        self.start_cal.setEnabled(not using_stats)
        if using_stats:self.finish_cal.setEnabled(False)
        self.cal_status.setText(f"Saved profile: Force {p['force']}, Aim {p['aim']}, Spin {p['spin']}. Exact Measurements uses the current game's force and spin automatically. Recorded checks include Force 2/3/5 and center, side and combined spin; untested shots remain estimates." if self.engine_trial() else
            'Clear-roll estimate: Bearpaw, center spin, 10–85% power. Some bank stops remain inaccurate. Ball impacts, spin and full power are unvalidated.' if p.get('cushion_model')=='september26' else
            'Recorded trial failed the 60% check. Stopping estimates and power/spin recommendations are paused; geometric lines remain available.' if p.get('validation_failed') else
            'Trial fit from four recorded rolls. Check a new center-spin shot. Ball collisions and spin remain uncalibrated.' if p.get('recorded_trial') else
            ('Custom measured power curve; further adjustments are unvalidated.' if p.get('speed_curve') else
             ('Distance fitted from '+str(int(p['samples']))+' clear roll(s). Spin and cushion still need checking.' if p['samples'] else 'Uncalibrated estimate. Tune in practice; changing cues keeps separate settings.')))
        cue_label='Game cue (automatic force / spin)' if using_stats else p['name']
        self.summary.setText(f"{cue_label} · target {self.power.value()}% · {self.spin_text.text()}" if self.enabled.isChecked() else 'Power preview off — geometric lines only')
        self.overlay.update()

    def pocket_edge(self):
        p=self.planner
        # The reference contour preserves remote lip blockers at their measured
        # positions. Only shots starting with cue/target on that lip are gated
        # globally; later lip contact is guarded by the integrator.
        if self.engine_trial():
            return any(p.table().on_pocket_lip(c) for c in (p.cue,p.target) if c is not None)
        return any(p.table().on_pocket_lip(c) for c in ([p.cue] if p.cue is not None else [])+
                   ([p.target] if p.target is not None else [])+p.obstacles)

    def failed_validation(self):
        return not self.engine_trial() and self.profiles[self.index].get('validation_failed',False)

    def clear_roll_trial(self):
        return self.profiles[self.index].get('cushion_model')=='september26'

    def engine_trial(self):
        from engine_reference import eligible_profile
        return eligible_profile(self.profiles[self.index])

    def trial_restriction(self):
        if not self.clear_roll_trial() and not self.engine_trial():return ''
        p=self.profiles[self.index]
        label='Engine estimate' if self.engine_trial() else 'Clear-roll trial'
        if not self.engine_trial() and (p['force'],p['spin'])!=(3,5):return label+' needs Bearpaw Force 3 / Spin 5.'
        if abs(self.disk.side)>1e-6 or abs(self.disk.top)>1e-6:return label+' needs center spin.'
        power=self.pull.percent if self.pull.active else self.power.value()
        if power is None or not math.isfinite(power):return 'Waiting for measured pull power.'
        if self.engine_trial():
            if not 0<=power<=100:return label+' needs power between 0 and 100%.'
        elif not 10<=power<=85:return label+' covers 10–85% power.'
        return ''

    def has_preview(self):
        snap=self.snapshot()
        return self.result is not None and snap is not None and self.result_key==snap[0]

    def has_display_preview(self):
        return self.display_preview() is not None

    def power_pull_mode(self):
        return self.enabled.isChecked() and self.source.currentIndex()==0 and self.live_power_active()

    def preview_context(self,args):
        return repr(({k:v for k,v in args.items() if k!='power'},self.planner.revision,self.source.currentIndex()))

    def display_preview(self):
        if self.source.currentIndex()==0 and not self.live_power_active():return None
        snap=self.snapshot()
        if self.result is None or self.result_args is None or snap is None:return None
        if self.pull.active and self.result_session!=self.pull.session:return None
        if snap[0]==self.result_key:
            self.result_at=time.monotonic()
            return self.result,self.result_args,False
        # A short, explicitly labeled hold bridges an asynchronous power-only
        # update. Never carry it across a new pull, map/aim/spin change or loss
        # of measured power, and never alternate back to geometric pots.
        if (self.power_pull_mode() and self.result_context==self.preview_context(snap[1])
                and time.monotonic()-self.result_at<=.75
                and abs(snap[1]['power']-self.result_args['power'])<=10):
            return self.result,self.result_args,True
        return None

    def snapshot(self,route=False):
        if getattr(self.planner,'lucky',None) is not None:return None
        p=self.planner
        self.input_problem=''
        if self.pull.blocked or self.pull.placing:return None
        if not route and self.source.currentIndex()==0 and self.enabled.isChecked() and p.active:
            exact=self.exact_current()
            if exact is not None:
                from exact_measurements import physics_args
                try:args=physics_args(*exact,self.profiles[self.index])
                except ValueError as ex:self.input_problem=str(ex);return None
                return repr((args,self.frame_key(),exact[0]['session'])),args
        if ((route or self.source.currentIndex()==1) and self.enabled.isChecked() and p.active and not p.stale
                and p.selected_route is not None and p.target is not None):
            exact=self.exact_current()
            if exact is not None:
                from exact_measurements import physics_args,project
                data,table=exact
                number=p.identities.number(p.target,p.radius.value())
                ball=next((b for b in data['balls'] if b.get('number')==number and b['state']==1),None)
                if (ball is not None and number!=0 and p.route_scene()[0]==table
                        and math.dist(project(ball,table),p.target)<.1):
                    try:args=physics_args(data,table,self.profiles[self.index])
                    except ValueError as ex:self.input_problem=str(ex);return None
                    key='engine-'+str(ball['index'])
                    args['balls']=[('target' if k==key else k,c) for k,c in args['balls']]
                    args.update(aim=p.route_contact(p.selected_route)[0],power=self.power.value(),
                                side=0.,top=0.,input_source='exact-route')
                    return repr((args,self.frame_key(),data['session'],self.route_key())),args
        if not self.enabled.isChecked() or not p.active or p.stale or p.cue is None:return None
        if self.failed_validation():return None
        if self.trial_restriction():return None
        observed=self.pull.frozen_spin_reading if self.pull.active else self.spin_guide.current()
        observed_offset=None
        if not route and self.source.currentIndex()==0 and self.engine_trial() and observed:
            from observed_spin import near_center
            observed_offset=near_center(observed)
            if observed_offset is None:
                self.input_problem='Game spin is off center. Match the pink ring on the game spin control.'
                return None
        if self.pocket_edge():return None
        if self.pull.active and not route:
            aim=self.pull.frozen_aim
        elif route or self.source.currentIndex()==1:
            if p.selected_route is None:return None
            aim=p.selected_route.ghost
        else:aim=p.live_aim if p.follow.isChecked() or p.live_once else p.aim
        if aim is None or length(sub(aim,p.cue))<1:return None
        from trajectory import validate_map
        centers=p.obstacles+([p.target] if p.target is not None else [])
        engine=self.engine_trial();clear_only=False
        validation_table,verified=p.route_scene() if route or self.source.currentIndex()==1 else (p.table(),())
        if engine and validate_map(validation_table,[p.cue]+centers,verified):
            # An uncertain remote cluster must not suppress an otherwise clear
            # roll. Check every leg against markers using the SAME stat model.
            clear_only=True
        if clear_only or self.clear_roll_trial() and not engine:
            from clear_roll_preview import map_problem
            if map_problem(p.table(),p.cue,centers):return None
        elif validate_map(validation_table,[p.cue]+centers,verified):return None
        balls=[(i,tuple(b)) for i,b in enumerate(p.obstacles)]
        if p.target is not None:balls.append(('target',tuple(p.target)))
        cue=tuple(p.cue);model_table=p.table()
        if engine:
            try:model_table=self.model_table()
            except ValueError as ex:self.input_problem=str(ex);return None
            from engine_reference import reconcile_guide
            if not route and self.source.currentIndex()==0 and p.live_aim is not None:
                if p.live_measurement is None:
                    self.input_problem='Waiting for the measured game guideline.';return None
                try:cue,aim,balls=reconcile_guide(model_table,cue,aim,balls,p.live_measurement)
                except ValueError as ex:self.input_problem=str(ex);return None
            elif (route or self.source.currentIndex()==1) and p.target is not None:
                aim=p.route_contact(p.selected_route)[0]
        elif not route and self.source.currentIndex()==0 and p.live_aim is not None and p.live_contact is not None:
            # Use the already-validated game contact ring to recover the surface
            # normal, then place its centre exactly one diameter from the ball.
            from trajectory import aimed_shot
            first,_,_=aimed_shot(p.table(),p.cue,aim,balls,p.banks.value(),p.live_contact)
            if first.end=='ball' and len(first.points)==2:
                center=next((b for key,b in balls if key==first.index),None)
                if center is not None:
                    normal=unit(sub(center,first.points[-1]))
                    aim=(center[0]-normal[0]*2*p.radius.value(),center[1]-normal[1]*2*p.radius.value())
        power=self.power.value()
        if self.pull.active and not route:
            if self.pull.percent is None:return None
            power=float(self.pull.percent)
        args=dict(table=model_table,cue=cue,aim=tuple(aim),balls=balls,
                  profile=copy.deepcopy(self.profiles[self.index]),power=power,side=self.disk.side,top=self.disk.top)
        if engine:args.update(engine_reference=True,pocket_geometry='compare',guard_pockets=True)
        if engine and observed_offset is not None:
            args.update(side=observed_offset[0],top=observed_offset[1],spin_trial=True)
        if clear_only:args['clear_roll_only']=True
        key=repr((args,p.revision,self.source.currentIndex()))
        return key,args

    def advice_context_key(self):
        p=self.planner
        return repr((p.table(),p.cue,p.target,p.obstacles,self.route_key(),
                     self.profiles[self.index],self.disk.side,self.disk.top))

    def recommended_power(self):
        saved=getattr(self,'checked_power_advice',None)
        if not saved or self.source.currentIndex()!=0:return None
        snap=self.snapshot(True)
        return saved[1] if snap and snap[0]==saved[0] else None

    def tick(self):
        if getattr(self.planner,'lucky',None) is not None:
            guide=getattr(self.planner,'lucky_guidance',None)
            plan=getattr(guide,'plan',None)
            self.status.setText('Lucky Shot uses its own measured cue and center-spin path estimate.')
            self.route_power.setText(f"Lucky Shot: {plan['power']:.1f}% power, centered spin; estimated yellow finish." if plan else
                'Lucky Shot: checking the scoring target and stopping power.')
            self.recommendation.clear()
            return
        self.spin_guide.refresh()
        p=self.planner
        from cue_placement_ui import active as placement_active
        if placement_active(p.auto_target):return
        advice_context=self.advice_context_key()
        if advice_context!=getattr(self,'advice_context',None):
            self.advice_context=advice_context;self.auto_key=None
            self.spin_retry_key=None
            self.checked_power_advice=None
            self.route_power.setText('Green route: direction only; no checked power yet.')
            self.recommendation.clear()
            if self.search_worker and self.search_worker.isRunning():self.search_worker.requestInterruption()
        if self.enabled.isChecked() and (self.clear_roll_trial() or self.engine_trial()):
            restriction=self.trial_restriction()
            if restriction:self.status.setText(restriction)
            if not self.engine_trial():self.recommendation.setText('Automatic power/spin advice awaits pocket and spin validation.')
        if self.enabled.isChecked() and self.failed_validation():
            self.status.setText('Recorded trial failed its check. Geometric lines only; stopping estimates paused.')
            self.recommendation.setText('Power/spin recommendations paused until the physics model passes validation.')
        if self.enabled.isChecked() and self.pocket_edge():
            self.status.setText('Ball at a pocket lip: geometric lines only. Power/spin stops are unavailable at the pocket jaws.')
            self.recommendation.setText('Pocket-edge shot: match the visible aim. No power/spin recommendation here.')
        auto=self.snapshot(True)
        if auto and (self.engine_trial() or not self.clear_roll_trial()) and self.auto_suggest.isChecked() and not self.pull.active and (self.engine_trial() or self.manual_override!=self.route_key()):
            # A search begun while another window covers the spin control can
            # only test center spin. Retry that unchanged failed scene once
            # when a fresh, visibly matched control supplies attainable spin.
            if self.spin_retry_key==auto[0] and self.spin_guide.attainable_options():
                self.spin_retry_key=None;self.auto_key=None
            _,args=auto
            route_key=repr((args['table'],args['cue'],args['aim'],args['balls'],args['profile'],self.planner.revision))
            if route_key!=self.auto_key and not (self.search_worker and self.search_worker.isRunning()):
                self.auto_key=route_key;self.search(automatic=True)
        if self.source.currentIndex()==0 and not self.live_power_active():
            if self.result is not None:
                self.result=None;self.result_key=None;self.overlay.update()
            if self.enabled.isChecked() and not self.failed_validation() and not self.pocket_edge():
                self.status.setText('Direction guides while aiming. Pull the cue for a measured-power estimate; the target slider is not the current pull.')
            return
        snap=self.snapshot()
        if not snap:
            if self.input_problem:self.status.setText(self.input_problem)
            if self.result is not None:self.result=None;self.result_key=None;self.overlay.update()
            return
        key,args=snap
        if key==self.result_key or self.worker and self.worker.isRunning():return
        if self.worker:self.worker.deleteLater()
        self.worker=PhysicsWorker(key,args,parent=self)
        self.worker.ready.connect(self.accept);self.worker.start()

    def accept(self,key,result):
        snap=self.snapshot()
        if snap is None or snap[0]!=key:return
        self.result_key=key
        if isinstance(result,str):
            self.result=None
            self.status.setText('Preview unavailable: '+result);self.overlay.update();return
        engine=snap[1].get('engine_reference',False)
        if (snap[1].get('clear_roll_only') or self.clear_roll_trial() and not engine) and (any(e[0]=='ball' for e in result.events) or result.pockets or not result.complete):
            self.result=None
            self.status.setText('Ball contact, pocket entry or unresolved stop: geometric lines only; this trial covers clear rolls and cushions.')
            self.overlay.update();return
        self.result=result
        self.result_args=snap[1];self.result_context=self.preview_context(snap[1])
        self.result_at=time.monotonic();self.result_session=self.pull.session
        warnings=[]
        exact=any(str(key).startswith('engine-') for key,_ in snap[1]['balls'])
        if snap[1].get('spin_trial'):
            warnings.append('actual game spin included; green route assumes center' if exact else 'small visible spin offset included; green route assumes center')
        if 'cue' in result.pockets:warnings.append('estimated cue scratch')
        if result.complete and result.first_hit is None and self.planner.target is not None:
            warnings.append('cue stops without hitting a ball at this power and aim')
        hits=[e for e in result.events if e[0]=='ball' and 'cue' in e[2:]]
        if len(hits)>1:warnings.append('cue contacts another ball again')
        if result.geometry_limited:warnings.append('jaw-sensitive path; faint dotted continuation is only a candidate')
        elif result.jaw_checked:warnings.append('jaw rebound agrees across pocket sizes and screen offsets')
        elif not result.complete:warnings.append('time limit reached; stops unresolved')
        if result.pocket_sensitive:warnings.append('pocket size changes the result; regular-pocket path shown')
        if result.position_status=='sensitive':warnings.append('small position/aim errors change the stops or contacts; dotted path is uncertain')
        elif result.position_status=='incomplete':warnings.append('position/aim check unfinished; route is not confirmed')
        self.status.setText(('Exact game inputs: ' if exact else 'Engine-based estimate: ')+(', '.join(warnings) if warnings else 'no cue scratch predicted')+('. Screen alignment remains measured.' if exact else '. Stops remain approximate. Keep game spin centered.') if engine else
            'Clear-roll trial — approximate stop; aim-reading errors grow across banks. Keep the game spin centered.' if self.clear_roll_trial() else
            'Estimated result: '+(', '.join(warnings) if warnings else 'no cue scratch predicted')+'. Match power/spin in the game.')
        self.overlay.update()

    def search(self,checked=False,automatic=False):
        if getattr(self.planner.selected_route,'strategy_goal',None)=='defense':return
        if self.clear_roll_trial() and not self.engine_trial():
            self.status.setText('Recommendations await pocket and spin validation. Center-spin previews are available at 10–85% power.');return
        if self.failed_validation():
            self.status.setText('Recorded trial failed its check. Use geometric lines while physics is being corrected.');return
        if automatic and not self.engine_trial() and self.manual_override==self.route_key():return
        if not automatic:self.manual_override=None
        self.enabled.setChecked(True)
        snap=self.snapshot(True)
        if snap is None:self.status.setText('Scan balls, select a target and choose a green route first.');return
        if self.search_worker and self.search_worker.isRunning():return
        if self.search_worker:self.search_worker.deleteLater()
        key,args=snap
        if args.get('clear_roll_only'):
            self.route_power.setText('Green route: check the uncertain ball markers before power can be recommended.')
            return
        for k in ('power','side','top'):args.pop(k)
        args.update(target='target',pocket=self.planner.selected_route.pocket)
        if self.engine_trial():
            args.update(route_points=self.planner.selected_route.path.points,route_banks=self.planner.selected_route.path.banks)
            # Automatic alternatives retain the selected legal target; an
            # explicit manual pocket selection remains on that chosen route.
            args['physical_fallback']=automatic and args.get('input_source')=='exact-route'
            if automatic and args.get('input_source')=='exact-route':
                args['spin_options']=self.spin_guide.attainable_options()
        self.search_key=key;self.suggest.setEnabled(False)
        self.spin_retry_key=None
        self.search_had_spin_options=bool(args.get('spin_options'))
        self.checked_power_advice=None
        self.status.setText('Checking center-spin power for the green route…' if self.engine_trial() else 'Comparing power and top/backspin… You can keep aiming.')
        self.route_power.setText('Green route: checking power…')
        self.search_automatic=automatic
        self.search_worker=PhysicsWorker(key,args,True,self)
        self.search_worker.ready.connect(self.accept_search);self.search_worker.start()

    def accept_search(self,key,result):
        self.suggest.setEnabled(True);snap=self.snapshot(True)
        if self.search_automatic and not self.engine_trial() and self.manual_override==self.route_key():return
        if self.pull.active:
            self.auto_key=None
            return  # Never change target power/spin during an active pull.
        if not snap or snap[0]!=key:self.status.setText('Shot changed during search. Press Estimate again.');return
        if isinstance(result,dict) and result.get('unavailable'):
            if (self.search_automatic and snap[1].get('input_source')=='exact-route'
                    and not getattr(self,'search_had_spin_options',False)):
                self.spin_retry_key=key
            self.recommendation.setText(result['reason']);self.route_power.setText(result['reason']);return
        if result is None or isinstance(result,str):
            self.status.setText('No scratch-free pot found in the sampled settings. Try another route; this does not prove the shot is impossible.');return
        if result.get('spin_checked') and not any(math.dist((result.get('side',0.),result['top']),v)<1e-7
                                                 for v in self.spin_guide.attainable_options()):
            self.auto_key=None
            self.route_power.setText('Spin control changed; checking its current mapping before recommending spin.')
            return
        if result.get('physical'):
            from physical_route_ui import adopt
            adopt(self,result)
        self.present_recommendation(result)

    def present_recommendation(self,result):
        self.spin_guide.advice=(result.get('side',0.),result['top'])
        self.spin_guide.advice_checked=bool(result.get('spin_checked'))
        self.spin_guide.advice_key=self.route_key()
        self.spin_guide.refresh()
        # Automatic advice must never masquerade as the game's current spin.
        # Only an explicit preview request applies the suggested controls.
        if not self.search_automatic:
            self.applying_suggestion=True
            try:
                self.source.setCurrentIndex(1)
                self.power.setValue(result['power']);self.disk.set_spin(result.get('side',0.),result['top'])
            finally:self.applying_suggestion=False
        current=self.snapshot(True)
        self.checked_power_advice=(current[0],result['power']) if current and result.get('engine') else None
        spin=spin_description(result.get('side',0.),result['top'])
        defense=result.get('strategy_goal')=='defense'
        self.recommendation.setText(f"Suggestion: {power_text(result['power'])}% power with {spin}. "+
                            (('Legal contact checked at ±3% in this model.' if defense else 'Also pots at ±3% in this model.') if result['margin'] else 'Sensitive to power — try in practice first.')+
                            (' Stopping positions are sensitive to small aim/position errors.' if result.get('position_sensitive') else '')+
                            (' Preview settings unchanged; use Preview recommended power / spin to apply here.' if self.search_automatic else ''))
        from defense_summary import label
        outcome=label(result.get('defense') or {}).capitalize() if defense else 'Pot'
        self.route_power.setText((f"Green route: try {power_text(result['power'])}% power, {spin}. {outcome} checked at {power_text(result['power']-3)}–{power_text(result['power']+3)}% with small position errors. "+
                                  ('Stops sensitive.' if result.get('position_sensitive') else 'Stops approximate.')) if result.get('engine') else self.recommendation.text())

    def begin_calibration(self):
        self.enabled.setChecked(True);self.source.setCurrentIndex(0);self.disk.set_spin(0,0)
        snap=self.snapshot()
        if snap is None:self.cal_status.setText('Show a stable scanned cue and game aim first.');return
        _,args=snap;power=self.power.value()
        if not 10<=power<=60:self.cal_status.setText('Choose 10–60% power; start with 25% and room ahead.');return
        path=trace(args['table'],args['cue'],sub(args['aim'],args['cue']),args['balls'],0)
        available=length(sub(path.points[-1],args['cue']))
        self.calibration=(args,self.planner.revision,available,self.index)
        self.clear_check.setChecked(False);self.finish_cal.setEnabled(True)
        self.cal_status.setText(f'Start saved at {power}%. Take that no-spin practice shot, wait for a scan, then confirm it touched nothing and use the stop.')

    def finish_calibration(self):
        if self.calibration is None:return
        args,revision,available,index=self.calibration;p=self.planner
        if not self.clear_check.isChecked():self.cal_status.setText('Watch the roll and confirm no rail or ball contact first.');return
        if p.stale or p.cue is None or p.revision<=revision:
            self.cal_status.setText('Wait until the shot stops, then Scan balls before using the stop.');return
        if index!=self.index or self.profiles[index]!=args['profile'] or p.table()!=args['table']:
            self.cal_status.setText('Cue settings or table changed. Record a new calibration start.');return
        current=p.obstacles+([p.target] if p.target is not None else [])
        if len(current)!=len(args['balls']) or any(not any(math.dist(old,new)<p.radius.value() for new in current) for _,old in args['balls']):
            self.cal_status.setText('Other ball markers changed. Use a roll that touches nothing and check the scan.');return
        delta=sub(p.cue,args['cue']);direction=unit(sub(args['aim'],args['cue']));travel=dot(delta,direction)
        sideways=abs(delta[0]*direction[1]-delta[1]*direction[0])
        if sideways>p.radius.value() or travel<=p.radius.value()*3 or travel>=available-p.radius.value()*2:
            self.cal_status.setText('Stop is outside the clear straight-roll corridor. Use a shorter, unobstructed practice shot.');return
        try:new=calibrate_distance(args['profile'],args['power'],travel/(p.table().right-p.table().left))
        except ValueError as ex:self.cal_status.setText(str(ex));return
        self.profiles[index]=new;self.calibration=None;self.finish_cal.setEnabled(False);self.refresh_profiles()
        self.overlay.save_config()

    def paint(self,painter):
        displayed=self.display_preview()
        if displayed is None:
            if self.power_pull_mode():
                self.paint_label(self.trial_restriction() or self.input_problem or 'Updating power estimate…',painter)
            return
        result,args,updating=displayed
        exact=args.get('input_source')=='exact-companion'
        if result.uncertain_paths:
            for key,path in result.uncertain_paths.items():
                color=QtGui.QColor('#68e2ff' if key=='cue' else '#ff5a67' if key=='target' or key==result.uncertain_first_hit else '#ffad42')
                color.setAlpha(110)
                painter.setPen(QtGui.QPen(color,max(1,self.overlay.line_thickness*.65),QtCore.Qt.DotLine))
                painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*p) for p in path.points]))
        for key,path in result.paths.items():
            color='#68e2ff' if key=='cue' else '#ff5a67' if key=='target' or key==result.first_hit else '#ffad42'
            pen=QtGui.QPen(QtGui.QColor(color),self.overlay.line_thickness)
            pen.setStyle(QtCore.Qt.DotLine if result.position_status=='sensitive' else QtCore.Qt.DashLine);painter.setPen(pen);painter.setBrush(QtCore.Qt.NoBrush)
            polygon=QtGui.QPolygonF([QtCore.QPointF(*p) for p in path.points]);painter.drawPolyline(polygon)
            end=polygon[-1];painter.drawEllipse(end,5,5)
            if not exact and self.clear_roll_trial() and not result.geometry_limited:painter.drawEllipse(end,2*self.planner.radius.value(),2*self.planner.radius.value())
            if not result.geometry_limited:
                painter.drawText(end+QtCore.QPointF(7,-7),'uncertain outcome' if result.position_status=='sensitive' else 'pocket-size sensitive' if key in result.pocket_sensitive else
                                 'pocket?' if path.end=='pocket' else 'stop?' if path.end=='stop' else 'continues…')
        p=self.profiles[self.index]
        spin=(f"spin right {args['side']*100:+.1f}% / top {args['top']*100:+.1f}%" if exact else self.spin_text.text())
        label=(f"Updating · showing {args['power']:.1f}% · current pull {self.pull.percent:.1f}%" if updating else
               f"{'Game inputs' if exact else 'Estimate'} · {args['power']:.1f}% · {spin}")
        if result.geometry_limited:label+=' · Dotted continuation uncertain'
        elif result.position_status=='sensitive':label+=' · Position-sensitive: dotted estimate'
        self.paint_label(label,painter)

    def paint_label(self,label,painter):
        painter.save()
        painter.setPen(QtGui.QColor('#ffda70'))
        label=painter.fontMetrics().elidedText(label,QtCore.Qt.ElideRight,int(self.overlay.table_rect.width()-30))
        # Reserve the first row for the existing map-confirmation notice.
        box=QtCore.QRectF(self.overlay.table_rect.left()+12,self.overlay.table_rect.top()+31,
                         painter.fontMetrics().horizontalAdvance(label)+8,20)
        painter.fillRect(box,QtGui.QColor(22,33,43,220))
        painter.drawText(box,QtCore.Qt.AlignCenter,label)
        painter.restore()

    def shutdown(self):
        self.shot_review.shutdown()
        self.pull.shutdown()
        self.timer.stop();self.dialog.hide()
        for worker in (self.worker,self.search_worker):
            if worker and worker.isRunning():worker.requestInterruption();worker.wait()
