"""Use authenticated online opponent levels only for opponent reply trials."""
from engine_reference import BUILD


FALLBACK='active cue attributes; opponent cue unavailable or not an online match'


def profile_for_reply(data,active):
    from controller_input_margins import without_controller
    active=without_controller(active)
    cue=(data.get('controls') or {}).get('opponentCue')
    if (data.get('build')!=BUILD or not isinstance(cue,dict)
            or cue.get('status')!='observed-match-stats'
            or type(cue.get('gameMode')) is not int or cue['gameMode']!=5
            or type(cue.get('id')) is not int or not 0<=cue['id']<=10000000
            or any(type(cue.get(k)) is not int or not 0<=cue[k]<=13
                   for k in ('force','spin','aim','time'))):
        return dict(active),FALLBACK
    return dict(active,force=cue['force'],spin=cue['spin']), 'observed online opponent cue levels'
