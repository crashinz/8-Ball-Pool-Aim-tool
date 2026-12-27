"""Wider-input contingency probes; never replace ordinary pot validation."""
import math,time
from exact_measurements import physics_args
from shot_physics import simulate
from search_physics import candidate_simulator
from practice_runner import legal_contact
from practice_defense import prediction


MAX_PENALTY=8.


def assess(data,table,profile,candidate,*,budget=.15,cancel=lambda:False):
    """Inspect eight inputs outside the normal accepted power/aim envelope.

    Penalties are capped ranking units, not a miss probability. No successful
    probe can certify a pot, erase a failed ordinary sample, or prove safety.
    """
    started=time.monotonic();rows=[]
    report=lambda:dict(samples=rows,complete=False,misses=0,misses_hide_direct_contacts=False,
        penalty=max((r['penalty'] for r in rows),default=0.),
        seconds=time.monotonic()-started,certified=False,
        scope='eight wider aim/power contingencies outside accepted input margins; geometric opponent replies only, not miss probabilities')
    stop=lambda:cancel() or time.monotonic()-started>=budget
    if (stop() or not candidate.get('outcome_checked') or candidate.get('trial_goal')!='pot'
            or candidate.get('group') not in ('solids','stripes') or not candidate.get('checked_result')):return report()
    args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return report()
    from strategy_choice import input_cases
    from shot_goal import pot_key
    intended=pot_key(candidate)
    case=dict(args,aim=candidate['aim'],power=candidate['power'],side=candidate['spin'][0],top=candidate['spin'][1],spin_trial=True)
    cue=args['cue'];length=math.dist(cue,candidate['aim']);angle=math.atan2(candidate['aim'][1]-cue[1],candidate['aim'][0]-cue[0])
    if length<=0:return report()
    near=next(input_cases(case,candidate['checked_result']),None)
    if near is None:return report()
    margin=2*abs(math.remainder(math.atan2(near['aim'][1]-cue[1],near['aim'][0]-cue[0])-angle,2*math.pi))
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']};missing={b['number'] for b in data['balls'] if b['state']==4}
    friendly=set(range(1,8)) if candidate['group']=='solids' else set(range(9,16))
    propose=candidate_simulator(simulate)
    inputs=[(dp,da) for dp,da in ((-6,0),(6,0),(0,-margin),(0,margin),(-6,-margin),(-6,margin),(6,-margin),(6,margin))]
    for dp,da in inputs:
        if stop():break
        power=candidate['power']+dp
        # Do not duplicate a boundary input by clipping it, or silently claim
        # a complete comparison when the requested wider power is impossible.
        if not 0<power<=100:
            rows.append(dict(power=power,angle_offset=da,outcome='outside-power-range',penalty=0.,observed=False));continue
        aim=(cue[0]+length*math.cos(angle+da),cue[1]+length*math.sin(angle+da))
        trial=dict(case,aim=aim,power=power);result=propose(**trial)
        row=dict(power=power,angle_offset=da,penalty=0.,observed=True)
        if not result.complete or result.geometry_limited or result.pocket_sensitive:
            row.update(outcome='unresolved',observed=False)
        elif any(numbers.get(k)==8 and candidate['number']!=8 for k in result.pockets):
            row.update(outcome='early-eight',penalty=MAX_PENALTY)
        elif 'cue' in result.pockets or result.first_hit!=candidate['target'] or not legal_contact(result):
            row.update(outcome='foul',penalty=MAX_PENALTY)
        elif result.pockets.get(intended)==candidate['pocket']:
            row.update(outcome='intended-pot')
        elif intended in result.pockets:
            row.update(outcome='different-pocket',penalty=2.)
        elif any(numbers.get(k) in friendly for k in result.pockets):
            row.update(outcome='other-friendly-pot')
        else:
            reply=prediction(result,trial,numbers,candidate['group'],missing)
            if reply is None:row.update(outcome='unresolved',observed=False)
            else:
                row.update(outcome='miss',reply=reply,cue_leave=list(result.paths['cue'].points[-1]),
                    penalty=(min(6.,3.+reply['threat_score']/50) if reply['clear_pots'] else
                             2. if reply['direct_contact_balls'] else 0.))
        rows.append(row)
    value=report();value['complete']=len(rows)==8 and all(r['observed'] for r in rows)
    misses=[r for r in rows if r['outcome']=='miss']
    value['misses']=len(misses)
    value['misses_hide_direct_contacts']=bool(value['complete'] and misses and
        all(r['outcome'] in ('intended-pot','other-friendly-pot','miss') for r in rows) and
        all(not r['reply']['direct_contact_balls'] for r in misses))
    return value


def description(value):
    if not value or not value.get('samples'):return ''
    prefix='Extra-error check (outside the normal aim/power tolerance): '
    if not value.get('complete'):return prefix+'incomplete; no two-way safety claim.'
    if any(r['outcome'] in ('foul','early-eight') for r in value['samples']):
        return prefix+'a wider error can cause a foul or early eight. Stay within the aim and power guide.'
    if value.get('misses_hide_direct_contacts'):
        return prefix+'sampled misses hide direct hits. Bank, kick and spin escapes remain possible.'
    if value.get('misses'):
        return prefix+'sampled misses leave the opponent direct access; this is not a snooker.'
    if any(r['outcome']=='different-pocket' for r in value['samples']):
        return prefix+'a wider error can change the pocket.'
    return prefix+'the sampled wider inputs still pot a friendly ball. This is not a guarantee.'
