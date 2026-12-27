"""Provisional Bearpaw fit from four recorded rolls; failed the independent 60 percent check."""
import copy

FITTED = {'roll_drag': 0.033510723302335635, 'slide_drag': 0.41131399626783477, 'cushion': 0.7745168192324272, 'cushion_roll': 0.6153386469077508, 'cushion_tangent': 0.14423610729469138, 'speed_curve': [[0, 0], [25.273141515435622, 0.33814943578653445], [49.90613604662537, 0.8855117196626406], [75.05740093929757, 1.2359611835722748], [100.0, 2.665471540037862]], 'curve_force': 3, 'recorded_trial': True, 'validation_failed': True, 'speed_scale': 1.0, 'samples': 0}

def trial_profile(original):
    if (original.get('force'),original.get('spin'))!=(3,5):
        raise ValueError('This recorded trial is for Bearpaw Force 3 / Spin 5 only.')
    result=copy.deepcopy(original)
    result.update(copy.deepcopy(FITTED))
    result['name']='Bearpaw - recorded trial'
    return result


# Fixed retrospective candidate. Full power, spin and ball impacts have not
# passed an independent check. The UI restricts this model to clear rolls.
CUSHION_TRIAL = dict(roll_drag=.042686420202224414,slide_drag=.7706160686558542,
    cushion=.8056506941597912,cushion_roll=.4779398406065968,
    cushion_roll_tangent=.9997339503049665,cushion_tangent=.2310992368664788,
    cushion_friction=.3048365210837278,side_decay=.46263628148436264,
    cushion_model='september26',speed_scale=1.,samples=0,curve_force=3,
    recorded_trial=True,validation_failed=False,
    speed_curve=[[0,0],[25,.35356100332045587],
                 [59.61538461538461,1.0156405270301974],[75,1.3681854166238987],
                 [84.61538461538461,1.9106950649237826],[100,2.6749730908932955]])


def migrate_cushion_trial(original):
    """Replace only the identified failed Bearpaw fit, preserving user setup."""
    result=copy.deepcopy(original)
    if (original.get('validation_failed') and original.get('recorded_trial')
            and original.get('name','').startswith('Bearpaw')
            and (original.get('force'),original.get('spin'))==(3,5)
            and all(original.get(k)==FITTED[k] for k in
                    ('roll_drag','slide_drag','cushion','speed_curve','speed_scale'))):
        result.update(copy.deepcopy(CUSHION_TRIAL))
        result['name']='Bearpaw - clear-roll trial'
    return result


def migrate_fractional_power(original):
    """Convert only the identified unmodified Bearpaw trial's power units.

    All launch speeds, drag and collision values stay fixed. Keep historic
    constants intact so their archived comparisons remain reproducible.
    """
    from cue_stick import BEARPAW_VISUAL_SPAN
    result=copy.deepcopy(original)
    if (original.get('name','').startswith('Bearpaw')
            and (original.get('force'),original.get('spin'))==(3,5)
            and ('visual_pull_span' not in original or original.get('visual_pull_span') in (104/660.,105/660.))
            and original.get('pull_span')==.39506128780733013
            and all(original.get(k)==v for k,v in CUSHION_TRIAL.items())):
        full=BEARPAW_VISUAL_SPAN*660
        curve=[[p*104/full,speed] for p,speed in original['speed_curve']]
        a,b=curve[-2:]
        # Profile schema requires 100%; extend the existing final line.
        # Full-power stopping estimates remain outside the accepted range.
        curve.append([100.,b[1]+(100-b[0])*(b[1]-a[1])/(b[0]-a[0])])
        result['speed_curve']=curve
        result['visual_pull_span']=BEARPAW_VISUAL_SPAN
    return result


# Full-path fit on nine older clear-roll shots; checked on two later recordings.
# The original launch curve and cloth friction are deliberately unchanged.
REBOUND_TRIAL = dict(cushion=.8324098340908885,cushion_roll=.16560699062464754,
    cushion_tangent=.2167747669344439,cushion_roll_tangent=.9990128924717416,
    cushion_friction=.1239973727361635,side_decay=.6127513673935793,
    cushion_normal_in=.40852853862558586,cushion_normal_out=.5115581558682566)


def migrate_rebound_trial(original):
    """Update only the exact unmodified Bearpaw 1.8.37 calibration."""
    result=copy.deepcopy(original)
    reference=migrate_fractional_power(dict(CUSHION_TRIAL,name='Bearpaw',force=3,spin=5,
        pull_span=.39506128780733013))
    if (isinstance(original,dict) and original.get('name','').startswith('Bearpaw')
            and (original.get('force'),original.get('spin'))==(3,5)
            and not any(k in original for k in ('cushion_normal_in','cushion_normal_out'))
            and all(original.get(k)==reference[k] for k in (*CUSHION_TRIAL,'pull_span','visual_pull_span'))):
        result.update(REBOUND_TRIAL)
    return result
