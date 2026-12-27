"""Recheck a retained candidate after a proven zero-power transport cancellation.

This retains a proposal, never its previous release authorization. Normal fresh
turn checks, attainable outcome checks and measured-pull approval still apply.
"""
import copy,time


def retain(state,data,group,profile,prepared):
    state.pop('retained_input_plan',None)
    if (prepared.get('trial_goal') in ('pot','defense') and
            prepared.get('outcome_checked') and prepared.get('attainable_outcome_checked')):
        state['retained_input_plan']=dict(data=copy.deepcopy(data),group=group,
            profile=copy.deepcopy(profile),prepared=copy.deepcopy(prepared))


def recover(data,group,profile,state,table,quantize,*,deadline,cancel,excluded):
    from practice_runner import same_shot,same_input_view,rejected_trial
    from tab_practice_session import settled
    old=state.pop('retained_input_plan',None)
    if not old or cancel() or time.monotonic()>=deadline:return None
    before=old['data'];candidate=old['prepared']
    try:
        online=data['controls']['opponentCue']['gameMode']==5
        if (group!=old['group'] or profile!=old['profile'] or
                data['session']!=before['session'] or data.get('build')!=before.get('build') or
                not 0<=data['at']-before['at']<30 or data.get('planningOnly') or
                data['controls'].get('diagnosticOnly') or not settled(data,allow_spin=True,online=online) or
                not same_shot(before,data) or not same_input_view(before,data) or
                rejected_trial(candidate['target'],candidate['angle'],candidate['power'],candidate['spin'],excluded)):
            return None
    except (KeyError,TypeError,ValueError):return None
    # Recreate the attainable pixel and fully validate the sampled outcome on
    # the fresh scene within the original retry budget. Never reuse approval.
    checked=quantize(data,candidate,table,profile,strategy=True,deadline=deadline,cancel=cancel)
    if checked:
        checked[0]['retained_after_transport']=True
    return checked
