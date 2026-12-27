"""Retry one unregistered zero-power aim click without weakening release checks."""
import math
from practice_runner import same_shot,spin_matches


def retry(runner,data):
    controls=data['controls']
    if (not runner.running or runner.held or runner.phase!='verify_aim'
            or runner.aim_adjustments or getattr(runner,'aim_click_retries',0)
            or not same_shot(runner.before,data) or controls['power']!=0
            or not spin_matches(runner.plan['spin'],controls['spin'])
            or abs(math.remainder(controls['angle']-runner.plan['angle'],2*math.pi))<math.radians(3)):
        return False
    runner.aim_click_retries=1
    runner.aim_angle=-runner.plan['angle']
    runner.entry['aim_click_retry']=dict(observed=controls['angle'],requested=runner.plan['angle'])
    runner.save_entry()
    runner.log('aim-click-retry',**runner.entry['aim_click_retry'])
    # Shared aiming only moves here. The regular state machine performs the
    # stationary click and requires another fresh reading before any pull.
    if runner.fine_aim():runner.save_entry()
    return True
