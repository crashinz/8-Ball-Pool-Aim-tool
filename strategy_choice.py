"""Compare potting, position and defense with explicit bounded model checks."""
import math,time
from practice_runner import plan,legal_contact,rejected_trial
from exact_measurements import physics_args
from shot_physics import simulate
from position_uncertainty import aim_distance,leave_change
from collision_sequence import signature
from practice_defense import prediction as defense_prediction
from spin_route_power import supported_spin


def utility(candidate):
    """Transparent ranking units, not a calibrated success probability."""
    if candidate.get('trial_goal')=='defense':
        defense=candidate.get('defense',{})
        escape=defense.get('spin_escapes',{})
        from defense_reply_risk import penalty
        reply_cost=penalty(defense['opponent_plan']) if 'opponent_plan' in defense else 0.
        return (45-defense.get('threat_score',100)*1.2-
                max(40 if any(r['pots'] for r in escape.get('replies',[])) else 0,
                    reply_cost))
    if candidate.get('trial_goal')!='pot':return -1000
    if candidate.get('number')==8:return 1000
    miss=candidate.get('miss_outcomes') or {}
    # Running out of contingency time is unknown risk, not a zero penalty.
    # Nominal proposals retain their optimistic bound until fully checked.
    miss_penalty=(8. if candidate.get('outcome_checked') and not miss.get('complete') else
                  min(8.,max(0.,miss.get('penalty',0.))))
    continuation=candidate.get('continuation') or {}
    if not continuation.get('sampled_inputs'):continuation={}
    from sampled_next import bonus as next_bonus
    return (100-candidate.get('strategy_base_rank',candidate.get('position',{}).get('penalty',0))
            +max(20*continuation.get('depth',0),next_bonus(candidate))
            +(400 if continuation.get('rack_complete') else 0)-miss_penalty)


def unique_candidates(candidates):
    """Check identical inputs once, keeping the best nominal explanation.

    In particular, open-table pot and defense searches can return the same
    shot. Do not merge nearby angles, powers or spins: their outcomes differ.
    """
    result={}
    for candidate in candidates:
        key=tuple(candidate.get(k) for k in ('target','number','pocket','trial_goal','group','angle','power'))
        key+=(candidate.get('pot_target',candidate.get('target')),candidate.get('pot_number',candidate.get('number')))
        key+=(tuple(candidate['aim']),tuple(candidate['spin']))
        if key not in result or utility(candidate)>utility(result[key]):result[key]=candidate
    return list(result.values())


def input_cases(args,result):
    """Exact bodies share the measured contour; uncertainty is in the input.

    Cover both practice's accepted angular error and the displayed green aim
    tolerance. Independent movement of known engine balls would invent a
    different board. Visual-only advice keeps its separate position checks.
    """
    cue=args['cue'];dx=args['aim'][0]-cue[0];dy=args['aim'][1]-cue[1]
    size=math.hypot(dx,dy)
    if size<=0:return
    angle=math.atan2(dy,dx)
    from controller_input_margins import enabled, aim_margin
    margin=(aim_margin(args['profile']) if enabled(args['profile']) else
            max(.0015,math.atan2(.04*args['table'].radius,aim_distance(args,result))))
    for sign in (-1,1):
        yield dict(args,aim=(cue[0]+size*math.cos(angle+sign*margin),cue[1]+size*math.sin(angle+sign*margin)))


