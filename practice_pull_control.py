"""Bound pull steps by both calibration and the game's measured response."""
import math


def step(distance,power,target,span,*,opening=False):
    if not all(math.isfinite(v) for v in (distance,power,target,span)) or span<=0:
        raise ValueError('Full pull calibration unavailable')
    if not 0<=power<target<=100 or distance<0:
        raise ValueError('Pull step requires increasing measured power')
    scale=span/100
    responding=distance>=2 and power>=1
    if responding:scale=min(scale,distance/power)
    # Observe the initial ordinary pull before allowing a larger step. The
    # measured release validator still decides whether any shot may be fired.
    cap=24. if opening or responding else 12.
    return max(1.,min(cap,scale*(target-power)*.65))


def timeout(runner,data,player):
    """One zero-power reset per unchanged turn; never blacklist a valid shot."""
    if not runner.running or not runner.held or runner.phase!='pull':return False
    from exact_measurements import scene
    from practice_pull_retry import retry
    key=(scene(data),player)
    counts=getattr(runner,'pull_timeouts',{})
    if counts.get(key,0)>=1:
        runner.stop('Repeated power-feedback timeout on the same table and player')
        return
    counts[key]=counts.get(key,0)+1;runner.pull_timeouts=counts
    return retry(runner,data,player,'Power feedback exceeded its time allowance',reject=False)
