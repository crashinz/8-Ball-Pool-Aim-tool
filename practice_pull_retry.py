"""Discard a changed held pull; resume only through verified zero-power reset."""
import copy

def retry(runner,data,player,reason,*,aim_only=False,reject=True):
    if not runner.running or not runner.held or runner.phase not in ('pull','verify_release'):
        return False
    if reject:runner.reject_trial(data,player,aim_only=aim_only)
    if runner.entry is not None:
        runner.entry['interrupted']=reason
        runner.entry['rejected_controls']=copy.deepcopy(data['controls'])
        runner.save_entry()
    runner.log('changed-pull-retry',reason=reason,number=runner.plan['number'],
        observed={key:copy.deepcopy(data['controls'][key]) for key in ('angle','power','spin')})
    runner.begin_reset()
    message='Shot inputs changed' if reject else 'Power feedback was too slow'
    runner.tell(message+' — returning to verified zero power, then preparing another shot. Escape stops testing.')
    return True
