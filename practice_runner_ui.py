from input_quantization import spin_matches
"""Explicitly armed practice batches using ordinary pointer input.

Never persisted as enabled; never clicks menus, purchases, or new opponents.
The measurement companion remains read-only. All input uses the app's existing
Windows mouse adapter, with fresh scene/turn/focus checks before each step.
"""
import copy
import json
import math
import time
from dataclasses import asdict
from pathlib import Path
from ctypes import wintypes
from PyQt5 import QtCore,QtWidgets
from exact_measurements import scene
from fine_aim import Input
from practice_runner import plan,same_shot,input_matches,check_release,attainable_plan,same_input_view,finished_rack
from turn_detection import PlayerTurnWatch,active_turn
from practice_spin import FAMILIES,LABELS,requested_spin
from practice_break import fresh_rack,break_setup
from match_control import PreparationClock,rack_identity,required_pocket,pocket_confirmed


def trial_spin(data,requested,guide):
    observed=tuple(data['controls']['spin'])
    if math.dist(observed,requested)<1e-6:return observed
    reading=guide.current()
    mapped=guide.mapped_target(reading,requested,for_advice=True) if reading else None
    return tuple(mapped['attainable']) if mapped else None


class TurnWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,float,object)
    inventory=QtCore.pyqtSignal(object,float)
    nomination=QtCore.pyqtSignal(object,float,object)
    def __init__(self,handle,bounds,table,parent,folder=None):
        super().__init__(parent);self.handle=handle;self.bounds=bounds;self.table=table;self.folder=folder
        self.capture_context=(bounds,table)
    def run(self):
        from window_capture import capture_window
        from spin_guide import read_spin
        from ball_inventory import remaining_rows,slot_rows
        from open_table_hud import unassigned_rows
        from practice_frames import Frames
        from exact_measurements import read_current
        evidence=Frames(self.folder/'table-frames') if self.folder else None
        recent=Frames(self.folder/'recent-table-frames',limit=4,byte_limit=3*1024**2,rolling=True) if self.folder else None
        next_inventory=0.
        while not self.isInterruptionRequested():
            at=time.monotonic()
            bounds,table=self.capture_context
            rgb=None
            before=read_current() if evidence else None
            try:
                rgb=capture_window(self.handle,bounds)
                value=active_turn(rgb,table) if rgb is not None else None
                if value is None and rgb is not None and self.folder:
                    import cv2
                    x,y,w,h=table
                    crop=rgb[max(0,round(y-.30*w)):max(0,round(y-.12*w)),max(0,round(x+.27*w)):max(0,round(x+.74*w))]
                    if crop.size:cv2.imwrite(str(self.folder/'unreadable-timer.png'),cv2.cvtColor(crop,cv2.COLOR_RGB2BGR))
                    (self.folder/'timer-crop.json').write_text(json.dumps(dict(table=table,bounds=bounds)))
                    self.folder=None
                spin=read_spin(rgb,table) if rgb is not None else None
            except Exception:value=None;spin=None
            self.ready.emit(value,at,spin)
            from pocket_prompt import rings
            from exact_measurements import read_rack_identity_status
            raw,_=read_rack_identity_status()
            hidden=raw and (raw.get('controls') or {}).get('diagnosticOnly') is True
            self.nomination.emit(rings(rgb,table) if hidden else None,at,bounds)
            if evidence and rgb is not None:
                after=read_current()
                evidence.add(rgb,before,after,table,bounds)
                recent.add(rgb,before,after,table,bounds)
            if rgb is not None and at>=next_inventory:
                try:
                    slots=slot_rows(rgb,table)
                    self.inventory.emit((remaining_rows(rgb,table,slots),unassigned_rows(rgb,table,slots)),at)
                except Exception:pass
                next_inventory=at+.5
            self.msleep(150)


class PlanWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object)
    def __init__(self,args,parent):
        super().__init__(parent);self.args=args
    def run(self):
        try:
            args=dict(self.args);options=args.pop('strategy_spins',())
            budget=args.pop('search_budget',11.)
            started=time.monotonic()
            cancelled=lambda:self.isInterruptionRequested() or time.monotonic()-started>=budget
            emergency=args.pop('emergency_compare',False)
            placed=args.pop('placed_candidate',None)
            placement_search=args.pop('placement_search',False)
            if break_setup(args['data']) is not None:
                from practice_break import prepare
                result=prepare(args['data'],args['table'],args['profile'],cancel=cancelled,
                    exclude_trials=args.get('exclude_trials',()))
            elif emergency:
                from emergency_foul import search
                result=search(args['data'],args['table'],args['profile'],args['group'],budget=min(2.,budget),
                    cancel=cancelled,exclude_trials=args.get('exclude_trials',()))
            elif placed is not None:
                from cue_placement import recheck
                result=recheck(args['data'],args['table'],args['profile'],placed,budget=min(1.5,budget),cancel=cancelled)
                if result.get('unavailable'):
                    result=plan(**dict(args,family='pots',budget=min(1.,budget)),cancel=cancelled)
            elif placement_search:
                from cue_placement import search
                from search_physics import search_session
                with search_session() as session:
                    result=search(args['data'],args['table'],args['profile'],args['group'],budget=min(3.,budget),cancel=cancelled)
                    result['candidate_search']=session.report()
                result['placement_search']=True
            elif args['family']=='strategy':
                from strategy_choice import choose
                from search_physics import search_session
                with search_session() as search:
                    result=(choose(args['data'],args['table'],args['profile'],args['group'],options,
                        budget=min(10.,max(0.,budget-1.)),cancel=cancelled,
                        exclude_targets=args.get('exclude_targets',()),exclude_trials=args.get('exclude_trials',()))
                        if not args.get('_contact') else {'unavailable':True,'reason':'Contact search budget used'})
                    result['candidate_search']=search.report()
                if result.get('unavailable') and not cancelled():
                    declined=result
                    with search_session() as contact_search:
                        result=plan(**dict(args,family='pots',_contact=True,budget=min(1.,max(0.,budget-(time.monotonic()-started)))),cancel=cancelled)
                        result['contact_candidate_search']=contact_search.report()
                    result.update(strategy_fallback=True,strategy_declined=declined)
                result.pop('checked_result',None)
                result['planning_seconds']=time.monotonic()-started
            else:result=plan(**dict(args,budget=min(args.get('budget',2.),budget)),cancel=cancelled)
        except Exception as error:result={'unavailable':True,'reason':str(error)}
        self.ready.emit(result)


class ReviewWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object)
    def __init__(self,folder,parent):
        super().__init__(parent);self.folder=folder
    def run(self):
        from practice_batch_review import review_until_ready
        from aim import CONFIG_FILE
        try:result=review_until_ready(self.folder,Path(CONFIG_FILE).parent/'Engine Measurements',
                                     cancel=self.isInterruptionRequested)
        except Exception as error:result={'error':str(error)}
        self.ready.emit(result)


class ReleaseWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object)
    def __init__(self,args,parent):
        super().__init__(parent);self.args=args
    def run(self):
        try:result=check_release(*self.args)
        except Exception as error:result=dict(accepted=False,reason=str(error))
        self.ready.emit(result)


