"""Shot setup editor with distinct simulation and single-practice actions."""
import copy,json,math,os
from datetime import datetime
from pathlib import Path
from PyQt5 import QtCore,QtGui,QtWidgets
import shot_lab as lab

COLORS=['#f7f7f7','#edc740','#3264bb','#c94242','#8355a8','#ed902e','#429853','#825237','#242424']

class Board(QtWidgets.QWidget):
    changed=QtCore.pyqtSignal()
    def __init__(self,parent=None):
        super().__init__(parent);self.scenario=lab.preset(lab.PRESETS[0]);self.result=None;self.drag=None
        self.setMinimumSize(640,330);self.setToolTip('Drag balls to build a test layout. This edits the local simulation only.')
    def rect_table(self):
        w=min(self.width()-28,(self.height()-28)*2);return QtCore.QRectF((self.width()-w)/2,(self.height()-w/2)/2,w,w/2)
    def to_screen(self,p):
        r=self.rect_table();return QtCore.QPointF(r.x()+p[0]*r.width()/254,r.y()+p[1]*r.width()/254)
    def mousePressEvent(self,e):
        for b in self.scenario['balls']:
            p=self.to_screen(b['point'])
            if math.hypot(e.x()-p.x(),e.y()-p.y())<14:self.drag=b;self.original=list(b['point']);break
    def mouseMoveEvent(self,e):
        if self.drag is None:return
        r=self.rect_table();self.drag['point']=[max(lab.RADIUS,min(254-lab.RADIUS,(e.x()-r.x())*254/r.width())),max(lab.RADIUS,min(127-lab.RADIUS,(e.y()-r.y())*254/r.width()))]
        self.result=None;self.update()
    def mouseReleaseEvent(self,e):
        if self.drag is None:return
        try:lab.validate(self.scenario)
        except ValueError:self.drag['point']=self.original
        self.drag=None;self.changed.emit();self.update()
    def paintEvent(self,e):
        p=QtGui.QPainter(self);p.setRenderHint(p.Antialiasing);r=self.rect_table()
        p.fillRect(self.rect(),QtGui.QColor('#17232c'));p.setBrush(QtGui.QColor('#20766f'));p.setPen(QtGui.QPen(QtGui.QColor('#774b32'),10));p.drawRoundedRect(r,8,8)
        p.setBrush(QtGui.QColor('#0c1118'));p.setPen(QtCore.Qt.NoPen)
        for xy in ((0,0),(127,0),(254,0),(0,127),(127,127),(254,127)):p.drawEllipse(self.to_screen(xy),10,10)
        if self.result:
            for key,path in self.result['paths'].items():
                points=path.get('points',[])
                if len(points)<2:continue
                p.setPen(QtGui.QPen(QtGui.QColor('#72e5ff' if key=='cue' else '#ff8274'),2))
                for a,b in zip(points,points[1:]):p.drawLine(self.to_screen(a),self.to_screen(b))
        else:
            cue=next(b['point'] for b in self.scenario['balls'] if b['number']==0);a=math.radians(self.scenario['angle'])
            p.setPen(QtGui.QPen(QtGui.QColor('#f1f3f7'),1.5,QtCore.Qt.DashLine));p.drawLine(self.to_screen(cue),self.to_screen([cue[0]+30*math.cos(a),cue[1]+30*math.sin(a)]))
        radius=lab.RADIUS*r.width()/254
        for b in self.scenario['balls']:
            n=b['number'];point=self.to_screen(b['point']);color=QtGui.QColor(COLORS[n if n<=8 else n-8])
            p.setPen(QtGui.QPen(QtGui.QColor('#ffffff' if n==self.scenario['target'] else '#15202a'),2));p.setBrush(color);p.drawEllipse(point,radius,radius)
            if n>8:
                p.setPen(QtGui.QPen(QtGui.QColor('#ffffff'),3));p.drawLine(QtCore.QPointF(point.x()-radius*.8,point.y()-radius*.55),QtCore.QPointF(point.x()+radius*.8,point.y()-radius*.55))
            p.setPen(QtGui.QColor('#ffffff'));p.drawText(QtCore.QRectF(point.x()-10,point.y()+radius+1,20,18),QtCore.Qt.AlignCenter,'C' if n==0 else str(n))

