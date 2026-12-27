"""Check one future pot on every sampled first-shot leave, inside a deadline."""
import time,copy
from exact_measurements import physics_args
from strategy_search import search

BONUS = 20.


def inputs(candidate):
    value=copy.deepcopy({key: candidate.get(key) for key in ('target','pot_target','number','pocket','aim','power','spin','input_policy')})
    for key in ('aim','spin'):
        if value[key] is not None:value[key]=list(value[key])
    return value


def assess(data, table, profile, candidate, *, budget, cancel=lambda: False):
    leaves = (candidate.get('position_plan') or {}).get('sampled_leaves') or []
    if (not leaves or not candidate.get('outcome_checked') or
            candidate.get('trial_goal') != 'pot' or candidate.get('number') == 8):
        return None
    start = time.monotonic()
    args = physics_args(data, table, profile)
    args.pop('input_source')
    numbers = {f"engine-{b['index']}": b['number'] for b in data['balls']}
    keys = {number: key for key, number in numbers.items()}
    from controller_input_margins import enabled, description
    controlled = enabled(profile)
    policy = description(profile,*candidate['spin'])['input_policy']
    if candidate.get('input_policy',policy) != policy:return None
    rows = []; seeds = []
    for index, leaf in enumerate(leaves):
        remaining = budget - (time.monotonic() - start)
        if cancel() or remaining <= 0:
            break
        child = dict(args, cue=leaf['cue'],
                     balls=[(keys[number], point) for number, point in leaf['balls']])
        if controlled:
            from next_leaf_probe import probe
            value = probe(child, numbers, leaf['group'], set(leaf['captured']), seeds,
                          budget=remaining, cancel=cancel)
            if value['depth']:
                step = value['sequence'][0]
                identity=lambda s:(s['number'],s['pocket'],tuple(s['aim']),s['power'],tuple(s['spin']))
                if not any(identity(step)==identity(s) for s in seeds):seeds.append(copy.deepcopy(step))
        else:
            value = search(child, numbers, leaf['group'], set(leaf['captured']),
                           budget=remaining, depth=1, node_limit=120,
                           sampled_inputs=True, contour_routes=True,
                           first_success=True, cancel=cancel)
        rows.append(dict(sample=index, **value))
        # A failed bounded probe is unknown, not proof that no pot exists.
        # It also cannot establish the all-sample evidence needed for credit.
        if not value['depth']:
            break
    complete = len(rows) == len(leaves) and all(r['depth'] for r in rows) and not cancel()
    return dict(all_checked=complete, samples=len(leaves), leaves_checked=len(rows),
                inputs=inputs(candidate), input_policy=policy,
                replies=rows, seconds=time.monotonic()-start, certified=False,
                scope='A sampled-input next pot exists on every checked first-shot leave only when all_checked; replan from the actual leave; no runout guarantee')


def bonus(candidate):
    result = candidate.get('sampled_next') or {}
    return BONUS if (result.get('all_checked') and result.get('samples', 0) > 0 and
                     result.get('inputs') == inputs(candidate)) else 0.
