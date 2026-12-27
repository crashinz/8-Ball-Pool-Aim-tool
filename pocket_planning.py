"""Plan before the game's one-time pocket declaration; never use hidden input."""
import copy,time
from exact_measurements import scene
from practice_runner import same_shot,same_input_view
from match_control import pocket_rules,required_pocket,pocket_confirmed


def snapshot(data,anchor):
    # Only stationary bodies and authenticated rules come from the hidden
    # observation. Previously measured geometry and owned cue levels are a
    # planning assumption, rechecked against live controls AFTER nomination.
    from cue_attributes import effective_controls
    from exact_measurements import pocket_model
    controls=anchor['controls']
    if (controls.get('visible')!=1 or controls.get('diagnosticOnly') or
            controls.get('selectedCue',{}).get('status')!='owned-stats' or
            pocket_model(controls.get('tablePhysics')) is None):
        raise ValueError('Missing previously verified cue and contour for pocket planning')
    result=copy.deepcopy(data)
    result['controls']=effective_controls(copy.deepcopy(controls))
    result['controls'].update(angle=0.,power=0.,spin=[0.,0.],visible=0,diagnosticOnly=True,
        matchState=copy.deepcopy(data['controls']['matchState']))
    result['planningOnly']=True
    return result


def accept(r,result):
    if r.running and r.phase=='nomination_planning':
        r.nomination_plan=result;r.phase='nomination_ready';r.phase_at=time.monotonic()


def advance(r,now):
    if not getattr(r,'match_mode',False):return False
    active=r.phase in ('nomination_planning','nomination_ready','nomination_verify')
    if not active and r.phase not in ('waiting','settling'):return False
    if active and (r.turn.active_player!=0 or not r.preparation.can_prepare(now)):
        if r.worker:r.worker.requestInterruption()
        r.defer('Pocket planning turn or time changed');return True
    if r.phase=='nomination_verify':
        current,reason=r.context()
        if not current:
            if now-r.phase_at>3.:r.stop('Called pocket: live controls did not return: '+reason)
            return True
        data,table,player,group=current
        if (player!=0 or group!=r.nomination_group or not same_shot(r.before,data) or
                not same_input_view(r.before,data) or table!=r.table or
                r.frame!=r.p.physics.frame_key() or r.profile!=r.p.physics.profiles[r.p.physics.index]):
            r.stop('Called pocket: board, cue or geometry changed during planning');return True
        if not pocket_confirmed(data,r.nomination_pocket):
            if now-r.phase_at>3.:r.stop('Game did not confirm the planned pocket')
            return True
        if data['controls']['power']!=0:return True
        # Replace the marked planning assumption with a fresh visible reading.
        # Ordinary acceptance, spin, fine aim and measured release run unchanged.
        r.before=copy.deepcopy(data);r.phase='planning'
        r.log('nomination-confirmed',pocket=r.nomination_pocket,plan_number=r.nomination_plan.get('number'))
        r.accept_plan(r.nomination_plan)
        return True
    from pocket_prompt import ready
    evidence=ready(r,now)
    if not evidence:
        if active and now-r.phase_at>12.:
            if r.worker:r.worker.requestInterruption()
            r.defer('Pocket prompt or fresh turn unavailable')
        return active
    data,group,points=evidence
    if r.phase=='nomination_planning':return True
    if r.phase=='nomination_ready':
        if (scene(data)!=scene(r.before) or group!=r.nomination_group or
                r.frame!=r.p.physics.frame_key() or r.profile!=r.p.physics.profiles[r.p.physics.index]):
            r.defer('Pocket planning board or geometry changed');return True
        plan=r.nomination_plan
        if plan.get('unavailable'):
            r.stop('No checked shot available before pocket declaration: '+plan.get('reason',''));return True
        try:pocket=required_pocket(plan,pocket_rules(data))
        except ValueError as error:r.stop(str(error));return True
        if pocket is None or not plan.get('outcome_checked'):
            r.stop('Pocket declaration requires a checked pot or safety');return True
        # Exactly one ordinary UI click, on the selected shot's actual pocket.
        # The game locks this choice. There is no provisional/second nomination.
        from fine_aim import Input
        point=points[pocket];desktop=(point[0]+r.bounds[0],point[1]+r.bounds[1])
        down=Input();down.mi.dwFlags=2;up=Input();up.mi.dwFlags=4
        if not r.io.send([r.io.move_event(desktop),down,up]):
            r.io.send([up]);r.stop('Planned pocket click failed');return True
        r.nomination_pocket=pocket;r.last_point=None;r.nomination_prompt=None
        r.phase='nomination_verify';r.phase_at=now
        r.log('nomination-selected',pocket=pocket,point=desktop,number=plan.get('number'))
        r.tell('Planned pocket selected; confirming controls before shooting.')
        return True
    if r.worker and r.worker.isRunning():return False
    # A hidden stationary map after our last pot completes that shot, but does
    # not refresh the visual binding or pretend the cue controls are visible.
    if r.phase=='settling' and r.entry and scene(data)!=scene(r.before):
        r.entry['after']=copy.deepcopy(data);r.entry['settled_at']=time.time()
        r.entry['actual_potted_numbers']=[b['number'] for a,b in zip(r.before['balls'],data['balls']) if a['state']==1 and b['state']==4]
        r.save_entry();r.completed+=1;r.entry=None;r.retries=0
        r.preparation.settled(0,now)
    if (not getattr(r,'table',None) or r.frame!=r.p.physics.frame_key() or
            r.profile!=r.p.physics.profiles[r.p.physics.index]):return False
    budget=r.preparation.search_budget(now,10.)
    if budget<.5:return False
    try:before=snapshot(data,r.match_anchor)
    except (KeyError,TypeError,ValueError) as error:
        r.tell(str(error));return False
    r.before=before;r.player=0;r.session=data['session'];r.nomination_group=group
    from practice_runner_ui import PlanWorker
    if r.worker:r.worker.deleteLater()
    r.worker=PlanWorker(dict(data=before,table=r.table,profile=copy.deepcopy(r.profile),group=group,
        family='strategy',spin=(0.,0.),strategy_spins=r.p.physics.spin_guide.attainable_options(),
        search_budget=budget,exclude_trials=tuple(r.rejected_trials.get((scene(data),0),()))),r)
    r.worker.ready.connect(lambda result:accept(r,result))
    r.phase='nomination_planning';r.phase_at=now;r.worker.start()
    r.log('nomination-planning',group=group,budget=budget)
    r.tell('Choosing the shot before calling its pocket…')
    return True
