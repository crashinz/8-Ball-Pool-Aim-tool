"""Present the active background request through the native shot formatter."""
from types import SimpleNamespace as N
from practice_meter import state as native_state


def state(reading,now):
    phases={'preparing-shot':'prepare_spin','setting-spin':'spin_down',
            'confirming-aim':'verify_aim','pulling-shot':'pull','awaiting-release-check':'verify_release'}
    valid=isinstance(reading,dict) and 0<=now-reading.get('at',0)<1.5 and reading.get('phase') in phases
    if not valid:
        return dict(title='Automatic play',detail='No active shot target',status='Waiting for the controller\'s next plan',power=None,target=None)
    runner=N(running=True,phase=phases[reading['phase']],plan=reading['plan'],entry={})
    result=native_state(runner,reading['power'])
    result['title']=result['title'].replace('Practice','Automatic play',1)
    return result
