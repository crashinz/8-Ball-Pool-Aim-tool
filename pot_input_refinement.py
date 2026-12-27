"""Bounded nearby inputs after a nominal pot fails; never waive validation."""
import math, time
from dataclasses import asdict
from auto_target import allowed_numbers
from exact_measurements import physics_args
from practice_position import prediction
from practice_runner import rejected_trial
from search_physics import candidate_simulator
from shot_physics import simulate
from strategy_search import safe_pot


def input_offsets(*, small=False, precise_kick=False):
    """Cover separated power/angle pairs before exhausting local variations."""
    if precise_kick:
        for power in (10., -10.):
            for angle in (-.003, .003):
                yield power, angle
    yield from ((0., -.0015), (0., .0015))
    for power in (20., -20.):
        for angle in (-.001, .001):
            yield power, angle
    # A nominal multi-rail pot can sit beyond the narrow local angle window.
    # Compare a wider angle together with speed before spending all proposals
    # on power changes that preserve the same marginal cushion contact.
    yield from ((0., -.0045), (0., .0045))
    for power in (10., -10.):
        for angle in (-.0045, .0045, -.006, .006):
            yield power, angle
    for power in (5., -5.):
        for angle in (-.0015, .0015, 0.):
            yield power, angle
    yield from ((0., -.003), (0., .003))
    for power in (10., -10., 30., -30.):
        for angle in (-.001, .001):
            yield power, angle
    # Preserve the established bank proposals' order and time allowance.
    # Moving a marginal ray by the whole aim tolerance can cross the usable
    # pocket interval, so use remaining time for smaller shifts too. Acceptance
    # still requires every sampled input bound of the active control policy.
    if small:
        for power in (0., 10., -10., 20., -20.):
            for angle in (-.0005, .0005):
                yield power, angle


def refine(data, table, profile, seed, *, budget=.25, cancel=lambda: False, exclude_trials=()):
    from shot_goal import pot_key,pot_number
    start = time.monotonic(); tested = 0; found = []
    report = lambda: dict(tested=tested, candidates=len(found), seconds=time.monotonic()-start)
    stop = lambda: cancel() or time.monotonic()-start >= budget
    if stop() or seed.get('trial_goal') != 'pot' or not isinstance(seed.get('position'),dict): return found, report()
    args = physics_args(data, table, profile); args.pop('input_source')
    if args['guard_pockets']: return found, report()
    numbers = {f"engine-{b['index']}": b['number'] for b in data['balls']}
    missing = {b['number'] for b in data['balls'] if b['state'] == 4}
    legal = allowed_numbers(seed['group'], missing)
    propose = candidate_simulator(simulate)
    width = table.right-table.left
    # A nominal bank can need both a different speed and a small aim shift.
    # Final-eight shots add ten small shifts to the established 32 probes.
    # Ordinary balls retain their original ordering and search workload.
    from controller_input_margins import KEY,PRECISE_POLICY
    precise_kick=profile.get(KEY)==PRECISE_POLICY and bool(seed.get('kick_search'))
    for power_delta, angle_delta in input_offsets(small=seed.get('number')==8,precise_kick=precise_kick):
        if stop(): break
        power = seed['power']+power_delta; angle = seed['angle']+angle_delta
        if not 3 < power < 97 or rejected_trial(seed['target'], angle, power, seed['spin'], exclude_trials): continue
        aim = (args['cue'][0]+width*math.cos(angle), args['cue'][1]-width*math.sin(angle))
        result = propose(**dict(args, aim=aim, power=power, side=seed['spin'][0], top=seed['spin'][1])); tested += 1
        if not safe_pot(result, seed['target'], numbers, legal,pot_key(seed)): continue
        if result.pockets[pot_key(seed)] != seed['pocket']: continue
        position = prediction(result, args, numbers, seed['group'], missing,pot_number(seed))
        candidate = dict(seed, power=power, angle=angle, aim=aim,
            direction=[math.cos(angle), -math.sin(angle)], position=position,
            strategy_base_rank=seed['strategy_base_rank']-seed['position']['penalty']+position['penalty'],
            continuation=None, outcome_checked=False, uncertainty_certified=False, input_refined=True,
            expected_pockets={str(numbers.get(k,k)): v for k,v in result.pockets.items()},
            paths={k: asdict(v) for k,v in result.paths.items()}, events=result.events)
        for key in ('nominal_position', 'nominal_strategy_base_rank', 'position_plan', 'checked_result','opening_hint'):
            candidate.pop(key, None)
        found.append(candidate)
    return found, report()
