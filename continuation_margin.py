"""Check future pot inputs from a predicted leave before rewarding a chain.

This covers sampled inputs on that leave, not all possible first-shot leaves.
Opponent threat searches deliberately retain their broader nominal probes.
"""
from spin_route_power import supported_spin
from strategy_search import safe_pot


def check(args,target,pocket,numbers,legal,reference,stop,*,cancelled=None):
    from strategy_choice import input_cases
    side,top=args.get('side',0.),args.get('top',0.)
    if stop() or ((side or top) and not supported_spin(side,top)):return None
    from controller_input_margins import power_margin, spin_neighbors as policy_neighbors
    margin=power_margin(args['profile'])
    powers=(args['power'],args['power']-margin,args['power']+margin)
    if any(not 0<p<=100 for p in powers):return None
    def matches(result):
        if not safe_pot(result,target,numbers,legal) or result.pockets[target]!=pocket:return False
        if args.get('profile',{}).get('_online_rest') is not None:
            from online_leave import layout
            if layout(args,result) is None:return False
        return True
    bases=[];first=None
    for power in powers:
        if stop():return None
        case=dict(args,power=power,spin_trial=True);result=reference(**case)
        if result is None or not matches(result):return None
        if first is None:first=result
        bases.append((case,result))
    for x,y in policy_neighbors(args['profile'],side,top):
        if stop():return None
        result=reference(**dict(args,side=x,top=y,spin_trial=True))
        if result is None or not matches(result):return None
    for case,result in bases:
        for near in input_cases(case,result):
            if stop():return None
            observed=reference(**near)
            if observed is None or not matches(observed):return None
    # Exhausting a node/time allowance on the final successful reference
    # does not make that completed result partial. Explicit cancellation still
    # discards it. Older callers without a separate cancellation signal retain
    # their conservative combined-stop behavior.
    return None if (stop if cancelled is None else cancelled)() else first
