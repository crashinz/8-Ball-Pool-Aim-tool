"""Check both kinds of useful shot before repeating nominal pot variants."""


def completed_first(pending,validated):
    """Consume full worker results before spending time on another batch."""
    pending.sort(key=lambda c:not bool(validated.get(id(c))))


def order(candidates,utility):
    from opening_hints import priority
    ranked=sorted(candidates,key=lambda c:priority(c,utility),reverse=True)
    if len(ranked)<2:return ranked
    first_goal=ranked[0].get('trial_goal')
    if first_goal not in ('pot','defense'):return ranked
    other='defense' if first_goal=='pot' else 'pot'
    groups=[[c for c in ranked if c.get('trial_goal')==goal] for goal in (first_goal,other)]
    result=[]
    for i in range(max(map(len,groups))):
        for group in groups:
            if i<len(group):result.append(group[i])
    return result+[c for c in ranked if c.get('trial_goal') not in (first_goal,other)]


def upper_bound(candidate,utility):
    from position_plan import MAX_BREAKOUT_BONUS
    bonus=MAX_BREAKOUT_BONUS if candidate.get('trial_goal')=='pot' and candidate.get('number')!=8 else 0.
    return utility(candidate)+bonus


def after_result(pending,candidate,checked,best,failures,utility):
    """Give another pocket a chance after failures, then tune a checked pot.

    Early defensive fallback opportunities stay in place. Once a defense has
    passed and a pot is best, rank every remaining option by its upper bound;
    repeated defensive slots must not hide a better power/spin leave.
    A failure is not proof that every input at that pocket fails; those variants
    remain queued. Once a checked pot exists, ordinary utility ranking resumes.
    """
    if (checked is not None and checked.get('trial_goal')=='defense'
            and best is not None and best.get('trial_goal')=='pot'):
        pending.sort(key=lambda c:upper_bound(c,utility),reverse=True)
    if (candidate.get('trial_goal')=='defense' and checked is None and
            all(k in candidate for k in ('target','power','spin'))):
        from defense_alternatives import key
        identity=('defense',)+key(candidate)
        failures[identity]=failures.get(identity,0)+1
        defenses=iter(sorted((c for c in pending if c.get('trial_goal')=='defense'),
            key=lambda c:(failures.get(('defense',)+key(c),0),-utility(c))))
        pending[:]=[next(defenses) if c.get('trial_goal')=='defense' else c for c in pending]
    if candidate.get('trial_goal')!='pot':return
    def route_key(c):
        base=(c.get('target'),c.get('pocket'))
        return base+(c['pot_target'],) if c.get('pot_target',c.get('target'))!=c.get('target') else base
    key=route_key(candidate)
    def input_key(c):
        return ('pot-input',)+route_key(c)+(c.get('power'),tuple(c.get('spin',())))
    def power_key(c):
        return ('pot-power',)+route_key(c)+(c.get('power'),)
    if not checked:
        failures[key]=failures.get(key,0)+1
        setting=input_key(candidate)
        failures[setting]=failures.get(setting,0)+1
        power=power_key(candidate)
        failures[power]=failures.get(power,0)+1
    diversify=best is None or best.get('trial_goal')!='pot'
    # A failure at 75% does not reject 35% at the same pocket. Compare other
    # nominal powers before repeated tiny repairs of the failed input; retain
    # every repair in the queue and resume utility tuning after a pot wins.
    from opening_hints import priority
    pots=sorted((c for c in pending if c.get('trial_goal')=='pot'),
        key=lambda c:(failures.get(route_key(c),0) if diversify else 0,
                      failures.get(power_key(c),0) if diversify else 0,
                      failures.get(input_key(c),0) if diversify else 0,
                      c.get('input_refined',False) if diversify else False,-priority(c,utility)))
    rows=iter(pots)
    pending[:]=[next(rows) if c.get('trial_goal')=='pot' else c for c in pending]
