"""Sample the enforced controller inputs without changing manual advice.

These are sampled sensitivity cases, not success probabilities or exhaustive
interval proofs. Actual observed inputs still need an independent release check.
The marker is local planning context and must never be saved as cue calibration.
"""
import math
from practice_contact_inputs import AIM_TOLERANCE

KEY = '_controller_input_margins'
POLICY = 'measured-tab-v1'
PRECISE_POLICY = 'measured-tab-aim-v2'
PRECISE_AIM = .0002
POWER_MARGIN = 1.
SPIN_MARGIN = .000101  # Four-decimal readback plus floating comparison allowance.


def enabled(profile):
    return isinstance(profile,dict) and profile.get(KEY) in (POLICY,PRECISE_POLICY)


def for_controller(profile, data=None):
    controls=(data or {}).get('controls') or {}
    precise=(controls.get('tabInputBuild') in ('0.10.56','0.10.57') and
             controls.get('tabAimTolerance')==PRECISE_AIM)
    return dict(profile, **{KEY: PRECISE_POLICY if precise else POLICY})


def aim_margin(profile):
    return PRECISE_AIM if enabled(profile) and profile[KEY]==PRECISE_POLICY else AIM_TOLERANCE


def without_controller(profile):
    return {k: v for k, v in profile.items() if k != KEY}


def power_margin(profile):
    return POWER_MARGIN if enabled(profile) else 3.


def spin_neighbors(profile, side, top):
    if not enabled(profile):
        from spin_route_power import spin_neighbors as manual_neighbors
        yield from manual_neighbors(side, top)
    elif side or top:
        for dx, dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
            x, y = side + dx * SPIN_MARGIN, top + dy * SPIN_MARGIN
            length = max(1., math.hypot(x, y))
            yield x / length, y / length


def description(profile, side, top):
    if enabled(profile):
        return dict(input_policy=profile[KEY], power_margin=POWER_MARGIN,
                    aim_input_margin=aim_margin(profile),
                    spin_input_margin=SPIN_MARGIN if side or top else 0.,
                    uncertainty_scope='Exact coordinates; sampled enforced controller aim/power and decimal spin readback; measured release must be rechecked')
    return dict(input_policy='manual-guide', power_margin=3.,
                spin_input_margin=1/35 if side or top else 0.,
                uncertainty_scope='exact ball/contour coordinates; sampled practice and green-guide aim tolerance, power and spin inputs')
