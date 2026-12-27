"""Read-only review of observed own-turn intervals and controller stalls."""
import json
from pathlib import Path


def audit(events):
    intervals=[];active=None;wait=None;releases=0;mode=None
    def finish(at,closed):
        nonlocal active
        if active is None:return
        active['ended_at']=at;active['seconds']=max(0.,at-active['started_at'])
        active['status']=('released' if active['releases'] else
            'no-release' if closed and active['seconds']>=5 else 'incomplete')
        intervals.append(active);active=None
    def end_wait(at):
        nonlocal wait
        if wait and active is not None:
            reason,start=wait;start=max(start,active['started_at'])
            active['wait_seconds'][reason]=active['wait_seconds'].get(reason,0.)+max(0.,at-start)
        wait=None
    for event in events:
        at=event.get('at');kind=event.get('event')
        if not isinstance(at,(float,int)):continue
        if kind=='start':mode=event.get('mode')
        if kind=='turn-ready':
            player=event.get('player')
            if player==0 and active is None:
                active=dict(started_at=at,releases=0,first_release_seconds=None,wait_seconds={},deferrals=[])
                if wait:wait=(wait[0],at)
            elif player==1 and active is not None:
                end_wait(at);finish(at,True)
        elif kind=='waiting':
            end_wait(at);wait=(event.get('reason','Unknown'),at)
        elif kind=='wait-ended':end_wait(at)
        elif kind=='deferred' and active is not None:
            active['deferrals'].append(dict(at=at,reason=event.get('reason'),phase=event.get('phase')))
        elif kind=='released':
            releases+=1
            if active is not None:
                active['releases']+=1
                if active['first_release_seconds'] is None:active['first_release_seconds']=at-active['started_at']
        elif kind=='stopped':
            end_wait(at);finish(at,False)
    if active is not None:
        at=events[-1].get('at',active['started_at']) if events else active['started_at']
        end_wait(at);finish(at,False)
    missed=[i for i in intervals if i['status']=='no-release']
    return dict(mode=mode,observed_own_turns=len(intervals),no_release_turns=len(missed),
        logged_releases=releases,intervals=intervals,
        scope='Observed Player 1 timer intervals only; missing timer detection and missed later shots within a retained turn require separate evidence. A logged release is not proof of a game launch.')


def from_folder(folder):
    path=Path(folder)/'events.jsonl'
    if not path.exists():return dict(status='unavailable',reason='No controller event log')
    events=[];invalid=0
    for line in path.read_text().splitlines():
        try:events.append(json.loads(line))
        except ValueError:invalid+=1
    result=audit(events);result['invalid_rows']=invalid
    return result
