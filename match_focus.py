"""Foreground recovery only during an explicitly armed automatic-play request."""
from dataclasses import dataclass
from ctypes import wintypes


@dataclass
class FocusRecovery:
    handle: int = 0
    pid: int = 0
    attempted: float = -100.

    def request(self, user, game, handle, now, blocked=False):
        if not handle or game.handle!=handle or not user.IsWindow(handle):return 'changed'
        pid=game.pid(handle)
        if not pid:return 'changed'
        if self.handle!=handle:self.handle=handle;self.pid=pid;self.attempted=-100.
        if pid!=self.pid:return 'changed'
        if user.GetForegroundWindow()==handle and not user.IsIconic(handle):return 'ready'
        if blocked or any(user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4)):return 'blocked'
        if now-self.attempted<2.:return 'waiting'
        self.attempted=now
        # Do not click the game to focus it: that could aim, place or shoot.
        if user.IsIconic(handle):
            user.ShowWindowAsync.argtypes=[wintypes.HWND,wintypes.INT]
            user.ShowWindowAsync(handle,9)
        user.SetForegroundWindow(handle)
        # Foreground acquisition is asynchronous. Never permit input on this tick.
        return 'requested'


def waiting(runner,now):
    next_match=getattr(runner,'pending_next_match',None)
    current=getattr(runner,'pending_match',None)
    running=getattr(runner,'running',False)
    session=getattr(runner,'city_session',None)
    session_active=bool(session and session.active)
    if session_active and getattr(session,'use_background',False) and not (next_match or current or running):
        runner.focus_recovery=None
        return False
    if not (next_match or current or running or session_active):
        runner.focus_recovery=None
        return False
    user=runner.io.user
    if not user:return False
    if user.GetAsyncKeyState(0x1b)&0x8000:
        if session_active:session.stop('Escape pressed')
        runner.stop('Escape pressed');return True
    pending=next_match or current
    if pending and now>=pending.expires:return False
    # Existing cancellation logic owns a held transaction; never refocus it
    # and accidentally release positive power into a different surface.
    if runner.held or runner.io.held or runner.io.pending:return False
    if running and runner.phase not in ('waiting','planning','plan_ready','settling'):return False
    game=runner.p.overlay.game_window
    handle=pending.handle if pending else runner.handle if running else session.handle
    if getattr(runner,'focus_recovery',None) is None:runner.focus_recovery=FocusRecovery()
    result=runner.focus_recovery.request(user,game,handle,now)
    if result=='ready':return False
    if result=='changed':
        if session_active:session.stop('Game window closed or changed')
        runner.stop('Game window closed or changed');return True
    if result=='requested':
        runner.log('focus-requested',handle=handle,phase=runner.phase)
        runner.tell('Bringing the game forward; waiting for Windows to confirm focus. Escape stops automatic play.')
    return True
