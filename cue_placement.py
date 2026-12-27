"""Measured ball-in-hand bounds and bounded legal placement search."""
import copy,math,time
from dataclasses import asdict
from auto_target import allowed_numbers
from exact_measurements import physics_args,project,numbered_map
from trajectory import unit,sub,trace
from shot_physics import simulate
from practice_position import prediction


def metadata(data):
    """Accept only the pinned reader layout verified in live practice transitions."""
    try:
        if data.get('build')!='4.4.3_8602f':return None
        cue=data['balls'][0];value=cue.get('placement')
        if value and value.get('schema')==1:return value
        raw=cue.get('placementDebug',{})
        if raw.get('offsets')!=[129,712,744] or type(raw.get('movable')) is not int or raw['movable'] not in (0,1):return None
        return dict(schema=1,movable=bool(raw['movable']),tableBounds=raw['rects'][0],respotBounds=raw['rects'][1])
    except (KeyError,TypeError,IndexError):return None


def bounds(data):
    """Inset the intersection of the engine's table and re-spot rectangles."""
    try:
        if data['status']!='stationary':return None
        balls=data['balls'];cue=balls[0];value=metadata(data);radius=cue['radius']
        if value is None:return None
        if (len(balls)!=16 or cue['number']!=0 or cue['state']!=1 or
                value.get('schema')!=1 or value.get('movable') is not True or
                not math.isfinite(radius) or abs(radius-3.800475)>1e-9):return None
        if any(b['state'] not in (1,4) or (b['state']==1 and
                (b['velocity']!=[0,0] or b.get('angular')!=[0,0,0])) for b in balls):return None
        rows=[value['tableBounds'],value['respotBounds']]
        if any(len(r)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>=1024 for v in r)
               or not 2*radius<r[2]<=512 or not 2*radius<r[3]<=512 for r in rows):return None
        inset=radius*1.025
        l=max(r[0] for r in rows)+inset;b=max(r[1] for r in rows)+inset
        r=min(row[0]+row[2] for row in rows)-inset;t=min(row[1]+row[3] for row in rows)-inset
        return (l,b,r,t) if l<r and b<t else None
    except (KeyError,TypeError,ValueError,IndexError):return None


def world(point,table):
    scale=254/(table.right-table.left)
    return ((point[0]-table.left)*scale-127,63.5-(point[1]-table.top)*scale)


def legal(data,point):
    area=bounds(data)
    if area is None or len(point)!=2 or not all(math.isfinite(v) for v in point):return False
    l,b,r,t=area
    return (l<=point[0]<=r and b<=point[1]<=t and all(
        math.dist(point,ball['position'])>=data['balls'][0]['radius']+ball['radius']+.025*ball['radius']
        for ball in data['balls'][1:] if ball['state']==1))


def candidates(data,table,group,*,cancel=lambda:False,contour=False):
    """Sample legal behind-contact positions and modest cut angles."""
    if bounds(data) is None or numbered_map(data,table) is None:return []
    gone={b['number'] for b in data['balls'] if b['state']==4}
    allowed=allowed_numbers(group,gone);balls=[(f"engine-{b['index']}",project(b,table)) for b in data['balls'][1:] if b['state']==1]
    radius=data['balls'][0]['radius']*(table.right-table.left)/254
    found=[];seen=set()
    for ball in data['balls'][1:]:
        if cancel():break
        if ball['state']!=1 or ball['number'] not in allowed:continue
        key=f"engine-{ball['index']}";center=project(ball,table)
        obstacles=[(k,p) for k,p in balls if k!=key]
        for pocket,end in enumerate(table.pockets):
            if cancel():break
            normal=unit(sub(end,center))
            path=trace(table,center,normal,obstacles,max_banks=0)
            if contour:
                # Rectangular rail approximations reject shallow corner
                # approaches before the measured jaw simulation can test them.
                # These seeds still require a nominal pot and full validation.
                if path.end=='ball':continue
            elif path.end!='pocket' or path.index!=pocket:continue
            ghost=tuple(center[i]-2*radius*normal[i] for i in (0,1));angle=math.atan2(normal[1],normal[0])
            for degrees in (0,-15,15,-30,30):
                if cancel():break
                direction=(math.cos(angle+math.radians(degrees)),math.sin(angle+math.radians(degrees)))
                for distance in (5,10,20,35):
                    point=tuple(ghost[i]-distance*radius*direction[i] for i in (0,1));position=world(point,table)
                    identity=(ball['number'],pocket,tuple(round(v,6) for v in position))
                    if identity in seen or not legal(data,position):continue
                    incoming=trace(table,point,direction,balls,max_banks=0)
                    if incoming.end!='ball' or incoming.index!=key:continue
                    seen.add(identity)
                    found.append(dict(number=ball['number'],target=key,pocket=pocket,cue=point,aim=ghost,
                        world=position,cut=abs(degrees),difficulty=abs(degrees)+distance*.1))
    # Give each ball/pocket an early trial, before dozens of nearby positions
    # for a single easy target consume the whole turn budget.
    from collections import defaultdict,deque
    groups=defaultdict(deque)
    for item in sorted(found,key=lambda p:(p['difficulty'],p['number'],p['pocket'])):
        groups[(item['number'],item['pocket'])].append(item)
    ordered=[]
    while groups:
        for key in list(groups):
            ordered.append(groups[key].popleft())
            if not groups[key]:del groups[key]
    return ordered


