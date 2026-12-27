"""Bounded nominal continuation search; never a probability of running out."""
import math,time
from types import SimpleNamespace
from auto_target import allowed_numbers
from trajectory import pocket_routes
from shot_physics import simulate
from practice_routes import pot_routes


def continuation_routes(table,cue,target,obstacles,*,number,verified_positions,endgame=False,max_banks=1,contour_fallback=False):
    """Include shallow contour approaches to ordinary endgame balls as well.

    Seeds need a successful physics trial below. They are not made shots and
    must not displace an existing bank in the small continuation beam.
    """
    routes=pocket_routes(table,cue,target,obstacles,max_banks=max_banks,
                         verified_positions=verified_positions)
    if (number!=8 and (endgame or (contour_fallback and not routes))) or (number==8 and not routes):
        routes=pot_routes(table,cue,target,obstacles,max_banks=max_banks,
                          verified_positions=verified_positions)
    return routes


def settled(args,result,numbers,group,potted):
    """Every moved object participates, including secondary collisions."""
    captured=set(potted)|{numbers[k] for k in result.pockets if k in numbers}
    target=numbers.get(result.first_hit)
    if group=='open' and target in captured and target!=8:
        group='solids' if target<8 else 'stripes'
    from online_leave import points
    end=points(args,result)
    balls=[(k,end[k])
           for k,point in args['balls'] if k not in result.pockets]
    return dict(args,cue=end['cue'],balls=balls),group,captured


def safe_pot(result,target,numbers,legal,pot_target=None):
    pot_target=target if pot_target is None else pot_target
    return (result.complete and not result.geometry_limited and not result.pocket_sensitive
            and result.first_hit==target and numbers.get(target) in legal
            and numbers.get(pot_target) in legal and pot_target in result.pockets and 'cue' not in result.pockets
            and not any(numbers.get(k)==8 and numbers.get(target)!=8 for k in result.pockets))


