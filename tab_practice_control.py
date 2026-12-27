"""Plan and review one background practice shot through the local companion.

No desktop input or window activation. Online input requires the separate
Player 1 authorization lane; practice remains restricted to practice mode.
"""
import copy,json,math,os,time
from pathlib import Path
from aim_input_geometry import AimInput
from spin_target_geometry import geometry
from trajectory import Table
from tab_shot_bridge import frame_key,shot_balls
from tab_probe_bridge import request_probe
from measurement_host import atomic_json

def read_current(root):
    # Windows can briefly deny a read during the host's atomic replacement.
    # Retry the read, never extend the measurement's freshness allowance.
    for attempt in range(6):
        try:s=json.loads((root/'current.json').read_text());break
        except (PermissionError,FileNotFoundError):
            if attempt==5:raise
            time.sleep(.02)
    if not 0<=time.time()-s['at']<.75:raise ValueError('Fresh measurement required')
    return s

def aiming_points(data,angle):
    """Attainable pixels in the selected tab, kept clear of every active ball."""
    c=data['controls'];g=c['geometry'];l=g['layout'];canvas=g['canvas']
    if canvas['canvasSize']!=[1154,768] or c['renderFrame']['matrix']!=[1,0,0,1,0,0]:
        raise ValueError('Unsupported input transform')
    geom=geometry((0,0,*l['viewport']),l,canvas)
    model=AimInput(geom,tuple(data['balls'][0]['position']))
    origin,inverse=model.transform
    def point(x,y):
        return (geom.frame_x+(geom.canvas_x+(origin[0]+x/inverse)/geom.width*int(geom.css_width))*geom.frame_scale,
                geom.frame_y+(geom.canvas_y+(geom.height-origin[1]-y/inverse)/geom.height*int(geom.css_height))*geom.frame_scale)
    # Table.bounds already subtracts the radius. Supply outer cloth bounds,
    # otherwise a cue near a cushion loses an extra radius of aiming space.
    left,top=point(-127,63.5);right,bottom=point(127,-63.5)
    radius=abs(point(3.800475,0)[0]-point(0,0)[0]);table=Table(left,top,right,bottom,radius)
    avoid=[point(*b['position']) for b in data['balls'] if b['state']==1]
    found=[]
    for _ in range(6):
        p=model.pixel(table,-angle,avoid=avoid,exclude=found)
        if p is None:break
        found.append(list(p))
    if not found:raise ValueError('No clear attainable aiming point')
    return found

def quantized_plan(data,prepared,table,profile,*,strategy=False,deadline=None,cancel=lambda:False):
    """Keep the intended goal at an attainable pixel before issuing input."""
    from practice_runner import check_release,check_outcome
    g=data['controls']['geometry'];l=g['layout'];c=g['canvas']
    model=AimInput(geometry((0,0,*l['viewport']),l,c),tuple(data['balls'][0]['position']))
    # Alternatives can carry a different nominal spin from the first choice.
    # Quantize each candidate before its outcome and ranking are checked.
    mapped_spin=geometry((0,0,*l['viewport']),l,c).target(prepared['spin'])
    prepared=dict(prepared,spin=mapped_spin['attainable'])
    try:points=aiming_points(data,prepared['angle'])
    except ValueError as error:
        if str(error)=='No clear attainable aiming point':return None
        raise
    candidates=points+[[p[0]+dx,p[1]+dy] for p in points[:2]
                       for dx,dy in ((0,-1),(0,1),(-1,0),(1,0))]
    strict=dict(prepared,allow_contact_fallback=False)
    for point in candidates:
        if cancel():raise InterruptedError('Background practice cancelled during planning')
        if deadline is not None and time.monotonic()>=deadline:break
        measured=copy.deepcopy(data);angle=model.angle(point)
        measured['controls'].update(angle=angle,power=prepared['power'],spin=prepared['spin'])
        result=(check_outcome if data.get('planningOnly') else check_release)(measured,table,profile,strict)
        if not result.get('accepted'):continue
        direction=[math.cos(angle),-math.sin(angle)];distance=math.dist(prepared['cue'],prepared['aim'])
        adapted=dict(prepared,nominal_angle=prepared['angle'],angle=angle,direction=direction,
                     aim=[prepared['cue'][i]+distance*direction[i] for i in (0,1)],
                     paths=result['paths'],events=result['events'],expected_pockets=result['predicted_pockets'],
                     position=result.get('position'),attainable_point=point,allow_contact_fallback=False)
        if strategy and adapted.get('trial_goal') in ('pot','defense'):
            from strategy_choice import validate
            checked=validate(data,table,profile,adapted,
                budget=max(0.,deadline-time.monotonic()) if deadline else 2.,cancel=cancel)
            if not checked:continue
            adapted=checked
            adapted['attainable_outcome_checked']=True
            from strategy_choice import utility
            from strategy_decision import explain
            adapted['strategy_utility']=utility(adapted)
            adapted['decision_summary']=explain(adapted,adapted.get('search_trace',[]))
        adapted.pop('checked_result',None)
        if adapted.get('trial_goal')=='break' and adapted.get('break_followup'):
            from break_followup import at_input
            adapted['break_followup']=at_input(measured,table,profile,
                deadline=min(deadline or time.monotonic()+1.,time.monotonic()+1.),cancel=cancel)
        if adapted.get('trial_goal')=='contact':
            adapted['contact_outcome_checked']=True
        return adapted,[point]
    return None


