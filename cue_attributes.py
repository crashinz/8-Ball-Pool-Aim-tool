"""Separate the selected local cue from the opponent's displayed cue scales."""
from engine_reference import stat_multiplier


def effective_controls(controls):
    """Preserve original measurements and derive launch scales from owned stats.

    Legacy recordings keep their measured scales. An explicit failed new-reader
    result cannot silently reuse the known ambiguous display globals.
    """
    if 'selectedCue' not in controls:return dict(controls)
    cue=controls['selectedCue']
    if (not isinstance(cue,dict) or cue.get('status')!='owned-stats' or
            type(cue.get('id')) is not int or not 0<=cue['id']<=10000000 or
            any(type(cue.get(k)) is not int or not 0<=cue[k]<=13
                for k in ('force','spin','aim','time'))):
        raise ValueError('Selected game cue levels unavailable')
    original=controls.get('displayCueScales') or {k:controls[k] for k in ('maxStrength','maxSpin')}
    return dict(controls,displayCueScales=dict(original),cueStatsSource='selected-owned-cue',
                maxStrength=685.*stat_multiplier(cue['force'],'force'),
                maxSpin=(20./29.)*stat_multiplier(cue['spin'],'spin'))


def launch_scale_check(controls,launch):
    try:
        effective=effective_controls(controls)
        expected={k:effective[k] for k in ('maxStrength','maxSpin')}
        actual={k:launch[k] for k in expected}
        return dict(matched=expected==actual,expected=expected,actual=actual,
                    source=effective.get('cueStatsSource','legacy-display-scales'),
                    selected_cue=effective.get('selectedCue'))
    except (KeyError,TypeError,ValueError):
        return dict(matched=False,reason='Cue scales unavailable or invalid')


def identity(controls):
    current=effective_controls(controls)
    cue=current.get('selectedCue') or {}
    return current['maxStrength'],current['maxSpin'],cue.get('id')