def search(data,table,profile,group,*,budget=3.,cancel=lambda:False):
    """Compare legal placements, then check the leading actual shot inputs."""
    started=time.monotonic();stop=lambda:cancel() or time.monotonic()-started>=budget
    if bounds(data) is None:return dict(unavailable=True,reason='Verified ball-in-hand placement bounds unavailable')
    try:args=physics_args(data,table,profile);args.pop('input_source')
    except (KeyError,TypeError,ValueError):return dict(unavailable=True,reason='Fresh cue controls unavailable')
    if args['guard_pockets']:return dict(unavailable=True,reason='Exact pocket contour unavailable')
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    gone={b['number'] for b in data['balls'] if b['state']==4};choices=[];tested=0
    from strategy_search import safe_pot
    allowed=allowed_numbers(group,gone)
    proposals=candidates(data,table,group,cancel=stop)
    if not proposals and not stop():
        proposals=candidates(data,table,group,cancel=stop,contour=True)
    for candidate in proposals:
        if stop() or time.monotonic()-started>budget*.55:break
        for power in (15.,25.,35.,50.):
            if stop() or time.monotonic()-started>budget*.55:break
            case=dict(args,cue=candidate['cue'],aim=candidate['aim'],power=power,side=0.,top=0.)
            result=propose(**case);tested+=1
            if not safe_pot(result,candidate['target'],numbers,allowed) or result.pockets[candidate['target']]!=candidate['pocket']:continue
            position=prediction(result,case,numbers,group,gone,candidate['number'])
            dx,dy=sub(candidate['aim'],candidate['cue'])
            proposal=dict(candidate,power=power,spin=[0.,0.],trial_goal='pot',group=group,
                angle=math.atan2(-dy,dx),direction=unit((dx,dy)),banks=result.paths[candidate['target']].banks,
                expected_pockets={str(numbers[k]):v for k,v in result.pockets.items()},
                paths={k:asdict(v) for k,v in result.paths.items()},events=result.events,position=position,
                strategy_base_rank=candidate['difficulty']+position['penalty'])
            choices.append(proposal)
    from strategy_choice import validate
    from strategy_choice import utility
    from strategy_priority import better
    fallback=None;checked_count=0
    for choice in sorted(choices,key=lambda c:c['strategy_base_rank']):
        if stop():break
        placed=copy.deepcopy(data);placed['balls'][0]['position']=list(choice['world'])
        checked=validate(placed,table,profile,choice,budget=max(0.,budget-(time.monotonic()-started)),cancel=cancel)
        if checked:
            checked_count+=1
            checked.pop('checked_result',None)
            value=dict(checked,placement=True,placement_bounds=bounds(data),tested=tested,
                        planning_seconds=time.monotonic()-started,
                        scope='bounded placement candidates with a checked first pot and sampled geometric next-shot accessibility')
            if fallback is None or better(value,fallback,utility):fallback=value
            # Do not stop at the first legal pot when its checked leaves
            # strand our cue. Use the remaining original allowance to seek
            # a placement retaining next-shot access, keeping the legal pot.
            if value['number']==8 or (value.get('position_plan') or {}).get('all_have_next'):
                break
    if fallback is not None and not cancel():
        return dict(fallback,placement_choices_checked=checked_count,
                    planning_seconds=time.monotonic()-started)
    return dict(unavailable=True,reason='No checked placement within the search budget',tested=tested)


def verify(before,after,point):
    """Replan from the measured new cue; never reuse an old predicted origin.

    Movable remains true after a placement drag, and clears only at shot launch.
    Zero power, unchanged objects and the measured endpoint confirm relocation.
    """
    try:
        if (before['session']!=after['session'] or not legal(before,point)
                or not legal(before,after['balls'][0]['position'])):return False
        # A resized table, new cue or rule change invalidates the transaction.
        from practice_runner import same_input_view
        if not same_input_view(before,after):return False
        from cue_attributes import identity as cue_identity
        if cue_identity(before['controls'])!=cue_identity(after['controls']):return False
        if len(before['balls'])!=16 or len(after['balls'])!=16:return False
        for index,(old,new) in enumerate(zip(before['balls'],after['balls'])):
            if (old['address'],old['number'],old['state'])!=(new['address'],new['number'],new['state']):return False
            # Captured balls keep sliding in the return tray after the cloth
            # is stationary. Only live object coordinates constrain placement;
            # identities and states must still match for every ball.
            if index and new['state']==1 and old['position']!=new['position']:return False
            if new['state']==1 and (new['velocity']!=[0,0] or new.get('angular')!=[0,0,0]):return False
        return (after['status']=='stationary' and after['controls']['power']==0 and
                metadata(after) is not None and
                # Drag endpoints are pixel-quantized. This only acknowledges
                # relocation; recheck must validate the actual origin before aim.
                math.dist(after['balls'][0]['position'],point)<=before['balls'][0]['radius']*.35)
    except (KeyError,TypeError,ValueError):return False


def recheck(data,table,profile,placed,*,budget=1.5,cancel=lambda:False):
    """Retain the searched placement shot only if its actual new origin passes."""
    from strategy_choice import validate
    candidate=copy.deepcopy(placed)
    for key in ('placement_search','placement','placed_scene','placed_player'):candidate.pop(key,None)
    cue=project(data['balls'][0],table);direction=unit(sub(candidate['aim'],cue))
    candidate.update(cue=cue,direction=direction,angle=math.atan2(-direction[1],direction[0]))
    start=time.monotonic();checked=validate(data,table,profile,candidate,budget=budget,cancel=cancel)
    if not checked:return dict(unavailable=True,reason='Actual placed shot did not pass input checks')
    result=checked.pop('checked_result');checked.update(paths={k:asdict(v) for k,v in result.paths.items()},
        events=result.events,planning_seconds=time.monotonic()-start)
    return checked
