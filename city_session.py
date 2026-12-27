"""Explicit city sessions: bounded entry spending and normal one-match control."""
import json,time
from datetime import datetime
from pathlib import Path
from PyQt5 import QtCore,QtWidgets
from city_vision import CITIES,ORDER


def result_wait_seconds(background,worker):
    # An eight can drop well before the final ball roll, You Win animation,
    # and result transition. This extends observation only, never credits a win.
    reason=getattr(worker,'end_reason',None) if background else None
    return 90 if reason in ('eight-potted','scene-exited','rack-changed') else 30


def preparing_background(session):
    return (session.use_background and session.tab.active and
            getattr(session.tab.worker,'preparing',False) is True)


class Budget:
    def __init__(self,fee,limit):
        if type(fee) is not int or type(limit) is not int or not 0<fee<=limit:
            raise ValueError('Loss limit must cover at least one entry')
        self.fee=fee;self.limit=limit;self.entries=0;self.wins=0;self.pending=False;self.unconfirmed=0

    @property
    def net(self):return 2*self.fee*self.wins-self.fee*self.entries

    def enter(self):
        if self.pending or self.net-self.fee < -self.limit:return False
        self.entries+=1;self.pending=True;return True

    def result(self,won):
        if not self.pending or type(won) is not bool:return False
        self.wins+=int(won);self.pending=False;return True

    def unconfirmed_result(self):
        if not self.pending:return False
        self.pending=False;self.unconfirmed+=1;return True

    def snapshot(self):return dict(fee=self.fee,limit=self.limit,entries=self.entries,wins=self.wins,
                                   net=self.net,pending=self.pending,unconfirmed=self.unconfirmed)


class LobbyWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,object,float,object)
    def __init__(self,handle,bounds,parent,*,prefer_result=False):
        super().__init__(parent);self.handle=handle;self.bounds=bounds
        self.prefer_result=prefer_result
    def run(self):
        from window_capture import capture_window
        from city_vision import read
        at=time.monotonic()
        try:
            rgb=capture_window(self.handle,self.bounds)
            self.ready.emit(read(rgb,prefer_result=self.prefer_result),rgb,at,self.bounds)
        except Exception:self.ready.emit(None,None,at,self.bounds)


