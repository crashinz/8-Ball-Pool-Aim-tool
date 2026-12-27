"""Background execution of one city-owned online rack."""
from PyQt5 import QtCore


class OnlineWorker(QtCore.QThread):
    progress=QtCore.pyqtSignal(str)
    outcome=QtCore.pyqtSignal(str)
    meter=QtCore.pyqtSignal(object)
    def __init__(self,folder,parent):
        super().__init__(parent);self.folder=folder;self.end_reason=None;self.preparing=False
    def ended(self,reason):self.end_reason=reason
    def preparing_changed(self,value):self.preparing=value
    def run(self):
        from tab_online_session import run
        try:
            result=run(self.folder,progress=self.progress.emit,cancelled=self.isInterruptionRequested,on_state=self.meter.emit,
                       on_end=self.ended,on_preparing=self.preparing_changed)
            self.outcome.emit(f'Background match ended after {len(result)} confirmed shots')
        except Exception as error:self.outcome.emit('Background match stopped: '+str(error))
