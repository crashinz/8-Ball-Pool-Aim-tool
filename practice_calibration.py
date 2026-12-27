"""Visible practice setup guides; sync their target without changing cue coefficients."""
from PyQt5 import QtCore, QtGui, QtWidgets


STEPS = [
    dict(id='repeat-10', title='1 · Repeatability: 10% straight roll × 3', start=(.15,.76), end=(.85,.76), power=10,
         instruction='Practice only. Place the cue on the blue ring, aim along the blue arrow, and use 10% with centered spin. Repeat this exact setup three times. The ball must stop before a cushion or another ball.'),
    dict(id='straight-15', title='2 · Power: 15% straight roll', start=(.15,.76), end=(.85,.76), power=15,
         instruction='Same cue and centered spin. Use 15%. Stop-before-cushion shots separate the power response from rebound behavior.'),
    dict(id='straight-20', title='2 · Power: 20% straight roll', start=(.15,.76), end=(.85,.76), power=20,
         instruction='Same setup at 20%. If this reaches a cushion, retain the initial straight leg but do not label it a cushion-free stopping test.'),
    dict(id='rail-normal', title='3 · Cushion: straight impact', start=(.3,.65), end=(.3,.97), power=15,
         instruction='Only after repeatability and straight rolls pass. Shoot straight at the bottom cushion at 15%, centered spin. Keep the rebound lane clear.'),
    dict(id='rail-angle', title='3 · Cushion: angled impact', start=(.3,.60), end=(.55,.97), power=20,
         instruction='Only after straight impact passes. Use 20%, centered spin. Measure the first rebound before adding multiple banks.'),
    dict(id='validation', title='4 · Independent multi-bank check', start=(.3,.75), end=(.23,.05), power=60,
         instruction='Use the empty left side of the practice table. Place the cue on the blue ring and aim up-left along the arrow. Use 60%, centered spin. The model must be frozen before this shot; compare every bank and the final position without tuning to the result. Keep the entire rebound lane clear.'),
    dict(id='collision', title='5 · Ball contact (after banks pass)', start=None, end=None, power=20,
         instruction='Place the cue ball inside the blue ring to the left of the blue 2. Aim through the center of the 2 along the arrow. Record a 20% shot with centered spin, keeping both balls visible until they stop. The ring is a setup marker, not a predicted stopping point.'),
    dict(id='spin', title='6 · Spin (after zero-spin contact passes)', start=None, end=None, power=20,
         instruction='Deferred until zero-spin tests pass. First establish a matching center-spin shot, then change one spin direction at a time with the control visible. No spin setting is changed automatically.'),
]


class PracticeCalibration(QtWidgets.QDialog):
    def __init__(self, recorder):
        super().__init__(recorder.w, QtCore.Qt.Window | QtCore.Qt.WindowTitleHint |
                         QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowMinMaxButtonsHint)
        self.recorder=recorder
        self.contact_setup=None
        self.setWindowTitle('Practice calibration — controlled tests')
        self.setAttribute(QtCore.Qt.WA_QuitOnClose,False)
        self.setMinimumWidth(480)
        layout=QtWidgets.QVBoxLayout(self)
        self.steps=QtWidgets.QComboBox()
        for step in STEPS:self.steps.addItem(step['title'],step['id'])
        layout.addWidget(self.steps)
        self.instructions=QtWidgets.QLabel();self.instructions.setWordWrap(True)
        self.instructions.setMinimumHeight(125);layout.addWidget(self.instructions)
        self.show_guide=QtWidgets.QCheckBox('Show setup guide on the table')
        layout.addWidget(self.show_guide)
        self.show_guide.toggled.connect(lambda _:self.recorder.w.update())
        self.record=QtWidgets.QPushButton('Record this setup');layout.addWidget(self.record)
        self.note=QtWidgets.QLabel('The blue guide stays on the table when this window closes. Uncheck Show setup guide to hide it. Finishing a recording does not mark physics passed.')
        self.note.setWordWrap(True);layout.addWidget(self.note)
        self.steps.currentIndexChanged.connect(self.changed)
        self.record.clicked.connect(self.start_recording)
        self.changed()

    def selected(self):return STEPS[self.steps.currentIndex()]

    def changed(self):
        self.contact_setup=None
        self.instructions.setText(self.selected()['instruction'])
        if self.isVisible():self.apply_target()
        self.recorder.w.update()

    def guide_points(self):
        step=self.selected();rect=self.recorder.w.table_rect
        if step['id']!='collision':return step['start'],step['end']
        # Freeze the setup in table coordinates: moving the cue, a hand hiding
        # it, or a temporary stale map must not move or erase its destination.
        if self.contact_setup is not None:return self.contact_setup
        p=self.recorder.p
        if p.stale or rect.width()<=0 or rect.height()<=0:return None,None
        targets=[b for b in p.identities.balls if b.identity.number==2]
        if len(targets)!=1:return None,None
        x,y=targets[0].center;radius=p.radius.value();start=(x-6*radius,y)
        inside=rect.adjusted(radius,radius,-radius,-radius)
        if not inside.contains(QtCore.QPointF(*start)):return None,None
        for ball in p.identities.balls:
            if ball.identity.number in (0,2):continue
            bx,by=ball.center
            nearest=max(start[0],min(x,bx))
            if (bx-nearest)**2+(by-y)**2<(2.2*radius)**2:return None,None
        def normalized(point):return ((point[0]-rect.x())/rect.width(),(point[1]-rect.y())/rect.height())
        self.contact_setup=normalized(start),normalized((x,y))
        return self.contact_setup

    def apply_target(self):
        # Opening/choosing a setup is explicit. Constructing the hidden dialog
        # during app startup must not overwrite the user's saved power or spin.
        self.recorder.p.physics.power.setValue(self.selected()['power'])

    def start_recording(self):
        if not self.recorder.pending and not (self.recorder.worker and self.recorder.worker.isRunning()):
            self.apply_target()
            self.recorder.selected_setup=dict(self.selected())
            self.recorder.toggle()

    def paint_guide(self,painter):
        if not self.show_guide.isChecked():return
        r=self.recorder.w.table_rect;step=self.selected()
        start,end=self.guide_points()
        if start is None:return
        def point(p):return QtCore.QPointF(r.x()+p[0]*r.width(),r.y()+p[1]*r.height())
        a,b=point(start),point(end)
        painter.save();painter.setPen(QtGui.QPen(QtGui.QColor('#71bfff'),2,QtCore.Qt.DashLine))
        radius=self.recorder.p.radius.value() if step['id']=='collision' else 12
        painter.setBrush(QtCore.Qt.NoBrush);painter.drawEllipse(a,radius,radius);painter.drawLine(a,b)
        v=b-a;length=(v.x()**2+v.y()**2)**.5
        if length:
            u=v/length;n=QtCore.QPointF(-u.y(),u.x())
            painter.drawLine(b,b-u*14+n*6);painter.drawLine(b,b-u*14-n*6)
        label=("Place cue here · aim through 2" if step['id']=='collision' else f"Target pull {step['power']}% · center spin")
        painter.drawText(a+QtCore.QPointF(-radius,-18),label)
        painter.restore()

    def closeEvent(self,event):
        super().closeEvent(event);self.recorder.w.update()

    def showEvent(self,event):
        super().showEvent(event)
        self.apply_target()
        self.show_guide.setChecked(True)
        self.recorder.w.update()