class CitySession(QtCore.QObject):
    def __init__(self,runner,layout):
        super().__init__(runner);self.runner=runner;self.active=False;self.worker=None;self.budget=None
        from city_background import BackgroundCity
        self.tab=BackgroundCity(self);self.use_background=False
        self.stage='off';self.handle=None;self.folder=None;self.last_key=None;self.same_since=0.;self.next_scan=0.
        self.button=QtWidgets.QPushButton('Play a city automatically…');layout.addWidget(self.button)
        self.label=QtWidgets.QLabel('City session off');self.label.setWordWrap(True);layout.addWidget(self.label)
        self.dialog=QtWidgets.QDialog(runner.p.overlay,QtCore.Qt.Window|QtCore.Qt.WindowCloseButtonHint)
        self.dialog.setWindowTitle('Automatic city session');box=QtWidgets.QVBoxLayout(self.dialog)
        self.dialog.setMinimumWidth(640)
        box.addWidget(QtWidgets.QLabel('City:'))
        self.city=QtWidgets.QComboBox()
        from city_catalogue import CATALOGUE,option_text
        for row in CATALOGUE:self.city.addItem(option_text(row),row['name'])
        self.city.setMaxVisibleItems(12)
        self.city.setCurrentIndex(self.city.findData('London'));box.addWidget(self.city)
        self.city_details=QtWidgets.QLabel();self.city_details.setWordWrap(True)
        self.city_details.setMinimumHeight(90);box.addWidget(self.city_details)
        box.addWidget(QtWidgets.QLabel('Stop before net match losses would exceed:'))
        self.limit=QtWidgets.QSpinBox();self.limit.setRange(50,1000000);self.limit.setSingleStep(50);self.limit.setValue(1000);box.addWidget(self.limit)
        self.background_option=QtWidgets.QCheckBox('Background control (London, Sydney and Moscow)')
        box.addWidget(self.background_option)
        note=QtWidgets.QLabel('Start authorizes entries in the selected city within this net-loss limit. '
            'The app enters, plays Player 1, and repeats after a recognized result. Background control keeps your mouse free; leave Chrome open and unminimized. '
            'Unconfirmed results count as losses against the limit. Cue recharge costs are separate. '
            'No cash purchases or other cities. Escape stops control. '
            'Keep the game open; recognition or unexpected dialogs can require your help.')
        note.setWordWrap(True);box.addWidget(note)
        start=QtWidgets.QPushButton('Start city session');self.start_button=start;box.addWidget(start)
        stop=QtWidgets.QPushButton('STOP session');box.addWidget(stop)
        start.clicked.connect(lambda:self.start(self.city.currentData(),self.limit.value(),background=self.background_option.isChecked()))
        stop.clicked.connect(lambda:self.stop('Stopped by user'));self.button.clicked.connect(self.dialog.show)
        self.city.currentIndexChanged.connect(self.city_changed);self.city_changed()
        self.timer=QtCore.QTimer(self);self.timer.setInterval(250);self.timer.timeout.connect(self.tick);self.timer.start()

    def city_changed(self):
        from city_catalogue import description
        name=self.city.currentData()
        self.city_details.setText(description(name))
        self.start_button.setEnabled(name in CITIES)

    def snapshot(self):
        from app_version import VERSION
        return dict(app_version=VERSION,active=self.active,stage=self.stage,city=getattr(self,'chosen',None),
                    status=self.label.text(),background=self.use_background,background_active=self.tab.active,
                    background_preparing=preparing_background(self),background_status=self.tab.message,budget=self.budget.snapshot() if self.budget else None)

    def tell(self,text):self.label.setText(text)

    def log(self,event,**data):
        if not self.folder:return
        with (self.folder/'events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(dict(at=time.time(),event=event,**data),default=str)+'\n')
        from measurement_host import atomic_json
        atomic_json(self.folder/'session.json',self.snapshot())
        if self.use_background:self.tab.persist()

    def start(self,city,limit,*,background=False):
        r=self.runner;game=r.p.overlay.game_window
        if getattr(getattr(r.p,'lucky_guidance',None),'auto',None) and r.p.lucky_guidance.auto.active:
            self.tell('Stop Lucky Shot control before starting a city session.');return
        if getattr(getattr(r,'background',None),'active',False):
            self.tell('Stop background practice before starting a city session.');return
        if self.active or self.tab.active or r.running or r.held or r.pending_match or r.pending_next_match:
            self.tell('Stop the current automatic run before starting a city session.');return
        if city not in CITIES:self.tell('This city is listed for future support; automatic entry is not ready.');return
        try:budget=Budget(CITIES[city],limit)
        except ValueError as e:self.tell(str(e));return
        if not r.io.user or not game.find_recording_window():
            self.tell('Open one pool game browser window first.');return
        if r.p.overlay.edit_mode or not r.p.overlay.locked or r.io.held or r.io.pending:
            self.tell('Switch to Play and finish the held pull first.');return
        from aim import CONFIG_FILE
        try:
            if background:self.tab.initialize(Path(CONFIG_FILE).parent,city,budget)
        except (OSError,ValueError,KeyError) as error:self.tell(str(error));return
        self.use_background=background
        self.folder=Path(CONFIG_FILE).parent/'City Sessions'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.folder.mkdir(parents=True)
        self.budget=budget;self.chosen=city;self.handle=game.handle
        self.generation=getattr(self,'generation',0)+1
        self.active=True;self.stage='navigate';self.started=time.monotonic();self.stage_at=self.started
        self.last_key=None;self.next_scan=0.;self.steps=0;self.saw_match=False
        if hasattr(self,'ended_at'):del self.ended_at
        if background and budget.pending:
            self.stage='match';self.tab.start_match()
        self.tell(f'{city}: starting automatic session; net-loss limit {limit:,} coins.')
        self.log('authorized',city=city,budget=budget.snapshot());self.dialog.hide()

    def stop(self,reason):
        was=self.active;self.active=False;self.stage='off';self.tab.stop()
        self.tell('City session stopped: '+reason)
        if was:
            self.log('stopped',reason=reason)
            self.runner.stop(reason)

    def tick(self):
        if not self.active:return
        r=self.runner;now=time.monotonic();game=r.p.overlay.game_window
        if r.io.user.GetAsyncKeyState(0x1b)&0x8000:self.stop('Escape pressed');return
        if game.handle!=self.handle or not r.io.user.IsWindow(self.handle):self.stop('Game window closed or changed');return
        if self.use_background:
            if not self.tab.poll():return
        elif r.io.user.GetForegroundWindow()!=self.handle:return
        # Match planning/input owns the shot clock. Menu templates cannot help
        # then; preserve result scans during waiting, rolling and termination.
        if self.stage=='match' and preparing_background(self):return
        if self.stage=='match' and r.running:
            # A quitter can retire the scene before any own shot (or before
            # the companion captures exit). Read menus when the HUD vanishes;
            # never spend image-matching CPU during active shot preparation.
            if r.phase not in ('waiting','settling') or r.turn.readable:return
        if self.stage=='match' and not (self.tab.active if self.use_background else r.running) and not hasattr(self,'ended_at'):
            self.ended_at=now
            self.log('result-wait-started',reason=getattr(self.tab.worker,'end_reason',None),
                     seconds=result_wait_seconds(self.use_background,self.tab.worker))
        if self.stage=='match' and hasattr(self,'ended_at') and now-self.ended_at>result_wait_seconds(self.use_background,self.tab.worker):
            self.log('result-wait-expired',worker_active=bool(self.worker and self.worker.isRunning()),
                     runner_held=r.held,input_held=r.io.held,input_pending=bool(r.io.pending),
                     last_observation=getattr(self,'last_observation',None))
            self.stop('Match controller stopped without a recognized result: '+
                      (self.tab.message if self.use_background else r.status.text()));return
        if self.stage=='entering' and r.running:
            self.stage='match';self.saw_match=True;self.stage_at=now;self.log('controller-started',folder=str(r.folder));return
        if now-self.stage_at>180 and self.stage!='match':
            self.stop('Timed out waiting for a recognized game screen; no additional entry made');return
        if self.worker and self.worker.isRunning():return
        if now<self.next_scan or r.held or r.io.held or r.io.pending:return
        bounds=game.rect(self.handle)
        if bounds is None:self.stop('Game window unavailable');return
        if self.worker:self.worker.deleteLater()
        self.worker=LobbyWorker(self.handle,bounds,self,prefer_result=self.stage=='match')
        generation=self.generation
        self.worker.ready.connect(lambda value,rgb,at,bounds:self.observed(value,rgb,at,bounds)
            if self.active and generation==self.generation else None)
        self.worker.start();self.next_scan=now+.6

    def click(self,point,bounds,kind='back'):
        if self.use_background:
            if not self.active or self.runner.p.overlay.game_window.rect(self.handle)!=bounds:return False
            result=self.tab.click(point,bounds,kind)
            if result:self.last_key=None;self.next_scan=time.monotonic()+1.2
            return result
        r=self.runner;user=r.io.user;game=r.p.overlay.game_window
        if (not self.active or user.GetForegroundWindow()!=self.handle or game.rect(self.handle)!=bounds or
            r.running or r.held or r.io.held or r.io.pending or any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,0x1b))):return False
        from fine_aim import Input
        down=Input();down.mi.dwFlags=2;up=Input();up.mi.dwFlags=4
        desktop=(point[0]+bounds[0],point[1]+bounds[1])
        if not r.io.send([r.io.move_event(desktop),down,up]):
            r.io.send([up]);self.stop('Menu input failed; check the current screen');return False
        self.last_key=None;self.next_scan=time.monotonic()+1.2
        self.log('menu-click',point=point,stage=self.stage);return True

    def observed(self,value,rgb,at,bounds):
        if not self.active:return
        if self.stage=='match' and preparing_background(self):return
        now=time.monotonic();r=self.runner
        current_bounds=r.p.overlay.game_window.rect(self.handle)
        if now-at>4 or current_bounds!=bounds:
            self.log('screen-rejected',age=round(now-at,3),bounds_changed=current_bounds!=bounds,stage=self.stage)
            return
        if self.stage=='match' and hasattr(self,'ended_at'):
            self.log('result-wait-frame',age=round(now-at,3),captured=rgb is not None,
                     reading=(value or {}).get('kind','unrecognized'),elapsed=round(now-self.ended_at,3))
            if rgb is not None and not value:
                import cv2
                cv2.imwrite(str(self.folder/'unrecognized-result-wait.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
        observation=(value or {}).get('kind','unrecognized'),(value or {}).get('city'),(value or {}).get('won')
        if observation!=getattr(self,'last_observation',None):
            self.last_observation=observation;self.log('screen',reading=observation,stage=self.stage)
            if value is None and rgb is not None:
                import cv2
                cv2.imwrite(str(self.folder/f'unrecognized-{self.stage}.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
        if not value:self.last_key=None;return
        key=(value['kind'],value.get('city'),value.get('won'),tuple(round(n,2) for n in value['frame']))
        # Results may be dismissed automatically within a second. The result
        # reader already requires independent back/VS/winner matches. Retain
        # that evidence once; only entry/navigation requires two stable frames.
        confirmed_result=value['kind']=='result' and self.budget.pending
        if not confirmed_result:
            if key!=self.last_key:self.last_key=key;self.same_since=now;return
            if now-self.same_since<.4:return
        kind=value['kind']
        if self.budget.pending:
            if kind=='result':
                if not self.budget.result(value['won']):return
                import cv2
                cv2.imwrite(str(self.folder/f'result-{self.budget.entries:03d}.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
                self.log('result',won=value['won'],budget=self.budget.snapshot())
                self.tab.stop();r.stop('Match result recognized by city session')
                self.stage='return';self.stage_at=now
                self.tell(f'{self.chosen}: {self.budget.entries} entries, net {self.budget.net:+,} coins.')
                self.click(value['back'],bounds);return
            if kind in ('lobby','home') and now-self.stage_at>20:
                if rgb is not None:
                    import cv2
                    cv2.imwrite(str(self.folder/f'unconfirmed-result-{self.budget.entries:03d}.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
                self.budget.unconfirmed_result()
                self.tab.stop();r.stop('Returned to lobby without a readable result')
                self.log('result-unconfirmed',budget=self.budget.snapshot())
                self.tell('Result unreadable: counting this entry as a loss against the budget.')
                self.stage='navigate';self.stage_at=now;self.steps=0;self.last_key=None
                return
            return
        if self.stage=='return' and kind=='result':
            # A failed back navigation is safe to repeat after a fresh stable result.
            self.click(value['back'],bounds);return
        if self.stage=='return':self.stage='navigate';self.stage_at=now;self.steps=0
        if self.stage=='navigate' and kind=='result':
            # Starting from an old result may leave it, but never credits it
            # to this newly authorized session.
            self.click(value['back'],bounds);return
        if kind=='home':self.click(value['play'],bounds,'home');return
        if kind!='lobby':return
        if value['city']!=self.chosen:
            if self.steps>=14:self.stop('Could not find the selected city; no entry made');return
            # The three supported cities are adjacent. Unknown higher-stake
            # cards can only be navigated left, never entered.
            direction='right' if value['city'] in ORDER and ORDER.index(value['city'])<ORDER.index(self.chosen) else 'left'
            if self.click(value[direction],bounds,direction):self.steps+=1
            return
        if self.budget.net-self.budget.fee < -self.budget.limit:
            self.stop(f'Net-loss limit reached ({-self.budget.net:,} coins)');return
        # Arm native turn control before entry. Reserve the entry exactly once
        # before sending input; an unknown input outcome must not double-spend.
        if not self.use_background:
            r.arm_next_match()
            if not r.pending_next_match:self.stop('Match controller could not arm; no entry made');return
        elif self.tab.active or self.tab.pending:return
        if self.use_background:
            # Reserve only after the tab's final preflight, immediately before
            # publishing. Stale geometry before publication cannot cost a fee.
            def reserve():
                if not self.budget.enter():raise ValueError('Entry budget unavailable')
                self.stage='entering';self.stage_at=now;self.saw_match=False
                if hasattr(self,'ended_at'):del self.ended_at
                self.log('entry-reserved',city=self.chosen,budget=self.budget.snapshot())
            if self.tab.click(value['entry'],bounds,'entry',before_send=reserve):
                import cv2
                cv2.imwrite(str(self.folder/f'entry-{self.budget.entries:03d}.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
            return
        if not self.budget.enter():self.stop('Entry budget unavailable');return
        self.stage='entering';self.stage_at=now;self.saw_match=False
        if hasattr(self,'ended_at'):del self.ended_at
        self.log('entry-reserved',city=self.chosen,budget=self.budget.snapshot())
        import cv2
        cv2.imwrite(str(self.folder/f'entry-{self.budget.entries:03d}.png'),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
        if not self.click(value['entry'],bounds,'entry'):self.stop('Entry click unconfirmed; reserved fee needs review')

    def shutdown(self):
        self.stop('Application closing')
        self.tab.shutdown()
        if self.worker and self.worker.isRunning():self.worker.wait()
