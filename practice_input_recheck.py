"""Re-simulate a normalized held input inside the original release deadline."""
import copy,time
from controller_input_policy import can_recheck


def recheck(runner,data,worker_type):
    if (not runner.running or not runner.held or runner.phase!='verify_release'
        or not can_recheck(runner.plan,runner.checked_data,data,
            len(runner.entry.get('input_rechecks',[])),time.monotonic()-runner.phase_at)):return False
    # The caller already required a new read and an exactly stationary pointer.
    # Do not retire a running worker or let its queued result approve new input.
    if runner.release_worker and runner.release_worker.isRunning():return True
    if runner.release_worker:runner.release_worker.deleteLater()
    change=dict(before=copy.deepcopy(runner.checked_data['controls']),after=copy.deepcopy(data['controls']))
    runner.entry.setdefault('input_rechecks',[]).append(change)
    runner.checked_data=copy.deepcopy(data);runner.release_result=None
    runner.release_worker=worker_type((runner.checked_data,runner.table,runner.profile,runner.plan),runner)
    runner.release_worker.ready.connect(runner.release_checked)
    runner.release_worker.start();runner.save_entry()
    runner.log('input-readback-recheck',power=data['controls']['power'])
    return True
