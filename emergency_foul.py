"""Practice-only last resort: compare object layouts with opponent ball in hand.

Scores are bounded geometric heuristics, never win probabilities. This module
does not authorize normal advice or search until the legal-contact budget has
been exhausted. Cue hiding earns no credit: the opponent may relocate it.
"""
import math
import time
from dataclasses import asdict
from auto_target import allowed_numbers
from trajectory import trace, unit, sub
from exact_measurements import physics_args
from shot_physics import simulate


def free_placement_threat(table, balls, group, missing):
    """Direct pot access from sampled freely placed cue positions.

    Bank/combination runouts and the opponent's cue profile are not certified.
    Use the same deterministic placement samples before and after each shot.
    """
    legal = allowed_numbers(group, missing)
    radius = table.radius
    l, t, r, b = table.bounds
    routes = []
    for number, center in balls:
        if number not in legal:
            continue
        obstacles = [(n, p) for n, p in balls if n != number]
        for pocket, end in enumerate(table.pockets):
            normal = unit(sub(end, center))
            path = trace(table, center, normal, obstacles, max_banks=0)
            if path.end != 'pocket' or path.index != pocket:
                continue
            ghost = tuple(center[i] - 2 * radius * normal[i] for i in (0, 1))
            angle = math.atan2(normal[1], normal[0])
            found = None
            for degrees in (0, -20, 20, -40, 40, -60, 60, -75, 75):
                direction = (math.cos(angle + math.radians(degrees)),
                             math.sin(angle + math.radians(degrees)))
                for distance in (.1, .5, 2.1, 5., 10.):
                    cue = tuple(ghost[i] - distance * radius * direction[i] for i in (0, 1))
                    if not (l <= cue[0] <= r and t <= cue[1] <= b):
                        continue
                    if any(math.dist(cue, point) < 2.025 * radius for _, point in balls):
                        continue
                    incoming = trace(table, cue, direction, balls, max_banks=0)
                    if incoming.end == 'ball' and incoming.index == number:
                        found = dict(number=number, pocket=pocket, cut=abs(degrees), cue=cue,
                                     quality=(1 - abs(degrees) / 90) /
                                     (1 + math.dist(center, end) / (r - l)))
                        break
                if found is not None:
                    break
            if found is not None:
                routes.append(found)
    best = {}
    for route in routes:
        best[route['number']] = max(best.get(route['number'], 0), route['quality'])
    return dict(score=100 * max(best.values(), default=0) + 25 * sum(best.values()),
                accessible_balls=sorted(best), routes=routes,
                scope='sampled direct pots with free cue placement; not a win probability')


def object_layout(result, args, numbers):
    return [(numbers[key], result.paths[key].points[-1] if key in result.paths else point)
            for key, point in args['balls'] if key not in result.pockets]


def assess(result, args, numbers, group, missing, baseline):
    """Keep all balls, including the eight; require material opponent harm."""
    if (not result.complete or result.geometry_limited or result.pocket_sensitive
            or result.first_hit is None or result.pockets):
        return None
    from practice_runner import legal_contact
    legal = allowed_numbers(group, missing)
    if numbers.get(result.first_hit) in legal and legal_contact(result):
        return None  # A legal escape belongs to the normal planner.
    opponent = 'stripes' if group == 'solids' else 'solids'
    after = free_placement_threat(args['table'], object_layout(result, args, numbers), opponent, missing)
    # Small score noise or simply hiding the cue cannot justify a foul.
    improvement = baseline['score'] - after['score']
    if (improvement < max(10., baseline['score'] * .10)
            or len(after['accessible_balls']) > len(baseline['accessible_balls'])):
        return None
    # Do not buy a reduced opponent score by burying additional friendly balls.
    own_before = free_placement_threat(args['table'], [(numbers[k], p) for k, p in args['balls']], group, missing)
    own_after = free_placement_threat(args['table'], object_layout(result, args, numbers), group, missing)
    if not set(own_before['accessible_balls']) <= set(own_after['accessible_balls']):
        return None
    return dict(baseline=baseline, after=after, improvement=improvement,
                own_before=own_before, own_after=own_after,
                opponent_ball_in_hand=True, certified=False)


