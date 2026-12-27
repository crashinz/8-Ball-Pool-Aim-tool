"""Explain bounded selections without mistaking unsearched shots for failures."""
def explain(selected, trace):
    from strategy_priority import exposed, priority, score_key
    from strategy_choice import utility
    from sampled_next import bonus as next_bonus
    validations=[r for r in trace if 'validation_number' in r]
    compared=[r for r in trace if 'checked_choice_number' in r]
    pots=[r for r in compared if r.get('goal')=='pot']
    attacks=[r for r in validations if r.get('goal')=='pot']
    strongest=max(pots,key=lambda r:score_key(r.get('priority',1),r['utility'],r),default=None)
    goal=selected.get('trial_goal')
    if goal=='pot':
        reason='checked_pot_selected'
    elif strongest:
        reason='defense_ranked_over_checked_pot'
    elif any(r.get('passed') for r in attacks):
        reason='defense_with_unranked_pot_validation'
    else:
        reason='defense_without_checked_pot_in_search'
    return dict(reason=reason,goal=goal,number=selected.get('number'),
        priority=priority(selected),utility=utility(selected),exposed=exposed(selected),
        compared_pot_variants=len(pots),best_compared_pot=strongest,
        pot_validation_attempts=len(attacks),pot_validation_rejections=sum(not r.get('passed') for r in attacks),
        attempted_pot_routes=sorted({(r.get('pot_number',r['validation_number']),r.get('pocket')) for r in attacks},key=str),
        checked_next_access=(selected.get('position_plan') or {}).get('all_have_next'),
        checked_next_pot_all_samples=next_bonus(selected)>0,
        optimality_established=False,
        scope='Recorded bounded comparisons only; untested candidates are unknown, and geometric next access is not a verified next pot')
