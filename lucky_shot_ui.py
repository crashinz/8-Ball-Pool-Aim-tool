"""Keep Lucky Shot maps separate from numbered racks and pocket strategy."""
import math
from PyQt5 import QtCore,QtGui


def leave(p):
    if p.lucky is None:return
    p.lucky=None;p.rack_identity.clear();p.identities.balls=[]
    p.cue=p.target=None;p.obstacles=[];p.scanned=False;p.invalidate()
    p.auto_target.group.setEnabled(True)
    p.choices.setEnabled(True)
    p.scan_scope.setEnabled(True)
    for i,text in enumerate(p._lucky_scope_labels):p.scan_scope.setItemText(i,text)
    p.select_target.setEnabled(True);p.auto_target.enabled.setEnabled(True)
    p.mode_state()


def accept(p,reading,sx=1.,sy=1.):
    x,y,w,h=reading.rect
    balls=[((x+a)*sx,(y+b)*sy) for a,b in reading.balls.centers]
    target=((x+reading.target[0])*sx,(y+reading.target[1])*sy,reading.target[2]*(sx+sy)/2)
    fresh=p.lucky is None
    p.lucky=dict(target=target,balls=balls,cue=reading.balls.cue,
                 radius=reading.balls.radius*(sx+sy)/2)
    if fresh:
        p._lucky_scope_labels=[p.scan_scope.itemText(i) for i in range(p.scan_scope.count())]
        p.rack_identity.clear();p.identities.balls=[];p.missing_numbers.clear()
        p.exact_inventory=None;p.exact_match_session=None
        p.physics.exact_binding.bound=None
        p.auto_target.serial+=1;p.auto_target.needs_choice=False
        for worker in (p.physics.worker,p.physics.search_worker):
            if worker and worker.isRunning():worker.requestInterruption()
        p.physics.result=None;p.physics.result_key=None
        p.practice_runner.stop('Lucky Shot uses its separate one-attempt controller')
    p.cancel();p.cue=balls[reading.balls.cue] if reading.balls.cue is not None else None
    p.target=None;p.aim=None;p.obstacles=[b for i,b in enumerate(balls) if i!=reading.balls.cue]
    p.identities.update(balls,reading.balls.identities,p.lucky['radius'])
    p.scanned=True;p.stale=False;p.changed()
    p.auto_target.group.setEnabled(False);p.choices.setEnabled(False)
    p.scan_scope.setEnabled(False)
    p.scan_scope.setItemText(p.scan_scope.currentIndex(),'Lucky Shot — stationary balls')
    p.select_target.setEnabled(False);p.auto_target.enabled.setEnabled(False)
    p.mode_label.setText('Lucky Shot: follow the displayed aim and power, or use Play this Lucky Shot below.')
    p.choices.setItemText(0,'Lucky Shot — land the gold ball on the target')
    n=len(p.obstacles)
    p.info.setText(f'Lucky Shot: cue '+('found' if p.cue else 'not confirmed')+f' · {n} object ball'+('s' if n!=1 else '')+' · scoring target found.')
    if not getattr(getattr(p,'lucky_guidance',None),'plan',None):
        p.route_help.setText('Cyan = cue; gold = object balls; pink = scoring target.\nChecking exact Lucky Shot measurements for aim and stopping power.')
    p.auto_target.status.setText('Lucky Shot uses the scoring target, not a pocket or player group.')
    p.aim_status.setText('Lucky Shot recognition active. Game guideline remains visible.')
    p.overlay.alignment.status.setText('Lucky Shot aligned automatically. Ball count is read from the table.')
    p.overlay.update()


def paint(p,painter):
    data=p.lucky
    if data is None:return False
    painter.save();painter.setBrush(QtCore.Qt.NoBrush)
    for i,center in enumerate(data['balls']):
        cue=i==data['cue'];color=QtGui.QColor('#68e2ff' if cue else '#ffda70')
        r=data['radius']+2
        painter.setPen(QtGui.QPen(color,1.5))
        painter.drawEllipse(QtCore.QPointF(*center),r,r)
        label='Cue' if cue else 'Object'
        rect=QtCore.QRectF(center[0]+r+3,center[1]-10,51,20)
        painter.fillRect(rect,QtGui.QColor('#16212b'));painter.drawText(rect,QtCore.Qt.AlignCenter,label)
    x,y,r=data['target'];painter.setPen(QtGui.QPen(QtGui.QColor('#ff80dc'),1.5))
    painter.drawLine(QtCore.QPointF(x-5,y),QtCore.QPointF(x+5,y))
    painter.drawLine(QtCore.QPointF(x,y-5),QtCore.QPointF(x,y+5))
    rect=QtCore.QRectF(x-49,y-r-25,98,21)
    painter.fillRect(rect,QtGui.QColor('#16212b'));painter.drawText(rect,QtCore.Qt.AlignCenter,'Scoring target')
    painter.restore()
    if hasattr(p,'lucky_guidance'):p.lucky_guidance.paint(painter)
    return True