def search(data, table, profile, group, *, budget=2., cancel=lambda: False, exclude_trials=()):
    started = time.monotonic()
    stop = lambda: cancel() or time.monotonic() - started >= budget
    unavailable = lambda reason: dict(unavailable=True, reason=reason, emergency_compared=True,
                                     planning_seconds=time.monotonic() - started)
    if stop():
        return unavailable('Emergency comparison cancelled or deadline reached')
    if group not in ('solids', 'stripes'):
        return unavailable('No foul comparison without confirmed groups')
    args = physics_args(data, table, profile)
    args.pop('input_source')
    if args['guard_pockets']:
        return unavailable('Exact pocket geometry unavailable')
    numbers = {f"engine-{ball['index']}": ball['number'] for ball in data['balls']}
    missing = {ball['number'] for ball in data['balls'] if ball['state'] == 4}
    opponent = 'stripes' if group == 'solids' else 'solids'
    baseline = free_placement_threat(table, [(numbers[k], p) for k, p in args['balls']], opponent, missing)
    from fine_aim import pixel_pointer_on_ray
    from practice_runner import rejected_trial
    width = table.right - table.left
    choices = []
    tested = 0
    for degrees in range(0, 360, 10):
        if stop() or time.monotonic() - started >= budget * .6:
            break
        angle = math.radians(degrees)
        direction = [math.cos(angle), -math.sin(angle)]
        if pixel_pointer_on_ray(table, args['cue'], -angle, avoid=[p for _, p in args['balls']]) is None:
            continue
        aim = [args['cue'][i] + width * direction[i] for i in (0, 1)]
        for power in (10., 25., 45.):
            if stop() or time.monotonic() - started >= budget * .6:
                break
            result = simulate(**dict(args, aim=aim, power=power, side=0., top=0.))
            tested += 1
            if rejected_trial(result.first_hit, angle, power, (0., 0.), exclude_trials):
                continue
            comparison = assess(result, args, numbers, group, missing, baseline)
            if comparison is not None:
                choices.append((comparison['after']['score'], angle, power, aim, result, comparison))
    for _, angle, power, aim, result, comparison in sorted(choices, key=lambda row: row[0]):
        checked = True
        for delta_angle, delta_power in ((-.0015, 0), (.0015, 0), (0, -1.), (0, 1.)):
            if stop():
                checked = False
                break
            altered = [args['cue'][0] + width * math.cos(angle + delta_angle),
                       args['cue'][1] - width * math.sin(angle + delta_angle)]
            sample = simulate(**dict(args, aim=altered, power=power + delta_power, side=0., top=0.))
            tested += 1
            if assess(sample, args, numbers, group, missing, baseline) is None:
                checked = False
                break
        if not checked:
            continue
        return dict(number=numbers[result.first_hit], target=result.first_hit, pocket=None,
                    trial_goal='emergency_foul', group=group, power=power, spin=[0., 0.],
                    angle=angle, direction=[math.cos(angle), -math.sin(angle)], cue=list(args['cue']),
                    aim=aim, banks=0, expected_pockets={}, paths={k: asdict(v) for k, v in result.paths.items()},
                    events=result.events, position={}, experimental=True, uncertainty_certified=False,
                    allow_contact_fallback=False, emergency=comparison,
                    practice_policy='win-oriented-last-resort-v1',
                    planning_seconds=time.monotonic() - started, tested=tested)
    value = unavailable('No checked foul improves the opponent ball-in-hand layout over a timeout')
    value.update(baseline=baseline, tested=tested)
    return value


def release_check(data, args, numbers, prepared, result):
    """Recompute timeout comparison from the unchanged pre-shot object map."""
    from practice_runner import input_matches
    group = prepared.get('group')
    if (prepared.get('practice_policy') != 'win-oriented-last-resort-v1'
            or group not in ('solids', 'stripes')
            or not input_matches(prepared, data)
            or math.dist(data['controls']['spin'], (0., 0.)) > 1e-6):
        return dict(accepted=False, reason='Emergency practice inputs changed')
    missing = {ball['number'] for ball in data['balls'] if ball['state'] == 4}
    opponent = 'stripes' if group == 'solids' else 'solids'
    baseline = free_placement_threat(args['table'], [(numbers[k], p) for k, p in args['balls']], opponent, missing)
    comparison = assess(result, args, numbers, group, missing, baseline)
    return dict(accepted=comparison is not None, trial_goal='emergency_foul',
                first_hit=result.first_hit, emergency=comparison, position={}, predicted_pockets={},
                paths={k: asdict(v) for k, v in result.paths.items()}, events=result.events,
                reason='Measured last-resort foul improves sampled ball-in-hand replies' if comparison else
                       'Measured foul no longer improves the timeout comparison')
