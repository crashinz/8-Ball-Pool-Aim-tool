"""Keep an early route visible while bounded strategic advice is checked."""
import copy,math
from PyQt5 import QtCore
from physical_target import snapshot
from exact_measurements import project


class Worker(QtCore.QThread):
    ready=QtCore.pyqtSignal(object,object)
    def __init__(self,key,args,parent):
        super().__init__(parent);self.key=key;self.args=args
    def run(self):
        from strategy_choice import choose
        try:
            args=dict(self.args)
            if args.pop('placement_search',False):
                from cue_placement import search
                args.pop('spin_options',None);args['budget']=3.
                value=search(**args,cancel=self.isInterruptionRequested);value['placement_search']=True
            else:
                from search_physics import search_session
                with search_session() as search:
                    value=choose(**args,cancel=self.isInterruptionRequested)
                    value['candidate_search']=search.report()
        except Exception as error:value=dict(unavailable=True,reason=str(error))
        self.ready.emit(self.key,value)


def key(auto):
    snap=snapshot(auto)
    return (snap[0],auto.p.physics.route_key()) if snap else None


def begin(auto):
    frozen=key(auto)
    if frozen is None:return False
    ui=auto.p.physics
    if ui.search_worker and ui.search_worker.isRunning():
        ui.search_worker.requestInterruption()
        serial=auto.serial
        QtCore.QTimer.singleShot(150,lambda:begin(auto) if serial==auto.serial and key(auto)==frozen else None)
        return True
    current=ui.exact_current()
    if current is None:return False
    if ui.search_worker:ui.search_worker.deleteLater()
    data,table=current
    args=dict(data=copy.deepcopy(data),table=table,profile=copy.deepcopy(ui.profiles[ui.index]),
              group=auto.group_name(),spin_options=ui.spin_guide.attainable_options(),budget=6.)
    from cue_placement_ui import wanted
    args['placement_search']=wanted(auto,data)
    # Target selection just changed this context. Acknowledge that change
    # before the ordinary preview timer can cancel our new worker as stale.
    ui.advice_context=ui.advice_context_key()
    ui.search_worker=Worker(frozen,args,ui)
    ui.search_worker.ready.connect(lambda k,r:accept(auto,k,r))
    auto.status.setText('Comparing legal cue placements and the next shot…' if args['placement_search'] else
        'Checking pot, next-shot position and defense. You can keep aiming along the current route.')
    ui.search_worker.start()
    return True


def presentation(candidate):
    """Rename the selected object only for the existing display convention."""
    result=copy.deepcopy(candidate['checked_result']);target=candidate['target']
    rename=lambda k:'target' if k==target else k
    result.paths={rename(k):v for k,v in result.paths.items()}
    result.pockets={rename(k):v for k,v in result.pockets.items()}
    result.events=[tuple(rename(v) if i>=2 and isinstance(v,str) else v for i,v in enumerate(e)) for e in result.events]
    result.first_hit=rename(result.first_hit)
    from shot_goal import pot_key,pot_number
    return dict(result=result,aim=tuple(candidate['aim']),pocket=candidate['pocket'],power=candidate['power'],
                side=candidate['spin'][0],top=candidate['spin'][1],physical=True,engine=True,margin=True,
                spin_checked=any(candidate['spin']),position_sensitive=candidate['position_sensitive'],
                first_number=candidate['number'],pot_number=pot_number(candidate),pot_path_key=rename(pot_key(candidate)),
                strategy_goal=candidate['trial_goal'],cue_banks=candidate.get('cue_banks',0),continuation=candidate.get('continuation'),
                defense=candidate.get('defense'),position_plan=candidate.get('position_plan'),
                miss_outcomes=candidate.get('miss_outcomes'),spin_input_margin=candidate['spin_input_margin'])


def accept(auto,frozen,candidate):
    if key(auto)!=frozen:return
    p=auto.p;ui=p.physics
    from cue_placement_ui import accept as accept_placement
    if isinstance(candidate,dict) and candidate.get('placement_search'):
        accept_placement(auto,frozen,candidate);return
    if not isinstance(candidate,dict) or candidate.get('unavailable'):
        auto.last_strategy_advice=dict(accepted=False,reason=candidate.get('reason') if isinstance(candidate,dict) else 'Invalid search result',
            search_trace=candidate.get('search_trace') if isinstance(candidate,dict) else None)
        auto.status.setText('Strategic search finished without a checked improvement. Current direction guide is retained.')
        return
    if any(candidate['spin']) and not any(math.dist(candidate['spin'],s)<1e-7 for s in ui.spin_guide.attainable_options()):return
    current=ui.exact_current()
    if current is None:return
    data,table=current
    row=next((b for b in data['balls'] if b['number']==candidate['number'] and b['state']==1),None)
    if row is None:return
    center=project(row,table);centers=p.obstacles+([p.target] if p.target is not None else [])
    target=next((c for c in centers if math.dist(c,center)<.1 and p.identities.number(c,p.radius.value())==candidate['number']),None)
    if target is None:return
    live=(p.live_aim,p.live_contact,p.live_at,p.live_once)
    p.target=target;p.obstacles=[c for c in centers if c!=target]
    p.changed();p.find_routes()
    from physical_route_ui import adopt
    display=presentation(candidate);ui.search_automatic=True
    adopt(ui,display);ui.present_recommendation(display)
    auto.last_strategy_advice={k:candidate.get(k) for k in ('number','pot_number','pot_target','trial_goal','cue_banks','power','spin','strategy_seconds',
        'strategy_candidates','strategy_utility','checks','position_checks','uncertainty_scope','search_trace','position_sensitive','continuation','defense','position_plan','miss_outcomes')}
    auto.last_strategy_advice.update(accepted=True,group=auto.group_name(),map_revision=p.revision)
    p.live_aim,p.live_contact,p.live_at,p.live_once=live
    p.update_match();p.overlay.update()
