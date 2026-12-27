"""Bounded experimental shot planning. Does not send input or certify advice."""
import math
from input_quantization import spin_matches
import time
from dataclasses import asdict
from types import SimpleNamespace
from exact_measurements import physics_args, scene
from auto_target import allowed_numbers
from practice_routes import pot_routes
from trajectory import pocket_routes
from shot_physics import simulate
from practice_position import prediction as predict_position
from practice_defense import prediction as predict_defense
from practice_contact_inputs import AIM_TOLERANCE


def finished_rack(before,path=None,now=None):
    """Read terminal evidence only; hidden controls can never authorize input."""
    import json,os
    from pathlib import Path
    from measurement_host import LIMIT,balls_valid
    from engine_reference import BUILD
    now=time.time() if now is None else now
    path=Path(path or Path(os.environ.get('LOCALAPPDATA',''))/'8 Ball Pool Aim/Engine Measurements/current.json')
    try:
        with path.open('rb') as stream:raw=stream.read(LIMIT+1)
        if len(raw)>LIMIT:return None
        data=json.loads(raw)
        if (data.get('schema')!=1 or data.get('build')!=BUILD or data.get('session')!=before['session']
                or not 0<=now-data['at']<=.6 or data.get('status')!='stationary'
                or not balls_valid(data.get('balls'))):return None
        if any(a['address']!=b['address'] for a,b in zip(before['balls'],data['balls'])):return None
        if any(b['state'] not in (1,4) or (b['state']==1 and (b['velocity']!=[0,0] or b['angular']!=[0,0,0])) for b in data['balls']):return None
        if not any(a['number']==b['number']==8 and a['state']==1 and b['state']==4 for a,b in zip(before['balls'],data['balls'])):return None
        return data
    except (OSError,ValueError,TypeError,KeyError):return None


def identity(data):
    from cue_attributes import identity as cue_identity
    return scene(data),cue_identity(data['controls'])


def same_shot(before, after):
    return identity(before) == identity(after)


def input_matches(plan, data, angle_tolerance=AIM_TOLERANCE, power_tolerance=1.):
    controls=data['controls']
    delta=math.remainder(controls['angle']-plan['angle'], 2*math.pi)
    return (abs(delta)<=angle_tolerance and
            spin_matches(plan['spin'],controls['spin']) and
            abs(controls['power']-plan['power'])<=power_tolerance)


def aim_correction(prepared,data,attempts):
    """Bounded feedback before any pull; this never authorizes a release.

    Observed short-ray clicks can miss by 1.2--2.5 degrees. Correct that small
    discrepancy instead of discarding the shot. Large direction changes, power
    or spin changes still require a new plan; all release tolerances stay fixed.
    """
    controls=data['controls']
    delta=math.remainder(prepared['angle']-controls['angle'],2*math.pi)
    if (attempts<4 and abs(delta)<math.radians(3) and controls['power']==0
            and spin_matches(prepared['spin'],controls['spin'])):return delta
    return None


def attainable_plan(prepared,data):
    """Use a nearby measured practice angle; release still needs simulation.

    This does not relax normal advice or accept a miss as the intended pot.
    The requested prediction is kept separately by the caller, and the actual
    prediction is populated only by the final measured-pull check.
    """
    controls=data['controls']
    if (not prepared.get('experimental') or not prepared.get('allow_contact_fallback')
            or controls['power']!=0 or not spin_matches(prepared['spin'],controls['spin'])
            or abs(math.remainder(controls['angle']-prepared['angle'],2*math.pi))>.02):return None
    angle=controls['angle'];direction=[math.cos(angle),-math.sin(angle)]
    distance=math.dist(prepared['cue'],prepared['aim'])
    return dict(prepared,angle=angle,direction=direction,
                aim=[prepared['cue'][i]+distance*direction[i] for i in (0,1)],
                paths={},events=[],expected_pockets={},position=None,prediction_pending=True)


def same_input_view(before,after):
    """Ignore observation timestamps, never canvas/window geometry changes."""
    try:
        def key(data):
            geometry=data['controls']['geometry']
            return tuple(geometry[section][field] for section,fields in (
                ('canvas',('canvasRect','canvasSize','viewport','dpr')),
                ('layout',('rect','size','viewport','dpr'))) for field in fields)
        return key(before)==key(after) and before['controls']['tablePhysics']==after['controls']['tablePhysics']
    except (KeyError,TypeError):return False


