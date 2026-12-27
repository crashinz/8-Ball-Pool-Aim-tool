"""Stationary Lucky Shot advice and measured feedback, isolated from pool routes."""
import math,time
from PyQt5 import QtCore,QtGui,QtWidgets
from lucky_advice import read,key,binding,solve


class Worker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,object)
    def __init__(self,data,parent):super().__init__(parent);self.data=data
    def run(self):
        try:result=solve(self.data,self.isInterruptionRequested)
        except (ValueError,InterruptedError) as error:result={'failure':str(error)}
        self.ready.emit(key(self.data),result)


class LuckyGuidance(QtCore.QObject):
    def __init__(self,p,layout):
        super().__init__(p);self.p=p;self.worker=None;self.scene=None;self.plan=None;self.data=None;self.transform=None
        self.message='Waiting for Lucky Shot measurements';self.failure=None
        self.last_binding=None
        at=layout.indexOf(p.route_help)+1
        self.button=QtWidgets.QPushButton('Play this Lucky Shot');self.button.hide();layout.insertWidget(at,self.button)
        self.stop_button=QtWidgets.QPushButton('STOP Lucky Shot');self.stop_button.hide();layout.insertWidget(at+1,self.stop_button)
        self.status=QtWidgets.QLabel();self.status.setWordWrap(True);self.status.hide();layout.insertWidget(at+2,self.status)
        from lucky_auto import LuckyAuto
        self.auto=LuckyAuto(self);self.button.clicked.connect(self.auto.start)
        self.stop_button.clicked.connect(lambda:self.auto.stop('Stopped by user'))
        self.timer=QtCore.QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(150)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.shutdown)

    def shutdown(self):
        self.auto.shutdown()
        if self.worker and self.worker.isRunning():self.worker.requestInterruption();self.worker.wait()

    def ready(self,scene,result):
        if scene!=self.scene:return
        self.failure=result.get('failure');self.plan=None if self.failure else result

    def tick(self):
        p=self.p;visible=p.lucky is not None
        self.button.setVisible(visible);self.stop_button.setVisible(visible and self.auto.active)
        self.status.setVisible(visible);self.status.setText(self.auto.message or 'Play uses one available attempt with the desktop mouse. No purchase or automatic retry.')
        self.data=read() if visible else None
        self.transform=binding(self.data,p.lucky) if self.data else None
        frame=(tuple(p.overlay.table_rect.getRect()),p.overlay.x(),p.overlay.y())
        if self.transform and self.data:self.last_binding=(key(self.data),frame,time.monotonic(),self.transform)
        elif self.data and self.last_binding:
            old_key,old_frame,at,transform=self.last_binding
            if key(self.data)==old_key and frame==old_frame and time.monotonic()-at<3:self.transform=transform
        if not visible:
            self.auto.stop('Left Lucky Shot');self.scene=None;self.plan=None
            if self.worker and self.worker.isRunning():self.worker.requestInterruption()
            return
        if not self.data or not self.transform:
            self.message='Lucky Shot: waiting for fresh measurements matching the visible balls and target.'
        else:
            scene=key(self.data)
            if scene!=self.scene:
                if not self.auto.active:self.auto.used=False
                self.scene=scene;self.plan=None;self.failure=None
                if self.worker and self.worker.isRunning():self.worker.requestInterruption()
            if self.plan is None and self.failure is None:
                self.message='Lucky Shot: calculating aim and stopping power…'
                if not self.worker or not self.worker.isRunning():
                    if self.worker:self.worker.deleteLater()
                    self.worker=Worker(self.data,self);self.worker.ready.connect(self.ready);self.worker.start()
            elif self.failure:self.message='Lucky Shot: '+self.failure
            else:
                power=self.plan['power'];m=self.data['measurement'];error=abs(math.remainder(-m['cue']['angle']-self.plan['angle'],math.tau))
                aim='ALIGNED' if error<=self.plan['aim_margin'] else f'Adjust aim ({math.degrees(error):.3f}° away)'
                spin='centered' if m['spin']==[0,0] else 'set the spin dot to center'
                self.message=f"{aim} · Power {m['cue']['power']:.1f}% / target {power:.1f}% · Spin: {spin}"
                contact='Hit gold first' if self.plan.get('first_hit','gold')=='gold' else 'Hit red first, then gold'
                p.route_help.setText(f"{contact}. Green = aim; gold/cyan/red = ball paths.\nPower {power:.1f}% ±0.5; centered spin. Estimated yellow-area finish.\nMatch the live aim/power readout. The reward is not guaranteed.")
        if self.auto.active:self.auto.tick()
        self.button.setEnabled(bool(self.plan and self.data and self.transform and not self.auto.active and not self.auto.used))
        p.aim_status.setText(self.auto.message if self.auto.active or self.auto.used else self.message)
        p.overlay.update()

    def paint(self,painter):
        if not self.p.lucky:return
        table=self.p.table();rect=QtCore.QRectF(self.p.physics.pull.display_rect());rect.setHeight(90)
        painter.save();painter.fillRect(rect,QtGui.QColor('#12212c'));painter.setPen(QtGui.QColor('#ffffff'))
        font=painter.font();font.setPointSize(10);painter.setFont(font)
        title=self.auto.message if self.auto.active else self.message
        painter.drawText(rect.adjusted(10,5,-10,-5),QtCore.Qt.TextWordWrap|QtCore.Qt.AlignLeft|QtCore.Qt.AlignTop,title)
        if self.plan and self.transform and self.data:
            origin,scale=self.transform
            project=lambda p:QtCore.QPointF(origin[0]+p[0]*scale,origin[1]+p[1]*scale)
            for name,points in self.plan['paths'].items():
                color='#ffcc55' if name=='gold' else '#59d9ef' if name=='cue' else '#ff7070'
                painter.setPen(QtGui.QPen(QtGui.QColor(color),2,QtCore.Qt.DashLine))
                painter.drawPolyline(QtGui.QPolygonF([project(v) for v in points]))
                painter.drawEllipse(project(points[-1]),5,5)
            cue=self.plan['cue'];a=self.plan['angle']
            # Physics paths contain per-step samples, not just collision vertices.
            # A single sample made the aim comparison almost invisible.
            dx,dy=math.cos(a),math.sin(a);r=3.800475
            limits=[50]
            if abs(dx)>1e-9:limits.append(((254-r if dx>0 else r)-cue[0])/dx)
            if abs(dy)>1e-9:limits.append(((127-r if dy>0 else r)-cue[1])/dy)
            reach=max(0,min(limits))
            painter.setPen(QtGui.QPen(QtGui.QColor('#5bff70'),3))
            painter.drawLine(project(cue),project((cue[0]+reach*math.cos(a),cue[1]+reach*math.sin(a))))
            actual=-self.data['measurement']['cue']['angle']
            painter.setPen(QtGui.QPen(QtGui.QColor('#ff7070'),1.5))
            painter.drawLine(project(cue),project((cue[0]+reach*math.cos(actual),cue[1]+reach*math.sin(actual))))
            reading=self.p.physics.spin_guide.current()
            if reading:
                painter.setPen(QtGui.QPen(QtGui.QColor('#ff80dc'),2));painter.drawEllipse(QtCore.QPointF(*reading['center']),5,5)
        painter.restore()
