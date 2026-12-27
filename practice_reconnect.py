"""Rebind an idle practice controller only to the same measured rack."""
from practice_runner import same_input_view
from cue_attributes import identity as cue_identity

def unchanged(anchor,current):
    try:
        if (not anchor or anchor['build']!=current['build'] or
                current['status']!='stationary' or current['controls']['power']!=0 or
                not same_input_view(anchor,current)):return False
        if cue_identity(anchor['controls'])!=cue_identity(current['controls']):return False
        a,b=anchor['balls'],current['balls']
        if len(a)!=16 or len(b)!=16 or {x['number'] for x in b}!=set(range(16)):return False
        for old,new in zip(a,b):
            if any(old[k]!=new[k] for k in ('address','index','number','type','radius','state')):return False
            if new['state'] not in (1,4):return False
            if new['state']==1 and (old['position']!=new['position'] or new['velocity']!=[0,0] or new['angular']!=[0,0,0]):return False
        return b[0]['number']==0 and b[0]['state']==1
    except (KeyError,TypeError,IndexError,ValueError):return False

def recover(runner,data,table):
    """Caller already checks fresh alignment, foreground and current player.

    Never adopt a session during a plan, held input or unsettled shot. No
    retained plan can authorize input after the handoff; search again first.
    """
    if (getattr(runner,'phase',None)!='waiting' or getattr(runner,'held',True) or
            getattr(runner,'entry',None) is not None or
            (runner.worker and runner.worker.isRunning())):return False
    anchor=getattr(runner,'reconnect_anchor',None)
    if not anchor or anchor[1]!=table or not unchanged(anchor[0],data):return False
    previous=runner.session;runner.session=data['session']
    runner.pending_plan=None;runner.placed_candidate=None;runner.cue_clicked=None
    runner.last_point=None
    runner.log('session-rebound',previous=previous,session=runner.session,
        reason='Fresh idle map matches the last verified settled rack; replan before input')
    return True