def validate(data,table,profile,candidate,*,budget=2.,cancel=lambda:False):
    """Check exact geometry with sampled power, aim and combined-spin inputs."""
    start=time.monotonic();stop=lambda:cancel() or time.monotonic()-start>=budget
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return None
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    first=None;position_sensitive=False;worst_defense=None;checks=0;position_checks=0;spread_all=0.
    checked_cases=[];position_bases=[];defensive_replies=[]
    target=candidate['target'];goal=candidate['trial_goal'];side,top=candidate['spin']
    if goal not in ('pot','defense'):return None
    from match_control import declared_pocket
    declaration=declared_pocket(data,candidate.get('group'))
    if declaration is not None and goal=='pot' and candidate.get('pocket')!=declaration:return None
    from auto_target import allowed_numbers
    from shot_goal import pot_key,valid
    if not valid(candidate,numbers,allowed_numbers(candidate.get('group'),missing)):return None
    pot_target=pot_key(candidate)
    if (side or top) and not supported_spin(side,top):return None
    def matches(result):
        if (not result.complete or result.geometry_limited or result.pocket_sensitive
                or result.first_hit!=target or 'cue' in result.pockets
                or any(numbers.get(k)==8 and candidate['number']!=8 for k in result.pockets)):return False
        if candidate.get('kick_search'):
            from kick_search import cue_banks
            if cue_banks(result)!=candidate.get('cue_banks'):return False
        if args['profile'].get('_online_rest') is not None:
            from online_leave import layout
            if layout(args,result) is None:return False
        return (result.pockets.get(pot_target)==candidate['pocket'] if goal=='pot' else
                not result.pockets and legal_contact(result))
    def inspect_leave(result,case):
        nonlocal worst_defense,spread_all,position_sensitive
        if first is not None:
            spread,changed=leave_change(first,result,table.radius)
            spread_all=max(spread_all,spread)
            # Power and spin samples can move a later contact or resting ball
            # even when each sample is stable to its own small aim variation.
            # Preserve the checked pot, but not a nominal continuation claim.
            position_sensitive=position_sensitive or changed
        checked_cases.append((result,case))
    from controller_input_margins import power_margin, spin_neighbors as policy_neighbors, description
    margin=power_margin(args['profile'])
    samples=[(power,side,top,True) for power in (candidate['power'],candidate['power']-margin,candidate['power']+margin)]
    samples += [(candidate['power'],x,y,False) for x,y in policy_neighbors(args['profile'],side,top)]
    from strategy_precheck import rejects
    if rejects(dict(args,aim=candidate['aim']),samples,matches,input_cases,simulate,stop):return None
    for power,trial_side,trial_top,check_position in samples:
        if stop() or not 0<power<=100:return None
        case=dict(args,aim=candidate['aim'],power=power,side=trial_side,top=trial_top,spin_trial=True)
        result=simulate(**case);checks+=1
        if first is None:first=result
        if not matches(result):return None
        inspect_leave(result,case)
        if check_position:position_bases.append((result,case))
    # Cheap power/spin rejection comes before expanding every positional case.
    for result,case in position_bases:
        # A changed later contact does not necessarily change the pot.
        # Keep the goal check separate from the final position's certainty.
        result.position_status='checked';result.position_cases=0
        for near in input_cases(case,result):
            if stop():return None
            observed=simulate(**near);position_checks+=1;result.position_cases+=1
            if not matches(observed):return None
            inspect_leave(observed,near)
            spread=max((math.dist(path.points[-1],observed.paths[k].points[-1])
                for k,path in result.paths.items() if k in observed.paths and path.end!='pocket'),default=0.)
            result.position_spread=max(result.position_spread,spread)
            if (spread>.1*table.radius or result.pockets!=observed.pockets
                    or signature(result.events)!=signature(observed.events)):
                result.position_status='sensitive';position_sensitive=True
        if not result.position_cases:return None
        result.outcome_status='checked'
    # Only score the many possible opponent replies after every sample has
    # passed legality. A late scratch/miss must not waste a turn evaluating
    # defensive merit for a shot that will be rejected anyway.
    if goal=='defense':
        for result,case in checked_cases:
            if stop():return None
            reply=defense_prediction(result,case,numbers,candidate['group'],missing)
            if reply is None:return None
            defensive_replies.append(reply)
        from defense_summary import combine
        worst_defense=combine(defensive_replies)
    if stop():return None
    if goal=='defense':
        from opponent_reply_plan import assess as assess_opponent
        from opponent_profile import profile_for_reply
        opponent_profile,profile_source=profile_for_reply(data,args['profile'])
        worst_defense['opponent_plan']=assess_opponent(checked_cases,defensive_replies,numbers,group=candidate['group'],
            missing=missing,budget=min(.65,max(0.,budget-(time.monotonic()-start))*.35),cancel=cancel,
            opponent_profile=opponent_profile,profile_source=profile_source)
        if cancel():return None
    # The caller will remap the selected object key for presentation only;
    # all other bodies keep their actual identities in the simulation.
    first.position_status='sensitive' if position_sensitive else first.position_status
    first.position_spread=max(first.position_spread,spread_all)
    checked=dict(candidate,checked_result=first,position_sensitive=position_sensitive,
                sampled_next=None,
                defense=worst_defense if goal=='defense' else candidate.get('defense'),
                continuation=None if position_sensitive else candidate.get('continuation'),
                outcome_checked=True,checks=checks,position_checks=position_checks,
                **description(args['profile'],side,top))
    if declaration is not None and goal=='defense':checked['pocket']=declaration
    if goal=='pot':
        from position_plan import assess,apply
        checked=apply(checked,assess(checked_cases,numbers,candidate['group'],missing,stop=stop))
        if cancel():return None
    return checked


