"""Sampled next-shot access and controlled breakouts after a checked pot.

Future routes are geometric opportunities, not certified future pots. Every
moved object participates. Credit for a breakout excludes simply removing the
potted ball; an additional ball must move and open retained friendly access.
"""
import math
from practice_position import options
from emergency_foul import free_placement_threat


MAX_BREAKOUT_BONUS = 16.


def leave(args, result, numbers, group, missing):
    captured = set(missing) | {numbers[k] for k in result.pockets if k in numbers}
    first = numbers.get(result.first_hit)
    if group == 'open' and first in captured and first != 8:
        group = 'solids' if first < 8 else 'stripes'
    from online_leave import points
    end=points(args,result)
    balls = [(numbers[k], end[k])
             for k, p in args['balls'] if k not in result.pockets]
    return end['cue'], balls, group, captured


def assess(cases, numbers, group, missing, *, stop=lambda: False):
    common = None
    worst = {}
    opened = None
    exposed = set()
    moved = set()
    groups = set()
    finished = True
    count = 0
    min_options = None
    worst_best = -math.inf
    all_have_next = True
    sampled_leaves = []
    for result, args in cases:
        if stop():
            return None
        count += 1
        table = args['table']
        cue, balls, active, captured = leave(args, result, numbers, group, missing)
        sampled_leaves.append(dict(cue=list(cue),balls=balls,group=active,captured=sorted(captured)))
        groups.add(active)
        won = numbers.get(result.first_hit) == 8 and 8 in captured
        finished = finished and won
        available = options(table, cue, balls, active, captured) if not won else []
        routes = {(r['number'], r['pocket']): r for r in available}
        min_options = len(routes) if min_options is None else min(min_options,len(routes))
        all_have_next = all_have_next and (won or bool(routes))
        common = set(routes) if common is None else common & set(routes)
        width = table.right - table.left
        best_cost=min((r['cut']*.6+r['distance']/width*10 for r in available),default=120.)
        worst_best=max(worst_best,0. if won else best_cost-min(len(routes),3)*3)
        for key, route in routes.items():
            cost = route['cut'] * .6 + route['distance'] / width * 10
            if key not in worst or cost > worst[key][0]:
                worst[key] = (cost, route)
        # Hold retained objects at their ORIGINAL positions for the baseline.
        # Removing the current pot alone must not masquerade as a breakout.
        original = [(numbers[k], p) for k, p in args['balls'] if k not in result.pockets]
        moved_now = {n for (n, p), (_, q) in zip(original, balls)
                     if math.dist(p, q) > .25 * table.radius}
        gained = set()
        if moved_now and active in ('solids', 'stripes'):
            if stop():
                return None
            before_access = free_placement_threat(table, original, active, captured)
            after_access = free_placement_threat(table, balls, active, captured)
            gained = set(after_access['accessible_balls']) - set(before_access['accessible_balls'])
            if gained:
                opponent = 'stripes' if active == 'solids' else 'solids'
                before_enemy = free_placement_threat(table, original, opponent, captured)
                after_enemy = free_placement_threat(table, balls, opponent, captured)
                exposed |= set(after_enemy['accessible_balls']) - set(before_enemy['accessible_balls'])
        opened = gained if opened is None else opened & gained
        moved |= moved_now
    if not count or stop():
        return None
    if len(groups) != 1:
        common = set(); opened = set(); all_have_next=False
    ranked = sorted((worst[k] for k in common), key=lambda row: row[0])
    penalty = 0. if finished else (worst_best if all_have_next else 120.)
    # The next ball may differ between leaves. Require a usable opportunity
    # in every sample; name a particular route only when it is shared.
    bonus = min(MAX_BREAKOUT_BONUS, max(0., 8. * len(opened) - 4. * len(exposed))) if all_have_next and not finished else 0.
    return dict(samples=count, common_routes=[r for _, r in ranked], penalty=penalty,
                opened_balls=sorted(opened), exposed_opponent_balls=sorted(exposed),
                moved_balls=sorted(moved), breakout_bonus=bonus, rack_complete=finished,
                all_have_next=all_have_next,minimum_options=min_options,
                sampled_leaves=sampled_leaves,
                flexible_next=all_have_next and not finished and not bool(ranked),
                scope='geometric direct opportunities in every sampled leave; named routes shared across samples; future pots not certified',
                certified=False)


def apply(candidate, assessment):
    nominal = candidate.get('nominal_position') or candidate.get('position') or {}
    old_penalty = nominal.get('penalty', 0.)
    base_rank = candidate.get('nominal_strategy_base_rank', candidate.get('strategy_base_rank', old_penalty))
    if assessment is None:
        penalty = max(120., old_penalty)
        position = dict(nominal, penalty=penalty, next_shot=None, available=0)
        return dict(candidate, nominal_position=nominal, nominal_strategy_base_rank=base_rank, position=position,
                    strategy_base_rank=base_rank-old_penalty+penalty,
                    position_plan=None, continuation=None)
    penalty = max(old_penalty, assessment['penalty'])
    routes = assessment['common_routes']
    position = dict(nominal, penalty=penalty, available=assessment['minimum_options'], next_shot=routes[0] if routes else None,
                    scope=assessment['scope'])
    return dict(candidate, nominal_position=nominal, nominal_strategy_base_rank=base_rank, position=position, position_plan=assessment,
                strategy_base_rank=base_rank-old_penalty+penalty-assessment['breakout_bonus'])


def review(plan, record):
    """Compare saved robust opportunities with the independently read leave."""
    assessment=plan.get('position_plan')
    if not assessment:return None
    from trajectory import Table
    settled=record['settled'];launch=record['launch']
    if settled[0]['state']!=1 or any(b['state'] not in (1,4) for b in settled):
        return dict(status='unavailable',reason='No settled cue leave')
    point=lambda b:(b['position'][0]+127,63.5-b['position'][1])
    table=Table(0,0,254,127,launch['radius'])
    captured={b['number'] for b in settled[1:] if b['state']==4}
    balls=[(b['number'],point(b)) for b in settled[1:] if b['state']==1]
    group=plan['position']['group']
    actual={(r['number'],r['pocket']) for r in options(table,point(settled[0]),balls,group,captured)}
    predicted=[(r['number'],r['pocket']) for r in assessment['common_routes']]
    baseline=[(b['number'],point(b)) for b in launch['balls'][1:] if b['number'] not in captured]
    gained=set(free_placement_threat(table,balls,group,captured)['accessible_balls'])-set(
        free_placement_threat(table,baseline,group,captured)['accessible_balls'])
    return dict(status='reviewed',predicted_common_routes=len(predicted),
        predicted_any_next=assessment.get('all_have_next',bool(predicted)) and not assessment['rack_complete'],
        observed_any_next=bool(actual),rack_complete=assessment['rack_complete'],
        flexible_next=assessment.get('flexible_next',False),
        common_routes_still_available=sum(r in actual for r in predicted),
        intended_next_route_available=bool(predicted and predicted[0] in actual),
        predicted_opened_balls=assessment['opened_balls'],observed_opened_balls=sorted(gained),
        claimed_openings_observed=set(assessment['opened_balls'])<=gained,
        scope='Recorded settled geometry; future pot success not certified',certified=False)
