"""Bounded legal target fallback when geometric routing finds no route."""
import math,time
from exact_measurements import physics_args,numbered_map,project
from physical_routes import search as search_target


def search(args,targets,budget=6.,cancel=lambda:False):
    started=time.monotonic();tested=0
    base={k:v for k,v in args.items() if k!='legal_targets'}
    for number,key,center in sorted(targets,key=lambda row:math.dist(args['cue'],row[2])):
        remaining=budget-(time.monotonic()-started)
        if cancel() or remaining<=0:break
        case=dict(base,balls=[('target' if k==key else k,p) for k,p in base['balls']])
        result=search_target(case,'target',budget=min(3.,remaining),cancel=cancel)
        tested+=result.get('tested',0)
        if not result.get('unavailable'):
            return dict(result,number=number,center=center,tested=tested)
    return dict(unavailable=True,reason='No checked legal pot within the search time.',tested=tested)


def snapshot(auto):
    p=auto.p;ui=p.physics
    if (not auto.enabled.isChecked() or not ui.enabled.isChecked() or not ui.auto_suggest.isChecked()
            or not ui.engine_trial() or p.stale or not p.active or p.overlay.edit_mode
            or ui.pull.active or ui.pull.blocked or ui.pull.placing):return None
    if hasattr(p.overlay,'game_window') and not p.overlay.game_window.layout.scan_allowed():return None
    exact=ui.exact_current()
    if exact is None:return None
    data,table=exact
    measured=numbered_map(data,table)
    if measured is None or p.route_scene()[0]!=table or data['controls']['power']>0:return None
    current=([p.cue] if p.cue is not None else [])+p.obstacles+([p.target] if p.target is not None else [])
    remaining=list(current)
    for center,number in measured:
        match=next((i for i,c in enumerate(remaining) if math.dist(c,center)<.1
                    and p.identities.number(c,p.radius.value())==number),None)
        if match is None:return None
        remaining.pop(match)
    if remaining:return None
    from auto_target import allowed_numbers
    legal=allowed_numbers(auto.group_name(),p.missing_numbers)
    targets=[(b['number'],'engine-'+str(b['index']),project(b,table)) for b in data['balls']
             if b['state']==1 and b['number'] in legal]
    if not targets:return None
    try:args=physics_args(data,table,ui.profiles[ui.index])
    except ValueError:return None
    args.update(input_source='exact-route',legal_targets=targets)
    # Live aim/spin are not search inputs. Group, map, cue stats and frame are.
    key=repr((auto.serial,auto.key(),data['session'],ui.frame_key(),
              {k:v for k,v in args.items() if k not in ('aim','power','side','top')}))
    return key,args


def begin(auto):
    snap=snapshot(auto)
    if snap is None:return False
    ui=auto.p.physics
    if ui.search_worker and ui.search_worker.isRunning():
        ui.search_worker.requestInterruption()
        auto.needs_choice=True
        from PyQt5 import QtCore
        QtCore.QTimer.singleShot(200,auto.begin)
        return True
    if ui.search_worker:ui.search_worker.deleteLater()
    from power_spin import PhysicsWorker
    key,args=snap
    ui.search_worker=PhysicsWorker(key,args,True,ui)
    ui.search_worker.ready.connect(lambda k,r:accept(auto,k,r))
    auto.status.setText('No geometric route; checking measured physics for legal balls…')
    ui.search_worker.start()
    return True


def accept(auto,key,result):
    snap=snapshot(auto)
    if snap is None or snap[0]!=key:return
    if not isinstance(result,dict) or result.get('unavailable'):
        auto.status.setText('No checked legal pot in this search. Manual aiming remains available.');return
    if not any(n==result['number'] and math.dist(c,result['center'])<.1 for n,k,c in snap[1]['legal_targets']):return
    p=auto.p;ui=p.physics
    centers=p.obstacles+([p.target] if p.target is not None else [])
    target=next((c for c in centers if math.dist(c,result['center'])<.1
                 and p.identities.number(c,p.radius.value())==result['number']),None)
    if target is None:return
    live=(p.live_aim,p.live_contact,p.live_at,p.live_once)
    p.target=target;p.obstacles=[c for c in centers if c!=target]
    p.changed();p.find_routes()
    from physical_route_ui import adopt
    ui.search_automatic=True
    adopt(ui,result);ui.present_recommendation(result)
    p.live_aim,p.live_contact,p.live_at,p.live_once=live
    p.update_match();p.overlay.update()
