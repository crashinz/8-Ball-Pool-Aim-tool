"""Retain the best confirmed pixel within one shot preparation, not the last."""
import math
from practice_runner import spin_matches


def observe(runner,data):
    controls=data['controls']
    if controls['power']!=0 or not spin_matches(runner.plan['spin'],controls['spin']):return
    error=abs(math.remainder(controls['angle']-runner.plan['angle'],math.tau))
    if not math.isfinite(error) or error>=math.radians(3):return
    entry=runner.entry
    previous=entry.get('best_aim')
    if previous is None or error<previous['error']:
        entry['best_aim']=dict(error=error,angle=controls['angle'],point=list(runner.origin))


def retry(runner,data):
    entry=runner.entry;best=entry.get('best_aim');controls=data['controls']
    if not best or entry.get('best_aim_retried') or runner.aim_adjustments<4:return False
    if controls['power']!=0 or not spin_matches(runner.plan['spin'],controls['spin']):return False
    error=abs(math.remainder(controls['angle']-runner.plan['angle'],math.tau))
    if best['error']+.0001>=error:return False
    entry['best_aim_retried']=True
    # This is one bounded ordinary mouse retry. Its next frame must still pass
    # input acceptance/adaptation, then the measured full release simulation.
    runner.fine_aim(preferred=best['point'])
    runner.save_entry()
    return True
