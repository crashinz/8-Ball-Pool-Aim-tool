"""Opponent route/escape coverage; threat scores are not probabilities."""
import math,time
from auto_target import allowed_numbers
from trajectory import pocket_routes,trace,unit,sub
from shot_physics import simulate


def kick_points(table,point):
    l,t,r,b=table.bounds
    reflect=(lambda p:(2*l-p[0],p[1]),lambda p:(2*r-p[0],p[1]),
             lambda p:(p[0],2*t-p[1]),lambda p:(p[0],2*b-p[1]))
    for f in reflect:yield f(point)
    for i,f in enumerate(reflect):
        for j,g in enumerate(reflect):
            if i!=j:yield f(g(point))


def route_quality(route,width):
    """Relative pot difficulty, never a probability of success."""
    return max(.05,1-route['cut']/90)/(1+route['distance']/width)/(1+route['banks']*.8)


def reply_score(pots,direct,kicks,width,*,version=4,contact_edges=True):
    threats=[route_quality(r,width) for r in pots]
    if version<4:
        return (max(threats,default=0)*100+sum(threats)*15+
                len(direct)*(12 if contact_edges else 2)+len({r['number'] for r in kicks})+
                (35 if contact_edges and direct else 0))
    # A single easy pot is more dangerous than several barely visible balls.
    # Contacts and extra routes break ties; they cannot swamp the best pot.
    return (max(threats,default=0)*200+min(10.,sum(threats)*3)+
            min(4.,len(direct)*.5)+min(1.,len({r['number'] for r in kicks})*.2)+
            (180. if any(r['number']==8 for r in pots) else 0.))


def geometry(table,cue,balls,group,potted,cancel=lambda:False,*,contact_edges=True,score_version=4):
    legal=allowed_numbers(group,set(potted)) if group in ('solids','stripes') else set()
    if not legal:return None
    pots=[];direct=[];kicks=[];aims=[];width=table.right-table.left;seen_kicks=set()
    for number,center in balls:
        if cancel():return None
        if number not in legal:continue
        obstacles=[(n,p) for n,p in balls if n!=number]
        for route in pocket_routes(table,cue,center,obstacles,max_banks=2,
                verified_positions=[cue]+[p for _,p in balls]):
            pots.append(dict(number=number,pocket=route.pocket,cut=route.cut,distance=route.distance,
                             banks=route.path.banks,aim=list(route.ghost)))
        path=trace(table,cue,unit(sub(center,cue)),balls,max_banks=0)
        if contact_edges:
            from direct_contacts import visible_aim
            contact=visible_aim(table,cue,number,center,balls)
        else:contact=center if path.end=='ball' and path.index==number else None
        if contact is not None:direct.append(number);aims.append((number,contact,0))
        for point in kick_points(table,center):
            if cancel():return None
            path=trace(table,cue,unit(sub(point,cue)),balls,max_banks=2)
            if path.end=='ball' and path.index==number and path.banks>0:
                key=(number,path.banks,round(point[0],8),round(point[1],8))
                if key in seen_kicks:continue
                seen_kicks.add(key)
                kicks.append(dict(number=number,banks=path.banks,aim=list(point)))
                aims.append((number,point,path.banks))
    pots.sort(key=lambda r:(r['banks'],r['cut'],r['distance'],r['number']))
    score=reply_score(pots,direct,kicks,width,version=score_version,contact_edges=contact_edges)
    best=max(pots,key=lambda r:route_quality(r,width)+(2 if r['number']==8 else 0),default=None)
    label='snooker attempt' if not direct else 'defensive leave'
    return dict(opponent_group=group,clear_pots=sum(r['banks']==0 for r in pots),
                bank_pots=sum(r['banks']>0 for r in pots),direct_contact_balls=direct,
                kick_contacts=kicks,easiest_reply=(best if score_version>=4 else pots[0] if pots else None),
                best_pot_quality=route_quality(best,width) if best else 0.,
                threat_score=score,routes=pots,contact_aims=aims,certified=False,
                defense_label=label,no_direct_contact=not direct,
                scope='geometric direct and two-rail bank/kick replies; spin needs separate simulation')


def spin_escapes(args,numbers,group,potted,*,budget=.25,node_limit=24,cancel=lambda:False):
    """Sample opponent spin escapes with explicit cue-stat assumptions.

    Finding none within this budget does not establish a snooker. The caller
    supplies the opponent profile; unknown cue stats must remain identified
    as an assumption in any displayed defense rating.
    """
    from search_physics import candidate_simulator
    propose=candidate_simulator(simulate)
    start=time.monotonic();tested=0;found=[];tested_targets=set();settings=set()
    stop=lambda:cancel() or tested>=node_limit or time.monotonic()-start>=budget
    balls=[(numbers[k],p) for k,p in args['balls']]
    options=geometry(args['table'],args['cue'],balls,group,potted,stop)
    if not options:return dict(tested=0,replies=[],complete=False,certified=False)
    legal=allowed_numbers(group,set(potted))
    base={k:v for k,v in args.items() if k!='input_source'}
    def report(complete):
        return dict(tested=tested,replies=found,complete=complete,certified=False,
                    tested_targets=sorted(tested_targets),tested_settings=[list(s) for s in sorted(settings)])
    from opponent_probe_order import trials
    for number,aim,power,(side,top) in trials(options,args['table'].right-args['table'].left):
        if stop():return report(False)
        result=propose(**dict(base,aim=aim,power=power,side=side,top=top));tested+=1
        tested_targets.add(number);settings.add((power,side,top))
        contacts=[e[1] for e in result.events if e[0]=='ball']
        if (not result.complete or result.geometry_limited or result.pocket_sensitive or
            numbers.get(result.first_hit) not in legal or 'cue' in result.pockets or
            any(numbers.get(k)==8 and numbers.get(result.first_hit)!=8 for k in result.pockets) or
            not contacts or not any(e[0] in ('rail','pocket') and e[1]>=min(contacts) for e in result.events)):continue
        found.append(dict(number=numbers[result.first_hit],power=power,spin=[side,top],
                          pots=[numbers[k] for k in result.pockets if numbers.get(k) in legal],
                          cue_leave=list(result.paths['cue'].points[-1])))
    return report(True)
