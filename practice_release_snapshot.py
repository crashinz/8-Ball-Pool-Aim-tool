"""Final uncached observation before releasing an already checked held shot."""
import math,time
from exact_measurements import read_current_status
from practice_runner import same_shot,same_input_view


def ready(runner,data):
    """Require a complete measured view before starting held-shot validation."""
    if not same_input_view(data,data):
        runner.entry['incomplete_pull_snapshot']=data
        return False
    return True


def fresh(runner):
    if not runner.running or not runner.held or runner.phase!='verify_release':return None
    cursor=runner.io.cursor()
    # Three pixels is useful for ordinary pointer-interruption detection,
    # but even one pixel can change power at the instant of release.
    if cursor is None:
        runner.stop('Pointer position unavailable before release');return None
    if runner.last_point is None or math.dist(cursor,runner.last_point)>0:
        runner.pointer_moved(cursor);return None
    data,reason=read_current_status()
    if data is None or data['at']<=runner.checked_data['at']:
        if time.monotonic()-runner.phase_at>2:
            runner.stop('Waiting for a newer measured input before release: '+reason)
        return None
    # Canvas metadata is optional in individual companion publications. A
    # missing read is not proof of movement. Pause without mouse input inside
    # the existing deadline, then require the full matching view before release.
    if not same_input_view(data,data):
        runner.entry['incomplete_release_snapshot']=data
        if time.monotonic()-runner.phase_at>2:
            runner.stop('Waiting for complete measured view before release')
        return None
    # Planning can start during a transient omission of optional canvas
    # metadata. The measured-pull snapshot came through context's independent
    # image/frame binding immediately before its physics check. Require its
    # complete view to match the new read; never treat missing geometry as equal.
    if (not same_shot(runner.before,data) or not same_shot(runner.checked_data,data)
            or not same_input_view(runner.checked_data,data)):
        runner.entry['checked_release_snapshot']=runner.checked_data
        runner.entry['rejected_release_snapshot']=data
        runner.stop('Table, cue or input view changed before release');return None
    runner.entry['final_snapshot_at']=data['at']
    runner.entry['final_snapshot_read_at']=time.time()
    runner.entry['release_pointer']=list(cursor)
    return data
