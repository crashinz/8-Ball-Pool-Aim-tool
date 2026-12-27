"""Read-only replay checks of completed companion shots; no screen-error claim."""
import math
import numpy as np
from measurement_host import BUILD, MOTION_LIMIT, balls_valid, finite, vector, validate
from exact_measurements import level, pocket_model
from engine_reference import simulate_spin_trial
from shot_physics import default_profile
from trajectory import Table

REVIEW_VERSION=4


def online_saved_point(record,point):
    """4.4.3 online getBallUpdate/1391 format, within cloth and jaw coordinates.

    This is the source-defined saved representation, not a fitted tolerance.
    See calibration_evidence/v18194-sydney/coordinate-serialization.wat.
    """
    mode=record['launch'].get('cueContext',{}).get('opponentCue',{}).get('gameMode')
    if record.get('build')!=BUILD or type(mode) is not int or mode!=5:return None
    raw=(point[0]-127,63.5-point[1])
    from online_leave import serialize
    saved=serialize(raw)
    if saved is None:return None
    return (saved[0]+127,63.5-saved[1])


def path_distance(point,points):
    points=np.asarray(points,dtype=float)
    if len(points)==1:return float(np.linalg.norm(points[0]-point))
    start=points[:-1];delta=points[1:]-start
    size=np.einsum('ij,ij->i',delta,delta)
    fraction=np.divide(np.einsum('ij,ij->i',point-start,delta),size,
                       out=np.zeros_like(size),where=size>1e-20)
    closest=start+np.clip(fraction,0.,1.)[:,None]*delta
    return float(np.min(np.linalg.norm(closest-point,axis=1)))


def review(record):
    """Never label missing/truncated/respotted observations an accuracy pass."""
    try:return _review(record)
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError) as error:
        return dict(review_version=REVIEW_VERSION,status='unreviewable',reason=str(error),
                    screen_alignment_verified=False,parameters_fitted=False)


