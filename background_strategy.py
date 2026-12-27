"""Use the match planner with attainable tab spin and an explicit test fallback."""
import time


def spin_options(geometry):
    from spin_route_power import supported_spin
    values=[]
    for requested in ((0.,.6),(0.,-.6),(.6,0.),(-.6,0.),
                      (0.,.3),(0.,-.3),(.3,0.),(-.3,0.),
                      (.3,.3),(-.3,.3),(.3,-.3),(-.3,-.3),
                      (.6,.6),(-.6,.6),(.6,-.6),(-.6,-.6),
                      (0.,1.),(0.,-1.),(.9,0.),(-.9,0.)):
        actual=tuple(geometry.target(requested)['attainable'])
        if supported_spin(*actual) and actual not in values:values.append(actual)
    return values


def choose(data,table,profile,group,geometry,*,budget,cancel,exclude_trials,fallback=True):
    from strategy_choice import choose as strategic
    from practice_runner import plan
    start=time.monotonic()
    result=strategic(data,table,profile,group,spin_options(geometry),
        budget=max(0.,budget-(1. if fallback else 0.)),cancel=cancel,exclude_trials=exclude_trials)
    if fallback and result.get('unavailable') and not cancel():
        remaining=budget-(time.monotonic()-start)
        if remaining>0:
            declined=result
            result=plan(data,table,profile,group,spin=geometry.target((0.,0.))['attainable'],
                _contact=True,budget=remaining,cancel=cancel,exclude_trials=exclude_trials)
            result.update(strategy_fallback=True,strategy_declined=declined,
                test_scope='Legal contact experiment; no robust pot or defensive leave was found')
    return result
