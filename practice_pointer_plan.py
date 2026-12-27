"""Reuse bounded pointer-interrupted planning, never an old release approval."""
import copy,math,time
from dataclasses import asdict
from exact_measurements import scene
from practice_runner import same_shot,same_input_view,rejected_trial


def changed(phase,expected,observed):
    # One pixel can change a spin step. Do not press or finish that click
    # at a shifted point; ordinary movement keeps its existing tolerance.
    tolerance=0. if phase in ('spin_move','spin_down') else 3.
    return expected is not None and observed is not None and math.dist(expected,observed)>tolerance


def remember(r):
    r.pointer_plan=None
    entry=r.entry
    if not entry or r.phase not in ('prepare_spin','spin_move','spin_down','spin_finished',
                                   'aim_move','aim_down','verify_aim','pull','verify_release'):
        return
    plan=entry.get('requested_plan') or entry.get('plan')
    if not plan or plan.get('trial_goal') not in ('pot','defense','contact'):return
    if not same_input_view(r.before,r.before):return
    uses=entry.get('pointer_plan_reuses',0)
    started=entry.get('pointer_plan_started',time.monotonic())
    if uses>=2 or not 0<=time.monotonic()-started<=30:return
    r.pointer_plan=copy.deepcopy(dict(plan=plan,before=r.before,player=r.player,
        table=asdict(r.table),frame=r.frame,profile=r.profile,handle=r.handle,bounds=r.bounds,
        started=started,uses=uses+1,from_attempt=r.attempt))


def resume(r,data,table,player,group):
    cached=getattr(r,'pointer_plan',None)
    if cached is None:return False
    r.pointer_plan=None
    key=(scene(data),player);plan=cached['plan'];physics=r.p.physics
    if (not r.running or r.held or r.phase!='waiting' or data['controls']['power']!=0
            or not 0<=time.monotonic()-cached['started']<=30
            or cached['player']!=player or plan['group']!=group
            or cached['handle']!=r.handle or cached['bounds']!=r.bounds
            or cached['frame']!=physics.frame_key() or cached['table']!=asdict(table)
            or cached['profile']!=physics.profiles[physics.index]
            or not same_shot(cached['before'],data) or not same_input_view(cached['before'],data)
            or plan['target'] in r.rejected.get(key,set())
            or rejected_trial(plan['target'],plan['angle'],plan['power'],plan['spin'],r.rejected_trials.get(key,()))):
        r.log('pointer-plan-discarded',from_attempt=cached['from_attempt'])
        return False
    # Normal acceptance prepares spin and aim again. Its context check and
    # every measured-pull/final release check still run; cache no approval.
    r.before=copy.deepcopy(data);r.table=table;r.player=player;r.session=data['session']
    r.frame=physics.frame_key();r.profile=copy.deepcopy(physics.profiles[physics.index])
    r.phase='planning';r.accept_plan(copy.deepcopy(plan))
    if r.entry is not None and r.phase=='prepare_spin':
        r.entry.update(pointer_plan_reuses=cached['uses'],pointer_plan_started=cached['started'],
                       pointer_plan_from_attempt=cached['from_attempt'])
        r.save_entry()
        r.log('pointer-plan-reused',from_attempt=cached['from_attempt'],reuse=cached['uses'],number=plan['number'])
    return True
