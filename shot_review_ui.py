"""Bounded background checking of local companion records, without videos."""
import json
from pathlib import Path
from PyQt5 import QtCore,QtWidgets
from measurement_host import atomic_json
from shot_review import review,REVIEW_VERSION


class ReviewWorker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,object)
    def __init__(self,path,output,parent=None):
        super().__init__(parent);self.path=path;self.output=output
    def run(self):
        try:
            with self.path.open('rb') as stream:raw=stream.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:raise ValueError('Shot record exceeds review size limit')
            result=review(json.loads(raw))
            result['record']=self.path.name
            self.output.parent.mkdir(parents=True,exist_ok=True)
            atomic_json(self.output,result)
        except Exception as error:
            result=dict(status='unreviewable',reason=str(error))
        self.ready.emit(self.path,result)


class ShotReview(QtCore.QObject):
    def __init__(self,parent,layout,directory):
        super().__init__(parent);self.directory=Path(directory);self.worker=None;self.seen=None;self.closed=False
        self.label=QtWidgets.QLabel('Automatic shot check: waiting for a completed companion shot.')
        self.label.setWordWrap(True)
        self.label.setFixedHeight(self.label.fontMetrics().lineSpacing()*3+4)
        self.label.setAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignTop)
        self.label.setToolTip('Checks recorded game positions against the physics calculation. This does not verify screen alignment, every contact, or the green recommendation. Reports stay on this computer in Shot Checks.')
        layout.addWidget(self.label)
        self.timer=QtCore.QTimer(self);self.timer.setInterval(1500);self.timer.timeout.connect(self.poll);self.timer.start()

    def poll(self):
        if self.closed or self.worker and self.worker.isRunning():return
        try:
            path=max((self.directory/'Engine Measurements').glob('shot-*.json'),key=lambda p:p.name,default=None)
            if path is None or path==self.seen:return
            self.seen=path
            output=self.directory/'Shot Checks'/(path.stem+'-review.json')
            if output.exists() and output.stat().st_mtime>=path.stat().st_mtime:
                try:saved=json.loads(output.read_text())
                except (OSError,ValueError):saved=None
                if isinstance(saved,dict) and saved.get('review_version')==REVIEW_VERSION:
                    self.accept(path,saved);return
            if self.worker:self.worker.deleteLater()
            self.label.setText('Automatic shot check: comparing the last recorded shot…')
            self.worker=ReviewWorker(path,output,self);self.worker.ready.connect(self.accept);self.worker.start()
        except (OSError,ValueError,TypeError):
            self.label.setText('Automatic shot check: local measurements unavailable.')

    def accept(self,path,result):
        if self.closed or path!=self.seen:return
        status=result.get('status')
        if status=='matched':
            text=('Last recorded shot: calculated travel and stops matched game measurements.' if result.get('moving_samples') else
                  'Last recorded shot: stops matched; moving path was not recorded.')
            if result.get('endpoint_comparison')=='online-saved-format':
                text=('Last recorded shot: travel and saved stops matched the game.' if result.get('moving_samples') else
                      'Last recorded shot: saved stops matched; moving path was not recorded.')
            color='#95dcb2'
        elif status=='mismatch':
            text='Last recorded shot: physics mismatch found. Saved for investigation.';color='#ffb080'
        else:
            text='Last recorded shot: check incomplete — '+result.get('reason','measurements unavailable')+'.';color='#e4c984'
        self.label.setText(text);self.label.setStyleSheet('color: '+color+';')
        detail=('\nStops use the verified online coordinate format; raw errors are retained in the report.'
                if result.get('endpoint_comparison')=='online-saved-format' else '')
        if result.get('endpoint_comparison')=='online-saved-correction':
            detail='\nStops include the verified online rail/contact correction; raw errors remain in the report.'
        self.label.setToolTip(text+detail+'\nScreen alignment and suggested shots are separate checks.\n'+str(self.directory/'Shot Checks'/(path.stem+'-review.json')))

    def shutdown(self):
        self.closed=True;self.timer.stop()
        if self.worker and self.worker.isRunning():self.worker.wait()
