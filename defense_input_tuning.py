"""Compare power and axial spin on an existing safety contact ray."""
import time
from dataclasses import asdict
from exact_measurements import physics_args
from search_physics import candidate_simulator
from shot_physics import simulate
from practice_runner import legal_contact
from practice_defense import prediction
from practice_position import prediction as position
from spin_target_geometry import geometry


def tune(data,table,profile,seed,*,budget,cancel):
    if budget<=0 or cancel() or not seed.get('aim') or not (data.get('controls') or {}).get('geometry') or seed.get('group') not in ('solids','stripes'):return [],0
    start=time.monotonic();args=physics_args(data,table,profile);args.pop('input_source')
    if args['guard_pockets']:return [],0
    g=data['controls']['geometry'];l=g['layout'];mapping=geometry((0,0,*l['viewport']),l,g['canvas'])
    axial=[tuple(mapping.target((0.,sign*.6))['attainable']) for sign in (1,-1)]
    spins=list(dict.fromkeys([tuple(seed['spin']),(0.,0.),*axial]))
    powers=list(dict.fromkeys([seed['power'],max(5.,seed['power']-10),min(95.,seed['power']+10)]))
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']};missing={b['number'] for b in data['balls'] if b['state']==4}
    propose=candidate_simulator(simulate);found=[];tested=0
    for spin in spins:
        for power in powers:
            if cancel() or time.monotonic()-start>=budget:return found,tested
            if spin==tuple(seed['spin']) and power==seed['power']:continue
            r=propose(**dict(args,aim=seed['aim'],power=power,side=spin[0],top=spin[1]));tested+=1
            if not r.complete or r.geometry_limited or r.pocket_sensitive or r.pockets or r.first_hit!=seed['target'] or not legal_contact(r):continue
            d=prediction(r,args,numbers,seed['group'],missing)
            if d is None or d['threat_score']>=seed['defense']['threat_score']:continue
            found.append(dict(seed,power=power,spin=list(spin),defense=d,
                position=position(r,args,numbers,seed['group'],missing,seed['number']),continuation=None,
                expected_pockets={},paths={str(k):asdict(v) for k,v in r.paths.items()},events=r.events,
                outcome_checked=False,uncertainty_certified=False,broadened_defense=True,input_tuned_defense=True))
    return found,tested
