"""Confirm scene exit independently of missing controls or an unreadable HUD."""
from exact_measurements import read_rack_identity_status
from match_control import rack_identity


def exited(runner,now):
    before=getattr(runner,'before',None) or getattr(runner,'match_anchor',None)
    if before is None:return False
    data,_=read_rack_identity_status()
    if (data is None or data.get('sceneStatus')!='exited' or
            (data.get('controls') is not None and not
             (data['controls'].get('diagnosticOnly') is True and data['controls'].get('visible')==0)) or
            data.get('controlStatus')!='no-visible-control' or
            rack_identity(data)!=rack_identity(before)):
        runner.scene_exit_sample=None
        return False
    previous=getattr(runner,'scene_exit_sample',None)
    sample=(data['at'],now,rack_identity(data))
    if previous is None or previous[2]!=sample[2] or not 0<=now-previous[1]<=1.:
        runner.scene_exit_sample=sample
        return False
    # Re-reading one cached file is not independent confirmation. Both frames
    # already passed the reader's600-ms capture-age and numbered-rack gates.
    return .1<=data['at']-previous[0]<=1. and now>=previous[1]
