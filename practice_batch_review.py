"""Associate saved test intentions with measured launches, without fitting."""
import json
import math
import time
from pathlib import Path
from shot_review import review
from practice_runner import input_matches
from cue_attributes import launch_scale_check


def before_match_kind(before,record):
    if before['session']!=record['session'] or before.get('build')!=record.get('build'):return None
    a,b=before['balls'],record['launch']['balls']
    if len(a)!=len(b) or not all(all(x.get(k)==y.get(k) for k in
            ('address','index','number','state')) for x,y in zip(a,b)):return None
    active=[(x['position'],y['position']) for x,y in zip(a,b) if x['state']==1]
    if all(math.dist(x,y)<1e-8 for x,y in active):return 'exact'
    # Online getBallUpdate serializes cloth coordinates through function1391:
    # %lf with six decimals, truncated to six characters plus a minus sign.
    # This is a directional source-defined transform, not a distance tolerance.
    if (before.get('build')!='4.4.3_8602f' or
            before.get('controls',{}).get('opponentCue',{}).get('gameMode')!=5):return None
    def matches(x,y):
        return len(x)==len(y)==2 and all(math.isfinite(u) and math.isfinite(v) and abs(u)<=127 and
            (abs(u-v)<1e-8 or float(format(u,'.6f')[:6+(u<0)])==v) for u,v in zip(x,y))
    if all(matches(x,y) for x,y in active):return 'online-serialized'
    # A placed cue can touch another ball. Serializing the cue can introduce
    # an overlap, so setBallUpdates restores the later body at its deterministic
    # legal point. Reuse the source-derived ordered correction, never a wider
    # distance tolerance or observed endpoints to repair the input map.
    if not all(all(math.isfinite(v) and abs(v)<=127 for v in x) for x,_ in active):return None
    from network_rest import saved_layout,RADIUS
    saved=saved_layout([dict(point=x['position'],state=x['state'],radius=x.get('radius',RADIUS)) for x in a],
        lambda point:tuple(float(format(v,'.6f')[:6+(v<0)]) for v in point))
    if saved is not None and all(math.dist(x['point'],y['position'])<1e-8
            for x,y in zip(saved['balls'],b) if x['state']==1):return 'online-saved-layout'
    return None


def before_matches(before,record):
    return before_match_kind(before,record) is not None


def check(attempt,records):
    if 'released_at' not in attempt:
        return dict(status='not-shot',reason=attempt.get('interrupted','No release recorded'))
    matches=[(name,r) for name,r in records if -.3<=r['started']-attempt['released_at']<=3
             and before_matches(attempt['before'],r)]
    if len(matches)!=1:return dict(status='unconfirmed',match_count=len(matches),reason='No unique measured launch matches this test')
    name,record=matches[0];launch=record['launch']
    controls=dict(angle=launch['angle'],power=launch['force']/launch['maxStrength']*100,
                  spin=[v/launch['maxSpin'] for v in launch['scaledSpin']])
    actual=[b.get('number',a.get('number')) for a,b in zip(launch['balls'],record['settled'])
            if a['state']==1 and b['state']==4]
    physics=review(record)
    from practice_position import review as review_position
    position=review_position(attempt.get('measured_pull_check',{}).get('position') or
                             attempt['plan'].get('position'),record)
    from practice_defense import review as review_defense
    defense=review_defense(attempt.get('measured_pull_check',{}).get('defense') or attempt['plan'].get('defense'),record)
    from position_plan import review as review_plan
    position_plan=review_plan(attempt['plan'],record)
    cue_scales=launch_scale_check(attempt['before']['controls'],launch)
    requested_input_matched=input_matches(attempt['plan'],dict(controls=controls))
    return dict(status='reviewed',record=name,actual_inputs=controls,
                before_match=before_match_kind(attempt['before'],record),
                trial_goal=attempt['plan'].get('trial_goal','pot'),
                requested_input_matched=requested_input_matched,cue_scales=cue_scales,
                actual_launch_verified=requested_input_matched and cue_scales['matched'],
                intended_ball_potted=attempt['plan'].get('pot_number',attempt['plan']['number']) in actual,
                intended_first_ball=attempt['plan']['number'],intended_pot_ball=attempt['plan'].get('pot_number',attempt['plan']['number']),
                predicted_potted_numbers=sorted(map(int,attempt['plan']['expected_pockets'].keys())),
                actual_potted_numbers=actual,physics=physics,position=position,defense=defense,position_plan=position_plan,
                screen_alignment_verified=False,parameters_fitted=False)


def review_folder(folder,measurements):
    folder=Path(folder);attempts=[]
    for file in sorted(folder.glob('attempt-*.json')):
        attempts.append((file,json.loads(file.read_text())))
    records=[]
    if attempts:
        earliest=min(a['planned_at'] for _,a in attempts)-1
        for file in sorted(Path(measurements).glob('shot-*.json'),reverse=True):
            record=json.loads(file.read_text())
            if record['started']<earliest:break
            records.append((file.name,record))
    result={'attempts':[dict(attempt=file.name,**check(a,records)) for file,a in attempts]}
    from turn_audit import from_folder
    result['turn_audit']=from_folder(folder)
    (folder/'review.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def review_until_ready(folder,measurements,*,timeout=15.,cancel=lambda:False):
    """Allow late host publication without firing or requiring another shot.

    Retry only absent launches, never ambiguous matches. A file inventory change
    triggers a new review; idle polling does not repeatedly simulate old shots.
    """
    def inventory():
        return frozenset((p.name,p.stat().st_mtime_ns,p.stat().st_size)
                         for p in Path(measurements).glob('shot-*.json'))
    deadline=time.monotonic()+timeout
    seen=inventory()
    result=review_folder(folder,measurements)
    while any(a.get('status')=='unconfirmed' and a.get('match_count')==0
              for a in result.get('attempts',[])):
        if cancel() or time.monotonic()>=deadline:break
        time.sleep(min(.25,max(0.,deadline-time.monotonic())))
        if cancel():break
        current=inventory()
        if current!=seen:
            seen=current
            result=review_folder(folder,measurements)
    return result


if __name__=='__main__':
    import sys
    print(json.dumps(review_folder(*sys.argv[1:3]),indent=2))
