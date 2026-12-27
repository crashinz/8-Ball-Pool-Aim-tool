"""One explicit next-rack request, armed before entry; never clicks a menu."""
from dataclasses import dataclass
from match_control import rack_identity
from practice_break import fresh_rack


@dataclass(frozen=True)
class NextMatchWait:
    previous: object
    handle: int
    bounds: tuple
    requested_at: float
    expires: float

    def check(self,data,handle,bounds,now):
        if now>=self.expires:return 'Next match request expired'
        if handle!=self.handle or bounds is None or tuple(bounds)!=self.bounds:
            return 'Game window moved or changed'
        if data is None or data['at']<=self.requested_at:return 'wait'
        if rack_identity(data)==self.previous:return 'wait'
        controls=data.get('controls') or {}
        if controls.get('opponentCue',{}).get('gameMode')!=5:return 'wait'
        if fresh_rack(data) is None:return 'wait'
        return 'ready'


def poll(runner,now):
    pending=getattr(runner,'pending_next_match',None)
    if pending is None:return False
    if runner.io.user.GetAsyncKeyState(0x1b)&0x8000:
        runner.stop('Escape pressed');return True
    if not runner.single_match.isChecked():
        runner.stop('Match mode deselected');return True
    from exact_measurements import read_rack_identity_status
    game=runner.p.overlay.game_window
    data,_=read_rack_identity_status()
    state=pending.check(data,game.handle,game.rect(game.handle),now)
    if state=='wait':return True
    runner.pending_next_match=None
    if state!='ready':runner.tell('Next match request cancelled: '+state);return True
    # Consume the request at the first new intact online rack. The existing
    # current-rack queue still requires independent visual binding and all
    # normal turn/foreground/input guards before any mouse operation.
    from match_arm_wait import MatchArmWait
    runner.pending_match=MatchArmWait.create(data,game.handle,game.rect(game.handle),now)
    runner.tell('New rack found — aligning automatically before our turn.')
    return True