def _review(record):
    validate(dict(schema=record['schema'],build=record['build'],session=record['session'],
                  kind='launch',launch=record['launch']))
    launch=record['launch'];initial=launch['balls'];settled=record['settled']
    if not balls_valid(settled):raise ValueError('Invalid settled ball map')
    expected=[b['address'] for b in initial]
    if expected!=[b['address'] for b in settled]:raise ValueError('Table changed during the shot')
    if any(b['state'] not in (1,4) or (b['state']==1 and b['velocity']!=[0,0]) for b in initial+settled):
        raise ValueError('Shot has not reached a supported resting state')
    if any(b['state']==1 and b.get('angular')!=[0,0,0] for b in initial):
        raise ValueError('Residual ball rotation at launch needs a separate review')
    if initial[0]['state']!=1 or settled[0]['state']!=1:raise ValueError('Cue capture needs a separate review')
    if any(a['state']==4 and b['state']!=4 for a,b in zip(initial,settled)):
        raise ValueError('A ball was respotted')
    geometry=pocket_model(launch.get('tablePhysics'))
    if geometry is None:raise ValueError('Active pocket geometry was not measured')
    if not finite(record['started'],1e11) or not finite(record['finished'],1e11) or not 0<record['finished']-record['started']<180:
        raise ValueError('Invalid shot timestamps')
    samples=record.get('motionSamples',[])
    if not isinstance(samples,list) or len(samples)>MOTION_LIMIT or record.get('motionSampleLimitReached'):
        raise ValueError('Moving measurements are incomplete')
    previous=record['started'];observations=[]
    for sample in samples:
        at=sample['at'];balls=sample['balls']
        if not finite(at,1e11) or not previous<=at<=record['finished']:
            raise ValueError('Moving measurements are out of order')
        previous=at
        if not isinstance(balls,list) or len(balls)!=16:raise ValueError('Incomplete moving ball map')
        for i,ball in enumerate(balls):
            if (ball.get('index')!=i or ball.get('address')!=expected[i] or
                    type(ball.get('state')) is not int or ball['state'] not in range(5) or
                    not vector(ball.get('position'),2,1024) or not vector(ball.get('velocity'),2,2048)):
                raise ValueError('Invalid moving ball measurement')
            if i==0 and ball['state']!=1:raise ValueError('Cue captured or respotted; resting position is not the shot endpoint')
            if ball['state']==1 and ball['velocity']!=[0,0]:observations.append(ball)
    profile=dict(default_profile(),reference_model=True,
                 force=level(launch['maxStrength'],'force',685.),
                 spin=level(launch['maxSpin'],'spin',20/29))
    power=launch['force']/launch['maxStrength']*100
    if not 0<power<=100+1e-6:raise ValueError('Unsupported launch power')
    spin=[v/launch['maxSpin'] for v in launch['scaledSpin']]
    if math.hypot(*spin)>1+1e-6:raise ValueError('Unsupported launch spin')
    point=lambda b:(b['position'][0]+127,63.5-b['position'][1])
    cue=point(initial[0]);angle=launch['angle']
    aim=(cue[0]+1000*math.cos(angle),cue[1]-1000*math.sin(angle))
    table=Table(0,0,254,127,launch['radius'])
    model=simulate_spin_trial(table,cue,aim,[(b['index'],point(b)) for b in initial[1:] if b['state']==1],
                              profile,power,*spin,pocket_geometry=geometry,capture_motion=True)
    if not model.complete:raise ValueError('Calculated shot did not finish')
    observed_pots={b['index'] for a,b in zip(initial,settled) if a['state']==1 and b['state']==4}
    predicted_pots=set(model.pockets)
    # A scratch can already have reset to state 1 before sampling begins. Do
    # not use that reset as a cloth endpoint or silently count it as a match.
    if 'cue' in predicted_pots and settled[0]['position']==[0,0]:
        raise ValueError('Possible cue respot; capture transition needs a separate review')
    from online_rest import predict as saved_prediction
    corrected=saved_prediction(record,model,online_saved_point)
    endpoint_errors=[];saved_matches=[];corrected_errors=[]
    for ball in settled:
        if ball['state']!=1:continue
        key='cue' if ball['index']==0 else ball['index']
        path=model.paths.get(key)
        end=path.points[-1] if path else point(initial[ball['index']])
        endpoint_errors.append(math.dist(end,point(ball)))
        saved=online_saved_point(record,end)
        # An unmoved body can already retain its exact prior coordinates,
        # including a jaw position outside the nominal cloth rectangle.
        saved_matches.append(endpoint_errors[-1]<=1e-6 or (saved is not None and saved==point(ball)))
        if corrected is not None:
            predicted=corrected['balls'][ball['index']]['point']
            corrected_errors.append(math.dist(predicted,ball['position']))
    motion_errors=[];counts={}
    for ball in observations:
        key='cue' if ball['index']==0 else ball['index']
        path=model.paths.get(key)
        if path is None:
            motion_errors.append(math.inf)
        else:
            points=model.motion_traces[key]
            motion_errors.append(path_distance(np.asarray(point(ball)),points))
        counts[str(key)]=counts.get(str(key),0)+1
    endpoint_error=max(endpoint_errors,default=math.inf)
    motion_error=max(motion_errors,default=None)
    raw_endpoints_match=endpoint_error<=1e-6
    serialized_endpoints_match=bool(saved_matches) and all(saved_matches)
    corrected_error=max(corrected_errors,default=None)
    corrected_endpoints_match=corrected_error is not None and corrected_error<=1e-8
    matches=(observed_pots==predicted_pots and (raw_endpoints_match or serialized_endpoints_match or corrected_endpoints_match) and
             (motion_error is None or motion_error<=table.radius*.001))
    # JSON reports must remain finite even when a moving body is absent from
    # the prediction. The mismatch itself is retained explicitly.
    missing_path=motion_error is not None and not math.isfinite(motion_error)
    return dict(review_version=REVIEW_VERSION,build=BUILD,session=record['session'],
        started=record['started'],finished=record['finished'],status='matched' if matches else 'mismatch',
        scope='moving paths and endpoints' if observations else 'endpoints only',
        power=power,spin=spin,cue_stats=dict(force=profile['force'],spin=profile['spin']),
        maximum_endpoint_error_world=endpoint_error if math.isfinite(endpoint_error) else None,
        raw_endpoints_match=raw_endpoints_match,
        endpoint_comparison=('raw' if raw_endpoints_match else 'online-saved-format' if serialized_endpoints_match
                             else 'online-saved-correction' if corrected_endpoints_match else 'unmatched'),
        maximum_saved_endpoint_error_world=corrected_error,
        saved_position_corrections=corrected['corrections'] if corrected is not None else None,
        maximum_path_error_world=motion_error if not missing_path else None,
        moving_samples=len(observations),moving_samples_by_ball=counts,missing_predicted_path=missing_path,
        pocketed_ball_set_matches=observed_pots==predicted_pots,
        screen_alignment_verified=False,contact_order_verified=False,parameters_fitted=False)
