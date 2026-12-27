"""Do not hand over an exposed table in preference to a checked pot.

This is an ordinal choice, not a calibrated win probability. Stronger sampled
safeties still compete on the existing position and opponent-reply score.
"""


def exposed(candidate):
    if candidate.get('trial_goal')!='defense' or not candidate.get('outcome_checked'):return False
    defense=candidate.get('defense') or {}
    # A merely geometric bank possibility can still be useful defensive
    # cover. Direct pots or an actually simulated bank/spin pot are stronger
    # exposure evidence; geometric bank counts retain their usual score.
    return bool(max(defense.get('sampled_clear_pots_max',0),defense.get('clear_pots',0))>0
                or (defense.get('opponent_plan',{}).get('best') or {}).get('depth',0)>0
                or any(r.get('pots') for r in defense.get('spin_escapes',{}).get('replies',[])))


def better(candidate,current,utility):
    if current is None:return True
    # A single ordering avoids a cycle where pot beats exposed safety,
    # stronger safety beats pot, but the exposed safety beats stronger safety.
    return rank(candidate,utility)>rank(current,utility)


def rank(candidate,utility):
    """Stable score buckets prevent floating-point noise choosing extra spin.

    The score precision is far below a meaningful ranking unit. This remains
    one total ordering, rather than pairwise epsilon tests that create cycles.
    """
    return score_key(priority(candidate),utility(candidate),candidate)


def score_key(category,value,candidate):
    spin=candidate.get('spin') or (0.,0.)
    return (category,round(value,6),
            bool((candidate.get('miss_outcomes') or {}).get('complete')),
            -sum(v*v for v in spin),-candidate.get('power',0.))


def priority(candidate):
    """Retain the turn when every checked leave has another shot opportunity.

    Geometric next-shot access is not a promised runout. It is nevertheless
    better evidence than the absence of a pot in a bounded opponent search.
    Keep true cover competitive when a pot strands our own cue instead.
    """
    if candidate.get('trial_goal')=='pot' and candidate.get('outcome_checked'):
        if candidate.get('number')==8:return 3
        position=candidate.get('position_plan') or {}
        continuation=candidate.get('continuation') or {}
        from sampled_next import bonus as next_bonus
        if ((position.get('samples',0)>0 and position.get('all_have_next') is True) or
                (continuation.get('sampled_inputs') and continuation.get('depth',0)>0) or next_bonus(candidate)>0):
            return 2
    return 0 if exposed(candidate) else 1


def potential(candidate,current,utility,upper_bound):
    if current is None:return True
    # Nominal candidates may earn a non-exposed classification after checking.
    # Do not prune them using the scalar score of an exposed fallback.
    # A nominal pot can gain sampled next-shot access after validation. The
    # old scalar bound incorrectly pruned it against a heuristic snooker.
    ceiling=(3 if candidate.get('number')==8 else 2) if candidate.get('trial_goal')=='pot' else 1
    return (ceiling,round(upper_bound(candidate,utility),6))>=(priority(current),round(utility(current),6))


def needs_attack_comparison(candidate):
    """A pot with no supported continuation is still a fallback worth improving."""
    return bool(candidate is not None and (candidate.get('trial_goal')=='defense' or
                (candidate.get('trial_goal')=='pot' and priority(candidate)<2)))


def promote_pots(pending,current):
    if not needs_attack_comparison(current):return
    # A legal fallback already exists; an empty opponent probe cannot justify
    # exhausting the clock on more defenses while our pots remain unchecked.
    pending.sort(key=lambda c:(c.get('trial_goal')!='pot',not c.get('contact_search',False)))