def search(args,numbers,group,potted,*,budget=.4,depth=2,node_limit=60,width=3,
           spin_options=((0.,0.),),cancel=lambda:False,contour_routes=False,sampled_inputs=False,
           max_banks=1,power_options=(25.,45.,65.),first_success=False):
    """Beam search of actual simulated leaves with a fixed time/node budget.

    Returns the best verified nominal prefix even if time runs out. A beam
    can prune a better sequence, so completeness is never a best-play claim.
    Spin options must already be attainable for the caller's current control.
    """
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    started=time.monotonic();tested=0;limited=False;reference_checks=0
    base={k:v for k,v in args.items() if k not in ('input_source','legal_targets')}
    beam=[(base,group,set(potted),[],0.)];best=None;completed=0
    def expired():return cancel() or tested>=node_limit or time.monotonic()-started>=budget
    def reference(**case):
        nonlocal tested,reference_checks
        if expired():return None
        tested+=1;reference_checks+=1
        return simulate(**case)
    spins=[tuple(v) for v in spin_options if len(v)==2 and all(math.isfinite(x) for x in v)
           and math.hypot(*v)<=1.000001]
    levels=max(0,min(depth,7))
    for level in range(levels):
        children=[];stage_limited=False
        # Do not spend the entire allowance retuning the first pot while
        # claiming to compare next-shot position. Reserve nodes AND time for
        # later leaves, even if the first level has many powers/spin choices.
        remaining_levels=levels-level
        node_end=tested+max(1,(node_limit-tested)//remaining_levels)
        stage_end=time.monotonic()+max(0.,budget-(time.monotonic()-started))/remaining_levels
        def stage_expired():
            return expired() or tested>=node_end or time.monotonic()>=stage_end
        for branch,(state,active,captured,chain,cost) in enumerate(beam):
            if stage_expired():stage_limited=True;break
            # Share this level between its distinct predicted cue leaves.
            # The first cheap-but-dead-end leave must not use every node
            # retuning powers while the other beam members get no trial.
            branches_left=len(beam)-branch
            branch_end=time.monotonic()+max(0.,stage_end-time.monotonic())/branches_left
            branch_nodes=min(node_end,tested+max(10 if sampled_inputs else 1,
                                                (node_end-tested)//branches_left))
            branch_limited=False
            def branch_expired():
                return stage_expired() or tested>=branch_nodes or time.monotonic()>=branch_end
            legal=allowed_numbers(active,captured);routes=[]
            # The caller may explicitly request this wider probe on a
            # crowded table after ordinary opponent routes found nothing.
            # Reapplying the endgame-only condition here made that fallback
            # silently repeat the same empty search.
            endgame=contour_routes and sum(numbers.get(k) in legal for k,_ in state['balls'])<=3
            for key,center in state['balls']:
                if branch_expired():branch_limited=True;break
                if numbers.get(key) not in legal:continue
                obstacles=[(k,p) for k,p in state['balls'] if k!=key]
                for route in continuation_routes(state['table'],state['cue'],center,obstacles,number=numbers[key],
                        verified_positions=[state['cue']]+[p for _,p in state['balls']],endgame=endgame,max_banks=max_banks,
                        contour_fallback=contour_routes):
                    routes.append((route.path.banks*30+route.cut+route.distance/(state['table'].right-state['table'].left)*5,key,route))
            # Expand diverse target/pocket choices before spending time on
            # extra powers of the same route. This avoids a power-first bias.
            from continuation_order import routes as order_routes,inputs as order_inputs
            routes=order_routes(routes,width)
            for power,side,top in order_inputs(spins,power_options):
                for difficulty,key,route in routes:
                    if branch_expired():branch_limited=True;break
                    trial=dict(state,aim=route.ghost,power=power,side=side,top=top)
                    result=propose(**trial);tested+=1
                    if not safe_pot(result,key,numbers,legal):continue
                    if sampled_inputs:
                        from continuation_margin import check
                        result=check(trial,key,result.pockets[key],numbers,legal,reference,branch_expired,cancelled=cancel)
                        if result is None:continue
                    child,child_group,new_potted=settled(trial,result,numbers,active,captured)
                    won=numbers[key]==8
                    step=dict(number=numbers[key],pocket=result.pockets[key],power=power,
                              spin=[side,top],aim=list(route.ghost),cue=list(state['cue']),
                              leave=list(child['cue']),banks=result.paths[key].banks)
                    # Contour seeds have no known bank count before the
                    # simulation. Charge their real banks when comparing
                    # successful continuations, not the placeholder zero.
                    actual_difficulty=difficulty
                    if getattr(route,'physical_seed',False):
                        actual_difficulty+=30*result.paths[key].banks
                    sequence=chain+[step];total=cost+actual_difficulty
                    value=dict(sequence=sequence,pots=len(new_potted-set(potted)),rack_complete=won,
                               cost=total,depth=len(sequence))
                    # Existence probes across several uncertain first-shot
                    # leaves need one fully checked next pot per leaf, not
                    # repeated tuning of an already demonstrated next pot.
                    if first_success and sampled_inputs and levels==1:
                        return dict(value,tested=tested,reference_checks=reference_checks,
                            sampled_inputs=True,search_limited=True,completed_depth=0,
                            seconds=time.monotonic()-started,certified=False,
                            scope='first sampled-input next pot on this leave; alternatives not exhausted')
                    rank=(won,len(sequence),-total)
                    if best is None or rank>best[0]:best=(rank,value)
                    if not won:children.append((child,child_group,new_potted,sequence,total))
                if branch_limited:break
            stage_limited=stage_limited or branch_limited
        limited=limited or stage_limited
        if not stage_limited:completed=level+1
        if expired():limited=True;break
        if not children:break
        beam=sorted(children,key=lambda v:(-len(v[3]),v[4]))[:width]
    result=best[1] if best else dict(sequence=[],pots=0,rack_complete=False,cost=0.,depth=0)
    return dict(result,tested=tested,reference_checks=reference_checks,sampled_inputs=sampled_inputs,
                search_limited=limited,completed_depth=completed,
                seconds=time.monotonic()-started,certified=False,
                scope=('sampled aim/power/spin checks on each predicted leave; first-shot leave uncertainty not covered; replan after every observed shot'
                       if sampled_inputs else 'bounded nominal physics continuations; replan after every observed shot'))


def rank_plans(args,numbers,group,potted,plans,*,budget=.6,cancel=lambda:False):
    """Compare the next shots of a few already legal first-shot candidates."""
    if not plans:return None
    started=time.monotonic();best=min(plans,key=lambda p:p['strategy_base_rank'])
    ordered=sorted(plans,key=lambda p:p['strategy_base_rank'])
    contenders=[];seen=set()
    for candidate in ordered:
        identity=(candidate['target'],candidate.get('pot_target',candidate['target']),candidate['pocket'])
        if identity not in seen:contenders.append(candidate);seen.add(identity)
        if len(contenders)==3:break
    for candidate in ordered:
        if len(contenders)==3:break
        if not any(candidate is p for p in contenders):contenders.append(candidate)
    by_number={v:k for k,v in numbers.items()}
    ranked=[]
    for index,plan in enumerate(contenders):
        remaining=budget-(time.monotonic()-started)
        if cancel() or remaining<=0:break
        first=SimpleNamespace(first_hit=plan['target'],
            pockets={by_number[int(n)]:p for n,p in plan['expected_pockets'].items() if int(n) in by_number},
            paths={k:SimpleNamespace(points=v['points']) for k,v in plan['paths'].items()})
        child,active,captured=settled(args,first,numbers,group,potted)
        own=allowed_numbers(active,captured)
        remaining_own=sum(numbers[k] in own for k,p in child['balls'])
        depth=min(7,remaining_own+1) if remaining_own<=3 else 2
        continuation=search(child,numbers,active,captured,
            budget=remaining/(len(contenders)-index),depth=depth,node_limit=60,cancel=cancel,sampled_inputs=True)
        # First-shot difficulty still counts. The reward measures a found
        # sequence, never an assumed chance of success or an exhaustive search.
        value=plan['strategy_base_rank']-25*continuation['depth']+.05*continuation['cost']
        if continuation['rack_complete']:value-=500
        ranked.append((value,dict(plan,continuation=continuation,strategy_rank=value)))
    return min(ranked,key=lambda row:row[0])[1] if ranked else best
