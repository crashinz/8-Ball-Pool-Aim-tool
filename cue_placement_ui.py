"""Click-through cue placement guide; ordinary play never moves the mouse."""
import copy
from PyQt5 import QtCore,QtGui
from cue_placement import bounds,verify
from exact_measurements import scene,project


def wanted(auto,data):
    old=getattr(auto,'placement_advice',None)
    if isinstance(old,dict) and verify(old['before'],data,old['plan']['world']):
        auto.placement_used=(scene(data),auto.player());auto.placement_advice=None
    return bounds(data) is not None and getattr(auto,'placement_used',None)!=(scene(data),auto.player())


def accept(auto,frozen,plan):
    if plan.get('unavailable'):
        auto.status.setText('Ball in hand: no checked placement found within the time limit. You can place the cue manually.')
        auto.last_placement_advice=dict(accepted=False,reason=plan.get('reason'));return
    current=auto.p.physics.exact_current()
    if not current:return
    p=auto.p;ui=p.physics
    p.routes=[];p.selected_route=None
    p.choices.blockSignals(True);p.choices.clear()
    p.choices.addItem(f"Place cue first → planned hit #{plan['number']}");p.choices.blockSignals(False)
    ui.checked_power_advice=None;ui.recommendation.clear()
    ui.route_power.setText('Place the cue first. Power and spin will be checked from its actual position.')
    ui.spin_guide.advice=None;ui.spin_guide.advice_checked=False
    ui.advice_context=ui.advice_context_key()
    p.aim_status.setText('Drag the cue to the cyan circle before aiming.')
    from strategy_ui import key
    frozen=key(auto)
    auto.placement_advice=dict(frozen=frozen,plan=plan,before=copy.deepcopy(current[0]),player=auto.player())
    auto.last_placement_advice={k:plan.get(k) for k in ('number','world','power','planning_seconds','tested','scope')}
    auto.last_placement_advice['accepted']=True
    auto.status.setText(f"Ball in hand: move the cue to the cyan circle for #{plan['number']}. The app will recheck after placement.")
    auto.p.route_help.setText(f"1. Drag the white ball to the cyan placement circle.\n2. Release it; let the map refresh.\n3. Follow the newly checked shot guide for #{plan['number']}.")
    auto.p.overlay.update()


def active(auto):
    advice=getattr(auto,'placement_advice',None)
    if not advice or auto.p.overlay.edit_mode:return False
    from strategy_ui import key
    return advice['frozen'] is not None and key(auto)==advice['frozen'] and auto.player()==advice['player']


def paint(p,painter):
    auto=p.auto_target
    if not active(auto):return False
    advice=auto.placement_advice
    plan=advice['plan'];center=QtCore.QPointF(*plan['cue']);origin=QtCore.QPointF(*project(advice['before']['balls'][0],p.physics.model_table()))
    radius=p.physics.model_table().radius
    painter.save();painter.setBrush(QtCore.Qt.NoBrush)
    pen=QtGui.QPen(QtGui.QColor('#68e2ff'),2);pen.setStyle(QtCore.Qt.DashLine);painter.setPen(pen)
    painter.drawLine(origin,center);pen.setStyle(QtCore.Qt.SolidLine);painter.setPen(pen)
    painter.setPen(QtGui.QPen(QtGui.QColor('#122832'),5));painter.drawEllipse(center,radius,radius)
    painter.setPen(QtGui.QPen(QtGui.QColor('#68e2ff'),2));painter.drawEllipse(center,radius,radius);painter.drawEllipse(center,2,2)
    painter.restore();return True
