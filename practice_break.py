"""Recognize an intact rack and prepare a measured full-power practice break."""
import math
import time
from dataclasses import asdict


def _packed_rack(data,*,forward_cue=False):
    """Require every identity and all five packed rows, never just 16 balls."""
    try:
        balls=data['balls']
        if len(balls)!=16 or {b['number'] for b in balls}!=set(range(16)):return None
        if any(b['state']!=1 or b['velocity']!=[0,0] or b['angular']!=[0,0,0] for b in balls):return None
        cue=next(b for b in balls if b['number']==0)
        r=cue['radius']
        if not 3.79<r<3.81 or any(abs(b['radius']-r)>1e-8 for b in balls):return None
        objects=sorted((b for b in balls if b['number']!=0),key=lambda b:b['position'][0])
        apex=objects[0];x,y=apex['position']
        # Pinned standard table: rack apex at the foot spot. Leave room for
        # tiny randomized packing offsets, not scattered or partially hit racks.
        if abs(x-63.5)>r*.3 or abs(y)>r*.3:return None
        # A legal break may touch either cushion. The old rounded 59-unit
        # limit rejected recorded opponent breaks at 59.699, losing open-table
        # history after a break pot. Use the actual standard-table clearance.
        # A missed opening turn can reset the cue exactly onto the centerline.
        # Keep the full packed-rack proof and permit that measured boundary.
        cue_x,cue_y=cue['position']
        limit=x-2*r-.0005 if forward_cue else .0005
        if not (-127+r-.0005<=cue_x<=limit and abs(cue_y)<=63.5-r+.0005):return None
        offset=0
        for column in range(5):
            row=sorted(objects[offset:offset+column+1],key=lambda b:b['position'][1]);offset+=column+1
            for i,b in enumerate(row):
                expected=(x+column*math.sqrt(3)*r,y+(i-column/2)*2*r)
                if math.dist(b['position'],expected)>r*.25:return None
        return apex
    except (KeyError,TypeError,ValueError,StopIteration):return None


def fresh_rack(data):
    """Strict opening/history recognition; forward cues do not reset a rack."""
    return _packed_rack(data)


def break_setup(data):
    """An intact rack can still be opened after a soft, non-contact break.

    This is shot preparation only. Keep new-rack and open-table history on
    fresh_rack so a forward cue cannot invent a new game or group assignment.
    """
    return fresh_rack(data) or _packed_rack(data,forward_cue=True)


def legal_break(result):
    if not result.first_hit:return False
    contacts=[e[1] for e in result.events if e[0]=='ball']
    if not contacts:return False
    first=min(contacts)
    rails={e[2] for e in result.events if e[0]=='rail' and e[1]>=first and e[2]!='cue'}
    return bool(any(k!='cue' for k in result.pockets) or len(rails)>=4)


def prepare(data,table,profile,*,budget=1.5,cancel=lambda:False,exclude_trials=()):
    from exact_measurements import physics_args,project
    from practice_runner import rejected_trial
    from shot_physics import simulate
    from search_physics import search_session,candidate_simulator
    started=time.monotonic();apex=break_setup(data)
    unavailable=dict(unavailable=True,reason='No verified full-power opening break')
    if apex is None or budget<=0:return unavailable
    if cancel():return dict(unavailable=True,reason='Break preparation cancelled')
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return unavailable
    target=f"engine-{apex['index']}";center=project(apex,table)
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    cue=args['cue'];seeds=[];tested=0
    def valid(result):
        return (result.complete and not result.geometry_limited and result.first_hit==target and
            legal_break(result) and 'cue' not in result.pockets and
            not any(numbers.get(k)==8 for k in result.pockets))
    # Leave time for an independent Python check of the nominal winner. The
    # measured-pull gate still checks actual inputs before any release.
    stop=lambda:cancel() or time.monotonic()-started>=max(0.,budget-.25)
    # Cover materially different cuts before refining near the center. A narrow
    # +/-0.35-radius fan missed legal potting breaks in a measured intact rack.
    # Keep the same deadline; any returned shot still needs the measured-pull
    # legality check before release, and a predicted pot is not a guarantee.
    with search_session() as session:
        propose=candidate_simulator(simulate)
        for fraction in (0.,-.6,.6,-1.1,1.1,-.15,.15,-.85,.85,-.35,.35,-1.35,1.35):
            if stop():break
            aim=(center[0],center[1]+fraction*table.radius)
            angle=math.atan2(cue[1]-aim[1],aim[0]-cue[0])
            if rejected_trial(target,angle,100.,(0.,0.),exclude_trials):continue
            result=propose(**dict(args,aim=aim,power=100.,side=0.,top=0.));tested+=1
            if valid(result):seeds.append(dict(angle=angle,aim=aim,result=result,samples=[]))
        for seed in seeds:
            for power in (100.,99.9):
                for offset in (0.,-.0015,.0015,-.00075,.00075):
                    if stop():break
                    if power==100. and offset==0.:result=seed['result']
                    else:
                        ray=seed['angle']+offset
                        aim=(cue[0]+254*math.cos(ray),cue[1]-254*math.sin(ray))
                        result=propose(**dict(args,aim=aim,power=power,side=0.,top=0.));tested+=1
                    seed['samples'].append(dict(power=power,offset=offset,legal=bool(valid(result)),pots=len(result.pockets)))
                if stop():break
            if stop():break
        stats=session.report()
    if cancel():return dict(unavailable=True,reason='Break preparation cancelled')
    from break_followup import compare,rank
    compare(seeds,args,numbers,deadline=started+budget-.25,cancel=cancel)
    for seed in sorted(seeds,key=rank,reverse=True):
        if cancel():return dict(unavailable=True,reason='Break preparation cancelled')
        if time.monotonic()-started>=budget:break
        result=simulate(**dict(args,aim=seed['aim'],power=100.,side=0.,top=0.));tested+=1
        if cancel():return dict(unavailable=True,reason='Break preparation cancelled')
        if not valid(result):continue
        angle=seed['angle']
        return dict(number=apex['number'],target=target,pocket=None,power=100.,spin=[0.,0.],
            angle=angle,direction=[math.cos(angle),-math.sin(angle)],cue=list(cue),
            aim=list(seed['aim']),banks=0,expected_pockets={str(numbers.get(k,k)):v for k,v in result.pockets.items()},
            paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,
            experimental=True,uncertainty_certified=False,allow_contact_fallback=False,
            group='open',trial_goal='break',position={},planning_seconds=time.monotonic()-started,tested=tested,
            break_samples=seed['samples'],candidate_search=stats,
            break_followup=seed.get('followup'))
    return unavailable


def consistency_rank(seed):
    """Promote only complete, legal samples; partial probes prove no margin."""
    samples=seed['samples'];nominal=len(seed['result'].pockets)
    if len(samples)!=10 or not all(s['legal'] for s in samples):
        return (0,0,0,0,nominal)
    return (1,sum(s['pots']>0 for s in samples),min(s['pots'] for s in samples),
        sum(s['pots'] for s in samples)/10,nominal)