def prepare(data,group,budget=3.,spin=None,exclude_trials=(),*,strategy=False,cancel=lambda:False,online=False,search_state=None,controlled_inputs=False):
    from practice_runner import plan
    from search_physics import search_session
    from shot_physics import default_profile
    if data['controls']['opponentCue']['gameMode']!=(5 if online else 7):raise ValueError('Wrong table mode for input lane')
    if not strategy and spin is None and data['controls']['spin']!=[0,0]:raise ValueError('Specify the spin to use for a nonzero-spin scene')
    mapped=None
    if spin is not None or strategy:
        if data['controls'].get('tabInputBridge',0)<5:raise ValueError('Reload companion 0.10.29 for background spin')
        g=data['controls']['geometry'];l=g['layout']
        spin_geometry=geometry((0,0,*l['viewport']),l,g['canvas'])
        mapped=spin_geometry.target(spin or (0.,0.))
    wanted=mapped['attainable'] if mapped else [0.,0.]
    if group not in ('open','solids','stripes'):raise ValueError('Supply the active practice group')
    table=Table(0,0,254,127,3.800475);profile=default_profile()
    if controlled_inputs:
        from controller_input_margins import for_controller
        profile=for_controller(profile,data)
    state=search_state if search_state is not None else {}
    started=time.monotonic();excluded=list(exclude_trials)+state.setdefault('failed_inputs',[]);chosen=None
    deadline=started+budget
    from practice_break import break_setup,prepare as break_plan
    is_break=break_setup(data) is not None
    # Keep a usable contact exit even when a nominal pot/defense cannot be
    # reproduced at a browser pixel. Retries share the original turn clock.
    preferred_deadline=deadline-min(2.,budget) if strategy and not is_break else deadline
    with search_session() as search:
        if strategy and state.pop('retry_checked',False):
            from retained_input_plan import recover
            chosen=recover(data,group,profile,state,table,quantized_plan,
                deadline=min(deadline-.4,started+1.2),cancel=cancel,excluded=excluded)
        for _ in range(3):
            if chosen:break
            if cancel():raise InterruptedError('Background practice cancelled during planning')
            remaining=preferred_deadline-time.monotonic()
            if remaining<=0:break
            if is_break:
                prepared=break_plan(data,table,profile,budget=remaining,cancel=cancel,exclude_trials=excluded)
            elif strategy:
                from background_strategy import choose
                prepared=choose(data,table,profile,group,spin_geometry,
                    budget=max(0.,remaining-2.5),cancel=cancel,exclude_trials=excluded,fallback=False)
            else:
                prepared=plan(data,table,profile,group,spin=wanted,budget=remaining,cancel=cancel,exclude_trials=excluded)
            attempt=None
            if strategy and not is_break:
                attempt=dict(goal=prepared.get('trial_goal'),number=prepared.get('number'),
                    unavailable=bool(prepared.get('unavailable')),reason=prepared.get('reason'),
                    decision=prepared.get('decision_summary'),search_trace=prepared.get('search_trace',[]),
                    attainable=None)
                state.setdefault('strategy_attempts',[]).append(attempt)
                state['strategy_attempts']=state['strategy_attempts'][-8:]
            if prepared.get('unavailable'):break
            if strategy:
                mapped=spin_geometry.target(prepared['spin'])
                prepared=dict(prepared,spin=mapped['attainable'])
            if strategy and not is_break:
                from attainable_selection import select
                chosen=select(data,prepared,table,profile,quantized_plan,
                    deadline=preferred_deadline,secured_deadline=deadline,cancel=cancel)
            else:
                chosen=quantized_plan(data,prepared,table,profile,
                    deadline=preferred_deadline,cancel=cancel)
            if attempt is not None:attempt['attainable']=bool(chosen)
            if chosen:break
            failed={k:prepared[k] for k in ('target','angle','power','spin')}
            excluded.append(failed);state['failed_inputs'].append(failed)
        if not chosen and strategy and not is_break:
            from background_recovery import contact
            chosen=contact(data,table,profile,group,spin_geometry,deadline=deadline,
                cancel=cancel,excluded=excluded,state=state)
            if chosen:mapped=spin_geometry.target(chosen[0]['spin'])
    if not chosen:raise ValueError('No attainable shot retained its intended outcome within the search budget')
    prepared,points=chosen
    if prepared.get('trial_goal') in ('contact','defense'):
        from match_control import declared_pocket
        declaration=declared_pocket(data,group)
        if declaration is not None:prepared['pocket']=declaration
    prepared.update(planning_seconds=time.monotonic()-started,candidate_search=search.report())
    if prepared['power']==100 and data['controls'].get('tabInputVersion')!='0.10.30':
        raise ValueError('Reload companion 0.10.30 for the full-power planned break')
    shot=dict(angle=prepared['angle'],power=prepared['power'],points=points,
        balls=shot_balls(data),frame=frame_key(data['controls']['geometry']))
    if mapped:
        mapped=spin_geometry.target(prepared['spin'])
        if mapped['attainable']!=prepared['spin']:
            raise ValueError('Selected shot spin was not checked at an attainable setting')
        shot.update(spin=mapped['attainable'],spinPoint=mapped['point'])
    if strategy:
        from retained_input_plan import retain
        retain(state,data,group,profile,prepared)
    return prepared,shot,table,profile