class Work(QtCore.QThread):
    ready=QtCore.pyqtSignal(object);progress=QtCore.pyqtSignal(str);outcome=QtCore.pyqtSignal(str)
    def __init__(self,scenario,folder=None,place=False,parent=None):
        super().__init__(parent);self.scenario=copy.deepcopy(scenario);self.folder=folder;self.place=place
    def run(self):
        try:
            if self.folder:
                from shot_lab_live import run
                message=run(self.scenario,self.folder,cancel=self.isInterruptionRequested,progress=self.progress.emit,place=self.place)
                self.outcome.emit(message)
            else:self.ready.emit(lab.evaluate(self.scenario,self.isInterruptionRequested))
        except Exception as error:self.outcome.emit(str(error))

class ShotLab(QtWidgets.QDialog):
    def __init__(self,background):
        super().__init__(background.runner.p.overlay,QtCore.Qt.Window|QtCore.Qt.WindowCloseButtonHint)
        self.background=background;self.worker=None;self.root=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Shot Tests'
        self.setWindowTitle('Shot tests — setup, simulate and compare');self.resize(970,720)
        self.setFont(QtGui.QFont('Segoe UI',10))
        self.setStyleSheet('QDialog {background:#17232c;color:#f3f6fa;} QLabel {color:#f3f6fa;} '
            'QPushButton,QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox {background:#f5f7fb;color:#17232c;padding:3px;} '
            'QComboBox QAbstractItemView {background:#f5f7fb;color:#17232c;selection-background-color:#c0e0fa;selection-color:#17232c;}')
        box=QtWidgets.QVBoxLayout(self)
        note=QtWidgets.QLabel('Drag balls to set up a test. Simulation does not rearrange the live game. '
            'A practice attempt requires the same balls and cue levels; cue placement also requires ball-in-hand.')
        note.setWordWrap(True);box.addWidget(note)
        row=QtWidgets.QHBoxLayout();self.presets=QtWidgets.QComboBox();self.presets.addItems(lab.PRESETS);row.addWidget(self.presets)
        self.button(row,'Load preset',lambda:self.load(lab.preset(self.presets.currentText())))
        self.button(row,'Capture current table',self.capture);self.button(row,'Load last planned shot',self.last_plan);box.addLayout(row)
        middle=QtWidgets.QHBoxLayout();self.board=Board();middle.addWidget(self.board,1);form=QtWidgets.QFormLayout();middle.addLayout(form)
        self.name=QtWidgets.QLineEdit();form.addRow('Name',self.name)
        self.fields={}
        for key,label,lo,hi,step in [('angle','Aim angle °',-360,360,.1),('power','Power %',10,100,1),('side','Side spin %',-100,100,1),('top','Top / back %',-100,100,1),('force','Cue force level',0,13,1),('spin_level','Cue spin level',0,13,1)]:
            w=QtWidgets.QDoubleSpinBox();w.setRange(lo,hi);w.setDecimals(2 if key in ('angle','side','top','power') else 0);w.setSingleStep(step);form.addRow(label,w);self.fields[key]=w;w.valueChanged.connect(lambda value,k=key:self.edit(k,value))
        self.first=QtWidgets.QComboBox();form.addRow('First ball to hit',self.first);self.first.currentIndexChanged.connect(lambda _:self.edit('first',self.first.currentData()))
        self.target=QtWidgets.QComboBox();form.addRow('Ball to pot',self.target);self.target.currentIndexChanged.connect(lambda _:self.edit('target',self.target.currentData()))
        self.pockets=QtWidgets.QComboBox();self.pockets.addItems(['ordinary','tight']);form.addRow('Pockets',self.pockets);self.pockets.currentIndexChanged.connect(lambda _:self.edit('pockets',self.pockets.currentText()))
        self.number=QtWidgets.QSpinBox();self.number.setRange(1,15);form.addRow('Add / remove #',self.number)
        br=QtWidgets.QHBoxLayout();self.button(br,'Add',self.add_ball);self.button(br,'Remove',self.remove_ball);form.addRow(br)
        box.addLayout(middle)
        row=QtWidgets.QHBoxLayout();self.button(row,'Simulate 9 variations',self.test);self.button(row,'Save setup',self.save)
        self.library=QtWidgets.QComboBox();self.library.setMinimumWidth(220);row.addWidget(self.library,1);self.button(row,'Load saved',self.load_saved);box.addLayout(row)
        row=QtWidgets.QHBoxLayout();self.button(row,'Place cue in practice',lambda:self.live(True));self.button(row,'Attempt this shot in practice',lambda:self.live(False));self.button(row,'STOP test',self.stop);box.addLayout(row)
        self.status=QtWidgets.QLabel();self.status.setWordWrap(True);self.status.setMinimumHeight(72);self.status.setMaximumHeight(72);box.addWidget(self.status)
        self.board.changed.connect(self.invalidate);self.name.textChanged.connect(lambda value:self.edit('name',value))
        self.load(lab.preset(lab.PRESETS[0]));self.refresh_library()
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.shutdown)
    def button(self,layout,label,fn):
        b=QtWidgets.QPushButton(label);b.clicked.connect(fn);layout.addWidget(b);return b
    def say(self,text):self.status.setText(text)
    def load(self,s):
        self.loading=True;s=lab.validate(s);self.board.scenario=s;self.board.result=None;self.name.setText(s['name'])
        for key,w in self.fields.items():w.setValue(s['spin'][0]*100 if key=='side' else s['spin'][1]*100 if key=='top' else s[key])
        self.target.clear();self.first.clear()
        for b in s['balls']:
            if b['number']:self.target.addItem(str(b['number']),b['number']);self.first.addItem(str(b['number']),b['number'])
        self.target.setCurrentIndex(self.target.findData(s['target']));self.first.setCurrentIndex(self.first.findData(s['first']));self.pockets.setCurrentText(s['pockets']);self.loading=False
        self.say('Setup loaded. Cyan = cue path; coral = object-ball paths. '+s.get('origin','Saved setup'));self.board.update()
    def edit(self,key,value):
        if getattr(self,'loading',True):return
        s=self.board.scenario
        if key in ('side','top'):s['spin'][0 if key=='side' else 1]=value/100
        else:s[key]=int(value) if key in ('force','spin_level') else value
        self.invalidate()
    def invalidate(self):self.board.result=None;self.board.update();self.say('Setup changed. Run simulation again; prior results no longer apply.')
    def capture(self):
        try:
            from tab_practice_control import read_current
            self.load(lab.from_measurement(read_current(self.root.parent/'Engine Measurements')))
        except Exception as e:self.say(str(e))
    def add_ball(self):
        s=copy.deepcopy(self.board.scenario);n=self.number.value()
        if any(b['number']==n for b in s['balls']):self.say('That ball is already on the table.');return
        for y in (63.5,30,95):
            for x in range(35,225,20):
                if all(math.dist([x,y],b['point'])>2*lab.RADIUS+1 for b in s['balls']):
                    s['balls'].append(dict(number=n,point=[x,y]));self.load(s);return
    def last_plan(self):
        try:
            folder=self.background.folder
            if not folder:raise ValueError('No background practice session is available yet')
            plans=sorted(Path(folder).rglob('plan.json'),key=lambda p:p.stat().st_mtime,reverse=True)
            if not plans:raise ValueError('No saved shot plan in the last practice session')
            p=plans[0];plan=json.loads(p.read_bytes());data=json.loads((p.parent/'before.json').read_bytes());s=lab.from_measurement(data)
            s.update(name='Saved trial '+p.parent.name,angle=-math.degrees(plan['angle']),power=plan['power'],spin=list(plan['spin']),first=plan['number'],target=plan.get('pot_number',plan['number']),origin='saved plan; simulation until independently tested')
            self.load(s)
        except Exception as e:self.say(str(e))
    def remove_ball(self):
        s=copy.deepcopy(self.board.scenario);s['balls']=[b for b in s['balls'] if b['number']!=self.number.value()]
        if len(s['balls'])<2:self.say('Keep at least one object ball.');return
        if s['target'] not in [b['number'] for b in s['balls']]:s['target']=next(b['number'] for b in s['balls'] if b['number'])
        if s['first'] not in [b['number'] for b in s['balls']]:s['first']=s['target']
        self.load(s)
    def refresh_library(self):
        self.library.clear()
        for p in sorted(self.root.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:300]:
            try:s=lab.validate(json.loads(p.read_text(encoding='utf-8')));self.library.addItem(s['name'],str(p))
            except (OSError,ValueError,TypeError,KeyError):continue
    def save(self):
        try:p=lab.save(self.root,self.board.scenario);self.refresh_library();self.say('Saved setup: '+p.name)
        except Exception as e:self.say(str(e))
    def load_saved(self):
        try:
            if self.library.currentData():self.load(json.loads(Path(self.library.currentData()).read_text(encoding='utf-8')))
        except Exception as e:self.say(str(e))
    def busy(self):
        r=self.background.runner
        return bool(self.worker and self.worker.isRunning()) or self.background.active or r.running or r.city_session.active or r.city_session.tab.active
    def test(self):
        if self.busy():self.say('Wait for the current test or press STOP.');return
        try:s=lab.validate(self.board.scenario)
        except Exception as e:self.say(str(e));return
        self.worker=Work(s,parent=self);self.worker.ready.connect(self.results);self.worker.outcome.connect(self.say);self.worker.start();self.say('Simulating aim ±0.15° and power ±1%. This does not play the game.')
    def results(self,result):
        if result['scenario']!=self.board.scenario:self.say('Setup changed during testing; result discarded.');return
        self.board.result=result;self.board.update()
        self.say(f"Simulation only: first hit #{result['first_hit'] or 'none'}; cue banks {result['cue_banks']}. Target potted in {result['target_pots']}/{result['count']} variations; scratches {result['scratches']}; completed {result['complete']}/{result['count']}. No live accuracy claim.")
    def live(self,place):
        bg=self.background;r=bg.runner
        if self.busy() or r.running or r.held or r.pending_match or r.pending_next_match or r.city_session.active or r.city_session.tab.active or r.io.held or r.io.pending:
            self.say('Stop other automatic play before a single shot test.');return
        try:s=lab.validate(self.board.scenario)
        except Exception as e:self.say(str(e));return
        folder=self.root/'Attempts'/datetime.now().strftime('%Y%m%d-%H%M%S-%f');bg.folder=folder
        bg.worker=Work(s,folder,place,parent=bg);bg.worker.progress.connect(bg.tell);bg.worker.progress.connect(self.say);bg.worker.outcome.connect(bg.tell);bg.worker.outcome.connect(self.say)
        bg.start_button.setEnabled(False);bg.worker.finished.connect(lambda:bg.start_button.setEnabled(True));bg.worker.start();self.say('Checking a matching ordinary practice table before any input.')
    def stop(self):
        if self.worker and self.worker.isRunning():self.worker.requestInterruption()
        if isinstance(self.background.worker,Work):self.background.stop()
    def shutdown(self):
        if self.worker and self.worker.isRunning():self.worker.requestInterruption();self.worker.wait()
