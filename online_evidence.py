"""Feed confirmed tab shots into the same independent review used by native play."""
import json
from pathlib import Path
from measurement_host import atomic_json


def save_attempt(folder,output,index,result):
    folder=Path(folder)
    if result.get('status')!='shot-launch-observed' or result.get('held'):
        raise ValueError('Only a confirmed released shot may enter the accuracy review')
    before=json.loads((folder/'before.json').read_bytes())
    plan=json.loads((folder/'plan.json').read_bytes())
    review=json.loads((folder/'release-review.json').read_bytes())
    value=dict(before=before,plan=plan,planned_at=before['at'],released_at=result['launch']['at'],
               measured_pull_check=review,transport='selected-tab-online',player=0)
    path=Path(output)/f'attempt-{index:03d}.json';atomic_json(path,value)
    return path
