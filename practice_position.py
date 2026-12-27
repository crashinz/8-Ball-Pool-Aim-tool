"""One-shot practice leave ranking and independently observed leave review.

Next-shot accessibility is geometric, not a certified pot or a win probability.
All moving object endpoints and pocketed balls participate in the next map.
"""
import math
from auto_target import allowed_numbers
from trajectory import Table,pocket_routes


def options(table,cue,balls,group,potted):
    legal=allowed_numbers(group,set(potted));found=[]
    for number,center in balls:
        if number not in legal:continue
        obstacles=[(n,p) for n,p in balls if n!=number]
        for route in pocket_routes(table,cue,center,obstacles,max_banks=0,
                verified_positions=[cue]+[p for _,p in balls]):
            found.append(dict(number=number,pocket=route.pocket,cut=route.cut,
                              distance=route.distance))
    return sorted(found,key=lambda r:(r['cut'],r['distance'],r['number'],r['pocket']))


def prediction(result,args,numbers,group,potted,target_number):
    table=args['table'];width=table.right-table.left;scale=254/width
    world=lambda p:[(p[0]-table.left)*scale,(p[1]-table.top)*scale]
    from online_leave import points
    end=points(args,result);cue=end['cue']
    captured=set(potted)|{numbers[k] for k in result.pockets if k in numbers}
    if group=='open' and target_number in captured and target_number!=8:
        group='solids' if target_number<8 else 'stripes'
    balls=[(numbers[k],end[k])
           for k,point in args['balls'] if k not in result.pockets]
    available=options(table,cue,balls,group,captured)
    won=8 in captured and target_number==8
    penalty=0 if won else (120 if not available else
            available[0]['cut']*.6+available[0]['distance']/width*10-min(len(available),3)*3)
    return dict(cue_world=world(cue),group=group,available=len(available),
                next_shot=available[0] if available else None,penalty=penalty,
                rack_complete=won,scope='geometric direct next-shot accessibility',certified=False)


def review(predicted,record):
    if not predicted:return None
    settled=record['settled'];cue=settled[0]
    if cue['state']!=1 or any(b['state'] not in (1,4) for b in settled):
        return dict(status='unavailable',reason='No settled cue leave')
    point=lambda b:[b['position'][0]+127,63.5-b['position'][1]]
    observed=point(cue);table=Table(0,0,254,127,record['launch']['radius'])
    balls=[(b['number'],point(b)) for b in settled[1:] if b['state']==1]
    potted={b['number'] for b in settled[1:] if b['state']==4}
    available=options(table,observed,balls,predicted['group'],potted)
    intended=predicted['next_shot']
    return dict(status='reviewed',predicted_cue_world=predicted['cue_world'],observed_cue_world=observed,
                cue_error_world=math.dist(predicted['cue_world'],observed),
                available=len(available),next_shot=available[0] if available else None,
                intended_next_route_available=bool(intended and any(
                    (r['number'],r['pocket'])==(intended['number'],intended['pocket']) for r in available)),
                scope=predicted['scope'],certified=False)
