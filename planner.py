from close_aim import aimed_shot
"""Protected manual ball mapping and geometric shot previews."""
import time
import copy
from PyQt5 import QtCore, QtGui, QtWidgets
from trajectory import Table, pocket_routes, validate_map, length, sub, unit, aim_error, recontact_risk, split_uncertain_path


def point(value): return QtCore.QPointF(*value)
def pair(value): return (value.x(), value.y())


class Planner(QtCore.QObject):
    def __init__(self, overlay, layout):
        super().__init__(overlay)
        self.overlay = overlay
        self.lucky = None
        self.cue = self.target = self.aim = None
        self.obstacles = []
        from ball_identity import BallIdentities
        self.identities = BallIdentities()
        from rack_identity import RackIdentity
        self.rack_identity = RackIdentity()
        from group_resume import GroupResume
        self.group_resume = GroupResume()
        self.inventory_pending = None; self.missing_numbers = set()
        self.pending = self.dragging = None
        self.quick_select = self.quick_selected = False
        self.routes = []
        self.selected_route = None
        self.rejected = {}; self.blocked_marker = None; self.undo_map = None
        self.stale = False
        self.scanned = False
        self.setting_radius = False
        self.revision = 0
        self.verified_route_scene = None
        self.exact_inventory = None
        self.exact_match_session = None
        self.live_aim = None
        self.live_ray_origin = None
        self.live_measurement = None
        self.live_precise = False
        self.live_contact = None
        self.live_at = 0
        self.live_once = False
        self.last_preview = None
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems(['Shot planner', 'Classic lines'])
        self.mode.currentIndexChanged.connect(self.mode_changed)
        row = QtWidgets.QHBoxLayout()
        self.edit = QtWidgets.QPushButton('Edit balls (protected)')
        self.select_target = QtWidgets.QPushButton('Choose target ball')
        self.play = QtWidgets.QPushButton('Play (click through)')
        self.edit.clicked.connect(self.edit_and_scan)
        self.select_target.clicked.connect(self.choose_target)
        self.play.clicked.connect(lambda: overlay.set_edit_mode(False))
        row.addWidget(self.select_target); row.addWidget(self.play); layout.addLayout(row)
        self.scan = QtWidgets.QPushButton('Scan balls / refresh shot')
        self.scan.setToolTip('Detect stationary balls and refit if the game moved. Then click your target.')
        self.scan.clicked.connect(lambda: overlay.scanner.begin(stay_edit=overlay.edit_mode))
        self.mode_label = QtWidgets.QLabel()
        self.mode_label.setWordWrap(True)
        layout.addWidget(self.mode_label)
        self.body = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(self.body); body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)
        self.manual_box=QtWidgets.QGroupBox('Manual tools / corrections')
        self.manual_layout=manual=QtWidgets.QVBoxLayout(self.manual_box)
        manual.addWidget(self.edit)
        manual.addWidget(self.mode)
        manual.addWidget(self.scan)
        picks = QtWidgets.QGridLayout()
        self.pick_buttons = {}
        for i, (key, label) in enumerate([('cue', '1. Set cue ball'), ('target', '2. Set target ball'),
                                        ('other', '3. Add other balls'), ('aim', 'Set aim direction'),
                                        ('remove', 'Remove a ball'), ('new', 'New shot / clear')]):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda _, k=key: self.arm(k))
            picks.addWidget(button, i//2, i % 2)
            self.pick_buttons[key] = button
        manual.addLayout(picks)
        fine_row = QtWidgets.QHBoxLayout()
        self.fine = QtWidgets.QCheckBox('Fine aim: ← / → (Shift = larger)')
        self.fine.setToolTip('In Play with the game focused, arrows make stationary aim clicks on the cloth. No power drag. Escape switches fine aim off.')
        fine_row.addWidget(self.fine)
        self.undo_button = QtWidgets.QPushButton('Undo ball edit')
        self.undo_button.setEnabled(False); self.undo_button.clicked.connect(self.undo_edit)
        manual.addWidget(self.undo_button); body.addLayout(fine_row)
        self.fine_status = QtWidgets.QLabel('Fine aim off')
        self.fine_status.setWordWrap(True); body.addWidget(self.fine_status)
        self.keyboard_power = QtWidgets.QCheckBox('Keyboard power: F8 holds · ↑ / ↓ adjust · Enter shoots')
        self.keyboard_power.setToolTip('Opt-in each launch. Aim normally first. F8 holds the mouse on the aim line; arrows pull along that direction. Escape returns to the starting pointer position before release. Do not move the physical mouse during a keyboard pull.')
        body.addWidget(self.keyboard_power)
        self.keyboard_power_status = QtWidgets.QLabel('Keyboard power off')
        self.keyboard_power_status.setWordWrap(True);body.addWidget(self.keyboard_power_status)
        aim_row = QtWidgets.QHBoxLayout()
        self.follow = QtWidgets.QCheckBox('Follow game’s white aim line')
        self.follow.setChecked(True)
        self.follow.toggled.connect(self.follow_changed)
        aim_row.addWidget(self.follow)
        self.read_aim = QtWidgets.QPushButton('Read game aim')
        self.read_aim.clicked.connect(lambda: overlay.game_window.layout.request_aim())
        aim_row.addWidget(self.read_aim); manual.addLayout(aim_row)
        self.aim_status = QtWidgets.QLabel('Scan the balls to extend the game’s white aiming line.')
        self.aim_status.setWordWrap(True); body.addWidget(self.aim_status)
        options = QtWidgets.QHBoxLayout()
        options.addWidget(QtWidgets.QLabel('Ball radius:'))
        self.radius = QtWidgets.QDoubleSpinBox()
        self.radius.setRange(3, 40); self.radius.setDecimals(1)
        self.radius.setValue(round(overlay.table_rect.width()/100, 1))
        self.radius.setSuffix(' px'); self.radius.valueChanged.connect(self.changed)
        options.addWidget(self.radius)
        options.addWidget(QtWidgets.QLabel('Bounces:'))
        self.banks = QtWidgets.QSpinBox(); self.banks.setRange(0, 6); self.banks.setValue(3)
        self.banks.valueChanged.connect(lambda: overlay.update())
        options.addWidget(self.banks); manual.addLayout(options)
        self.auto_radius = QtWidgets.QCheckBox('Estimate ball size when scanning')
        self.auto_radius.setChecked(True)
        scan_options = QtWidgets.QHBoxLayout()
        scan_options.addWidget(self.auto_radius)
        manual.addLayout(scan_options)
        automatic_row = QtWidgets.QHBoxLayout()
        self.auto_scan = QtWidgets.QCheckBox('Auto align + scan')
        self.auto_scan.setChecked(True)
        self.auto_scan.toggled.connect(self.mode_state)
        self.auto_scan.setToolTip('Find the game, keep its alignment, and refresh stationary balls without taking focus.')
        automatic_row.addWidget(self.auto_scan)
        self.scan_scope=QtWidgets.QComboBox()
        self.scan_scope.addItems(['Practice — after every shot','Player 1 — only on my turn'])
        self.scan_scope.setToolTip('Practice refreshes after each shot. Player 1 waits for the left player timer; an unreadable timer does not authorize a refresh.')
        self.scan_scope.currentIndexChanged.connect(self.mode_state)
        automatic_row.addWidget(self.scan_scope, 1)
        body.addLayout(automatic_row)
        from auto_target import AutoTarget
        self.auto_target=AutoTarget(self,body)
        self.radius.valueChanged.connect(self.radius_edited)
        self.confirm = QtWidgets.QCheckBox('All ball markers checked — confirm pocket routes')
        self.confirm.toggled.connect(self.confirm_changed)
        manual.addWidget(self.confirm)
        self.find = QtWidgets.QPushButton('Refresh routes (direct + up to 3 banks)')
        self.find.clicked.connect(self.find_routes); self.find.setEnabled(False)
        route_row = QtWidgets.QHBoxLayout(); route_row.addWidget(self.find)
        self.id_button = QtWidgets.QPushButton('Ball IDs…')
        self.id_button.clicked.connect(self.edit_identities)
        route_row.addWidget(self.id_button); manual.addLayout(route_row)
        from selection_controls import ChoiceBox,style_choice
        self.choices = style_choice(ChoiceBox())
        self.choices.setToolTip('Hit the named ball first. Bank names describe that ball bouncing off cushions, not the cue ball.')
        self.choices.addItem('No pocket route selected')
        self.choices.currentIndexChanged.connect(self.select_route)
        body.addWidget(self.choices)
        from wrapping_label import WrappingLabel
        self.route_help = WrappingLabel('Choose a target ball to see its suggested shot.')
        self.route_help.setWordWrap(True)
        self.route_help.setStyleSheet('color: #e9fff0; background: #20372b; padding: 7px;')
        body.addWidget(self.route_help)
        self.info = QtWidgets.QLabel('Set cue, then target. Click other balls to mark obstacles; drag any marked ball to correct it.')
        self.info.setWordWrap(True); self.info.setMinimumHeight(36); body.addWidget(self.info)
        from power_spin import PowerSpin
        self.physics = PowerSpin(self, body)
        legend = QtWidgets.QLabel('Cyan: CUE   Coral: HIT ball   Green: suggested route\n'
                                'Power preview adds estimated stops, spin and later collisions.')
        legend.setToolTip('Cyan/red follow the current aim. Paths end at the next marked ball, pocket or bounce limit.')
        legend.setWordWrap(True); body.addWidget(legend)
        layout.addWidget(self.body)
        self.manual_toggle=QtWidgets.QPushButton('Manual tools / corrections ▾')
        self.manual_toggle.setCheckable(True)
        self.manual_toggle.toggled.connect(self.toggle_manual)
        layout.addWidget(self.manual_toggle);layout.addWidget(self.manual_box);self.manual_box.hide()
        from test_recording import TestRecorder
        self.recorder=TestRecorder(self,layout)
        self.mode_state()
        self.expiry = QtCore.QTimer(self)
        self.expiry.timeout.connect(self.expire_aim)
        self.expiry.start(200)
        from fine_aim import FineAim
        self.fine_control = FineAim(self)
        self.fine.toggled.connect(self.fine_control.enable)
        from keyboard_power import KeyboardPower
        self.keyboard_power_control = KeyboardPower(self)
        self.keyboard_power.toggled.connect(self.keyboard_power_control.enable)
        from practice_runner_ui import PracticeRunner
        self.practice_runner = PracticeRunner(self, layout)
        from lucky_guidance_ui import LuckyGuidance
        self.lucky_guidance = LuckyGuidance(self, body)

    def toggle_manual(self,shown):
        self.manual_box.setVisible(shown)
        self.manual_toggle.setText('Manual tools / corrections ▴' if shown else 'Manual tools / corrections ▾')
        if hasattr(self.overlay,'alignment'):
            self.overlay.alignment.bar.adjustSize()
            self.overlay.alignment.keep_controls_visible()

    @property
    def active(self): return self.mode.currentIndex() == 0

    def table(self):
        r = self.overlay.table_rect
        return Table(r.left(), r.top(), r.right(), r.bottom(), self.radius.value())

    def route_scene(self):
        from route_scene import scene
        return scene(self)

    def direction_inputs(self):
        """Use a fresh bound physical scene for automatic aim, including at zero power.

        Visible marker radius is not the game's collision radius. Never combine
        an exact ray with the smaller visual circles or a stale pixel contact.
        Manual directions and snapshots retain their explicit visual inputs.
        """
        aim=self.live_aim if self.follow.isChecked() or self.live_once else self.aim
        args=dict(table=self.table(),cue=self.cue,aim=aim,
                  balls=list(enumerate(self.obstacles+([self.target] if self.target is not None else []))),
                  contact=self.live_contact if self.live_aim is not None else None,
                  precise=self.live_precise and self.live_aim is not None,source='visual')
        if self.follow.isChecked() and not self.live_once:
            current=self.physics.exact_current()
            if current is not None:
                from exact_measurements import direction_args
                args.update(direction_args(*current),contact=None,precise=False,source='exact-companion')
        return args if args['cue'] is not None and args['aim'] is not None else None

    def direction_paths(self,args):
        return aimed_shot(args['table'],args['cue'],args['aim'],args['balls'],self.banks.value(),
                          args['contact'],precise=args['precise'])

    def mode_changed(self):
        self.cancel()
        self.body.setVisible(self.active)
        self.overlay.set_edit_mode(True)
        self.overlay.alignment.bar.adjustSize()
        self.overlay.alignment.keep_controls_visible()
        self.overlay.update()

    def mode_state(self):
        editing = self.overlay.edit_mode
        self.edit.setEnabled(not editing); self.play.setEnabled(editing)
        self.mode_label.setText('CHOOSE TARGET: click a marked ball. Play resumes after you release.' if self.quick_select else
                               'EDIT: game clicks blocked. Select or drag balls here.' if editing else
                               'PLAY: clicks reach the game. ' +
                               ('Auto align + scan: '+self.scan_scope.currentText()+'. Choose target ball finds routes.' if self.auto_scan.isChecked() else
                                'Auto scan off: use Scan balls after each shot.'))
        self.mode_label.setStyleSheet('color: #8ef2b3;' if editing else 'color: #ffd27e;')
        if not editing and hasattr(self,'auto_target') and self.auto_target.needs_choice:
            QtCore.QTimer.singleShot(0,self.auto_target.begin)

    def cancel(self):
        self.pending = self.dragging = None
        self.quick_select = self.quick_selected = False
        for button in self.pick_buttons.values(): button.setStyleSheet('')

    def choose_target(self):
        if self.stale or not self.scanned:
            self.info.setText('Use Align + scan first, then choose a marked target ball.')
            return
        self.overlay.set_edit_mode(True)
        self.cancel()
        self.quick_select = True
        self.mode_state()
        self.info.setText('Click a marked object ball. This click is protected; Play resumes after release.')

    def edit_and_scan(self):
        self.overlay.set_edit_mode(True)
        self.cancel(); self.mode_state()
        if self.stale or not self.scanned: self.overlay.scanner.begin(stay_edit=True)
        else: self.info.setText('Click your next target. Scan balls is available if a marker needs refreshing.')

    def radius_edited(self):
        if not self.setting_radius: self.auto_radius.setChecked(False)

    def follow_changed(self):
        self.live_aim = None; self.live_once = False
        self.live_contact = None
        self.live_measurement = None; self.live_ray_origin = None
        if hasattr(self, 'aim_status'):
            self.aim_status.setText('Waiting for a visible game guideline.' if self.follow.isChecked() else
                                    'Automatic aim off. Read game aim or use Set aim direction.')
        self.overlay.update()

    def accept_aim(self, aim, contact=None, precise=False, ray_origin=None, measurement=None):
        if self.physics.pull.active:return  # The game locks aim during pullback.
        self.live_aim = aim
        self.live_ray_origin = ray_origin if aim is not None else None
        self.live_measurement = measurement if aim is not None else None
        self.live_precise = bool(aim is not None and precise)
        self.live_contact = contact
        self.live_at = time.monotonic()
        self.live_once = not self.follow.isChecked()
        if aim is not None:
            self.last_preview = {'at':time.monotonic(),'table':list(self.overlay.table_rect.getRect()),
                                 'radius':self.radius.value(),'cue':self.cue,'aim':aim,'contact':contact,'aim_precise':self.live_precise,
                                 'measured_guide':self.live_measurement,
                                 'balls':[(b.center,b.identity.number) for b in self.identities.balls],
                                 'target':self.target,'selected_pocket':self.selected_route.pocket if self.selected_route else None}
            if self.physics.enabled.isChecked():
                self.last_preview['physics_inputs']=self.physics.dump()
        self.aim_status.setText(('Game aim detected. Cyan/red extend it; green shows the selected pot.' if not self.live_once else
                                'Aim snapshot read. Read again after aiming; green is the selected pot.') if aim else
                                'White guideline not clear. Aim in the game, or use Set aim direction.')
        self.update_match()
        if aim is not None and self.cue is not None:
            inputs=self.direction_inputs()
            _,obj,rest=self.direction_paths(inputs)
            risk=recontact_risk(obj,rest,inputs['table'].radius)
            self.last_preview['direction_source']=inputs['source']
            self.last_preview['exact_read_reason']=self.physics.exact_read_reason
            self.last_preview['exact_binding_reason']=self.physics.exact_binding.reason
            self.last_preview['target_status']=self.auto_target.status.text()
            self.last_preview['group']=self.auto_target.group_name()
            self.last_preview['player']=self.auto_target.player()
            self.last_preview['recontact_possible']=risk is not None
            if risk and not self.physics.enabled.isChecked():
                self.aim_status.setText(self.aim_status.text()+' Possible cue re-hit; dotted continuation is uncertain. Cyan = cue, coral = hit ball.')
        self.overlay.update()

    def update_match(self):
        if self.selected_route is None:return
        inputs=self.direction_inputs()
        if inputs is None:return
        error = aim_error(inputs['cue'], inputs['aim'], self.route_contact(self.selected_route)[0])
        from pull_meter import green_alignment
        _,close=green_alignment(inputs['cue'],inputs['aim'],*self.route_contact(self.selected_route))
        rotate='Rotate %s %.2f° toward green' % ('clockwise / →' if error > 0 else 'counterclockwise / ←', abs(error))
        text=rotate
        if close:
            _,obj,_=self.direction_paths(inputs)
            target_matches=(obj is not None and self.target is not None and
                            (obj.points[0]==self.target or (inputs['source']=='exact-companion' and
                             length(sub(obj.points[0],self.target))<=min(2.,inputs['table'].radius*.3))))
            matches=(target_matches and obj.end=='pocket'
                     and obj.index==self.selected_route.pocket)
            if getattr(self.selected_route,'strategy_goal',None)=='defense':
                text='Aim close to the selected safety; match its power and spin.'
            elif getattr(self.selected_route,'checked_pot',None):
                text=f'Aim close for first hit {self.target_name()} → pot #{self.selected_route.pot_number}; match the checked power and spin.'
            elif matches:text='Aim matches within %.2f° (geometric estimate)' % abs(error)
            elif inputs['contact'] is not None:
                text='Aim close, but the visible contact predicts a different path. Selected pot is not confirmed.'
            else:text=rotate+' — current path misses the selected pot.'
        self.aim_status.setText(text + (' — snapshot; read again after moving' if self.live_once else ''))

    def remember_edit(self):
        self.undo_map = (self.cue, self.target, self.aim, list(self.obstacles), self.scanned, self.stale)
        self.undo_ids = copy.deepcopy(self.identities)
        self.undo_button.setEnabled(True)

    def undo_edit(self):
        if self.undo_map is None: return
        self.cue,self.target,self.aim,self.obstacles,self.scanned,self.stale = self.undo_map
        self.identities = self.undo_ids
        self.undo_map = None; self.undo_button.setEnabled(False)
        self.cancel(); self.changed(); self.find_routes()

    def expire_aim(self):
        if self.physics.pull.active:return
        if self.live_aim is not None and not self.live_once and time.monotonic()-self.live_at > .9:
            self.live_aim = None
            self.aim_status.setText('Game aim unavailable. Show a clear guideline or read it again.')
            self.overlay.update()

    def detected_radius(self, value):
        if self.auto_radius.isChecked():
            self.setting_radius = True
            self.radius.setValue(value)
            self.setting_radius = False

    def translate(self, dx, dy):
        for key in ('cue', 'target', 'aim'):
            p = getattr(self, key)
            if p is not None: setattr(self, key, (p[0]+dx, p[1]+dy))
        self.obstacles = [(x+dx, y+dy) for x,y in self.obstacles]
        self.invalidate()

    def accept_scan(self, balls, cue_index, radius, elapsed, identities=(), automatic=False):
        # A visual scan can check location, but cannot demote an established
        # engine identity to a color guess when a badge turns away or is hidden.
        if self.rack_identity.active:
            current=self.physics.exact_current()
            if current is not None:return self.accept_exact_map(*current)
            if not self.stale:self.invalidate()
            self.info.setText('Ball identities retained. Waiting for verified positions and table alignment.')
            return False
        if len(balls)==16:
            self.inventory_pending=None;self.missing_numbers.clear()
            self.auto_target.hud_group=None
            self.auto_target.group.setCurrentIndex(0)
            self.exact_inventory=None
        old_target = self.identities.number(self.target,self.radius.value())
        self.identities.update(balls,list(identities),radius)
        self.identities.resolve_inventory(self.missing_numbers)
        if cue_index is not None: self.identities.correct(balls[cue_index],0,radius,manual=False)
        else:
            # None is an explicit detector abstention, including ambiguity.
            # Do not turn a retained/ambiguous white identity into a chosen cue.
            for ball in self.identities.balls:
                if ball.identity.number==0:
                    ball.identity.number=None;ball.manual=False
        self.cancel()
        self.undo_map = None; self.undo_button.setEnabled(False)
        self.cue = balls[cue_index] if cue_index is not None else None
        self.target = self.aim = None
        self.obstacles = [p for i,p in enumerate(balls) if i != cue_index]
        self.detected_radius(radius)
        self.scanned = True; self.stale = False; self.changed()
        self.pending = 'target' if self.cue is not None else 'cue'
        if automatic:
            self.pending = None
            match = next((b for b in self.obstacles if old_target is not None and self.identities.number(b,radius) == old_target),None)
            if match is not None:
                self.target = match; self.obstacles.remove(match); self.find_routes()
        self.info.setText(f'{len(balls)} candidate circles in {elapsed:.1f}s. ' +
                          ('Extra circles detected: remove false markers. ' if len(balls) > 16 else '') +
                          ('Click your target ball. Check for missed balls.' if self.cue is not None else
                           'Waiting for a clear cue — the placement hand may be covering it. Auto scan resumes when it is visible.'))
        if automatic:
            self.info.setText(f'Auto scan: {len(balls)} balls ready. ' +
                              ('Target kept; check the refreshed route.' if self.target else 'Choose target ball for pocket routes.') +
                              (' Waiting for a clear cue; automatic scanning continues.' if self.cue is None else ''))
        self.auto_target.request()

    def accept_exact_map(self,data,table):
        """Replace color guesses only after an independent current-table binding."""
        from exact_measurements import numbered_map
        from ball_identity import Identity,TrackedBall
        values=numbered_map(data,table)
        if values is None:return False
        previous_generation=self.rack_identity.generation
        if not self.rack_identity.accept(data):
            if not self.stale:self.invalidate()
            self.info.setText(self.rack_identity.reason)
            return False
        new_rack=previous_generation>0 and self.rack_identity.generation!=previous_generation
        missing={b['number'] for b in data['balls'] if b['state']==4}
        if (new_rack or self.exact_match_session is not None and self.exact_match_session!=data['session']
                or self.exact_inventory and not missing and len(values)==16):
            self.auto_target.hud_group=None
            self.inventory_pending=None
        self.exact_match_session=data['session']
        self.exact_inventory=set(missing)
        remembered=self.group_resume.sync(data,self.auto_target.hud_groups)
        if remembered!=self.auto_target.hud_groups:
            self.auto_target.hud_groups=remembered
            self.auto_target.request()
        inventory_changed=self.missing_numbers!=missing
        self.missing_numbers=missing
        previous_scene=self.verified_route_scene
        self.verified_route_scene=(self.physics.frame_key(),table,tuple(sorted(center for center,number in values)))
        if (self.scanned and not self.stale and self.cue is not None
                and len(values)==len(self.identities.balls) and all(
                any(b.identity.number==number and length(sub(center,b.center))<.10
                    for b in self.identities.balls) for center,number in values)):
            if previous_scene!=self.verified_route_scene or inventory_changed:
                selected=(self.selected_route.pocket,self.selected_route.rail) if self.selected_route else None
                self.find_routes()
                if selected is not None:
                    for i,route in enumerate(self.routes,1):
                        if (route.pocket,route.rail)==selected:self.choices.setCurrentIndex(i);break
                self.auto_target.request()
            return False
        previous_target=None if new_rack else self.target
        previous_number=(self.identities.number(previous_target,self.radius.value())
                         if previous_generation>0 and not new_rack else None)
        previous_route=(self.selected_route.pocket,self.selected_route.rail) if self.selected_route else None
        self.identities.balls=[TrackedBall(center,Identity((number,),number,1.)) for center,number in values]
        self.cue=next(center for center,number in values if number==0)
        self.target=None
        if previous_number is not None:
            self.target=next((center for center,number in values if number==previous_number and number!=0),None)
        elif previous_target is not None:
            candidates=sorted((length(sub(center,previous_target)),number,center) for center,number in values if number!=0)
            if candidates and candidates[0][0]<=table.radius*.6:
                self.target=candidates[0][2]
        self.obstacles=[center for center,number in values if number!=0 and center!=self.target]
        self.scanned=True;self.stale=False
        self.changed()
        self.confirm.setChecked(True)
        if self.target is not None:
            self.find_routes()
            if previous_route is not None:
                for i,route in enumerate(self.routes,1):
                    if (route.pocket,route.rail)==previous_route:self.choices.setCurrentIndex(i);break
        self.info.setText(f'{len(values)} balls mapped from verified game identities.')
        self.auto_target.request();self.overlay.update()
        return True

    def accept_inventory(self, rows):
        if rows != self.inventory_pending:
            self.inventory_pending=rows;return
        from ball_inventory import absent_numbers
        # A partial HUD cannot resurrect confirmed potted balls or overwrite
        # the complete, explicit game identity set with color-derived absence.
        if self.exact_inventory is not None:
            self.missing_numbers=set(self.exact_inventory)
        else:self.missing_numbers.update(absent_numbers(rows))
        self.auto_target.inventory(rows)
        previous=self.target_name()
        self.identities.resolve_inventory(self.missing_numbers)
        if self.target_name()!=previous:self.refresh_route_labels()
        self.overlay.update()

    def edit_identities(self):
        dialog = QtWidgets.QDialog(self.overlay.alignment.bar)
        dialog.setWindowTitle('Ball numbers — starting rack works best')
        dialog.setWindowFlags(dialog.windowFlags() | QtCore.Qt.WindowStaysOnTopHint)
        layout = QtWidgets.QVBoxLayout(dialog)
        message = QtWidgets.QLabel('Labels use visible numbers, color/stripes and tracking. ? means uncertain.\nReview possible number pairs here; scan the rack before breaking when possible.')
        layout.addWidget(message)
        table = QtWidgets.QTableWidget(0,2); table.setHorizontalHeaderLabels(['Marker / table position','Number'])
        table.setStyleSheet('QTableWidget { color: #eeeeee; background: #20252b; } QComboBox { color: #111111; background: #ffffff; }')
        centers = ([self.cue] if self.cue else [])+([self.target] if self.target else [])+self.obstacles
        choices = []
        for row,center in enumerate(centers):
            table.insertRow(row)
            label = self.identities.label(center,self.radius.value())
            rect = self.overlay.table_rect
            item = QtWidgets.QTableWidgetItem(f'{label} · {100*(center[0]-rect.x())/rect.width():.0f}% across, {100*(center[1]-rect.y())/rect.height():.0f}% down')
            item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable); table.setItem(row,0,item)
            choice = QtWidgets.QComboBox(); choice.addItem('Unknown',None); choice.addItem('Cue',0)
            for n in range(1,16): choice.addItem(str(n),n)
            number = self.identities.number(center,self.radius.value())
            choice.setCurrentIndex(choice.findData(number)); table.setCellWidget(row,1,choice)
            choices.append((center,choice,number))
        table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        layout.addWidget(table)
        status = QtWidgets.QLabel(); layout.addWidget(status)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        def save():
            numbers = [choice.currentData() for _,choice,_ in choices if choice.currentData() is not None]
            if len(numbers) != len(set(numbers)):
                status.setText('Each number can appear once. Change the duplicate to Unknown.'); return
            self.remember_edit()
            for center,choice,original in choices:
                if choice.currentData() != original: self.identities.correct(center,choice.currentData(),self.radius.value())
            cue = next((center for center,choice,_ in choices if choice.currentData() == 0),None)
            if cue != self.cue:
                all_balls = [b for b in centers if b != cue]
                self.cue = cue
                if self.target == cue: self.target = None
                self.obstacles = [b for b in all_balls if b != self.target]
                self.changed()
            self.overlay.update(); dialog.accept()
        buttons.accepted.connect(save); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        dialog.resize(500,420); dialog.exec_()

    def arm(self, key):
        self.overlay.set_edit_mode(True)
        previous = self.pending
        self.cancel()
        if key == 'other' and previous == 'other':
            self.info.setText('Obstacle marking finished. Check every ball, then confirm the map.')
            return
        if key == 'new':
            self.remember_edit()
            self.cue = self.target = self.aim = None; self.obstacles = []
            self.stale = False; self.changed()
            self.scanned = False
            self.identities.balls = []
            self.inventory_pending=None;self.missing_numbers.clear()
            self.exact_inventory=None;self.exact_match_session=None
            self.rack_identity.clear()
            self.auto_target.hud_group=None
            self.info.setText('New shot: click Set cue ball, then its center on the table.')
            return
        if key == 'aim': self.follow.setChecked(False)
        self.pending = key
        self.pick_buttons[key].setStyleSheet('background: #24744d;')
        self.info.setText({'cue': 'Click the center of the white cue ball.',
                           'target': 'Click the center of the ball you want to pot.',
                           'other': 'Click each remaining ball once. Click this button or another tool when finished.',
                           'aim': 'Click where you want the cue to aim; a small offset beside the target changes the cut angle.',
                           'remove': 'Click a marked ball to remove it.'}[key])

    def changed(self, *args):
        self.revision += 1
        self.live_aim = None; self.live_once = False
        self.live_contact = None
        self.live_measurement = None; self.live_ray_origin = None
        self.last_preview = None
        self.routes = []; self.selected_route = None
        self.rejected = {}; self.blocked_marker = None
        self.choices.blockSignals(True); self.choices.clear()
        self.choices.addItem('No pocket route selected'); self.choices.blockSignals(False)
        self.route_help.setText('Choose a target ball to see its suggested shot.' if self.target is None else
                                'Route needs refreshing for the current ball positions.')
        self.confirm.setChecked(False); self.find.setEnabled(False)
        self.overlay.update()

    def invalidate(self):
        self.undo_map = None; self.undo_button.setEnabled(False)
        self.stale = True; self.cancel(); self.changed()
        self.info.setText('Positions need checking. Update or clear the map after balls move, then confirm all balls.')

    def confirm_changed(self, checked):
        self.find.setEnabled(self.cue is not None and self.target is not None)
        if checked:
            self.stale = False
        self.overlay.update()

    def nearest(self, pos):
        items = ([('cue', self.cue)] if self.cue else []) + ([('target', self.target)] if self.target else [])
        items += list(enumerate(self.obstacles))
        near = [(length(sub(p, pos)), key) for key, p in items]
        return min(near, key=lambda a: a[0])[1] if near and min(v[0] for v in near) <= max(18, self.radius.value()+5) else None

    def put(self, key, pos):
        if key=='target':self.auto_target.manual()
        l, t, r, b = self.table().bounds
        pos = (min(r, max(l, pos[0])), min(b, max(t, pos[1])))
        old = self.obstacles[key] if isinstance(key,int) else getattr(self,key,None)
        match = self.identities.nearest(old,self.radius.value())
        if match and key == self.dragging: match.center = pos
        if isinstance(key, int): self.obstacles[key] = pos
        else:
            setattr(self, key, pos)
            if key == 'target': self.aim = None
        self.changed()

    def press(self, pos, button):
        if button != QtCore.Qt.LeftButton:
            choosing = self.quick_select
            self.cancel()
            if choosing: self.overlay.set_edit_mode(False)
            return
        pos = pair(pos)
        if not self.overlay.table_rect.contains(point(pos)): return
        if self.quick_select:
            hit = self.nearest(pos)
            if not isinstance(hit, int) and hit != 'target':
                self.info.setText('Click a marked object ball, or Play to cancel. Correct missing markers in Manual tools.')
                return
            self.remember_edit()
            if isinstance(hit, int):
                selected = self.obstacles.pop(hit)
                if self.target is not None: self.obstacles.append(self.target)
                self.put('target', selected)
            self.quick_selected = True
            self.find_routes()
            if self.cue is None:self.info.setText('Target selected. Waiting for the cue; Manual tools → Set cue ball can correct it.')
            return
        self.remember_edit()
        key = self.pending
        if key == 'remove':
            hit = self.nearest(pos)
            center = self.obstacles[hit] if isinstance(hit,int) else getattr(self,hit,None) if hit else None
            identity = self.identities.nearest(center,self.radius.value())
            if identity is not None: self.identities.balls.remove(identity)
            if isinstance(hit, int): self.obstacles.pop(hit)
            elif hit: setattr(self, hit, None)
            self.changed(); self.cancel()
        elif key == 'other':
            if self.nearest(pos) is None:
                self.obstacles.append(pos); self.changed()
                self.info.setText(f'{len(self.obstacles)} other balls marked. Keep clicking the remaining balls, or select another tool.')
        elif key in ('cue', 'target', 'aim'):
            if key in ('cue', 'target'):
                hit = self.nearest(pos)
                if isinstance(hit, int):
                    pos = self.obstacles.pop(hit)
                    old = getattr(self, key)
                    if old is not None: self.obstacles.append(old)
            self.put(key, pos); self.cancel()
            if key == 'cue': self.identities.correct(pos,0,self.radius.value())
            if key == 'target': self.find_routes()
            else: self.info.setText('Drag a marker to correct it. Green routes use all marked balls as obstacles.')
        else:
            self.dragging = self.nearest(pos)
            if self.scanned and isinstance(self.dragging, int):
                selected = self.obstacles.pop(self.dragging)
                if self.target is not None: self.obstacles.append(self.target)
                self.put('target', selected); self.dragging = 'target'
                self.find_routes()

    def move(self, pos):
        if self.dragging is not None: self.put(self.dragging, pair(pos))

    def release(self):
        if self.quick_select and self.quick_selected:
            # Keep the native protection until the selecting click is fully up.
            self.overlay.set_edit_mode(False)
            return
        dragged = self.dragging
        self.dragging = None
        if dragged is not None and self.cue is not None and self.target is not None:
            self.find_routes()

    def find_routes(self):
        if self.lucky is not None:return
        if self.cue is None or self.target is None or self.stale: return
        self.find.setEnabled(True)
        table,verified=self.route_scene()
        error = validate_map(table, [self.cue, self.target]+self.obstacles,verified)
        if error:
            self.info.setText(error); self.confirm.setChecked(False); return
        self.rejected = {}; self.blocked_marker = None
        self.routes = pocket_routes(table, self.cue, self.target, list(enumerate(self.obstacles)), self.rejected,verified_positions=verified)
        self.choices.blockSignals(True); self.choices.clear(); self.choices.addItem('Show all routes')
        names = ['top left', 'top middle', 'top right', 'bottom left', 'bottom middle', 'bottom right']
        for route in self.routes:
            self.choices.addItem(f'Hit {self.target_name()} → {names[route.pocket]} · {route.rail}'+(' · cue re-hit risk' if route.recontact else ''))
            self.choices.setItemData(self.choices.count()-1,self.route_instructions(route),QtCore.Qt.ToolTipRole)
        for pocket in sorted(self.rejected): self.choices.addItem(f'Why no direct → {names[pocket]}?', pocket)
        self.choices.blockSignals(False); self.selected_route = None
        self.choices.view().setMinimumWidth(min(800,max(self.choices.width(),
            max(self.choices.fontMetrics().horizontalAdvance(self.choices.itemText(i)) for i in range(self.choices.count()))+40)))
        self.route_help.setText('No clear pocket route found. Check the markers or choose another target.')
        self.info.setText(f'{len(self.routes)} routes. Cue re-hit risks rank last; dotted continuations are uncertain. Choose “Why no direct” for blocked pockets.'
                          if self.routes else 'No clear route found through three banks. Check the map or try another target.')
        if self.routes: self.choices.setCurrentIndex(1)
        self.overlay.update()

    def target_name(self):
        label=self.identities.label(self.target,self.radius.value()) if self.target is not None else '?'
        return f'#{label}' if label!='?' else 'the selected ball (number unknown)'

    def refresh_route_labels(self):
        names=['top left','top middle','top right','bottom left','bottom middle','bottom right']
        for i,route in enumerate(self.routes,1):
            from physical_route_ui import destination
            self.choices.setItemText(i,f'Hit {self.target_name()} → {destination(route)} · {route.rail}'+(' · cue re-hit risk' if route.recontact else ''))
            self.choices.setItemData(i,self.route_instructions(route),QtCore.Qt.ToolTipRole)
        if self.selected_route:self.route_help.setText(self.route_instructions(self.selected_route))

    def route_contact(self,route):
        radius=self.radius.value()
        if getattr(route,'physical_checked',False):
            return route.ghost,self.physics.model_table().radius
        if self.physics.engine_trial() and self.target is not None:
            try:radius=self.physics.model_table().radius
            except ValueError:return route.ghost,radius
            normal=unit(sub(self.target,route.ghost))
            return tuple(self.target[i]-2*radius*normal[i] for i in (0,1)),radius
        return route.ghost,radius

    def route_instructions(self,route):
        from physical_route_ui import instructions
        checked=instructions(self,route)
        if checked:return checked
        names=['top left','top middle','top right','bottom left','bottom middle','bottom right']
        l,t,r,b=self.route_scene()[0].bounds
        rails=[]
        for x,y in route.path.points[1:-1]:
            rails.append(min(((abs(x-l),'left'),(abs(x-r),'right'),(abs(y-t),'top'),(abs(y-b),'bottom')))[1]+' cushion')
        finish=names[route.pocket]+' pocket'
        travel=' → '.join(rails+[finish])
        return (f'First hit: {self.target_name()}. Aim the cue along green into the green contact circle.\n'
                f'Then {self.target_name()} → {travel}. {route.cut:.0f}° cut. '+
                ('Possible cue re-hit: dotted continuation and pocket outcome are uncertain.' if route.recontact else
                 'Green is direction only. Use the checked power below when available; otherwise no pot power is established.'))

    def select_route(self, index):
        self.selected_route = self.routes[index-1] if 0 < index <= len(self.routes) else None
        self.blocked_marker = None
        self.route_help.setText('Showing all routes for '+self.target_name()+'. Choose one option to isolate its path.')
        if index > len(self.routes):
            pocket = self.choices.itemData(index)
            if pocket in self.rejected:
                reason, self.blocked_marker = self.rejected[pocket]
                self.info.setText(reason + ('. Blocking marker highlighted in pink.' if self.blocked_marker is not None else '.'))
                self.route_help.setText('No direct route for '+self.target_name()+': '+reason+'.')
        if self.selected_route:
            self.route_help.setText(self.route_instructions(self.selected_route))
            self.banks.setValue(max(self.banks.value(), self.selected_route.path.banks))
            if getattr(self.selected_route,'strategy_goal',None)=='defense':
                from defense_summary import label
                self.info.setText(label(getattr(self.selected_route,'defense',None) or {}).capitalize()+': match the shown direction, power and spin. Opponent replies remain possible.')
            else:
                self.info.setText(f'{self.selected_route.cut:.0f}° cut. ' + ('Thin cut: sensitive to aim and ball-center error.' if self.selected_route.cut > 60 else 'Match the green cue approach in Play.'))
            if self.selected_route.recontact:
                self.info.setText(self.info.text()+' Possible cue re-hit after a bank. Power/spin determine whether the balls meet; dotted continuation is uncertain.')
        self.update_match()
        self.overlay.update()

    def paint(self, painter):
        from lucky_shot_ui import paint as paint_lucky
        if paint_lucky(self,painter):return
        from cue_placement_ui import paint as paint_placement
        if paint_placement(self,painter):return
        self.physics.pull.paint(painter)
        r = self.radius.value()
        if self.stale and not self.overlay.edit_mode:
            if self.physics.exact_current() is not None and self.physics.power_pull_mode():
                self.physics.paint(painter)
                return
            message='Waiting for a stable scan…' if self.auto_scan.isChecked() else 'Scan balls before planning the next shot'
            game=getattr(self.overlay,'game_window',None)
            if self.auto_scan.isChecked() and self.scan_scope.currentIndex()==1 and game:
                turn=game.layout.player_turn
                if turn.readable and turn.player==1:message='Player 2 turn — waiting for Player 1'
                elif not turn.readable or turn.player!=0:message='Waiting for a readable Player 1 timer'
            if self.physics.exact_read_reason.startswith('Companion stopped'):
                message='Companion stopped — open its Chrome icon → Start on this game tab'
            painter.setPen(QtGui.QColor('#ffda70'))
            painter.drawText(self.overlay.table_rect.topLeft()+QtCore.QPointF(15,25),message)
            return
        colors = {'cue': '#68e2ff', 'target': '#ff5a67', 'other': '#ffda70'}
        def line(path, color, dashed=False, uncertain=False):
            pen = QtGui.QPen(QtGui.QColor(color), self.overlay.line_thickness)
            if dashed: pen.setStyle(QtCore.Qt.DashLine)
            if uncertain: pen.setStyle(QtCore.Qt.DotLine)
            painter.setPen(pen); painter.setBrush(QtCore.Qt.NoBrush)
            for a, b in zip(path.points, path.points[1:]): painter.drawLine(point(a), point(b))
            if path.points:
                end = point(path.points[-1])
                if path.end == 'ball':
                    painter.drawLine(end+QtCore.QPointF(-5,-5), end+QtCore.QPointF(5,5))
                    painter.drawLine(end+QtCore.QPointF(-5,5), end+QtCore.QPointF(5,-5))
                elif path.end == 'pocket': painter.drawEllipse(end, 5, 5)
                elif path.end == 'limit': painter.drawText(end+QtCore.QPointF(5,-5), 'limit')
        def uncertain(path,distance,color,dashed=False):
            before,after=split_uncertain_path(path,distance)
            # Uncertainty changes the stroke, never which ball the color means.
            line(before,color,dashed);line(after,color,uncertain=True)
        legend_offset=12
        def path_label(path,text,color):
            nonlocal legend_offset
            if not path:return
            for a,b in zip(path.points,path.points[1:]):
                size=length(sub(b,a))
                if size<30:continue
                dx,dy=(b[0]-a[0])/size,(b[1]-a[1])/size
                distance=min(45,size*.5)
                tip=point((a[0]+dx*distance,a[1]+dy*distance))
                painter.save()
                painter.setPen(QtGui.QPen(QtGui.QColor(color),2))
                for sign in (-1,1):
                    painter.drawLine(tip,tip+QtCore.QPointF(-dx*7-sign*dy*4,-dy*7+sign*dx*4))
                font=painter.font();font.setBold(True);font.setPixelSize(11);painter.setFont(font)
                width=painter.fontMetrics().horizontalAdvance(text)+8
                # Labels live between the warning row and top rail. Only the
                # small arrow stays on the shot, so text cannot mask the aim.
                height=max(26,painter.fontMetrics().height()+10)
                box=QtCore.QRectF(self.overlay.table_rect.left()+legend_offset,
                                 self.overlay.table_rect.top()-height-4,width,height)
                legend_offset+=width+12
                painter.fillRect(box,QtGui.QColor(22,33,43,235))
                painter.setPen(QtGui.QColor(color));painter.drawText(box,QtCore.Qt.AlignCenter,text)
                painter.restore()
                break
        warnings=[]
        use_physics=self.physics.power_pull_mode() or self.physics.has_display_preview()
        inputs=self.direction_inputs()
        if inputs and not self.stale and not use_physics:
            # Unrelated touching markers must not suppress the incoming guide.
            # Only a cue starting outside the cloth or inside another ball is
            # unusable for this first-contact preview.
            if inputs['table'].contains(inputs['cue']) and all(length(sub(inputs['cue'],b)) >= 2*inputs['table'].radius-.25 for _,b in inputs['balls']):
                first, obj, cue = self.direction_paths(inputs)
                line(first, '#68e2ff')
                risk=recontact_risk(obj,cue,inputs['table'].radius)
                if risk:
                    uncertain(obj,risk.object_distance,'#ff5a67')
                    uncertain(cue,risk.cue_distance,'#68e2ff',True)
                    warnings.append(risk)
                else:
                    if obj: line(obj, '#ff5a67')
                    if cue: line(cue, '#68e2ff', True)
                if obj:
                    identity=self.identities.label(obj.points[0],r)
                    path_label(obj,'HIT '+('#'+identity if identity and identity!='?' else 'BALL'),'#ff5a67')
                path_label(cue,'CUE','#68e2ff')
        for route in ([self.selected_route] if self.selected_route else self.routes if self.choices.currentIndex() == 0 else []):
            if route.recontact:
                uncertain(route.path,route.recontact.object_distance,'#76ff91',True)
                warnings.append(route.recontact)
            else:line(route.path, '#76ff91', True)
            checked_pot=getattr(route,'checked_pot',None)
            if checked_pot:line(checked_pot,'#76ff91',True)
            painter.setPen(QtGui.QPen(QtGui.QColor('#76ff91'),max(2,self.overlay.line_thickness),QtCore.Qt.DashLine))
            painter.setBrush(QtCore.Qt.NoBrush)
            ghost,contact_radius=self.route_contact(route)
            checked_cue=getattr(route,'checked_cue',None)
            if checked_cue:
                line(checked_cue,'#b5e8b8',True,uncertain=getattr(route,'position_sensitive',False))
                from physical_route_ui import contact_point
                contact=contact_point(route,self.target,contact_radius)
                if contact:painter.drawEllipse(point(contact),contact_radius,contact_radius)
                if checked_cue.end!='pocket':
                    stop=point(checked_cue.points[-1])
                    spread=max(contact_radius,getattr(route,'position_spread',0.))
                    painter.setPen(QtGui.QPen(QtGui.QColor('#b5e8b8'),1,QtCore.Qt.DotLine))
                    painter.drawEllipse(stop,spread,spread)
            else:
                painter.drawLine(point(self.cue), point(ghost))
                painter.drawEllipse(point(ghost), contact_radius, contact_radius)
            if self.selected_route is route:
                # Arrowheads distinguish the chosen instructions from live aim.
                arrow_path=split_uncertain_path(route.path,route.recontact.object_distance)[0] if route.recontact else route.path
                legs=(list(zip(checked_cue.points,checked_cue.points[1:])) if checked_cue else [(self.cue,ghost)])+list(zip(arrow_path.points,arrow_path.points[1:]))
                if checked_pot:legs+=list(zip(checked_pot.points,checked_pot.points[1:]))
                painter.setPen(QtGui.QPen(QtGui.QColor('#76ff91'),2))
                for a,b in legs:
                    size=length(sub(b,a))
                    if size<25:continue
                    dx,dy=(b[0]-a[0])/size,(b[1]-a[1])/size
                    tip=((a[0]+b[0])/2,(a[1]+b[1])/2)
                    for sign in (-1,1):
                        painter.drawLine(point(tip),point((tip[0]-dx*8-sign*dy*4,tip[1]-dy*8+sign*dx*4)))
        if use_physics:
            self.physics.paint(painter)
        elif self.physics.enabled.isChecked() and self.physics.failed_validation():
            painter.setPen(QtGui.QColor('#ffda70'))
            painter.drawText(self.overlay.table_rect.bottomLeft()+QtCore.QPointF(15,-12),'Geometric lines — power/spin stopping estimates paused')
        elif self.physics.enabled.isChecked() and self.physics.pocket_edge():
            painter.setPen(QtGui.QColor('#ffda70'))
            painter.drawText(self.overlay.table_rect.bottomLeft()+QtCore.QPointF(15,-12),'Pocket lip: geometric lines; power/spin estimate unavailable')
        elif self.physics.enabled.isChecked():
            if self.physics.source.currentIndex()==0 and not self.physics.pull.active:
                painter.save()
                painter.setPen(QtGui.QColor('#ffda70'))
                painter.drawText(self.overlay.table_rect.topLeft()+QtCore.QPointF(15,44),
                                 'Direction guide · pull cue for measured-power estimate')
                painter.restore()
        if warnings:
            painter.save()
            painter.setPen(QtGui.QPen(QtGui.QColor('#ffad42'),2))
            for risk in warnings:
                p=point(risk.point)
                painter.drawLine(p+QtCore.QPointF(-6,-6),p+QtCore.QPointF(6,6))
                painter.drawLine(p+QtCore.QPointF(-6,6),p+QtCore.QPointF(6,-6))
            font=painter.font();font.setBold(True);font.setPixelSize(12);painter.setFont(font)
            # Keep the notice in the gap below the avatars and above the rail.
            box=QtCore.QRectF(self.overlay.table_rect.left()+12,self.overlay.table_rect.top()-60,
                             self.overlay.table_rect.width()-24,28)
            painter.fillRect(box,QtGui.QColor(22,33,43,235))
            painter.drawText(box.adjusted(6,2,-6,-2),QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter|QtCore.Qt.TextWordWrap,
                             'Possible cue re-hit — dotted paths uncertain. Cyan: cue · Coral: hit ball')
            painter.restore()
        balls = ([('cue', self.cue, 'C')] if self.cue else []) + ([('target', self.target, 'T')] if self.target else [])
        balls += [('other', p, '') for i, p in enumerate(self.obstacles)]
        for kind, center, label in balls:
            color = QtGui.QColor(colors[kind]); painter.setPen(QtGui.QPen(color, 2))
            color.setAlpha(45 if self.overlay.edit_mode else 0); painter.setBrush(color)
            painter.drawEllipse(point(center), r, r)
        # Keep the ball surface visible. Spread crowded side labels onto clear
        # cloth, and paint them after every ring so later markers cannot erase them.
        painter.save()
        font = painter.font(); font.setBold(True); font.setPixelSize(max(9,round(r*1.15)))
        painter.setFont(font)
        labels = ['C' if kind == 'cue' else self.identities.label(center,r) for kind,center,_ in balls]
        centers = [center for _,center,_ in balls]
        metrics = painter.fontMetrics()
        sizes = [(metrics.horizontalAdvance(label)+6,metrics.height()+2) for label in labels]
        key = (tuple(centers),tuple(labels),tuple(sizes),r,tuple(self.overlay.table_rect.getRect()))
        if key != getattr(self,'_label_key',None):
            from ball_labels import side_labels
            self._label_boxes = side_labels(centers,sizes,r,self.overlay.table_rect.adjusted(3,3,-3,-3))
            self._label_key = key
        clear_cloth = QtGui.QPainterPath(); clear_cloth.addRect(self.overlay.table_rect)
        for center in centers: clear_cloth.addEllipse(point(center),r+1,r+1)
        painter.save(); painter.setClipPath(clear_cloth)
        for (kind,center,_),box in zip(balls,self._label_boxes):
            destination = box.center()
            delta = destination-point(center)
            distance = max(1,length((delta.x(),delta.y())))
            start = point(center)+delta*(r/distance)
            end = QtCore.QPointF(min(max(center[0],box.left()),box.right()),
                                min(max(center[1],box.top()),box.bottom()))
            color = QtGui.QColor(colors[kind]); color.setAlpha(140)
            painter.setPen(QtGui.QPen(color,1)); painter.drawLine(start,end)
        painter.restore()
        for (kind,center,_),label,box in zip(balls,labels,self._label_boxes):
            painter.setPen(QtCore.Qt.NoPen); painter.setBrush(QtGui.QColor('#16212b'))
            painter.drawRoundedRect(box,3,3)
            painter.setPen(QtGui.QColor(colors[kind]))
            painter.drawText(box,QtCore.Qt.AlignCenter,label)
        painter.restore()
        if isinstance(self.blocked_marker,int) and 0 <= self.blocked_marker < len(self.obstacles):
            painter.setPen(QtGui.QPen(QtGui.QColor('#ff55ee'),3)); painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawEllipse(point(self.obstacles[self.blocked_marker]),r+5,r+5)
        if self.stale:
            painter.setPen(QtGui.QColor('#ffda70'))
            painter.drawText(self.overlay.table_rect.topLeft()+QtCore.QPointF(15, 25), 'Update ball positions in Edit before planning the next shot')
        elif not self.confirm.isChecked():
            painter.setPen(QtGui.QColor('#ffda70'))
            painter.drawText(self.overlay.table_rect.topLeft()+QtCore.QPointF(15, 25),
                             'Green = checked shot estimate; follow its power and spin instructions' if
                             self.selected_route is not None and getattr(self.selected_route,'physical_checked',False)
                             and self.physics.exact_current() is not None else
                             'Green = unconfirmed pot route; check every ball marker' if self.routes else
                             'Scan balls, then click your target' if not self.scanned else 'Check all detected ball markers')
