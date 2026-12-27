"""Reuse a direction as a proposal, rechecking physics on each new leave."""
import time
from auto_target import allowed_numbers
from continuation_margin import check
from shot_physics import simulate
from strategy_search import search, settled


def probe(args, numbers, group, captured, seeds, *, budget, cancel):
    start = time.monotonic()
    deadline = start + budget
    seed_deadline = min(deadline, start + min(.2, budget * .25))
    references = 0
    keys = {n: k for k, n in numbers.items()}
    present = {k for k, _ in args['balls']}
    legal = allowed_numbers(group, captured)

    def stop():
        return cancel() or references >= 36 or time.monotonic() >= seed_deadline

    def reference(**case):
        nonlocal references
        if stop():
            return None
        references += 1
        return simulate(**case)

    for seed in seeds[-3:]:
        if stop():
            break
        key = keys.get(seed['number'])
        if key not in present or seed['number'] not in legal:
            continue
        trial = dict(args, aim=seed['aim'], power=seed['power'],
                     side=seed['spin'][0], top=seed['spin'][1], spin_trial=True)
        result = check(trial, key, seed['pocket'], numbers, legal, reference, stop, cancelled=cancel)
        if result is None or time.monotonic() > deadline:
            continue
        child, _, potted = settled(trial, result, numbers, group, captured)
        step = dict(seed, cue=list(args['cue']), leave=list(child['cue']), banks=result.paths[key].banks)
        return dict(sequence=[step], depth=1, pots=len(potted-set(captured)),
                    rack_complete=seed['number']==8, cost=0., tested=references,
                    reference_checks=references, sampled_inputs=True, search_limited=True,
                    completed_depth=0, certified=False, reused_direction=True,
                    seconds=time.monotonic()-start,
                    scope='Previously found direction independently rechecked on this new leave; alternatives not exhausted')
    value = search(args, numbers, group, captured, budget=max(0., deadline-time.monotonic()),
                   depth=1, node_limit=120-references, sampled_inputs=True,
                   contour_routes=True, first_success=True, cancel=cancel,
                   power_options=(25.,45.,65.,75.,35.,55.,85.,95.))
    value['tested'] += references
    value['reference_checks'] += references
    value['seconds'] = time.monotonic()-start
    return value