def check_release(data,table,profile,prepared):
    """Predict the measured pull, not the nearby nominal requested inputs."""
    if data.get('planningOnly') or data.get('controls',{}).get('diagnosticOnly'):
        return dict(accepted=False,reason='Planning-only or hidden controls cannot authorize release')
    return check_outcome(data,table,profile,prepared)


def check_outcome(data,table,profile,prepared):
    """Simulate proposed inputs, including explicitly marked pocket planning.

    This function supplies a prediction only. Input release must continue using
    check_release, which rejects every hidden or planning-only observation.
    """
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return dict(accepted=False,reason='Pocket geometry unavailable')
    result=simulate(**args)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    from shot_goal import valid,pot_key,pot_number
    # Historical single-target measurements predate stored group metadata.
    # They retain their existing replay contract; multi-ball goals explicitly
    # require an assigned group in shot_goal.valid. Current planners supply it.
    legal=(allowed_numbers(prepared['group'],{b['number'] for b in data['balls'] if b['state']==4})
           if prepared.get('group') is not None else set(numbers.values()))
    if not valid(prepared,numbers,legal) and prepared.get('trial_goal') not in ('break','emergency_foul'):
        return dict(accepted=False,reason='First contact or pot identity is no longer legal')
    if prepared.get('trial_goal')=='emergency_foul':
        from emergency_foul import release_check
        return release_check(data,args,numbers,prepared,result)
    if prepared.get('trial_goal')=='break':
        from practice_break import break_setup,legal_break
        accepted=(break_setup(data) is not None and input_matches(prepared,data,power_tolerance=.1)
            and result.complete and not result.geometry_limited and result.first_hit==prepared['target']
            and legal_break(result) and 'cue' not in result.pockets
            and not any(numbers.get(k)==8 for k in result.pockets))
        return dict(accepted=bool(accepted),trial_goal='break',first_hit=result.first_hit,
            paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,position={},
            predicted_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
            reason='Measured full-power break verified' if accepted else 'Full-power break checks failed')
    defense=predict_defense(result,args,numbers,prepared.get('group'),
        {b['number'] for b in data['balls'] if b['state']==4}) if prepared.get('trial_goal')=='defense' else None
    defense_ok=(defense is not None and not result.pockets and
        defense['threat_score']<=prepared.get('defense',{}).get('threat_score',-1)+1e-6)
    accepted=(result.complete and not result.geometry_limited and not result.pocket_sensitive
              and result.first_hit==prepared['target']
              and (legal_contact(result) if prepared.get('trial_goal') in ('contact','defense') else
                   result.pockets.get(pot_key(prepared))==prepared['pocket'])
              and (prepared.get('trial_goal')!='defense' or defense_ok)
              and 'cue' not in result.pockets
              and not (prepared.get('trial_goal')=='contact' and any(numbers.get(k)==8 for k in result.pockets))
              and not any(numbers.get(k)==8 and prepared['number']!=8 for k in result.pockets))
    # A practice pot which becomes a measurable contact at the actual pull
    # need not waste the turn. Keep its nominal miss in the record, and never
    # promote this fallback to a promised pot or normal shot advice.
    contact_fallback=(prepared.get('allow_contact_fallback',False) and result.complete
        and not result.geometry_limited and result.first_hit==prepared['target']
        and legal_contact(result) and 'cue' not in result.pockets
        and not any(numbers.get(k)==8 for k in result.pockets))
    goal=prepared.get('trial_goal','pot') if accepted else 'contact'
    return dict(accepted=bool(accepted or contact_fallback),first_hit=result.first_hit,trial_goal=goal,
                defense=defense,
                paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,
                position=(predict_position(result,args,numbers,prepared['group'],
                    {b['number'] for b in data['balls'] if b['state']==4},pot_number(prepared))
                    if (accepted or contact_fallback) and prepared.get('group') else None),
                predicted_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
                reason=('Measured pull retains the intended trial' if accepted else
                        ('Measured pull retained as a contact experiment; defensive leave changed' if prepared.get('trial_goal')=='defense' else
                         'Measured pull retained as an experimental contact, not a promised pot') if contact_fallback else
                        'Measured pull changes the intended trial or scratch outcome'))


