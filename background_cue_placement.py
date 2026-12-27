"""Bounded ball-in-hand planning and verified background relocation."""
import time
from pathlib import Path
from measurement_host import atomic_json
from cue_placement import bounds,search,recheck
from trajectory import Table
from shot_physics import default_profile
from companion_compatibility import PLACEMENT_BUILDS


def wanted(data):
    from practice_break import fresh_rack
    return (data.get('controls',{}).get('tabInputBuild') in PLACEMENT_BUILDS and
            data['controls'].get('power')==0 and bounds(data) is not None and
            fresh_rack(data) is None)


def attempt(root,folder,group,*,budget,cancel,authorize,online=False,on_plan=lambda _:None):
    """A proposed position is never a shot origin until measured after dragging.

    None means no movement was attempted. Once input begins, any unconfirmed
    result propagates to the controller instead of blindly retrying a drag.
    """
    from tab_practice_control import read_current,quantized_plan
    from tab_placement_control import relocate
    from tab_shot_bridge import frame_key,shot_balls
    from spin_target_geometry import geometry
    from search_physics import search_session
    start=time.monotonic();deadline=start+budget
    before=read_current(root)
    if budget<6 or not wanted(before):return None
    if before['controls']['opponentCue']['gameMode']!=(5 if online else 7):
        raise ValueError('Placement table mode changed')
    if authorize is None or not authorize(before):
        raise ValueError('Fresh turn authority required before placement search')
    table=Table(0,0,254,127,3.800475);profile=default_profile()
    folder=Path(folder)/'placement';folder.mkdir(parents=True,exist_ok=True)
    with search_session():
        plan=search(before,table,profile,group,budget=min(3.,budget*.3),cancel=cancel)
        atomic_json(folder/'plan.json',plan)
        if plan.get('unavailable') or cancel():return None
        # Check an attainable aim before spending time moving the cue. The
        # measured position will still be independently checked afterward.
        import copy
        proposed=copy.deepcopy(before);proposed['balls'][0]['position']=list(plan['world'])
        if not quantized_plan(proposed,plan,table,profile,strategy=True,
                deadline=min(deadline-3.,time.monotonic()+1.5),cancel=cancel):
            atomic_json(folder/'no-move.json',dict(reason='No attainable checked placement aim'))
            return None
        if deadline-time.monotonic()<3 or cancel():return None
        from practice_runner import same_shot,same_input_view
        fresh=read_current(root)
        if (not same_shot(before,fresh) or not same_input_view(before,fresh)
                or not authorize(fresh)):
            raise ValueError('Placement scene changed during search; no movement sent')
        on_plan(plan)
        after=relocate(root,folder,plan['world'],cancel=cancel,authorize=authorize,online=online,group=group)
        checked=recheck(after,table,profile,plan,
            budget=min(1.5,max(0.,deadline-time.monotonic())),cancel=cancel)
        atomic_json(folder/'actual-origin-review.json',checked)
        if checked.get('unavailable'):
            raise ValueError('Placed cue confirmed but proposed shot failed actual-origin review')
        chosen=quantized_plan(after,checked,table,profile,strategy=True,deadline=deadline,cancel=cancel)
        if not chosen:raise ValueError('Placed cue confirmed but no checked attainable shot remained')
    prepared,points=chosen
    c=after['controls'];g=c['geometry'];l=g['layout']
    mapped=geometry((0,0,*l['viewport']),l,g['canvas']).target(prepared['spin'])
    shot=dict(angle=prepared['angle'],power=prepared['power'],points=points,
        balls=shot_balls(after),frame=frame_key(g),spin=mapped['attainable'],spinPoint=mapped['point'])
    prepared.update(placement_used=True,placement_world=list(after['balls'][0]['position']),
        placement_requested=list(plan['world']),planning_seconds=time.monotonic()-start)
    return after,prepared,shot,table,profile