class PracticeRunner(QtCore.QObject):
    def __init__(self,p,layout):
        super().__init__(p);self.p=p;self.io=p.keyboard_power_control
        self.running=False;self.held=False;self.worker=None;self.phase='off'
        self.turn_worker=None;self.turn=PlayerTurnWatch();self.review_worker=None
        self.review_queue=[];self.closing=False
        self.release_worker=None;self.release_result=None
        self.attainable_worker=None
        self.entry=None;self.last_point=None;self.last_scene=None;self.completed=0;self.pending_move=None
        self.match_mode=False;self.preparation=PreparationClock();self.match_rack=None;self.pending_match=None;self.pending_next_match=None
        self.button=QtWidgets.QPushButton('Practice testing…');layout.addWidget(self.button)
        self.status=QtWidgets.QLabel('Practice testing off');self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.dialog=QtWidgets.QDialog(p.overlay,QtCore.Qt.Window|QtCore.Qt.WindowCloseButtonHint)
        self.dialog.setWindowTitle('Automatic play — practice or current match');self.dialog.setMinimumWidth(470)
        box=QtWidgets.QVBoxLayout(self.dialog)
        note=QtWidgets.QLabel('Runs a bounded batch, or controls Player 1 in the current match, using mouse input. '
            'Experimental predictions can miss. No menus or new games are clicked. '
            'An intact rack uses a measured 100% power, centered-spin break. '
            'Automatically brings the game forward while armed. Escape stops control; accidental mouse movement is retried.');note.setWordWrap(True);box.addWidget(note)
        self.confirm=QtWidgets.QCheckBox('This is a practice table; control either player');box.addWidget(self.confirm)
        self.single_match=QtWidgets.QCheckBox('Current match only — control Player 1; never enter another game');box.addWidget(self.single_match)
        self.pocket_status=QtWidgets.QLabel('Pocket rules: detected automatically from the game');box.addWidget(self.pocket_status)
        self.call_eight=QtWidgets.QCheckBox('Manual fallback: call the 8-ball pocket if rules are unavailable');box.addWidget(self.call_eight)
        self.single_match.toggled.connect(lambda checked:self.confirm.setChecked(False) if checked else None)
        self.confirm.toggled.connect(lambda checked:self.single_match.setChecked(False) if checked else None)
        self.open_table=QtWidgets.QCheckBox('Open table: neither player has a group yet');box.addWidget(self.open_table)
        self.open_table.setToolTip('Use only before groups are assigned. A readable game assignment takes precedence.')
        self.player_one=QtWidgets.QComboBox();self.player_one.addItems(['Groups: read from game','Player 1: solids','Player 1: stripes'])
        self.player_one.setToolTip('Optional confirmation for resuming a late practice rack after restarting the app. Readable game groups take precedence.')
        box.addWidget(self.player_one)
        self.family=QtWidgets.QComboBox();self.family.addItems(LABELS)
        box.addWidget(self.family)
        row=QtWidgets.QHBoxLayout();self.limit_label=QtWidgets.QLabel('Maximum practice shots:');row.addWidget(self.limit_label)
        self.limit=QtWidgets.QSpinBox();self.limit.setRange(1,30);self.limit.setValue(8);row.addWidget(self.limit);box.addLayout(row)
        self.limit.setToolTip('Practice batches only. Online matches have no shot-count or batch-duration limit.')
        self.single_match.toggled.connect(lambda checked:self.limit.setEnabled(not checked))
        self.single_match.toggled.connect(lambda checked:self.limit_label.setEnabled(not checked))
        self.start_button=QtWidgets.QPushButton('Start selected mode');box.addWidget(self.start_button)
        self.next_match_button=QtWidgets.QPushButton('Ready for next match — Player 1 only');box.addWidget(self.next_match_button)
        self.next_match_button.setToolTip('Arm before entering a match. Automatically align the next intact online rack and play our turns, including the break. Stops after that match; never pays an entry fee or joins another game.')
        self.next_match_button.clicked.connect(lambda:self.arm_next_match(self.call_eight.isChecked()))
        self.stop_button=QtWidgets.QPushButton('STOP automatic play');box.addWidget(self.stop_button)
        self.detail=QtWidgets.QLabel('If the selected trial has no pot, try a legal contact experiment. Every planned shot and observed input is saved locally. A successful test does not certify normal shot advice.')
        self.detail.setWordWrap(True);box.addWidget(self.detail)
        self.button.clicked.connect(self.dialog.show)
        self.start_button.clicked.connect(self.start);self.stop_button.clicked.connect(lambda:self.stop('Stopped by user'))
        from city_session import CitySession
        self.city_session=CitySession(self,layout)
        from background_practice_ui import BackgroundPractice
        self.background=BackgroundPractice(self,layout)
        self.stop_button.clicked.connect(lambda:self.city_session.stop('Stopped by user'))
        self.timer=QtCore.QTimer(self);self.timer.setInterval(40);self.timer.timeout.connect(self.tick);self.timer.start()
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.shutdown)

    def tell(self,text):
        self.status.setText(text);self.detail.setText(text)

    def observe_hud(self,value,at,spin):
        if not self.running or at<getattr(self,'hud_changed_at',0.):return
        self.turn.observe(value,at)
        now=time.monotonic()
        state=(self.turn.readable,self.turn.player,self.turn.active_player)
        if state!=getattr(self,'logged_turn',None):
            self.logged_turn=state
            self.log('timer',reading=value,readable=state[0],player=state[1],owner=state[2],
                     capture_age=now-at,phase=self.phase)
        if self.turn.readable and self.turn.player in (0,1) and now-at<1:
            self.confirm_turn(self.turn.player,now)
        if (spin is not None and time.monotonic()-at<.8
                and self.p.overlay.game_window.rect(self.handle)==self.bounds):
            # The small HUD read is independent of slow table/route work.
            origin=self.local_point((0,0));scale=self.p.overlay.devicePixelRatioF()
            spin=dict(spin)
            for key in ('center','dot'):
                spin[key]=tuple(spin[key][i]+self.bounds[i]-origin[i] for i in (0,1))
            self.p.physics.spin_guide.observe(spin,(scale,scale),self.hud_context)

    def confirm_turn(self,player,now):
        """A failed search belongs to this turn, not every visit to the board."""
        if player==getattr(self,'confirmed_player',None):return
        self.confirmed_player=player
        self.preparation.observe(player,now)
        self.skipped.clear();self.trial_failures.clear();self.rejected.clear();self.rejected_trials={};self.spin_revealed.clear()
        self.cue_clicked=None;self.placement_attempted=None;self.placed_candidate=None;self.retries=0;self.contact_progress={}
        if self.phase=='waiting':self.phase_at=now
        self.log('turn-ready',player=player,phase=self.phase)

    def observe_groups(self,rows,at):
        if (not self.running or at<getattr(self,'hud_changed_at',0.) or time.monotonic()-at>.8 or
                self.p.overlay.game_window.rect(self.handle)!=self.bounds):return
        if not (isinstance(rows,tuple) and rows[1]):self.hud_open_at=0.
        # Use the existing two-matching-read gate. This fast HUD-only path is
        # independent of slow table fitting and ball recognition.
        if rows!=getattr(self,'pending_groups',None) or at-getattr(self,'groups_at',at)>1.5:
            self.pending_groups=rows;self.groups_at=at;return
        self.groups_at=at
        rows,unassigned=rows if isinstance(rows,tuple) else (rows,False)
        was_open=bool(getattr(self,'hud_open_at',0.))
        self.hud_open_at=at if unassigned else 0.
        if unassigned and not was_open:self.log('open-table-hud',reason='Both complete seven-slot rows are empty')
        before=dict(self.p.auto_target.hud_groups)
        self.p.auto_target.inventory(rows)
        if before!=self.p.auto_target.hud_groups:
            self.log('groups',groups=self.p.auto_target.hud_groups)

    def expire_open_table(self,before,after):
        if self.entry and self.entry.get('plan',{}).get('trial_goal')=='break':
            self.open_table.setChecked(True);return
        if not self.open_table.isChecked():return
        newly_potted=[b['number'] for a,b in zip(before['balls'],after['balls'])
                      if a['state']==1 and b['state']==4 and b['number'] not in (0,8)]
        if newly_potted:
            self.open_table.setChecked(False)
            self.log('open-table-ended',potted=newly_potted)

    def record_wait(self,reason):
        """Retain transitions and elapsed waits without logging every tick."""
        now=time.monotonic();previous=getattr(self,'wait_reason','')
        if previous==reason:return
        if previous:self.log('wait-ended',reason=previous,seconds=now-self.wait_started,phase=self.phase)
        self.wait_reason=reason;self.wait_started=now
        if reason:
            details={}
            if reason=='Waiting for a fresh, aligned stationary map':
                physics=self.p.physics;bound=physics.exact_binding.bound
                details=dict(reader=physics.exact_read_reason,binding=physics.exact_binding.reason,
                    binding_age=now-bound[3] if bound else None,
                    scanner_busy=self.p.overlay.scanner.busy,alignment_busy=self.p.overlay.alignment.busy,
                    placing=physics.pull.placing,blocked=physics.pull.blocked)
            self.log('waiting',reason=reason,phase=self.phase,**details)

    def reject_trial(self,data,player,aim_only=False):
        key=(scene(data),player)
        self.rejected.setdefault(key,set()).add(self.plan['target'])
        self.rejected_trials.setdefault(key,[]).append(dict(
            {k:self.plan[k] for k in ('target','angle','power','spin')},aim_only=aim_only))

    def log(self,event,**values):
        if not getattr(self,'folder',None):return
        with (self.folder/'events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(at=time.time(),event=event,**values),default=str)+'\n')

    def save_entry(self):
        if self.entry is not None:
            from measurement_host import atomic_json
            atomic_json(self.folder/f'attempt-{self.attempt:03d}.json',self.entry)

    def arm_batch(self,count,family,open_table=False,player_one=None):
        if self.running or self.held:return
        if not 1<=count<=30 or family not in FAMILIES:return
        self.confirm.setChecked(True);self.limit.setValue(count)
        self.open_table.setChecked(open_table)
        self.player_one.setCurrentIndex({None:0,'solids':1,'stripes':2}.get(player_one,0))
        self.family.setCurrentIndex(FAMILIES.index(family))
        self.start()

    def arm_match(self,call_eight=False):
        if self.running or self.held:return
        self.pending_next_match=None
        self.single_match.setChecked(True);self.call_eight.setChecked(call_eight)
        self.family.setCurrentIndex(FAMILIES.index('strategy'))
        self.player_one.setCurrentIndex(0);self.open_table.setChecked(False)
        self.start()

    def arm_next_match(self,call_eight=False):
        if getattr(getattr(self,'background',None),'active',False) or getattr(getattr(getattr(self,'city_session',None),'tab',None),'active',False):self.tell('Stop background practice before arming a match.');return
        if self.running or self.held or self.phase=='cancel':return
        p=self.p;game=p.overlay.game_window
        if not self.io.user or not game.find_recording_window():
            self.tell('Open one pool game browser window before arming the next match.');return
        if p.overlay.edit_mode or not p.overlay.locked or self.io.held or self.io.pending:
            self.tell('Switch to Play and finish any held pull before arming.');return
        from exact_measurements import read_rack_identity_status
        from next_match_wait import NextMatchWait
        data,_=read_rack_identity_status()
        previous=rack_identity(data) if data is not None else getattr(self,'match_rack',None)
        bounds=game.rect(game.handle)
        if bounds is None:self.tell('Game window is unavailable.');return
        self.single_match.setChecked(True);self.call_eight.setChecked(call_eight)
        self.family.setCurrentIndex(FAMILIES.index('strategy'))
        self.player_one.setCurrentIndex(0);self.open_table.setChecked(False)
        p.mode.setCurrentIndex(0);p.auto_scan.setChecked(True)
        self.pending_match=None
        self.pending_next_match=NextMatchWait(previous,game.handle,tuple(bounds),time.time(),time.monotonic()+180.)
        self.tell('Ready for the next match — enter it within 3 minutes. Our break and turns run automatically. Escape cancels.')
        self.dialog.hide()

    def review_finished(self,result):
        if not self.running and self.review_worker.folder==getattr(self,'folder',None):
            rows=[a for a in result.get('attempts',[]) if a.get('status')=='reviewed']
            pots=[a for a in rows if a.get('trial_goal','pot')=='pot']
            defensive=[a for a in rows if a.get('trial_goal')=='defense']
            message=(f"{sum(bool(a.get('intended_ball_potted')) for a in pots)}/{len(pots)} pot trials potted; "
                     f"{len(defensive)} defensive leaves; {len(rows)-len(pots)-len(defensive)} contact trials; "
                     f"{sum(bool(a.get('actual_launch_verified')) for a in rows)} launches matched requested inputs. "
                     'Report saved in this batch’s folder.') if rows else 'Review incomplete: '+result.get('error','no matching completed launch')
            missed=result.get('turn_audit',{}).get('no_release_turns',0)
            if missed:message=f'{missed} detected own turn(s) ended without a shot. '+message
            self.detail.setText(message)

    def queue_review(self,folder):
        if self.closing:return
        if folder not in self.review_queue:self.review_queue.append(folder)
        self.start_review()

    def start_review(self):
        if self.closing or not self.review_queue:return
        if self.review_worker and self.review_worker.isRunning():return
        if self.review_worker:self.review_worker.deleteLater()
        self.review_worker=ReviewWorker(self.review_queue.pop(0),self)
        self.review_worker.ready.connect(self.review_finished)
        self.review_worker.finished.connect(self.start_review)
        self.review_worker.start()

    def start(self):
        if self.p.lucky is not None:self.tell('Use Play this Lucky Shot for this minigame.');return
        if getattr(getattr(self,'background',None),'active',False) or getattr(getattr(getattr(self,'city_session',None),'tab',None),'active',False):self.tell('Stop background practice before starting native input.');return
        if self.running or self.held or self.phase=='cancel':return
        self.pending_next_match=None
        if self.turn_worker and self.turn_worker.isRunning():
            self.tell('Previous timer reader is stopping; retry shortly.');return
        if not (self.confirm.isChecked() or self.single_match.isChecked()):
            self.tell('Choose a practice batch or explicitly arm the current match.');return
        self.match_mode=self.single_match.isChecked();self.match_rack=None;self.preparation=PreparationClock()
        p=self.p;game=p.overlay.game_window
        if not game.handle or not self.io.user:self.tell('Align the game first.');return
        if p.overlay.edit_mode or not p.overlay.locked:self.tell('Switch to Play with the table aligned.');return
        if self.io.held or self.io.pending:self.tell('Finish the keyboard pull first.');return
        initial=p.physics.exact_current() if self.match_mode else None
        if self.match_mode and initial is None:
            from exact_measurements import read_rack_identity_status
            from match_arm_wait import MatchArmWait
            data,_=read_rack_identity_status()
            if getattr(self,'pending_match',None) is None:
                self.pending_match=MatchArmWait.create(data,game.handle,game.rect(game.handle),time.monotonic())
            if self.pending_match is not None:
                self.tell('Current match queued — starts when this rack has a fresh aligned map. Escape cancels.')
                self.dialog.hide();return
            self.tell('Current match needs a fresh aligned table before arming.');return
        self.pending_match=None
        # Moscow does not expose a valid nominated pocket before nomination.
        # Require feedback when preparing the eight, not when arming ordinary
        # shots. call_pocket and final release still require fresh confirmation.
        self.match_anchor=copy.deepcopy(initial[0]) if initial else None
        if initial:
            self.match_rack=rack_identity(initial[0])
            # A prior practice rack's assignment is not match evidence. The
            # independent HUD worker will establish fresh matching rows.
            p.auto_target.hud_groups.clear()
        from aim import CONFIG_FILE
        from datetime import datetime
        self.folder=Path(CONFIG_FILE).parent/'Practice Tests'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.folder.mkdir(parents=True)
        self.saved=(p.scan_scope.currentIndex(),p.auto_target.group.currentIndex(),p.keyboard_power.isChecked(),p.fine.isChecked(),
                    p.auto_target.enabled.isChecked(),p.physics.enabled.isChecked())
        p.keyboard_power.setChecked(False);p.fine.setChecked(False)
        p.auto_target.enabled.setChecked(False);p.physics.enabled.setChecked(False)
        p.scan_scope.setCurrentIndex(1 if self.match_mode else 0);p.auto_target.group.setCurrentIndex(0)
        self.handle=game.handle;self.bounds=game.rect(self.handle)
        if self.turn_worker:self.turn_worker.deleteLater()
        self.turn.reset();rect=p.overlay.table_rect;ratio=p.overlay.devicePixelRatioF()
        point=self.local_point((rect.left(),rect.top()))
        hud=(point[0]-self.bounds[0],point[1]-self.bounds[1],rect.width()*ratio,rect.height()*ratio)
        self.hud_context=(self.handle,tuple(rect.getRect()))
        self.turn_worker=TurnWorker(self.handle,self.bounds,hud,self,self.folder)
        self.hud_changed_at=time.monotonic()
        self.turn_worker.ready.connect(self.observe_hud)
        from pocket_prompt import observe as observe_nomination
        self.turn_worker.nomination.connect(lambda points,at,bounds:observe_nomination(self,points,at,bounds))
        self.turn_worker.inventory.connect(self.observe_groups);self.turn_worker.start()
        self.session=None;self.started=time.monotonic();self.phase_at=self.started
        self.rack_potted=set();self.reconnect_anchor=None
        self.running=True;self.phase='waiting';self.completed=0;self.last_scene=None;self.entry=None;self.last_point=None;self.pending_move=None
        self.before=None
        self.pointer_plan=None
        self.cue_clicked=None;self.placement_attempted=None;self.placed_candidate=None
        self.skipped=set()
        self.rejected={}
        self.rejected_trials={}
        self.trial_failures={}
        self.contact_progress={}
        self.pull_timeouts={}
        self.spin_revealed=set()
        self.confirmed_player=None;self.logged_turn=None;self.wait_reason=''
        self.pending_groups=None;self.groups_at=0.;self.hud_open_at=0.
        self.attempt=0;self.retries=0;self.uncertain_since=None
        self.maximum=None if self.match_mode else self.limit.value();self.kind=FAMILIES[self.family.currentIndex()]
        self.log('start',family=self.kind,maximum=self.maximum,budget_seconds=None if self.match_mode else 900,
                 mode='single-match-player-one' if self.match_mode else 'practice',call_eight=self.call_eight.isChecked())
        self.tell(('Current match armed: Player 1 only' if self.match_mode else 'Practice batch armed')+' — return to Chrome. Escape stops it.');self.dialog.hide()

    def stop(self,reason):
        if hasattr(self,'background'):self.background.stop()
        if hasattr(self,'city_session'):self.city_session.tab.stop()
        if getattr(self,'pending_next_match',None) is not None:
            self.pending_next_match=None;self.tell('Next match request cancelled: '+reason)
        if getattr(self,'pending_match',None) is not None:
            self.pending_match=None;self.tell('Current match request cancelled: '+reason)
        self.pending_move=None
        stopped_phase=self.phase
        if self.worker and self.worker.isRunning():self.worker.requestInterruption()
        if getattr(self,'attainable_worker',None) and self.attainable_worker.isRunning():self.attainable_worker.requestInterruption()
        if self.turn_worker and self.turn_worker.isRunning():self.turn_worker.requestInterruption()
        if not self.running and not self.held:return
        self.running=False
        if self.held:
            game=self.p.overlay.game_window
            if self.phase in ('pull','verify_release','retry_cancel') and self.io.user.GetForegroundWindow()==self.handle and game.rect(self.handle)==self.bounds:
                self.begin_reset('cancel')
            else:self.release();self.phase='off'
        else:self.phase='off'
        if hasattr(self,'saved'):
            scope,group,keyboard,fine,auto,physics=self.saved
            self.p.scan_scope.setCurrentIndex(scope);self.p.auto_target.group.setCurrentIndex(group)
            self.p.keyboard_power.setChecked(keyboard);self.p.fine.setChecked(fine)
            self.p.auto_target.enabled.setChecked(auto);self.p.physics.enabled.setChecked(physics)
        try:
            self.log('stopped',reason=reason,completed=self.completed,phase=stopped_phase)
            if self.entry is not None:
                self.entry['interrupted']=reason;self.save_entry()
        except (OSError,TypeError,ValueError):reason+=' (test report could not be saved)'
        self.tell(f'Practice testing stopped: {reason}. {self.completed} shots completed.')
        if getattr(self,'folder',None):self.queue_review(self.folder)

    def release(self):
        if self.held:
            if self.phase=='spin_down' and self.entry is not None:
                point=self.io.cursor()
                self.entry['spin_release_point']=list(point) if point is not None else None
            up=Input();up.mi.dwFlags=4
            if not self.io.send([up]):self.io.send([up])
        self.held=False

    def begin_reset(self,phase='retry_cancel'):
        # The actual down point is authoritative if the pointer moved between
        # aiming and pressing. Never substitute a prior intended aim point.
        self.reset_origin=getattr(self,'press_point',None) or self.origin
        self.reset_feedback_key=None
        self.log('reset-start',origin=self.reset_origin,pointer=getattr(self,'last_point',None),phase=phase)
        self.move(self.reset_origin)
        # Reset uses its own fresh exact-zero feedback, not movement arrival.
        self.pending_move=None
        self.reset_sent=self.sent_at;self.reset_tries=0
        self.phase=phase

    def finish_reset(self):
        """A delay or return-to-origin is not proof that game power is zero."""
        from exact_measurements import read_current_status
        game=self.p.overlay.game_window
        if self.io.user.GetForegroundWindow()!=self.handle or game.rect(self.handle)!=self.bounds:
            self.release();self.running=False;self.phase='off';return
        data,_=read_current_status()
        # Cancelling at measured zero power does not execute a shot. Optional
        # canvas geometry can briefly be absent from either snapshot; requiring
        # it here left the native button held forever after a safe reset.
        # Keep the same session, foreground window, bounds and fresh-read gates.
        # Positive/unavailable power still cannot authorize mouse-up.
        fresh=(data and data['session']==self.before['session'] and
               data['at']>self.reset_sent+.06)
        from practice_reset import displaced
        cursor=self.io.cursor()
        if fresh and displaced(getattr(self,'last_point',None),cursor):
            # Continued external movement cannot consume correction attempts
            # or make a just-observed zero authorize release at another point.
            self.move(self.last_point);self.reset_sent=self.sent_at
            self.pending_move=None;return
        feedback=(self.reset_tries,round(data['controls']['power'],4) if fresh else None)
        if feedback!=getattr(self,'reset_feedback_key',None):
            self.reset_feedback_key=feedback
            self.log('reset-feedback',tries=feedback[0],power=feedback[1],fresh=bool(fresh),
                     power_raw=data['controls']['power'] if fresh else None,pointer=self.io.cursor())
        if fresh and data['controls']['power']==0:
            resume=self.running and self.phase=='retry_cancel'
            self.release();self.entry=None;self.phase='waiting' if resume else 'off'
            self.phase_at=time.monotonic();self.last_point=None
            self.log('reset-confirmed',resume=resume)
            self.tell('Pull canceled at confirmed zero power; replanning.' if resume else
                      'Practice stopped; pull canceled at confirmed zero power.')
            return
        if fresh and time.time()-self.reset_sent>.25 and self.reset_tries<8:
            point=self.reset_origin
            # Only a fresh positive reading from the same stationary shot
            # can advance past the native press origin. Never treat a small
            # positive value as zero, and never release on a stale reading.
            if data['controls']['power']>0 and same_shot(self.before,data):
                from practice_reset import correction
                point=correction(self.reset_origin,data['controls']['angle'],self.reset_tries) or point
                from practice_reset import feedback_step
                ratio=getattr(self,'profile',{}).get('pull_span',0)
                span=self.p.overlay.table_rect.width()*self.p.overlay.devicePixelRatioF()*ratio if ratio>0 else 0.
                point=feedback_step(getattr(self,'last_point',None),data['controls']['angle'],
                    data['controls']['power'],span,self.reset_tries) or point
            self.move(point);self.reset_sent=self.sent_at;self.reset_tries+=1
            self.pending_move=None
        elif self.reset_tries>=8:
            self.tell('Waiting for confirmed zero power before releasing; no unverified shot will be fired.')

    def move(self,point):
        game=self.p.overlay.game_window
        hit=self.io.user.GetAncestor(self.io.user.WindowFromPoint(wintypes.POINT(*map(round,point))),2)
        if hit!=self.handle:raise ValueError('Input point is covered by another window')
        event=self.io.move_event(point)
        previous=self.io.cursor()
        if not self.io.send([event]):raise ValueError('Mouse movement failed')
        observed=self.io.cursor()
        from practice_move_wait import sent
        sent(self,tuple(map(round,point)),previous,observed,time.monotonic())
        self.log('pointer-command',phase=self.phase,requested=list(map(round,point)),
            normalized=[event.mi.dx,event.mi.dy],observed=list(observed) if observed is not None else None,
            previous=list(previous) if previous is not None else None)
        self.sent_at=time.time();self.phase_at=time.monotonic()

    def press(self):
        down=Input();down.mi.dwFlags=2
        self.press_point=self.io.cursor()
        if self.phase=='spin_move' and self.entry is not None:
            self.entry['spin_press_point']=list(self.press_point) if self.press_point is not None else None
        self.held=True
        if not self.io.send([down]):raise ValueError('Mouse press failed')
        self.sent_at=time.time();self.phase_at=time.monotonic()

    def local_point(self,point):
        return self.p.overlay.game_window.desktop_point(QtCore.QPointF(*point))

    def refresh_hud(self):
        """Rebind timer pixels after a scroll/move only while no input is held."""
        if self.phase!='waiting' or self.held or not self.turn_worker:return
        p=self.p;game=p.overlay.game_window
        if game.handle!=self.handle:return
        bounds=game.rect(self.handle);rect=p.overlay.table_rect
        context=(self.handle,tuple(rect.getRect()))
        if not bounds or (context==self.hud_context and bounds==self.bounds):return
        point=self.local_point((rect.left(),rect.top()));ratio=p.overlay.devicePixelRatioF()
        hud=(point[0]-bounds[0],point[1]-bounds[1],rect.width()*ratio,rect.height()*ratio)
        self.hud_changed_at=time.monotonic();self.turn.reset();self.pending_groups=None;self.hud_open_at=0.
        self.bounds=bounds;self.hud_context=context
        self.turn_worker.capture_context=(bounds,hud)
        self.log('timer-layout-refreshed',table=hud,bounds=bounds)

    def context(self):
        p=self.p;game=p.overlay.game_window;turn=self.turn
        self.refresh_hud()
        if game.handle!=self.handle or game.rect(self.handle)!=self.bounds:return None,'Game window moved or changed'
        if self.io.user.GetForegroundWindow()!=self.handle:return None,'Return to the practice game'
        if p.overlay.edit_mode or not p.overlay.locked or game.hidden:return None,'Play mode is unavailable'
        # The lower border empties partway through a turn. A fresh, readable
        # depleted border retains its confirmed owner; it is not a new turn.
        player=turn.active_player
        if not turn.readable or player not in (0,1) or turn.last is None or time.monotonic()-turn.last>1.:
            return None,'Waiting for a fresh player timer'
        current=p.physics.exact_current()
        if not current and getattr(self,'phase','off') in ('prepare_spin','spin_move','spin_finished',
                'aim_move','verify_aim','pull','verify_release','retry_cancel','reveal_move','reveal_finished'):
            # A held mouse prevents visual re-fitting. The already matched
            # frame may finish this bounded input transaction only while the
            # independently read canvas geometry, balls, rules and cue stats
            # remain identical. Never renew it from a failed image or use it
            # to start a new shot. Normal binding still expires at 8 seconds.
            bound=p.physics.exact_binding.bound
            age=time.monotonic()-self.input_started
            if (bound and 0<=age<=10 and time.monotonic()-bound[3]>8
                    and bound[0]==self.frame==p.physics.frame_key()
                    and bound[1]==scene(self.before) and bound[2]==self.table
                    and not (p.overlay.scanner.busy or p.overlay.alignment.busy
                             or p.physics.pull.placing or p.physics.pull.blocked)):
                from exact_measurements import read_current_status
                fresh,_=read_current_status()
                if fresh and same_shot(self.before,fresh) and same_input_view(self.before,fresh):
                    current=(fresh,self.table)
                    if getattr(self,'leased_attempt',None)!=self.attempt:
                        self.leased_attempt=self.attempt;self.log('binding-lease',attempt=self.attempt,input_age=age)
        if not current:return None,'Waiting for a fresh, aligned stationary map'
        data,table=current
        if getattr(self,'match_mode',False):
            identity=rack_identity(data)
            if self.match_rack is None:self.match_rack=identity
            if identity!=self.match_rack:return None,'Current match ended or measurement session changed'
            if any(b['number']==8 and b['state']==4 for b in data['balls']):return None,'Current match ended: eight ball pocketed'
            self.match_anchor=copy.deepcopy(data)
        if self.session is not None and data['session']!=self.session:
            from practice_reconnect import recover
            if not recover(self,data,table):return None,'Measurement session changed'
        potted={b.get('number',b['index']) for b in data['balls'][1:] if b['state']==4}
        if not getattr(self,'rack_potted',set())<=potted:return None,'Practice rack finished or reset'
        self.rack_potted=potted
        if getattr(self,'phase',None) in ('waiting','settling') and data['status']=='stationary' and data['controls']['power']==0:
            self.reconnect_anchor=(copy.deepcopy(data),table)
        # A complete packed opening rack has no group, even if an old HUD
        # assignment survived a prior game. Scattered 16-ball layouts do not.
        if fresh_rack(data) is not None:return (data,table,player,'open'),''
        group=p.auto_target.hud_groups.get(player)
        confirmed=self.player_one.currentIndex()
        if group is None and confirmed:
            group=('solids','stripes')[confirmed-1]
            if player==1:group='stripes' if group=='solids' else 'solids'
        # At a new rack, after the break, no numbered ball has been captured:
        # this establishes an open table without guessing an assigned group.
        open_at=getattr(self,'hud_open_at',0.)
        hud_open=open_at>0 and 0<=time.monotonic()-open_at<=1.5
        if group is None and (self.open_table.isChecked() or hud_open or all(b['state']==1 for b in data['balls'])):group='open'
        if group in ('solids','stripes'):self.open_table.setChecked(False)
        if group is None:return None,'Waiting for the active player’s group'
        return (data,table,player,group),''

    def accept(self,result):
        if self.running and self.phase=='planning':
            # Let queued HUD captures catch up after a CPU-heavy search. A
            # successful plan need not be searched again for a one-frame gap.
            self.pending_plan=result;self.phase='plan_ready';self.phase_at=time.monotonic()

    def accept_plan(self,result):
        if not self.running or self.phase!='planning':return
        current,reason=self.context()
        if not current or current[2]!=self.player or not same_shot(self.before,current[0]):
            self.defer(reason or 'Table or turn changed during planning');return
        if not result.get('unavailable') and result.get('group')!=current[3]:
            self.defer('Player group changed during planning');return
        if self.match_mode and current[2]!=0:
            self.defer('Opponent turn — waiting for Player 1');return
        if not self.preparation.can_prepare(time.monotonic()):
            self.defer('Preparation time used on this turn');return
        from practice_placement import accept as accept_placement
        if accept_placement(self,result,current):return
        if result.get('unavailable'):
            key=(scene(self.before),self.player)
            self.trial_failures[key]=self.trial_failures.get(key,0)+1
            if 'contact_cursor' in result:
                self.contact_progress[(key,tuple(result['contact_spin']))]=result['contact_cursor']
            self.phase='waiting';self.phase_at=time.monotonic();self.last_point=None
            if self.trial_failures[key]<5 and result.get('reason','').startswith('No measurable legal contact'):
                self.log('retry-search',player=self.player,attempt=self.trial_failures[key],reason=result['reason'],contact_cursor=result.get('contact_cursor',0))
                self.tell('Search time used; trying another bounded search on this turn.');return
            self.skipped.add(key)
            self.phase='waiting';self.phase_at=time.monotonic();self.last_point=None
            self.log('no-trial',player=self.player,reason=result['reason'])
            if result.get('emergency_compared'):
                self.log('timeout-preferred',player=self.player,comparison=result)
                self.tell('No checked legal escape or beneficial foul found; preserving this layout for the next turn.')
            else:self.tell('No suitable trial on this turn; a fresh player timer will retry the board.')
            return
        self.plan=result
        if result.get('trial_goal')=='break':
            self.open_table.setChecked(True)
            self.p.auto_target.hud_groups.clear()
        self.attempt+=1
        self.aim_adjustments=0
        self.aim_click_retries=0
        self.spin_click_retries=0
        self.aim_angle=-result['angle']
        self.input_started=time.monotonic()
        self.entry=dict(plan=result,before=self.before,player=self.player,planned_at=time.time(),
                        table=asdict(current[1]),profile=copy.deepcopy(self.profile),
                        actual_launch_verified=False,screen_alignment_verified=False)
        self.save_entry()
        # The shared fine-aim routine selects and verifies the real mouse
        # point immediately before input. An unused keyboard drag-start
        # search here used to abort valid cushion-facing trials.
        self.axis=tuple(-x for x in result['direction']);self.distance=0.
        # Planning can outlive a HUD sample. Wait for a new bound reading on
        # the next ticks rather than treating a transient missing read as a
        # changed mapping, or repeatedly performing the same physics search.
        self.phase='prepare_spin';self.phase_at=time.monotonic()
        from match_control import pocket_rules
        try:
            self.pocket_policy=pocket_rules(current[0],self.call_eight.isChecked()) if self.match_mode else dict(regular=False,eight=False,source='practice')
            self.called_pocket=required_pocket(result,self.pocket_policy)
        except ValueError as error:
            self.defer(str(error));return
        self.entry['pocket_rules']=self.pocket_policy;self.save_entry()
        regular,eight=self.pocket_policy['regular'],self.pocket_policy['eight']
        self.pocket_status.setText('Pocket rules: '+('call every pocket' if regular and eight else
            'call regular-ball pockets' if regular else 'call the 8-ball pocket' if eight else 'no pocket call required'))
        from match_control import declared_pocket
        locked=declared_pocket(current[0],current[3])
        if self.called_pocket is not None and locked is not None and locked!=self.called_pocket:
            self.defer('Planned shot conflicts with the locked pocket');return
        if self.called_pocket is not None and not pocket_confirmed(current[0],self.called_pocket):
            self.phase='call_pocket'
        elif self.called_pocket is not None:
            self.entry['called_pocket']=self.called_pocket;self.save_entry()
        goal={'contact':'contact trial','defense':'defensive leave','break':'opening break',
              'emergency_foul':'last-resort foul; opponent gets ball in hand'}.get(result.get('trial_goal'),'pot trial')
        following=result.get('position',{}).get('next_shot')
        leave=f" · then try #{following['number']}" if following else ''
        if result.get('defense'):
            from defense_summary import label,contact_text
            if result.get('trial_goal')=='defense':goal=label(result['defense'])
            leave=' · '+contact_text(result['defense'])
        kick=f" · {result['cue_banks']}-cushion cue kick" if result.get('cue_banks') else ''
        from shot_goal import contact_text
        self.tell(f"Testing: {contact_text(result)} ({goal}){kick} · {result['power']:.0f}%{leave} · planned in {result['planning_seconds']:.2f}s. Escape stops.")

    def defer(self,reason):
        """Before a pull, discard stale work and wait for another usable turn."""
        self.pending_move=None
        if self.held:
            if self.phase in ('pull','verify_release'):
                if self.entry is not None:self.entry['interrupted']=reason;self.save_entry()
                self.log('deferred-held-pull',reason=reason);self.begin_reset()
                self.tell('Turn changed before release; returning to zero power and preparing the next turn.')
            else:self.stop(reason)
            return
        self.retries+=1
        if self.retries>6:self.stop('Repeatedly unable to prepare a shot: '+reason);return
        self.log('deferred',reason=reason,phase=self.phase,turn_readable=self.turn.readable,
                 turn_age=time.monotonic()-self.turn.last if self.turn.last is not None else None,
                 turn_player=self.turn.player,active_player=self.turn.active_player)
        if self.entry is not None:
            self.entry['interrupted']=reason;self.save_entry();self.entry=None
        self.phase='waiting';self.phase_at=time.monotonic();self.last_point=None;self.uncertain_since=None
        self.tell('Practice batch waiting for a usable turn: '+reason)

    def fine_aim(self,preferred=None):
        # Use the shared fine-aim placement, then let a full game frame see
        # each stationary button transition before reading back its angle.
        from exact_measurements import project
        avoid=[project(b,self.table) for b in self.before['balls'][1:] if b['state']==1]
        # A measured small-angle correction must not resend a pixel already
        # tried for this plan. Keep the separate unregistered-click retry intact.
        tried=self.entry.setdefault('aim_points',[])
        excluded=tried if self.aim_adjustments else ()
        try:
            self.origin=self.p.fine_control.aim_at(self.aim_angle,self.table,self.plan['cue'],click=False,avoid=avoid,exclude=excluded,preferred=preferred)
        except ValueError as error:
            if str(error)!='cue too close to this cushion':raise
            self.reject_trial(self.before,self.player,aim_only=True)
            self.defer('No clear mouse position for this direction; trying another trial');return False
        self.last_point=self.origin
        tried.append(list(self.origin))
        self.entry['pointer_origin']=self.origin
        if getattr(self.p.fine_control,'last_command',None):
            self.entry['aim_input_command']=copy.deepcopy(self.p.fine_control.last_command)
        self.sent_at=time.time();self.phase_at=time.monotonic();self.phase='aim_move'
        return True

    def reveal_spin(self,data,table,player,resume):
        """Turn the stick horizontally at zero power, then retry the HUD read."""
        key=(scene(data),player,resume)
        if key in self.spin_revealed:return False
        if data['controls']['power']!=0:return False
        from exact_measurements import project
        cue=project(data['balls'][0],table)
        self.before=copy.deepcopy(data);self.player=player;self.session=data['session']
        self.table=table;self.frame=self.p.physics.frame_key()
        self.profile=copy.deepcopy(self.p.physics.profiles[self.p.physics.index])
        self.input_started=time.monotonic()
        # Horizontal aiming keeps the stick below the top-right HUD. Choose
        # the long half of the cloth to retain a usable pointer position.
        angle=0. if cue[0]<(table.left+table.right)/2 else math.pi
        point=self.p.fine_control.aim_at(angle,table,cue,click=False)
        self.last_point=point;self.sent_at=time.time();self.phase_at=time.monotonic()
        self.spin_resume=resume;self.phase='reveal_move';self.spin_revealed.add(key)
        self.log('uncover-spin',player=player,resume=resume,point=point)
        return True

    def release_checked(self,result):
        if self.running and self.phase=='verify_release' and self.sender() is self.release_worker:
            self.release_result=result

    def pointer_moved(self,observed=None):
        self.pending_move=None
        # No active input needs correction while observing or planning.
        if self.phase in ('waiting','planning','plan_ready','settling'):
            self.last_point=None;return
        game=self.p.overlay.game_window
        if self.io.user.GetForegroundWindow()!=self.handle or game.rect(self.handle)!=self.bounds:
            self.stop('Return to the practice game before retrying input');return
        self.log('pointer-retry',phase=self.phase,expected=self.last_point,
                 observed=observed if observed is not None else self.io.cursor())
        from practice_pointer_plan import remember
        remember(self)
        if self.entry is not None:
            self.entry['interrupted']='Pointer moved; retrying without firing';self.save_entry()
        if self.held:
            pulling=self.phase in ('pull','verify_release','retry_cancel')
            if pulling:self.begin_reset()
            else:self.move(self.press_point)
            # Held pulls already have a verified zero-power cancellation path.
            self.phase='retry_cancel' if pulling else 'pointer_cancel'
        else:
            self.entry=None;self.phase='waiting';self.phase_at=time.monotonic();self.last_point=None
        self.tell('Pointer moved — resetting and preparing the shot again. Escape stops testing.')

    def tick(self):
        try:
            from match_focus import waiting as waiting_for_focus
            if waiting_for_focus(self,time.monotonic()):return
            from next_match_wait import poll as poll_next
            if poll_next(self,time.monotonic()):return
            from match_arm_wait import poll
            if not poll(self,time.monotonic()):self.advance()
        except Exception as error:self.stop('Controller error: '+str(error))

    def advance(self):
        now=time.monotonic()
        match_mode=getattr(self,'match_mode',False)
        if self.running or self.held:
            from practice_scene import exited
            if exited(self,now):
                # Both manager and table completed engine scene exit. Their
                # old physics bodies can persist in the lobby indefinitely;
                # waiting for that retired cue's zero power would never end.
                if self.held:self.release()
                self.stop('Game scene closed')
                self.phase='off'
                return
        if self.phase in ('cancel','retry_cancel'):
            if self.running and self.io.user.GetAsyncKeyState(0x1b)&0x8000:
                self.stop('Escape pressed')
            self.finish_reset()
            return
        if not self.running:return
        if self.io.user.GetAsyncKeyState(0x1b)&0x8000:self.stop('Escape pressed');return
        from pocket_prompt import recover as recover_nomination
        if recover_nomination(self,now):return
        if not match_mode and now-self.started>900:self.stop('15-minute batch limit');return
        if match_mode and self.phase=='waiting' and self.match_anchor and finished_rack(self.match_anchor):
            self.stop('Current match ended: eight ball pocketed');return
        if match_mode and self.phase=='waiting' and self.turn.active_player==1 and self.turn.readable and self.turn.last is not None and now-self.turn.last<=1:
            self.phase_at=now;self.last_point=None
            self.tell('Current match: watching Player 2; waiting for Player 1.');return
        # A match may wait through an opponent run, but may never send input
        # on that player's timer. Complete an in-progress zero-power release
        # or reset a held pull before returning to observation.
        if match_mode and self.phase not in ('waiting','settling','planning','plan_ready') and self.turn.active_player!=0:
            self.defer('Opponent turn — waiting for Player 1');return
        from practice_move_wait import waiting as waiting_for_move
        if waiting_for_move(self,now):return
        if self.last_point is not None:
            from practice_pointer_plan import changed as pointer_changed
            cursor=self.io.cursor()
            if pointer_changed(self.phase,self.last_point,cursor):
                self.pointer_moved(cursor);return
        from practice_placement import advance as advance_placement
        if advance_placement(self,now):return
        if self.phase=='pointer_cancel':
            if now-self.phase_at<.25:return
            self.release();self.entry=None;self.phase='waiting';self.phase_at=now;self.last_point=None
            return
        # Complete zero-drag clicks even when pressing the cue temporarily
        # hides its controller or marks it as being placed. Requiring a valid
        # stationary map BEFORE releasing that click creates a deadlock.
        if self.phase in ('cue_down','spin_down','aim_down','reveal_down','pocket_down'):
            if now-self.phase_at<.18:return
            phase=self.phase;self.release();self.sent_at=time.time();self.phase_at=now
            if phase=='cue_down':
                self.cue_clicked=(self.before['session'],self.player);self.phase='waiting'
                self.log('cue-placement-click',player=self.player,point=self.origin)
            elif phase=='reveal_down':self.phase='reveal_finished'
            elif phase=='pocket_down':self.phase='pocket_verify'
            else:self.phase='spin_finished' if phase=='spin_down' else 'verify_aim'
            return
        if self.phase=='settling':
            if now-self.phase_at>60:self.stop('Shot did not settle within 60 seconds');return
            current,reason=self.context()
            self.record_wait(reason)
            if reason:self.tell('Waiting after shot: '+reason)
            if reason=='Practice rack finished or reset' or (reason.startswith('Current match ended') and 'eight ball pocketed' not in reason):self.stop(reason);return
            terminal=finished_rack(self.before) if not current else None
            if terminal:
                self.entry['after']=terminal;self.entry['settled_at']=time.time()
                self.entry['actual_potted_numbers']=[b['number'] for a,b in zip(self.before['balls'],terminal['balls']) if a['state']==1 and b['state']==4]
                self.save_entry();self.completed+=1;self.entry=None
                self.stop('Practice rack finished: eight ball pocketed');return
            if current and scene(current[0])!=scene(self.before):
                self.expire_open_table(self.before,current[0])
                self.entry['after']=current[0];self.entry['settled_at']=time.time()
                self.entry['actual_potted_numbers']=[b['number'] for a,b in zip(self.before['balls'],current[0]['balls'])
                                                    if a['state']==1 and b['state']==4]
                self.save_entry();self.completed+=1;self.last_scene=scene(current[0]);self.entry=None
                self.retries=0
                self.preparation.settled(current[2],now)
                if not match_mode and self.completed>=self.maximum:self.stop('Requested shot count reached');return
                self.phase='waiting';self.phase_at=now;self.last_point=None
            return
        if self.phase=='planning':
            if (match_mode and self.turn.active_player!=0) or self.preparation.search_budget(now)<=0:
                if self.worker:self.worker.requestInterruption()
                self.defer('Planning budget used or player changed')
            return
        if self.phase not in ('waiting','plan_ready') and now-self.input_started>10:
            self.stop('Ten-second input limit');return
        current,reason=self.context()
        self.record_wait(reason)
        if not current:
            if reason=='Practice rack finished or reset' or reason.startswith('Current match ended'):self.stop(reason);return
            if self.phase!='waiting':
                # A transient unreadable timer is not permission to act. Wait
                # briefly without input, then abandon this prepared attempt.
                if reason not in ('Waiting for a fresh player timer','Waiting for a fresh, aligned stationary map'):
                    self.stop(reason)
                elif self.uncertain_since is None:self.uncertain_since=now
                else:
                    # Recorded preparation gaps recovered after 1.0-1.9 s.
                    # With no button held, wait briefly rather than planning
                    # the same shot again. No input occurs here; fresh scene,
                    # turn and cue checks below still govern resumption.
                    # A recorded held-pull HUD dropout recovered in1.16s;
                    # cancelling at0.8s consumed the rest of that turn. Pause
                    # all input for at most1.5s, then require fresh context.
                    # This does not lease a stale owner or extend the overall
                    # ten-second input limit. Changed owners still reject below.
                    grace=1.5 if (self.held and self.phase in ('pull','verify_release')
                        and reason=='Waiting for a fresh player timer') else 2.5 if (not self.held and reason=='Waiting for a fresh, aligned stationary map'
                        and self.phase in ('prepare_spin','spin_move','spin_finished','aim_move',
                            'verify_aim','reveal_move','reveal_finished')) else .8
                    if now-self.uncertain_since>grace:self.defer(reason)
            elif now-self.phase_at>45 and not match_mode:self.stop(reason)
            else:self.tell('Practice batch waiting: '+reason)
            return
        self.uncertain_since=None
        data,table,player,group=current
        if match_mode and player!=0:
            if self.phase!='waiting':self.defer('Opponent turn — waiting for Player 1')
            self.phase_at=now;self.last_point=None
            self.tell('Current match: watching Player 2; waiting for Player 1.');return
        if self.phase=='plan_ready':
            self.phase='planning';self.accept_plan(self.pending_plan);return
        if self.phase=='waiting':
            # Reusing a checked plan requires no new search. Do this before
            # the search-time cutoff, while normal acceptance still enforces
            # the preparation deadline and all fresh context/input checks.
            if data['controls']['power']==0 and not (self.worker and self.worker.isRunning()):
                from practice_pointer_plan import resume as resume_pointer_plan
                if resume_pointer_plan(self,data,table,player,group):return
            remaining=self.preparation.search_budget(now,11. if self.kind=='strategy' else 7.)
            if remaining<.1:
                self.tell('Preparation budget used; waiting for the next confirmed turn.');return
            if (scene(data),player) in self.skipped:
                if now-self.phase_at>45:self.stop('No other usable practice turn within 45 seconds')
                return
            if data['controls']['power']!=0:return
            if self.worker and self.worker.isRunning():return
            from practice_placement import wanted
            is_break=break_setup(data) is not None
            if not is_break and wanted(self,data,player):
                self.before=copy.deepcopy(data);self.player=player;self.session=data['session']
                self.table=table;self.frame=self.p.physics.frame_key();self.profile=copy.deepcopy(self.p.physics.profiles[self.p.physics.index])
                if self.worker:self.worker.deleteLater()
                self.worker=PlanWorker(dict(data=self.before,table=table,profile=self.profile,group=group,placement_search=True,search_budget=min(3.,remaining)),self)
                self.worker.ready.connect(self.accept);self.phase='planning';self.phase_at=now;self.worker.start()
                self.tell('Comparing legal cue placements and the next shot (three-second budget)…');return
            # Timed-out practice turns can leave ball-in-hand active without
            # drawing a hand at the distant pointer. A zero-drag click on the
            # exact cue completes placement. Replan from the resulting map.
            if self.cue_clicked!=(data['session'],player):
                from exact_measurements import project
                self.before=copy.deepcopy(data);self.player=player;self.session=data['session']
                self.table=table;self.frame=self.p.physics.frame_key();self.profile=copy.deepcopy(self.p.physics.profiles[self.p.physics.index])
                self.input_started=now;self.origin=self.local_point(project(data['balls'][0],table))
                self.move(self.origin);self.phase='cue_move';return
            spin=(0.,0.) if is_break else requested_spin(self.kind,self.completed)
            if self.trial_failures.get((scene(data),player),0)>=2:
                spin=(0.,0.)  # Useful baseline when the selected spin has no trial.
            resolved=trial_spin(data,spin,self.p.physics.spin_guide)
            if resolved is None:
                if self.reveal_spin(data,table,player,'waiting'):return
                if now-self.phase_at>12:self.stop('Fresh spin-control mapping unavailable')
                return
            self.before=copy.deepcopy(data);self.player=player;self.session=data['session']
            self.table=table;self.frame=self.p.physics.frame_key();self.profile=copy.deepcopy(self.p.physics.profiles[self.p.physics.index])
            if self.worker:self.worker.deleteLater()
            placed=self.placed_candidate
            if placed and (placed.get('placed_scene')!=scene(data) or placed.get('placed_player')!=player):placed=None
            self.placed_candidate=None
            self.worker=PlanWorker(dict(data=self.before,table=table,profile=self.profile,group=group,
                placed_candidate=placed,family=self.kind,spin=resolved,
                search_budget=remaining,
                emergency_compare=(not self.match_mode and self.kind=='strategy' and self.trial_failures.get((scene(data),player),0)>=4),
                strategy_spins=self.p.physics.spin_guide.attainable_options() if self.kind=='strategy' else (),
                _contact=self.trial_failures.get((scene(data),player),0)>0,
                contact_start=self.contact_progress.get(((scene(data),player),tuple(resolved)),0),
                exclude_trials=tuple(self.rejected_trials.get((scene(data),player),())),
                exclude_targets=tuple(self.rejected.get((scene(data),player),()))),self)
            self.worker.ready.connect(self.accept);self.phase='planning';self.phase_at=now;self.worker.start()
            self.tell((f'Planning match shot {self.completed+1} (' if match_mode else f'Planning practice shot {self.completed+1}/{self.maximum} (')+
                      (f'up to {min(10.,max(0.,remaining-1.)):.1f}s strategy search' if self.kind=='strategy' else 'two-second search budget')+')…');return
        if (player!=self.player or (self.phase!='cue_down' and not same_shot(self.before,data)) or self.frame!=self.p.physics.frame_key()
                or self.profile!=self.p.physics.profiles[self.p.physics.index]):
            self.defer('Shot, turn, frame, or cue profile changed');return
        if self.phase in ('prepare_spin','spin_move','spin_down','spin_finished','aim_move','aim_down','verify_aim','pull','verify_release') and group!=self.plan['group']:
            self.defer('Player group changed before release');return
        if now-self.phase_at<.18:return
        if self.phase=='call_pocket':
            from match_control import match_reading
            if match_reading(data) is None:
                self.stop('Pocket confirmation unavailable; no shot released.');return
            from pocket_prompt import click_point as nomination_point
            point=nomination_point(self,data,self.called_pocket,now)
            self.move(point or self.local_point(table.pockets[self.called_pocket]));self.phase='pocket_move'
        elif self.phase=='pocket_move':self.press();self.phase='pocket_down'
        elif self.phase=='pocket_verify':
            if data['at']<=self.sent_at+.05:return
            if not pocket_confirmed(data,self.called_pocket):
                if now-self.phase_at>1.5:self.stop('Game did not confirm the intended pocket')
                return
            self.entry['called_pocket']=self.called_pocket;self.save_entry();self.phase='prepare_spin'
        elif self.phase=='prepare_spin':
            if spin_matches(self.plan['spin'],data['controls']['spin']):
                self.fine_aim();return
            guide=self.p.physics.spin_guide;reading=guide.current()
            mapped=guide.mapped_target(reading,self.plan['spin'],for_advice=True) if reading else None
            if not mapped:
                self.reveal_spin(data,table,player,'prepare_spin');return
            if math.dist(mapped['attainable'],self.plan['spin'])>1e-6:
                self.defer('Spin input mapping changed; preparing a fresh trial');return
            self.move(self.local_point(mapped['point']))
            self.entry['spin_last_point']=list(self.last_point)
            self.phase='spin_move'
        elif self.phase=='cue_move':self.press();self.phase='cue_down'
        elif self.phase=='reveal_move':
            if data['controls']['power']!=0:self.stop('Power changed while uncovering spin');return
            self.press();self.phase='reveal_down'
        elif self.phase=='reveal_finished':
            if data['at']<=self.sent_at+.05:return
            if data['controls']['power']!=0:self.stop('Power changed while uncovering spin');return
            self.phase=self.spin_resume;self.phase_at=now
        elif self.phase=='spin_move':self.press();self.phase='spin_down'
        elif self.phase=='spin_finished':self.fine_aim()
        elif self.phase=='aim_move':self.press();self.phase='aim_down'
        elif self.phase=='verify_aim':
            if data['at']<=self.sent_at+.05:return
            from practice_aim_best import observe as observe_aim, retry as retry_best_aim
            observe_aim(self,data)
            expected=dict(self.plan,power=0.)
            if not input_matches(expected,data):
                from practice_spin_retry import retry as retry_spin_click
                if retry_spin_click(self,data):return
                from practice_aim_retry import retry as retry_aim_click
                if retry_aim_click(self,data):return
                from attainable_pot import advance as recheck_attainable_pot
                if recheck_attainable_pot(self,data,table):return
                from practice_runner import aim_correction
                angle_error=aim_correction(self.plan,data,self.aim_adjustments)
                if angle_error is not None:
                    # Integer browser coordinates can miss the intended ray.
                    # Correct from the observed game angle before any pull.
                    self.aim_angle-=angle_error
                    self.aim_adjustments+=1
                    if not self.fine_aim():return
                    self.entry.setdefault('aim_adjustments',[]).append(dict(observed=data['controls']['angle'],point=self.origin))
                    self.save_entry();return
                if retry_best_aim(self,data):return
                adapted=attainable_plan(self.plan,data)
                if adapted is None:
                    self.entry['rejected_controls']=copy.deepcopy(data['controls'])
                    from practice_spin_retry import replan_unmatched
                    if replan_unmatched(self,data):return
                    if data['controls']['power']==0 and spin_matches(self.plan['spin'],data['controls']['spin']):
                        self.reject_trial(data,player,aim_only=True)
                        self.defer('Fine aim could not attain this trial angle; trying another target');return
                    self.stop('Observed aim or spin differs from the prepared shot; no pull started');return
                self.entry['requested_plan']=copy.deepcopy(self.plan)
                self.plan=adapted;self.entry['plan']=self.plan
                self.axis=tuple(-v for v in self.plan['direction'])
                self.log('attainable-angle',number=self.plan['number'],requested=self.entry['requested_plan']['angle'],observed=self.plan['angle'])
                self.save_entry()
            self.press();self.origin=self.press_point
            self.entry['pull_origin']=self.origin;self.save_entry()
            self.phase='pull';self.pull_started=now;self.distance=0.
        elif self.phase=='pull':
            pull_limit=6.5 if self.plan.get('trial_goal')=='break' else 5.
            if now-self.pull_started>pull_limit:
                from practice_pull_control import timeout
                timeout(self,data,player);return
            if data['at']<=self.sent_at+.06:return
            controls=data['controls'];value=controls['power'];target=self.plan['power']
            self.entry.setdefault('pull_feedback',[]).append(dict(at=data['at'],seconds=now-self.pull_started,
                distance=self.distance,power=value,target=target))
            if abs(math.remainder(controls['angle']-self.plan['angle'],2*math.pi))>.0015 or not spin_matches(self.plan['spin'],controls['spin']):
                from practice_pull_retry import retry
                retry(self,data,player,'Aim or spin changed during pull',aim_only=True);return
            if value>target+1.:
                from practice_pull_retry import retry
                retry(self,data,player,'Measured power overshot; reset instead of taking a different trial');return
            tolerance=.1 if self.plan.get('trial_goal')=='break' else 1.
            if abs(value-target)<=tolerance:
                from practice_release_snapshot import ready as ready_release_snapshot
                if not ready_release_snapshot(self,data):return
                if self.release_worker and self.release_worker.isRunning():return
                if self.release_worker:self.release_worker.deleteLater()
                self.checked_data=copy.deepcopy(data);self.release_result=None
                self.entry['checked_inputs']=copy.deepcopy(data['controls'])
                self.release_worker=ReleaseWorker((self.checked_data,table,self.profile,self.plan),self)
                self.release_worker.ready.connect(self.release_checked)
                self.phase='verify_release';self.phase_at=now;self.release_worker.start();return
            # Start conservatively, then use observed game power for feedback.
            span=self.p.overlay.table_rect.width()*self.p.overlay.devicePixelRatioF()*self.profile.get('pull_span',0)
            if span<=0:self.stop('Full pull calibration unavailable');return
            from practice_pull_control import step as pull_step
            step=pull_step(self.distance,value,target,span,opening=self.plan.get('trial_goal')=='break')
            self.distance+=step
            self.move(tuple(self.origin[i]+self.axis[i]*self.distance for i in (0,1)))
        elif self.phase=='verify_release':
            from practice_release_snapshot import fresh as fresh_release_snapshot
            data=fresh_release_snapshot(self)
            if data is None:return
            if match_mode and getattr(self,'pocket_policy',None):
                from match_control import rules_unchanged
                if not rules_unchanged(data,self.pocket_policy):
                    self.defer('Pocket rules changed or became unreadable before release');return
            if match_mode and getattr(self,'called_pocket',None) is not None and not pocket_confirmed(data,self.called_pocket):
                self.defer('Called pocket changed before release');return
            a=self.checked_data['controls'];b=data['controls']
            if any(a[k]!=b[k] for k in ('angle','power','spin')):
                from practice_input_recheck import recheck
                if recheck(self,data,ReleaseWorker):return
                from practice_pull_retry import retry
                retry(self,data,player,'Inputs changed during final measured-pull check');return
            if self.release_result is None:
                if now-self.phase_at>2:self.stop('Measured-pull check exceeded two seconds')
                return
            self.entry['measured_pull_check']=self.release_result
            self.entry['checked_inputs']=copy.deepcopy(self.checked_data['controls'])
            if not self.release_result['accepted']:
                self.reject_trial(data,player)
                self.entry['interrupted']=self.release_result['reason'];self.save_entry()
                self.log('rejected-pull',number=self.plan['number'],reason=self.release_result['reason'])
                self.begin_reset();return
            if self.release_result.get('trial_goal')=='contact' and self.plan.get('trial_goal')!='contact':
                original_key='original_defense_plan' if self.plan.get('trial_goal')=='defense' else 'original_pot_plan'
                self.entry[original_key]=copy.deepcopy(self.plan)
                self.plan=dict(self.plan,trial_goal='contact',fallback_reason=self.release_result['reason'])
                self.entry['plan']=self.plan
                self.log('contact-fallback',number=self.plan['number'],reason=self.release_result['reason'])
            if self.plan.get('prediction_pending'):
                self.plan.update(paths=self.release_result['paths'],events=self.release_result['events'],
                    expected_pockets=self.release_result['predicted_pockets'],position=self.release_result['position'],
                    defense=self.release_result.get('defense'),
                    prediction_pending=False)
                self.entry['plan']=self.plan
            self.entry['observed_before_release']=copy.deepcopy(b)
            self.entry['preparation_seconds']=now-self.preparation.started if self.preparation.started is not None else None
            self.entry['released_at']=time.time();self.entry['execution_seconds']=now-self.pull_started
            self.save_entry();self.release();self.phase='settling';self.phase_at=now
            self.log('released',shot=self.completed+1,power=b['power'],spin=b['spin'])
            self.tell(f"Shot {self.completed+1}: released at {b['power']:.1f}%; waiting for recorded result.")

    def shutdown(self):
        self.closing=True;self.review_queue.clear()
        self.city_session.shutdown()
        self.stop('Application closing');self.release()
        if hasattr(self,'background'):self.background.shutdown()
        if self.worker and self.worker.isRunning():self.worker.requestInterruption();self.worker.wait()
        if self.turn_worker and self.turn_worker.isRunning():self.turn_worker.requestInterruption();self.turn_worker.wait()
        if self.review_worker and self.review_worker.isRunning():self.review_worker.requestInterruption();self.review_worker.wait()
        if self.release_worker and self.release_worker.isRunning():self.release_worker.wait()
        if getattr(self,'attainable_worker',None) and self.attainable_worker.isRunning():self.attainable_worker.requestInterruption();self.attainable_worker.wait()