def legal_contact(result):
    """A contact experiment must still reach a rail/pocket after first contact."""
    contacts=[e[1] for e in result.events if e[0]=='ball']
    return bool(contacts and any(e[0] in ('rail','pocket') and e[1]>=min(contacts) for e in result.events))


def rejected_trial(target,angle,power,spin,previous):
    """Reject a failed input neighborhood, not every shot on the same ball."""
    return any(p['target']==target and abs(math.remainder(angle-p['angle'],2*math.pi))<.02
               and (p.get('aim_only') or (abs(power-p['power'])<=2 and math.dist(spin,p['spin'])<1e-6)) for p in previous)


def plan(data, table, profile, group, family='pots', spin=(0.,0.), budget=2., cancel=lambda:False,exclude_targets=(),_contact=False,exclude_trials=(),contact_start=0,retain_alternatives=False,route_cache=None):
    """Prefer a quick, reproducible trial over an unbounded best-shot search.

    This deliberately uses nominal outcomes. Sensitivity certification belongs
    to normal advice and is never granted by taking an experimental shot.
    """
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    started=time.monotonic()
    if family=='defense' and group=='open':
        result=plan(data,table,profile,group,'pots',spin,budget,cancel,exclude_targets,_contact,exclude_trials,contact_start,retain_alternatives,route_cache)
        result['requested_family']='defense'
        result['defense_note']='Open table: establish groups before ranking opponent replies'
        return result
    if family=='defense':_contact=True
    missing={b['number'] for b in data['balls'] if b['state']==4}
    legal=allowed_numbers(group,missing)
    if not legal:return {'unavailable':True,'reason':'Player group is unknown'}
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return {'unavailable':True,'reason':'Exact pocket geometry is unavailable'}
    width=table.right-table.left
    rows={f"engine-{b['index']}":b['number'] for b in data['balls']}
    candidates=[]
    # Reserve part of the same total budget for a contact experiment. A lack
    # of potting routes must not consume the turn's whole search allowance.
    preferred_budget=budget if _contact else budget*.6
    def fallback_trial(tested):
        remaining=budget-(time.monotonic()-started)
        if cancel() or _contact or remaining<=0:return None
        fallback=plan(data,table,profile,group,family,spin,remaining,cancel,exclude_targets,True,exclude_trials,route_cache=route_cache)
        if fallback.get('unavailable'):return None
        fallback.update(planning_seconds=time.monotonic()-started,tested=tested+fallback['tested'],
                        fallback_reason='No preferred pot; recording a legal contact experiment',requested_family=family)
        return fallback
    for key,center in args['balls']:
        if cancel() or time.monotonic()-started>=preferred_budget:break
        if rows[key] not in legal or (key in exclude_targets and not _contact):continue
        if _contact:
            # Direct contacts and one-cushion kicks give blocked layouts
            # useful experiments without requiring an object-pocket route.
            l,t,r,b=table.bounds
            points=[center,(2*l-center[0],center[1]),(2*r-center[0],center[1]),
                    (center[0],2*t-center[1]),(center[0],2*b-center[1])]
            for banks,point in enumerate(points):
                distance=math.dist(args['cue'],point)
                candidates.append((distance if banks==0 else distance+4*(table.right-table.left),key,SimpleNamespace(ghost=point,pocket=None,path=SimpleNamespace(banks=int(banks>0)))))
            if family=='defense':
                distance=math.dist(args['cue'],center)
                angle=math.atan2(center[1]-args['cue'][1],center[0]-args['cue'][0])
                span=math.asin(min(.99,2*table.radius/max(distance,1e-9)))
                for order,fraction in enumerate((-.55,.55,-.85,.85,-.25,.25)):
                    theta=angle+fraction*span
                    point=(args['cue'][0]+distance*math.cos(theta),args['cue'][1]+distance*math.sin(theta))
                    candidates.append((distance+(order+1)*width*.2,key,SimpleNamespace(ghost=point,pocket=None,path=SimpleNamespace(banks=0))))
            continue
        obstacles=[(k,c) for k,c in args['balls'] if k!=key]
        # In the endgame, shallow jaw approaches can pot ordinary balls too.
        # Keep early-rack coverage unchanged; every added seed still needs
        # a successful physics trial and the normal outcome/input checks.
        remaining=sum(rows[k] in legal for k,_ in args['balls'])
        route_finder=pot_routes if remaining<=3 else pocket_routes
        finder_args=(table,args['cue'],center,obstacles)
        finder_options=dict(max_banks=3,verified_positions=[c for _,c in args['balls']]+[args['cue']])
        routes=(route_cache.routes(route_finder,*finder_args,**finder_options) if route_cache is not None
                else route_finder(*finder_args,**finder_options))
        for route in routes:
            if family=='banks' and route.path.banks==0 and not getattr(route,'physical_seed',False):continue
            candidates.append((route.path.banks*50+route.cut,key,route))
        if family in ('spin','side','mixed'):
            # A controlled full-ball contact is useful spin data even when
            # no geometric pocket route exists. It still needs a legal exit.
            candidates.append((999,key,SimpleNamespace(ghost=center,pocket=None,path=SimpleNamespace(banks=0))))
    tested=0;fallback=None;best_pot=None;best_rank=math.inf;best_defense=None;defense_rank=math.inf
    pot_choices=[];defense_choices={}
    def finish_defense():
        selected=best_defense
        if retain_alternatives:
            from defense_alternatives import alternatives
            selected=dict(selected,alternative_defenses=alternatives(defense_choices,selected))
        selected.update(planning_seconds=time.monotonic()-started,tested=tested)
        return selected
    def finish_pot():
        from strategy_search import rank_plans
        remaining=max(0.,budget-(time.monotonic()-started))
        selected=rank_plans(args,rows,group,missing,pot_choices,budget=min(.6,remaining),cancel=cancel) or best_pot
        if retain_alternatives:
            # Preserve already simulated pockets for the strategic checker.
            # They remain nominal proposals, never checked recommendations.
            alternatives=[];seen={(selected['target'],selected['pocket'])}
            for candidate in sorted(pot_choices,key=lambda c:c['strategy_base_rank']):
                key=(candidate['target'],candidate['pocket'])
                if key in seen:continue
                seen.add(key);alternatives.append(dict(candidate))
                if len(alternatives)>=3:break
            selected=dict(selected,alternative_pots=alternatives)
        selected.update(planning_seconds=time.monotonic()-started,tested=tested)
        return selected
    if _contact:
        # Pocket jaws can deflect the initial cue path before it reaches an
        # object. Direct and mirrored target centers miss those legal exits.
        # Try directions around the open table center within the SAME budget.
        central=math.atan2(args['cue'][1]-(table.top+table.bottom)/2,
                           (table.left+table.right)/2-args['cue'][0])
        width=table.right-table.left
        offsets=[0]+[sign*step for step in range(2,181,2) for sign in (1,-1)]
        for order,degrees in enumerate(offsets):
            angle=central+math.radians(degrees)
            point=(args['cue'][0]+width*math.cos(angle),args['cue'][1]-width*math.sin(angle))
            candidates.append((2*width+order,None,SimpleNamespace(ghost=point,pocket=None,path=SimpleNamespace(banks=0))))
    contact_cursor=0
    from proposal_route_order import ordered as ordered_routes
    for _,key,route in ordered_routes(candidates,contact=_contact,final_eight=legal=={8}):
        from fine_aim import pixel_pointer_on_ray
        angle=math.atan2(args['cue'][1]-route.ghost[1],route.ghost[0]-args['cue'][0])
        # A sufficiently long ray can still be covered entirely by ball hit
        # areas. Reject it before changing spin or starting mouse input.
        if pixel_pointer_on_ray(table,args['cue'],-angle,avoid=[c for _,c in args['balls']]) is None:continue
        for power in ((20.,35.,10.,55.,75.) if family=='defense' else (35.,55.,75.,20.)):
            if _contact:
                contact_cursor+=1
                if contact_cursor<=contact_start:continue
            if rejected_trial(key,angle,power,spin,exclude_trials):continue
            if cancel():return {'unavailable':True,'reason':'Trial cancelled','tested':tested}
            if time.monotonic()-started>=preferred_budget:
                if best_defense:
                    return finish_defense()
                if best_pot:
                    return finish_pot()
                if fallback:fallback.update(planning_seconds=time.monotonic()-started,tested=tested)
                return fallback or fallback_trial(tested) or {'unavailable':True,'reason':'No measurable legal contact inside the planning budget','tested':tested,
                    **({'contact_cursor':contact_cursor-1,'contact_spin':list(spin)} if _contact else {})}
            trial=dict(args,aim=route.ghost,power=power,side=spin[0],top=spin[1])
            result=propose(**trial);tested+=1
            target=key if key is not None else result.first_hit
            # A nominal trial must still have a legal first hit and no scratch
            # or premature eight. Later legal contacts are useful test data.
            if (not result.complete or result.geometry_limited or (result.pocket_sensitive and not _contact) or
                    target is None or rows.get(target) not in legal or result.first_hit!=target or
                    'cue' in result.pockets or
                    any(rows.get(k)==8 and rows[target]!=8 for k in result.pockets)):continue
            if rejected_trial(target,angle,power,spin,exclude_trials):continue
            pot=route.pocket is not None and result.pockets.get(target)==route.pocket
            banks=result.paths[target].banks if pot else route.path.banks
            if family=='banks' and pot and banks==0:continue
            if not pot and (not (_contact or family in ('spin','side','mixed')) or not legal_contact(result)):continue
            if not pot:
                # The pull controller accepts up to one percentage point below
                # the request. A marginal rail contact at nominal power is not
                # enough: avoid preparing a trial that becomes a foul there.
                if cancel() or time.monotonic()-started>=preferred_budget:continue
                floor=propose(**dict(trial,power=power-1));tested+=1
                if (not floor.complete or floor.geometry_limited or floor.first_hit!=target
                        or not legal_contact(floor) or 'cue' in floor.pockets
                        or any(rows.get(k)==8 and rows[target]!=8 for k in floor.pockets)):continue
                if family!='defense':
                    from practice_contact_inputs import check
                    stable,count=check(trial,target,rows,propose,
                        lambda:cancel() or time.monotonic()-started>=preferred_budget)
                    tested+=count
                    if not stable:continue
            if family=='defense' and result.pockets:continue
            contacts=[e for e in result.events if e[0]=='ball']
            if family=='collisions' and not _contact and len(contacts)<2:continue
            dx,dy=route.ghost[0]-args['cue'][0],route.ghost[1]-args['cue'][1]
            candidate=dict(number=rows[target],target=target,pocket=route.pocket,power=power,spin=list(spin),
                        angle=math.atan2(-dy,dx),direction=[dx/math.hypot(dx,dy),dy/math.hypot(dx,dy)],
                        cue=list(args['cue']),aim=list(route.ghost),banks=banks,
                        expected_pockets={str(rows.get(k,k)):v for k,v in result.pockets.items()},
                        paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,planning_seconds=time.monotonic()-started,
                        tested=tested,experimental=True,uncertainty_certified=False,allow_contact_fallback=True,
                        group=group,trial_goal='pot' if pot else 'contact')
            if not pot:candidate['legal_power_floor']=power-1
            if not pot and family!='defense':candidate['contact_aim_margin']=AIM_TOLERANCE
            candidate['position']=predict_position(result,args,rows,group,missing,rows[target])
            if family=='defense':
                defense=predict_defense(result,args,rows,group,missing)
                if defense is None:continue
                candidate.update(trial_goal='defense',defense=defense)
                if retain_alternatives:
                    from defense_alternatives import retain
                    retain(defense_choices,candidate)
                # Current safety dominates; own next-shot accessibility only
                # breaks similar leaves. This is not a multi-turn game model.
                rank=defense['threat_score']+candidate['position']['penalty']*.01
                if rank<defense_rank:best_defense=candidate;defense_rank=rank
                continue
            if _contact:
                candidate['contact_cursor']=contact_cursor
                return candidate
            if pot:
                # Keep the search bounded; rank attainable pots by first-shot
                # difficulty and the remaining direct shot after all motion.
                rank=route.cut+banks*25+candidate['position']['penalty']
                candidate['strategy_base_rank']=rank
                pot_choices.append(candidate)
                if rank<best_rank:best_pot=candidate;best_rank=rank
                continue
            if fallback is None:fallback=candidate
    if cancel():return {'unavailable':True,'reason':'Trial cancelled','tested':tested}
    if best_defense:
        return finish_defense()
    if best_pot:
        return finish_pot()
    if fallback:fallback.update(planning_seconds=time.monotonic()-started,tested=tested)
    return fallback or fallback_trial(tested) or {'unavailable':True,'reason':'No measurable legal contact in the current layout','tested':tested}
