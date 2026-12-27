"""Explicit background practice control; never armed by startup or city mode."""
import json
from datetime import datetime
from pathlib import Path
from PyQt5 import QtCore,QtWidgets


class Worker(QtCore.QThread):
    progress=QtCore.pyqtSignal(str)
    outcome=QtCore.pyqtSignal(str)
    def __init__(self,count,family,folder,parent):
        super().__init__(parent);self.count=count;self.family=family;self.folder=folder
    def run(self):
        from tab_practice_session import run
        try:
            result=run(self.count,self.folder,family=self.family,progress=self.progress.emit,
                       cancelled=self.isInterruptionRequested)
            self.outcome.emit(f'Background practice finished: {len(result)} shots. No new game entered.')
        except Exception as error:
            self.outcome.emit('Background practice stopped: '+str(error))


class BackgroundPractice(QtCore.QObject):
    def __init__(self,runner,layout):
        super().__init__(runner);self.runner=runner;self.worker=None;self.folder=None;self.result='Background practice off'
        self.button=QtWidgets.QPushButton('Background practice…');layout.addWidget(self.button)
        self.dialog=QtWidgets.QDialog(runner.p.overlay,QtCore.Qt.Window|QtCore.Qt.WindowCloseButtonHint)
        self.dialog.setWindowTitle('Background practice — use your mouse elsewhere');self.dialog.setMinimumWidth(460)
        box=QtWidgets.QVBoxLayout(self.dialog)
        note=QtWidgets.QLabel('Plays either player in the current practice rack using the companion. '
            'Chrome must stay open on the game, but another window can be in front. '
            'Does not enter new games or online matches. Stop or Escape cancels control.')
        note.setWordWrap(True);box.addWidget(note)
        self.family=QtWidgets.QComboBox()
        for label,value in [('Best shot — pot, position & defense','strategy'),
                            ('Center-spin pot tests','pots'),('Combined-spin tests','mixed')]:
            self.family.addItem(label,value)
        box.addWidget(self.family)
        row=QtWidgets.QHBoxLayout();row.addWidget(QtWidgets.QLabel('Play until:'))
        self.count=QtWidgets.QSpinBox();self.count.setRange(0,30);self.count.setSpecialValueText('Finish current game');self.count.setValue(0);row.addWidget(self.count);box.addLayout(row)
        self.start_button=QtWidgets.QPushButton('Start background practice');box.addWidget(self.start_button)
        self.stop_button=QtWidgets.QPushButton('STOP background practice');box.addWidget(self.stop_button)
        self.status=QtWidgets.QLabel(self.result);self.status.setWordWrap(True);self.status.setMinimumHeight(65);box.addWidget(self.status)
        self.button.clicked.connect(self.dialog.show)
        self.start_button.clicked.connect(lambda:self.start(self.count.value(),self.family.currentData()))
        self.stop_button.clicked.connect(self.stop)
        self.shot_lab=None
        self.lab_button=QtWidgets.QPushButton('Shot tests — set up a shot…');layout.addWidget(self.lab_button)
        self.lab_button.clicked.connect(self.open_lab)

    def open_lab(self):
        if self.shot_lab is None:
            from shot_lab_ui import ShotLab
            self.shot_lab=ShotLab(self)
        self.shot_lab.show();self.shot_lab.raise_()

    @property
    def active(self):return bool(self.worker and self.worker.isRunning())

    def tell(self,text):
        self.result=text;self.status.setText(text);self.runner.tell(text)

    def start(self,count=0,family='strategy'):
        r=self.runner
        if self.active or r.running or r.held or r.pending_match or r.pending_next_match or r.city_session.active or r.city_session.tab.active:
            self.tell('Stop the current automatic run before starting background practice.');return
        if r.io.held or r.io.pending:
            self.tell('Finish the held keyboard pull first.');return
        if not 0<=count<=30 or family not in ('pots','mixed','strategy'):return
        from aim import CONFIG_FILE
        base=Path(CONFIG_FILE).parent
        # The worker waits briefly for a fresh authenticated practice sample.
        # A momentary host replacement must not leave the Start button idle.
        self.folder=base/'Background Practice'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.worker=Worker(count,family,self.folder,self)
        self.worker.progress.connect(self.tell);self.worker.outcome.connect(self.tell)
        self.start_button.setEnabled(False);self.worker.finished.connect(lambda:self.start_button.setEnabled(True))
        self.tell('Background practice starting; desktop mouse stays available.')
        self.worker.start()

    def stop(self):
        if self.active:
            self.worker.requestInterruption()
            self.tell('Stopping background practice; waiting for any held pull to cancel safely.')

    def shutdown(self):
        self.stop()
        if self.active:self.worker.wait()

    def snapshot(self):return dict(active=self.active,status=self.result,folder=str(self.folder) if self.folder else None)