def choose(data,table,profile,group,spin_options=(),*,budget=6.,cancel=lambda:False,
           exclude_targets=(),exclude_trials=(),proposal_workers=None):
    started=time.monotonic()
    from search_physics import parallel_available
    from strategy_proposals import worker_count
    from strategy_parallel_validation import ValidationPool
    workers=proposal_workers if proposal_workers is not None else worker_count() if parallel_available() else 1
    validator=ValidationPool(workers) if workers>1 else None
    try:
        startup=validator.warm(deadline=started+budget,cancel=cancel) if validator else None
        return _choose(data,table,profile,group,spin_options,budget=max(0.,budget-(time.monotonic()-started)),cancel=cancel,
            exclude_targets=exclude_targets,exclude_trials=exclude_trials,
            proposal_workers=proposal_workers,validator=validator,startup=startup)
    finally:
        if validator is not None:validator.close()


def _choose(data,table,profile,group,spin_options=(),*,budget=6.,cancel=lambda:False,
            exclude_targets=(),exclude_trials=(),proposal_workers=None,validator=None,startup=None):
    """Build early legal candidates, compare them, then validate the best.

    No unchecked fallback is ever promoted into normal advice. Practice can
    separately retain its clearly labeled contact fallback when this declines.
    """
    start=time.monotonic();candidates=[];alternates=[];tested=0;search_trace=[];contact_attempted=False
    if startup is not None:search_trace.append(dict(process_startup=startup))
    checked_options=[]
    stop=lambda:cancel() or time.monotonic()-start>=budget
    options=[tuple(s) for s in spin_options if len(s)==2 and supported_spin(*s)]
    # Cover side/combined inputs before spending the whole budget on follow/draw.
    options.sort(key=lambda s:(not bool(s[0] and s[1]),not bool(s[0]),abs(s[0])+abs(s[1])))
    spins=[(0.,0.)]+options
    # Reserve most of the total time for power/position outcome checks.
    from strategy_trial_families import trials as proposal_trials
    trials=proposal_trials(options)
    from search_physics import parallel_available,merge_parallel_reports
    from strategy_proposals import worker_count
    from strategy_process_proposals import run as parallel_proposals
    from proposal_route_cache import RouteCache
    route_cache=RouteCache()
    workers=proposal_workers if proposal_workers is not None else worker_count() if parallel_available() else 1
    proposal_rows=[]
    if workers>1 and not stop():
        proposal_rows,parallel_trace=parallel_proposals(validator,trials,plan,
            dict(data=data,table=table,profile=profile,group=group,
                 exclude_targets=exclude_targets,exclude_trials=exclude_trials,retain_alternatives=True,route_cache=route_cache),
            budget=max(0.,min(1.3,budget*.22)-(time.monotonic()-start)),cancel=stop,workers=workers,
            broaden_defense=True)
        merge_parallel_reports(parallel_trace['branches'])
        search_trace.append(dict(parallel_proposals=parallel_trace))
    for index,(family,spin) in enumerate(trials if workers<=1 else []):
        remaining=min(1.3,budget*.22)-(time.monotonic()-start)
        if stop() or remaining<=0:break
        result=plan(data,table,profile,group,family,spin,budget=min(.8,remaining/(len(trials)-index)),cancel=stop,
                    exclude_targets=exclude_targets,exclude_trials=exclude_trials,retain_alternatives=True,route_cache=route_cache)
        proposal_rows.append((family,spin,result))
    search_trace.append(dict(route_geometry=route_cache.report()))
    for family,spin,result in proposal_rows:
        tested+=result.get('tested',0)
        search_trace.append(dict(family=family,spin=spin,number=result.get('number'),goal=result.get('trial_goal'),
                                 seconds=result.get('planning_seconds'),reason=result.get('reason')))
        if not result.get('unavailable') and result.get('trial_goal') in ('pot','defense'):
            result=dict(result);alternates.extend(result.pop('alternative_pots',[]))
            candidates.extend(result.pop('alternative_defenses',[]))
            candidates.append(result)
    # A later friendly pot can open a better final-ball leave than pocketing
    # the first contact itself. Limit added proposals to the last two to four
    # assigned balls and charge them to the existing proposal/turn allowance.
    from combination_search import eligible as combination_eligible,search as combination_search
    if combination_eligible(data,group) and not stop():
        extra,trace=combination_search(data,table,profile,group,
            budget=min(.22,max(0.,min(1.8,budget*.3)-(time.monotonic()-start))),cancel=stop,
            exclude_targets=exclude_targets,exclude_trials=exclude_trials)
        candidates.extend(extra);tested+=trace['tested'];search_trace.append(dict(combinations=trace))
    # Earlier selection only tried the first two combined-spin directions.
    # Reuse found potting rays to compare follow, draw and both lateral signs
    # without repeatedly rebuilding geometric routes or extending the budget.
    if not any(c.get('trial_goal')=='pot' for c in candidates):
        contact_attempted=True
        from pot_contact_search import search as contact_search
        found,trace=contact_search(data,table,profile,group,
            budget=max(0.,min(1.8,budget*.3)-(time.monotonic()-start)),cancel=stop,
            exclude_targets=exclude_targets,exclude_trials=exclude_trials)
        candidates.extend(found);tested+=trace['tested']
        search_trace.append(dict(contact_angles=trace))
    from strategy_variants import retune
    proposal_limit=min(1.8,budget*.3)
    opening_reserve=min(.08,proposal_limit/20)
    alternate_reserve=min(.1,proposal_limit/18) if alternates else 0.
    variants,trace=retune(data,table,profile,candidates,options,
        budget=max(0.,proposal_limit-alternate_reserve-opening_reserve-(time.monotonic()-start)),cancel=stop)
    candidates.extend(variants);tested+=trace['tested']
    search_trace.append(dict(retuned=trace))
    if alternates:
        # Keep the main power/spin seeds intact. Cheap center-spin power
        # tuning on other pockets uses only the last slice of the SAME budget.
        extra,trace=retune(data,table,profile,alternates,(),
            budget=max(0.,proposal_limit-opening_reserve-(time.monotonic()-start)),cancel=stop)
        candidates.extend(alternates);candidates.extend(extra);tested+=trace['tested']
        search_trace.append(dict(alternate_pots=len(alternates),alternate_tuning=trace))
    candidates=[c for c in candidates if not rejected_trial(c['target'],c['angle'],c['power'],c['spin'],exclude_trials)]
    total_candidates=len(candidates)
    candidates=unique_candidates(candidates)
    search_trace.append(dict(duplicate_candidates_removed=total_candidates-len(candidates)))
    from match_control import declared_pocket
    declaration=declared_pocket(data,group)
    if declaration is not None:
        candidates=[c for c in candidates if c['trial_goal']!='pot' or c['pocket']==declaration]
        search_trace.append(dict(locked_pocket=declaration))
    from opening_hints import annotate
    candidates,opening_trace=annotate(data,table,profile,candidates,
        budget=max(0.,min(opening_reserve,proposal_limit-(time.monotonic()-start))),cancel=stop)
    search_trace.append(dict(opening_proposals=opening_trace))
    from strategy_validation_order import order,after_result,upper_bound,completed_first
    from strategy_priority import better,potential,exposed,promote_pots,needs_attack_comparison
    ordered=order(candidates,utility)
    # A geometric obstruction is not evidence that spin cannot escape it.
    # Sample the accepted safety's replies without delaying rejection of an
    # illegal candidate; unknown opponent cue attributes remain an assumption.
    from opponent_replies import spin_escapes
    from strategy_search import settled
    from types import SimpleNamespace
    args=physics_args(data,table,profile);args.pop('input_source')
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    by_number={v:k for k,v in numbers.items()}
    missing={b['number'] for b in data['balls'] if b['state']==4}
    def inspect_spin(candidate):
        result=SimpleNamespace(first_hit=candidate['target'],pockets={},
            paths={k:SimpleNamespace(points=v['points']) for k,v in candidate['paths'].items()})
        leave,_,captured=settled(args,result,numbers,group,missing)
        from opponent_profile import profile_for_reply
        reply_profile,profile_source=profile_for_reply(data,args['profile'])
        leave=dict(leave,profile=reply_profile)
        opponent='stripes' if group=='solids' else 'solids'
        candidate['defense']['spin_escapes']=spin_escapes(leave,numbers,opponent,captured,
            budget=min(.2,max(0.,budget-(time.monotonic()-start))),node_limit=14,cancel=cancel)
        candidate['defense']['opponent_profile_assumption']=profile_source
        record_choice(candidate)
    def record_choice(candidate):
        checked_options.append(candidate)
        from strategy_priority import priority
        search_trace.append(dict(checked_choice_number=candidate['number'],goal=candidate['trial_goal'],
            pocket=candidate.get('pocket'),utility=utility(candidate),priority=priority(candidate),
            power=candidate['power'],spin=list(candidate['spin']),
            miss_outcomes={'complete':bool((candidate.get('miss_outcomes') or {}).get('complete'))},
            sampled_next_access=(candidate.get('position_plan') or {}).get('all_have_next')))
    def inspect_miss(candidate):
        if candidate['trial_goal']!='pot':return
        from pot_miss_outcomes import assess
        candidate['miss_outcomes']=assess(data,table,profile,candidate,
            budget=min(.15,max(0.,budget-(time.monotonic()-start))),cancel=stop)
        value=candidate['miss_outcomes']
        search_trace.append(dict(miss_outcomes_number=candidate['number'],samples=len(value['samples']),
            complete=value['complete'],penalty=value['penalty'],seconds=value['seconds']))
        record_choice(candidate)
    best=None;failed=[];expanded_count=0;failures={};refined=set();validated={};kick_attempted=False
    center_refinement_reserved=True
    while ordered:
        promote_pots(ordered,best)
        completed_first(ordered,validated)
        # No reply found in a small opponent search is not proof of cover.
        # Preserve another attack comparison for both defensive fallbacks and
        # checked pots with no supported next shot, within the same deadline.
        reserve=2. if needs_attack_comparison(best) and not contact_attempted else 0.
        if (best is not None and exposed(best) and not contact_attempted
                and best['defense'].get('sampled_clear_pots_max',0)>=2):
            reserve=max(reserve,min(4.,budget*.4))
        validation_deadline=start+budget-reserve
        if time.monotonic()>=validation_deadline:break
        # Preserve time for different safety leaves once repeated pot attempts
        # have failed. A weak checked contact is not a reason to spend the whole
        # deadline validating minor variations of the same difficult pocket.
        if (best is not None and best['trial_goal']=='defense' and
                best['defense'].get('clear_pots',0)>0 and sum(v for k,v in failures.items() if k[0] not in ('defense','pot-input','pot-power'))>=4
                and budget-(time.monotonic()-start)<1.8):break
        if validator is not None and not stop():
            pending=[c for c in ordered if id(c) not in validated and
                potential(c,best,utility,upper_bound)][:validator.workers]
            if pending and id(ordered[0]) not in validated:
                values,trace=validator.run(data,table,profile,pending,
                    deadline=validation_deadline,cancel=cancel)
                validated.update(values)
                search_trace.append(dict(parallel_validation=trace))
                completed_first(ordered,validated)
        candidate=ordered.pop(0)
        if stop():break
        # Validation can remove a continuation or expose a direct opponent hit
        # in a nearby input case. Nominal ranking is only an upper bound: keep
        # comparing while an untested candidate could beat the checked leave.
        if not potential(candidate,best,utility,upper_bound):continue
        check_start=time.monotonic()
        checked=(validated.pop(id(candidate)) if id(candidate) in validated else
                 validate(data,table,profile,candidate,budget=max(0.,validation_deadline-time.monotonic()),cancel=cancel))
        search_trace.append(dict(validation_number=candidate['number'],pot_number=candidate.get('pot_number',candidate['number']),pocket=candidate['pocket'],
            power=candidate['power'],goal=candidate['trial_goal'],
            spin=candidate['spin'],cue_banks=candidate.get('cue_banks'),seconds=time.monotonic()-check_start,passed=bool(checked)))
        if checked:
            if checked['trial_goal']=='defense':
                inspect_spin(checked)
            else:inspect_miss(checked)
            if better(checked,best,utility):best=checked
        else:
            failed.append(candidate)
            key=(candidate.get('target'),candidate.get('pot_target',candidate.get('target')),candidate.get('pocket'),candidate.get('cue_banks',0))
            remaining=budget-(time.monotonic()-start)
            # A reflected-pocket ray can lie near a narrow miss boundary.
            # Mixed-spin and kick routes can consume both early refinements.
            # Retain one final slot for a different ordinary center-spin pot;
            # it uses the same remaining clock and full outcome checks.
            use_reserved=(len(refined)>=2 and center_refinement_reserved
                          and not candidate.get('kick_search') and not any(candidate['spin']))
            if (candidate['trial_goal']=='pot' and key not in refined and (len(refined)<2 or use_reserved)
                    and (best is None or best['trial_goal']!='pot') and remaining>.4):
                from pot_input_refinement import refine
                if use_reserved:center_refinement_reserved=False
                refined.add(key)
                extra,trace=refine(data,table,profile,candidate,budget=min(.25,remaining*.1),
                    cancel=stop,exclude_trials=exclude_trials)
                ordered.extend(extra);expanded_count+=len(extra);tested+=trace['tested']
                search_trace.append(dict(input_refinement=trace,number=candidate['number'],pocket=candidate['pocket'],reserved_center=use_reserved))
        after_result(ordered,candidate,checked,best,failures,utility)
        # A checked fallback now exists. Briefly compare cushion-first routes
        # before spending the remaining turn on variations of an exposed hit.
        # The same total clock and reference validator govern these proposals.
        remaining=budget-(time.monotonic()-start)
        if needs_attack_comparison(best) and not kick_attempted and remaining>1.3:
            from kick_search import search as search_kicks,shortlist
            kick_attempted=True
            extra,trace=search_kicks(data,table,profile,group,budget=min(.7,remaining*.15),
                cancel=stop,exclude_targets=exclude_targets,exclude_trials=exclude_trials)
            tested+=trace['tested'];candidates.extend(extra)
            pending=shortlist(extra,utility)
            trace['shortlisted']=len(pending);search_trace.append(dict(cue_kicks=trace))
            ordered[:0]=order(pending,utility)
    remaining=budget-(time.monotonic()-start)
    if needs_attack_comparison(best) and not contact_attempted and remaining>.5:
        from pot_contact_search import search as contact_search
        contact_attempted=True
        extra,trace=contact_search(data,table,profile,group,
            budget=min(.5,remaining*.3),cancel=stop,
            exclude_targets=exclude_targets,exclude_trials=exclude_trials)
        tested+=trace['tested'];candidates.extend(extra)
        trace['checked']=0;trace['accepted']=0
        search_trace.append(dict(defensive_fallback_pot_search=trace))
        # The reserved search may find nothing. It must not discard attacks
        # already waiting in the main queue and spend their remaining clock
        # on further defense variants instead.
        pending_attacks=order(unique_candidates(extra),utility)+[c for c in ordered if c['trial_goal']=='pot']
        trace['queued_attacks']=len(pending_attacks)-len(unique_candidates(extra))
        trace['parallel_batches']=0;trace['reused_checks']=0;late_refined=0
        # Reserve only after repeated failures leave variants of one route.
        # Distinct remaining targets/pockets retain their attack allowance.
        repeated_routes={(c['target'],c.get('pot_target',c['target']),c.get('pocket'),c.get('cue_banks',0)) for c in pending_attacks}
        rejected_pots=sum(v for k,v in failures.items() if k[0] not in ('defense','pot-input','pot-power'))
        defense_reserve=(min(1.8,max(0.,budget-(time.monotonic()-start))*.5)
            if exposed(best) and len(repeated_routes)==1 and rejected_pots>=4 else 0.)
        trace['defense_reserve']=defense_reserve
        while pending_attacks:
            completed_first(pending_attacks,validated)
            attack_deadline=start+budget-(defense_reserve if best['trial_goal']=='defense' else 0.)
            if stop() or time.monotonic()>=attack_deadline:break
            # This reserved branch used to discard the warmed validation pool
            # and check each remaining attack serially. Keep the same deadline
            # and full validators, sharing CPU work and completed results.
            if validator is not None and id(pending_attacks[0]) not in validated:
                pending=[c for c in pending_attacks if id(c) not in validated and
                    potential(c,best,utility,upper_bound)][:validator.workers]
                if pending:
                    values,stats=validator.run(data,table,profile,pending,
                        deadline=attack_deadline,cancel=cancel)
                    validated.update(values);trace['parallel_batches']+=1
                    search_trace.append(dict(late_parallel_validation=stats))
                    completed_first(pending_attacks,validated)
            candidate=pending_attacks.pop(0)
            if not potential(candidate,best,utility,upper_bound):continue
            if id(candidate) in validated:
                checked=validated.pop(id(candidate));trace['reused_checks']+=1
            else:
                checked=validate(data,table,profile,candidate,budget=max(0.,attack_deadline-time.monotonic()),cancel=cancel)
            trace['checked']+=1
            if checked:
                inspect_miss(checked)
                # Full outcome validation already passed. Optional wider-error
                # probes may exhaust the clock; their unknown risk keeps the
                # conservative utility penalty, not an automatic veto on a pot.
                if better(checked,best,utility):
                    best=checked;trace['accepted']+=1
            elif candidate.get('contact_search') and not candidate.get('input_refined'):
                key=(candidate.get('target'),candidate.get('pot_target',candidate.get('target')),candidate.get('pocket'),candidate.get('cue_banks',0))
                remaining=attack_deadline-time.monotonic()
                if key not in refined and late_refined<1 and remaining>.5:
                    from pot_input_refinement import refine
                    refined.add(key);late_refined+=1
                    adjusted,detail=refine(data,table,profile,candidate,
                        budget=min(.15,remaining*.1),cancel=stop,exclude_trials=exclude_trials)
                    tested+=detail['tested'];expanded_count+=len(adjusted)
                    pending_attacks[:0]=order(unique_candidates(adjusted),utility)
                    search_trace.append(dict(late_input_refinement=detail,number=candidate['number'],pocket=candidate['pocket']))
            after_result(pending_attacks,candidate,checked,best,failures,utility)
    # Rejecting the first few suggestions does not exhaust the turn budget.
    # Try different inputs/targets before declining ordinary checked advice.
    if best is None and not stop():
        from strategy_retry import expand
        best,trace=expand(data,table,profile,group,spins,failed,
            budget=max(0.,budget-(time.monotonic()-start)),cancel=cancel,
            exclude_targets=exclude_targets,exclude_trials=exclude_trials)
        tested+=trace['tested'];expanded_count=trace['candidates']
        search_trace.append(dict(expanded=trace))
        if best is not None and best['trial_goal']=='defense':inspect_spin(best)
        elif best is not None:inspect_miss(best)
    # A fallback discovered by the retry above never passed through the main
    # candidate loop's kick branch. Cover that path too, while reserving the
    # original defensive refinement time and keeping the checked fallback.
    remaining=budget-(time.monotonic()-start)
    if best is not None and exposed(best) and not kick_attempted and remaining>2.:
        from kick_search import search as search_kicks,shortlist
        kick_attempted=True
        kick_deadline=min(start+budget-.7,time.monotonic()+1.3)
        extra,trace=search_kicks(data,table,profile,group,budget=min(.45,remaining*.1),
            cancel=stop,exclude_targets=exclude_targets,exclude_trials=exclude_trials)
        tested+=trace['tested'];candidates.extend(extra)
        trace['checked']=0;trace['accepted']=0;search_trace.append(dict(late_cue_kicks=trace))
        for candidate in shortlist(extra,utility):
            if stop() or time.monotonic()>=kick_deadline:break
            if not potential(candidate,best,utility,upper_bound):continue
            checked=validate(data,table,profile,candidate,budget=kick_deadline-time.monotonic(),cancel=cancel)
            trace['checked']+=1
            if checked:
                if checked['trial_goal']=='defense':inspect_spin(checked)
                else:inspect_miss(checked)
                if not stop() and better(checked,best,utility):best=checked;trace['accepted']+=1
    # A checked full-ball safety is a usable fallback, not the end of the
    # search. Spend only remaining time on different contact angles, then
    # apply the same power/aim/spin and opponent-reply checks before replacing
    # it. Keep the checked fallback if refinement runs out of time.
    remaining=budget-(time.monotonic()-start)
    if best is not None and best['trial_goal']=='defense' and remaining>.1:
        # The reserved attack search must not erase distinct safety leaves
        # already queued (or already checked by a parallel worker). Reuse
        # those before spending their remaining time generating more cuts.
        queued=[c for c in ordered if c['trial_goal']=='defense']
        variants=[]
        if remaining>1.:
            from defense_variants import broaden
            variants,trace=broaden(data,table,profile,[best],
                budget=min(.15 if queued else .8,(remaining-.7)/2),cancel=stop,cover=True,spin_options=options)
            tested+=trace['tested'];search_trace.append(dict(defense_angles=trace))
        variants=[c for c in variants if not rejected_trial(c['target'],c['angle'],c['power'],c['spin'],exclude_trials)]
        candidates.extend(variants)
        from defense_alternatives import validation_order as defense_order
        pending_defenses=defense_order(unique_candidates(queued+variants),utility)
        search_trace.append(dict(resumed_defenses=len(queued),new_defenses=len(variants),
            cached_defense_checks=sum(id(c) in validated for c in pending_defenses)))
        for index,candidate in enumerate(pending_defenses):
            if stop():break
            if not potential(candidate,best,utility,upper_bound):continue
            if validator is not None and id(candidate) not in validated:
                pending=[c for c in pending_defenses[index:] if id(c) not in validated and
                    potential(c,best,utility,upper_bound)][:validator.workers]
                values,stats=validator.run(data,table,profile,pending,deadline=start+budget,cancel=cancel)
                validated.update(values);search_trace.append(dict(parallel_defense_validation=stats))
            checked=(validated.pop(id(candidate)) if id(candidate) in validated else
                validate(data,table,profile,candidate,budget=budget-(time.monotonic()-start),cancel=cancel))
            search_trace.append(dict(defense_angle_number=candidate['number'],power=candidate['power'],
                spin=candidate['spin'],passed=bool(checked)))
            if checked:
                inspect_spin(checked)
                # A late candidate cannot look better merely because its
                # opponent-reply inspection exhausted the remaining budget.
                # Preserve the checked fallback, as for pot refinements.
                if not stop() and better(checked,best,utility):best=checked
    # A batch may finish several validations just as the search clock expires.
    # Loop exit must not discard a completed pot merely because an earlier
    # queue item consumed the remaining time. No new physics work starts here:
    # retain full worker approvals with the usual unknown-contingency penalty.
    # Defenses still need their separate spin-reply inspection; do not promote
    # those from this drain. Explicit cancellation invalidates the whole batch.
    if not cancel():
        completed=[c for c in validated.values() if c is not None and
                   c.get('trial_goal')=='pot' and c.get('outcome_checked')]
        search_trace.append(dict(completed_parallel_pots_retained=len(completed)))
        for checked in completed:
            record_choice(checked)
            if better(checked,best,utility):best=checked
    # Improve a checked pot only after the ordinary comparison is finished.
    # Keep that exact fallback if time expires or every nearby input fails.
    remaining=budget-(time.monotonic()-start)
    if (best is not None and best['trial_goal']=='pot' and best['number']!=8 and remaining>1.
            and best.get('outcome_checked') and best.get('checked_result') is not None):
        from position_refinement import candidates as refine_position
        variants,trace=refine_position(data,table,profile,best,candidates,
            budget=min(.15,remaining*.15),cancel=stop,exclude_trials=exclude_trials)
        trace['fallback_utility']=utility(best)
        tested+=trace['tested'];search_trace.append(dict(checked_position_refinement=trace))
        candidates.extend(variants)
        for candidate in sorted(variants,key=lambda c:upper_bound(c,utility),reverse=True):
            if stop() or utility(best)>=upper_bound(candidate,utility):break
            checked=validate(data,table,profile,candidate,budget=budget-(time.monotonic()-start),cancel=cancel)
            search_trace.append(dict(position_refinement_number=candidate['number'],power=candidate['power'],passed=bool(checked)))
            if checked:
                inspect_miss(checked)
                # utility applies maximum contingency penalty when unfinished;
                # the completed ordinary validation still remains usable.
                if better(checked,best,utility):best=checked
        trace['selected_utility']=utility(best)
    if best is not None:
        from strategy_decision import explain
        best.update(strategy_utility=utility(best),strategy_candidates=len(candidates)+expanded_count,
                    strategy_seconds=time.monotonic()-start,nominal_trials=tested,
                    search_trace=search_trace,
                    ranking_scope='checked pots preferred over safeties with found opponent pots; other choices use heuristic position and reply scores')
        best['decision_summary']=explain(best,search_trace)
        # Retain bounded, already checked alternatives for the browser's real
        # input pixels. Rechecking can expose a reply absent from the first
        # search; the winning nominal candidate must not erase its competitors.
        from attainable_selection import alternatives
        best['attainable_alternatives']=alternatives(best,checked_options)
        return best
    return dict(unavailable=True,reason='No strategic option passed the sampled outcome checks within the time limit.',
                nominal_trials=tested,strategy_candidates=len(candidates)+expanded_count,strategy_seconds=time.monotonic()-start,search_trace=search_trace)
