"""Resume the native legal-contact search inside the remaining turn budget."""
import time


def contact(data,table,profile,group,geometry,*,deadline,cancel,excluded,state):
    from practice_runner import plan
    from tab_practice_control import quantized_plan
    spin=geometry.target((0.,0.))['attainable']
    while True:
        if cancel():raise InterruptedError('Background practice cancelled during recovery')
        remaining=deadline-time.monotonic()
        if remaining<=.6:return None
        candidate=plan(data,table,profile,group,spin=spin,_contact=True,
            budget=remaining-.6,cancel=cancel,exclude_trials=excluded,
            contact_start=state.get('contact_cursor',0))
        state['contact_cursor']=candidate.get('contact_cursor',state.get('contact_cursor',0))
        state['contact_reason']=candidate.get('reason','Attainable input check')
        if candidate.get('unavailable'):return None
        chosen=quantized_plan(data,candidate,table,profile,deadline=deadline,cancel=cancel)
        if chosen:
            from contact_defense_recovery import improve
            chosen,trace=improve(data,table,profile,group,chosen,deadline=deadline,
                cancel=cancel,excluded=excluded)
            refined=chosen[0].get('contact_recovery_refined',False)
            chosen[0].update(strategy_fallback=True,
                strategy_attempts=list(state.get('strategy_attempts',[])),
                contact_recovery_checks=trace,
                decision_summary=dict(reason='checked_defense_from_contact_recovery' if refined else 'legal_contact_after_strategy_search',goal=chosen[0]['trial_goal'],
                    number=chosen[0]['number'],optimality_established=False,
                    scope='Resumed contact rays passed ordinary defensive input and reply checks.' if refined else 'Legal contact fallback; no attainable checked pot or defensive choice retained. Saved strategy attempts distinguish search failure from input mismatch.'),
                test_scope='Checked defensive recovery; opponent replies remain bounded.' if refined else 'Legal contact experiment; no attainable robust pot or defensive leave was found')
            return chosen
        failed={k:candidate[k] for k in ('target','angle','power','spin')}
        excluded.append(failed);state.setdefault('failed_inputs',[]).append(failed)