def review(data,checked,shot,prepared,table,profile,*,online=False):
    from practice_runner import check_release
    from input_quantization import spin_matches
    spin=data['controls']['spin'];wanted=shot.get('spin',[0,0])
    if (shot_balls(data)!=shot['balls'] or frame_key(data['controls']['geometry'])!=shot['frame'] or
        data['controls']['angle']!=checked['angle'] or data['controls']['power']!=checked['power'] or
        spin!=checked.get('spin',spin) or
        not (spin_matches(wanted,spin) if online else math.dist(spin,wanted)<1e-6)):
        return dict(accepted=False,reason='Measured scene or inputs changed')
    from controller_input_margins import enabled
    from practice_runner import input_matches
    from controller_input_margins import aim_margin,KEY,PRECISE_POLICY,for_controller
    if enabled(profile) and profile.get(KEY)==PRECISE_POLICY and for_controller(profile,data)[KEY]!=PRECISE_POLICY:
        return dict(accepted=False,reason='Precise controller capability changed before release')
    if enabled(profile) and not input_matches(dict(shot,spin=wanted),data,angle_tolerance=aim_margin(profile)):
        return dict(accepted=False,reason='Measured inputs exceed the controller planning margins')
    return check_release(data,table,profile,prepared)

def run_once(group,output,root=None,authorize=None,spin=None,exclude_trials=(),*,strategy=False,cancel=lambda:False,on_plan=lambda _:None,on_input=lambda _:None,online=False,budget=None,prepared_input=None,search_state=None):
    root=Path(root or Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Engine Measurements')
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    before=read_current(root)
    atomic_json(output/'before.json',before)
    try:frame_key(before['controls']['geometry'])
    except (KeyError,TypeError):raise ValueError('Fresh practice geometry unavailable; no input sent') from None
    relocated=None
    if prepared_input is None and strategy and not (search_state or {}).get('skip_placement'):
        from background_cue_placement import wanted,attempt
        if wanted(before):
            started=time.monotonic()
            allocation=budget if budget is not None else 11.
            relocated=attempt(root,output,group,budget=allocation,cancel=cancel,
                authorize=authorize,online=online,on_plan=on_plan)
            budget=max(0.,allocation-(time.monotonic()-started))
            before=read_current(root)
            atomic_json(output/'before.json',before)
    if relocated is not None:
        from practice_runner import same_shot,same_input_view
        placed,prepared,shot,table,profile=relocated
        if not same_shot(placed,before) or not same_input_view(placed,before):
            raise ValueError('Placed scene changed before shot; no input sent')
    elif prepared_input is None:
        try:
            prepared,shot,table,profile=prepare(before,group,spin=spin,exclude_trials=exclude_trials,
                strategy=strategy,budget=budget if budget is not None else (11. if strategy else 3.),
                cancel=cancel,online=online,search_state=search_state,controlled_inputs=True)
        finally:
            if search_state is not None:atomic_json(output/'search-state.json',search_state)
    else:
        from practice_runner import same_shot,same_input_view
        from tab_practice_session import settled
        planned_before,prepared,shot,table,profile=prepared_input
        if (not settled(before,allow_spin=True,online=online) or
                before.get('planningOnly') or before['controls'].get('diagnosticOnly') or
                not same_shot(planned_before,before) or not same_input_view(planned_before,before)):
            raise ValueError('Called-pocket scene, cue or geometry changed; no input sent')
    atomic_json(output/'plan.json',prepared)
    on_plan(prepared)
    current=read_current(root)
    if cancel():raise InterruptedError('Background practice cancelled before input')
    try:current_frame=frame_key(current['controls']['geometry'])
    except (KeyError,TypeError):raise ValueError('Fresh practice geometry unavailable; no input sent') from None
    if current['session']!=before['session'] or shot_balls(current)!=shot['balls'] or current_frame!=shot['frame']:
        raise ValueError('Scene changed while planning; no input sent')
    if authorize is not None and not authorize(current):
        raise ValueError('Practice turn not confirmed after planning; no input sent')
    match=None
    if online:
        from tab_online_policy import context
        from match_control import required_pocket,pocket_confirmed,pocket_rules
        match=context(current,group)
        pocket=required_pocket(prepared,pocket_rules(current))
        if pocket is not None and not pocket_confirmed(current,pocket):raise ValueError('Required pocket is not confirmed; no input sent')
    request=request_probe(root,action='match-shot' if online else 'practice-shot',shot=shot,match=match);atomic_json(output/'request.json',request)
    aim_deadline=min(request.get('expires',0),request.get('issued',-17)+17);aim_attempts=0;aim_command=shot['angle'];aim_used=[]
    decided=set();checked_data=None;check_started=None;power_adjustment=None
    for _ in range(300):
        time.sleep(.1)
        try:
            status=json.loads((root/'Tab Input/status.json').read_text())
            if status.get('request',{}).get('id')==request['id'] and status.get('status')!='sent':
                from background_aim_retry import correction,publish
                report=status.get('result') or {}
                aim_used.extend(s['point'] for s in report.get('steps',[]) if s.get('kind')=='aim' and 'point' in s)
                adjusted=None
                try:
                    if report.get('reason')=='No supplied point attained the planned angle' and not cancel() and time.time()+3<aim_deadline:
                        fresh=read_current(root)
                        if authorize is None or authorize(fresh):
                            adjusted=correction(before,fresh,prepared,shot,report,aim_attempts,aim_command,aim_used)
                except (ValueError,KeyError,TypeError,OSError):pass
                if adjusted:
                    new_shot,new_angle=adjusted
                    try:
                        atomic_json(output/f'aim-attempt-{aim_attempts+1}.json',status)
                        new_request=publish(root,request,new_shot,aim_deadline,fresh)
                        aim_attempts+=1;shot=new_shot;aim_command=new_angle;request=new_request
                        atomic_json(output/'request.json',request)
                    except (ValueError,KeyError,TypeError,OSError) as error:
                        raise RuntimeError('Aim retry publication failed; inspect input state: '+str(error)) from error
                    decided=set();checked_data=None;check_started=None;power_adjustment=None
                    continue
                atomic_json(output/'result.json',status)
                try:atomic_json(output/'input-result-state.json',read_current(root))
                except (ValueError,OSError):pass
                return status
            data=read_current(root);r=(data.get('controls') or {}).get('tabInputProbe') or {}
            if r.get('requestId')==request['id']:on_input(data)
            if r.get('requestId')!=request['id'] or r.get('status')!='awaiting-release-check':continue
            checked=r['checked'];started=time.time()
            revision=checked.get('revision',0)
            if type(revision) is not int or not 0<=revision<=2 or revision in decided:continue
            try:
                from controller_input_policy import can_recheck
                if check_started is None:check_started=time.monotonic()
                # Bound when the revised measurement arrived. Reading the HUD
                # below can take a second; it must not turn an on-time input
                # normalization into a late one. Turn authority and fresh
                # measured-input simulation are still required afterward.
                observed_elapsed=time.monotonic()-check_started
                if authorize is not None and not authorize(data):
                    result=dict(accepted=False,reason='Practice turn not confirmed before release')
                # The host can first observe revision 1 when normalization
                # replaces revision 0 between snapshots. With no decision
                # issued yet this is the initial measured-input simulation,
                # not reuse of an earlier approval. Later changes still need
                # the shared small-change policy and monotonically newer ID.
                elif power_adjustment is not None and revision==1:
                    from held_power_recovery import corrected
                    target,issued_at=power_adjustment
                    if checked_data is None or not corrected(checked_data,data,checked,target,time.monotonic()-issued_at):
                        result=dict(accepted=False,reason='Held correction changed scene or did not approach planned power')
                    else:
                        check_started=time.monotonic()
                        result=review(data,checked,shot,prepared,table,profile,online=online)
                elif decided and (checked_data is None or revision<=max(decided) or
                        not can_recheck(prepared,checked_data,data,len(decided)-1,observed_elapsed)):
                    result=dict(accepted=False,reason='Held input cannot use a new physics check')
                else:result=review(data,checked,shot,prepared,table,profile,online=online)
            except (InterruptedError,ValueError,KeyError,TypeError) as e:result=dict(accepted=False,reason=str(e))
            atomic_json(output/'release-review.json',dict(result,seconds=time.time()-started))
            atomic_json(output/f'release-review-{revision}.json',dict(result,seconds=time.time()-started,checked=checked))
            now=time.time();decision=dict(id=request['id'],session=request['session'],issued=now,expires=now+1.5,
                angle=checked['angle'],power=checked['power'],allow=result.get('accepted') is True)
            if 'spin' in shot:decision['spin']=checked['spin']
            if 'revision' in checked:decision['revision']=revision
            try:stopped=bool(cancel())
            except InterruptedError:stopped=True
            if stopped:decision['allow']=False
            if not stopped and revision==0 and power_adjustment is None:
                from held_power_recovery import propose
                target=propose(data,checked,shot,prepared,table,profile,result,online=online)
                if target is not None:
                    decision['adjustPower']=target
                    power_adjustment=(target,time.monotonic())
                    atomic_json(output/'power-adjustment.json',dict(target=target,checked=checked,at=time.time()))
            atomic_json(root/'Tab Input/decision.json',decision);decided.add(revision)
            # The live sample may already contain normalized power while its
            # adapter report still describes the previous checked revision.
            # Preserve that revision's actual reported inputs as the baseline,
            # not the newer live value. This baseline never authorizes release:
            # the next revision still needs shared policy and fresh simulation.
            checked_data=copy.deepcopy(data)
            for field in ('angle','power','spin'):
                if field in checked:checked_data['controls'][field]=copy.deepcopy(checked[field])
        except (OSError,ValueError,KeyError):continue
    raise TimeoutError('Practice input result missing; inspect held state before any retry')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group',required=True,choices=['open','solids','stripes'])
    parser.add_argument('--output',required=True)
    parser.add_argument('--spin',type=float,nargs=2,default=None,metavar=('SIDE','TOP'))
    args=parser.parse_args();result=run_once(args.group,args.output,spin=args.spin)
    print(json.dumps(dict(status=result.get('status'),result=result.get('result')),indent=2))
