"""Ordinary mouse relocation, only inside an explicitly armed practice batch."""
import copy,math,time
from exact_measurements import project,scene,read_current_status
from cue_placement import bounds,legal,verify
from practice_runner import same_shot


def wanted(r,data,player):
    return (bounds(data) is not None and data['controls']['power']==0 and
            getattr(r,'placement_attempted',None)!=(scene(data),player))


def accept(r,result,current):
    """A search result never authorizes input against a changed board."""
    if not result.get('placement_search'):return False
    r.placement_attempted=(scene(r.before),r.player)
    if result.get('unavailable'):
        r.log('placement-unavailable',reason=result.get('reason'))
        r.phase='waiting';r.phase_at=time.monotonic();return True
    if not legal(current[0],result['world']):
        r.defer('Legal placement bounds changed');return True
    r.placement_plan=result;r.placement_before=copy.deepcopy(current[0])
    r.input_started=time.monotonic()
    r.origin=r.local_point(project(current[0]['balls'][0],r.table))
    r.move(r.origin);r.phase='placement_move'
    r.log('placement-planned',plan=result,before=r.placement_before,player=r.player)
    r.tell(f"Placing the cue for #{result['number']}; then checking its actual position before aiming.")
    return True


def advance(r,now):
    if not r.phase.startswith('placement_'):return False
    game=r.p.overlay.game_window
    if (r.io.user.GetForegroundWindow()!=r.handle or game.rect(r.handle)!=r.bounds or
            r.frame!=r.p.physics.frame_key() or r.profile!=r.p.physics.profiles[r.p.physics.index] or
            r.turn.active_player!=r.player or not r.turn.readable or
            r.turn.last is None or now-r.turn.last>1 or now-r.input_started>5):
        reason='Cue placement interrupted by changed turn, frame or focus'
        if r.phase=='placement_move' and not r.held:
            r.placement_attempted=None
            r.defer(reason)
        else:r.stop(reason)
        return True
    if now-r.phase_at<.18:return True
    if r.phase=='placement_move':
        data,_=read_current_status()
        if not data or not same_shot(r.placement_before,data) or not legal(data,r.placement_plan['world']):
            r.defer('Cue placement scene changed before mouse press');return True
        r.press();r.phase='placement_down'
    elif r.phase=='placement_down':
        r.move(r.local_point(tuple(r.placement_plan['cue'])));r.phase='placement_drag'
    elif r.phase=='placement_drag':
        r.release();r.sent_at=time.time();r.phase_at=now;r.phase='placement_verify'
    elif r.phase=='placement_verify':
        data,_=read_current_status()
        if not data or data['at']<=r.sent_at+.05:return True
        # Ball updates can arrive between the companion's frame observations.
        # Wait within the existing five-second deadline for a complete view.
        if not data['controls'].get('geometry'):return True
        if not verify(r.placement_before,data,r.placement_plan['world']):
            r.log('placement-rejected',after=data,world=r.placement_plan['world'],player=r.player)
            r.stop('Cue relocation did not match the measured legal position');return True
        r.log('placement-verified',after=data,world=r.placement_plan['world'],player=r.player)
        r.placed_candidate=dict(r.placement_plan,placed_scene=scene(data),placed_player=r.player)
        r.placement_attempted=(scene(data),r.player);r.cue_clicked=(data['session'],r.player)
        r.phase='waiting';r.phase_at=now;r.last_point=None
        # Placement changes coordinates, not rack identity or player groups.
        # Full Align + scan clears those facts before the moved-scene cache can
        # recover them. Keep them and require a fresh independently bound map.
        r.p.invalidate()
        game.layout.reset_balls()
        r.tell('Cue placement verified. Refreshing the map and planning from its actual position.')
    return True
