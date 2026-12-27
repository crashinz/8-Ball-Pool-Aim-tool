"""Remember an explicit current-rack request until its visual binding is ready.

No input is sent here. Normal start, HUD, foreground and release guards still
apply; an unbound observation identifies the requested rack only.
"""
from dataclasses import dataclass
from match_control import rack_identity


@dataclass(frozen=True)
class MatchArmWait:
    identity: tuple
    handle: int
    bounds: tuple
    expires: float

    @classmethod
    def create(cls,data,handle,bounds,now):
        if data is None or not handle or bounds is None:return None
        if {b.get('number') for b in data['balls']}!=set(range(16)):return None
        if any(b.get('number')==8 and b['state']==4 for b in data['balls']):
            return None
        return cls(rack_identity(data),handle,tuple(bounds),now+900.)

    def check(self,data,bound,handle,bounds,now):
        if now>=self.expires:return 'Current match request expired'
        if handle!=self.handle or bounds is None or tuple(bounds)!=self.bounds:return 'Game window moved or changed'
        if data is None:return 'wait'
        if rack_identity(data)!=self.identity:return 'Current match changed before arming'
        if any(b.get('number')==8 and b['state']==4 for b in data['balls']):
            return 'Current match ended before arming'
        if bound is None:return 'wait'
        if rack_identity(bound[0])!=self.identity:return 'Current match binding changed'
        return 'ready'


def poll(runner,now):
    pending=getattr(runner,'pending_match',None)
    if pending is None:return False
    if runner.io.user.GetAsyncKeyState(0x1b)&0x8000:
        runner.stop('Escape pressed');return True
    if not runner.single_match.isChecked():
        runner.stop('Current match mode deselected');return True
    from exact_measurements import read_rack_identity_status
    game=runner.p.overlay.game_window
    data,_=read_rack_identity_status()
    bound=runner.p.physics.exact_current()
    state=pending.check(data,bound,game.handle,game.rect(game.handle),now)
    if state=='wait':return True
    runner.pending_match=None
    if state!='ready':runner.tell('Current match request cancelled: '+state);return True
    runner.start()
    return True
