"""A queued mouse move must arrive before another input or power decision."""
import time


def sent(runner, requested, previous, observed, now):
    runner.last_point=tuple(requested)
    runner.pending_move=None
    if observed!=tuple(requested):
        runner.pending_move=dict(point=tuple(requested),previous=previous,at=now)


def waiting(runner, now):
    pending=getattr(runner,'pending_move',None)
    if pending is None:return False
    observed=runner.io.cursor()
    if observed==pending['point']:
        runner.pending_move=None
        # The immediate read was the old location. Start the normal browser
        # settling/fresh-measurement interval at observed arrival instead.
        runner.sent_at=time.time();runner.phase_at=now
        runner.log('pointer-arrived',requested=list(pending['point']),seconds=now-pending['at'])
        return False
    if 0<=now-pending['at']<.25 and observed==pending['previous']:
        return True
    runner.pending_move=None
    runner.log('pointer-arrival-failed',requested=list(pending['point']),observed=observed,
               seconds=now-pending['at'])
    if observed is None:runner.stop('Pointer position unavailable after movement')
    else:runner.pointer_moved(observed)
    return True
