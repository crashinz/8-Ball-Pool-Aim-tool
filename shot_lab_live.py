"""One explicit shot test on a matching ordinary practice table."""
import copy,json,math,os,time
from pathlib import Path
from shot_lab import validate,matches_practice

def prepare(s,data,group,cancel=lambda:False):
    from tab_practice_control import quantized_plan
    from spin_target_geometry import geometry
    from tab_shot_bridge import frame_key,shot_balls
    from exact_measurements import physics_args
    from shot_physics import simulate,default_profile
    from trajectory import Table
    from auto_target import allowed_numbers
    s=validate(s)
    if not matches_practice(s,data):raise ValueError('Live practice balls, cue levels and pockets must match this setup first')
    allowed=allowed_numbers(group,{b['number'] for b in data['balls'] if b['state']==4})
    if s['first'] not in allowed or s['target'] not in allowed:raise ValueError('The selected balls are not legal for the active practice player')
    measured=copy.deepcopy(data);g=data['controls']['geometry'];l=g['layout']
    mapping=geometry((0,0,*l['viewport']),l,g['canvas']);spin=mapping.target(s['spin'])
    measured['controls'].update(angle=-math.radians(s['angle']),power=s['power'],spin=spin['attainable'])
    table=Table(0,0,254,127,3.800475);profile=default_profile();args=physics_args(measured,table,profile);args.pop('input_source')
    if cancel():raise InterruptedError('Shot test stopped')
    result=simulate(**args);target=next(b for b in data['balls'] if b['number']==s['first']);key='engine-'+str(target['index'])
    pot_target=next(b for b in data['balls'] if b['number']==s['target']);pot_key='engine-'+str(pot_target['index'])
    if result.first_hit!=key:raise ValueError('Simulation does not hit the selected first ball; adjust the angle')
    cue=args['cue'];aim=args['aim'];pocket=result.pockets.get(pot_key)
    candidate=dict(number=s['first'],target=key,angle=measured['controls']['angle'],power=s['power'],spin=spin['attainable'],
        group=group,trial_goal='pot' if pocket is not None else 'contact',pocket=pocket,cue=cue,aim=aim,banks=0,
        direction=[math.cos(measured['controls']['angle']),-math.sin(measured['controls']['angle'])],
        expected_pockets={},allow_contact_fallback=False,test_scope='Explicit practice experiment; not certified advice')
    if pocket is not None and pot_key!=key:candidate.update(pot_target=pot_key,pot_number=s['target'])
    chosen=quantized_plan(data,candidate,table,profile,deadline=time.monotonic()+3,cancel=cancel)
    if not chosen:raise ValueError('No attainable legal trial retained this setup; no input sent')
    plan,points=chosen
    shot=dict(angle=plan['angle'],power=plan['power'],spin=plan['spin'],spinPoint=spin['point'],
        points=points,balls=shot_balls(data),frame=frame_key(g))
    return data,plan,shot,table,profile

def run(s,folder,*,cancel=lambda:False,progress=lambda _:None,place=False):
    from tab_practice_control import read_current,run_once
    from tab_practice_observer import ChromeObserver
    from measurement_host import atomic_json
    from shot_lab import from_measurement
    root=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Engine Measurements';folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    observer=ChromeObserver();stopped=lambda:cancel() or observer.escaped() or (folder/'stop').exists()
    before=read_current(root);s=validate(s);hud=observer.read(before)
    if hud.get('player') not in (0,1) or hud.get('group') not in ('open','solids','stripes'):raise ValueError('Wait for a readable practice turn')
    def authorize(data):
        if stopped():return False
        current=observer.read(data)
        return data['session']==before['session'] and current.get('player')==hud['player'] and current.get('group')==hud['group']
    if place:
        from tab_placement_control import relocate
        # Every object must already match; only the cue is movable through the
        # verified game placement control. Never rewrite object-ball memory.
        actual=from_measurement(before);probe=copy.deepcopy(s)
        probe['balls']=[b for b in probe['balls'] if b['number']]+[next(b for b in actual['balls'] if b['number']==0)]
        if not matches_practice(probe,before):raise ValueError('Object balls and cue levels must match before placing the cue')
        cue=next(b['point'] for b in s['balls'] if b['number']==0)
        progress('Placing the cue only if the practice game grants ball-in-hand')
        relocate(root,folder,[cue[0]-127,63.5-cue[1]],cancel=stopped,authorize=authorize)
        return 'Cue placement completed; use Attempt this shot when ready'
    prepared=prepare(s,before,hud['group'],stopped);atomic_json(folder/'scenario.json',s)
    progress('Attempting this setup in practice; checking aim, spin and measured power')
    report=run_once(hud['group'],folder,root,authorize=authorize,cancel=stopped,prepared_input=prepared)
    result=report.get('result') or {}
    if result.get('status')!='shot-launch-observed':raise ValueError(result.get('reason','Shot was not confirmed'))
    deadline=time.monotonic()+30;record=None
    while time.monotonic()<deadline:
        if stopped():raise InterruptedError('Stopped waiting; the released shot remains recorded')
        for p in sorted(root.glob('shot-*.json'),reverse=True)[:6]:
            try:r=json.loads(p.read_bytes())
            except (OSError,ValueError):continue
            if r.get('session')==before['session'] and abs(r.get('started',0)-result['launch']['at'])<.3:record=r;break
        if record:break
        time.sleep(.15)
    if not record:raise ValueError('Shot launched; settled recording is not yet available')
    atomic_json(folder/'shot.json',record)
    from practice_batch_review import check
    reviewed=check(dict(before=before,plan=prepared[1],released_at=result['launch']['at'],
        measured_pull_check=json.loads((folder/'release-review.json').read_bytes())),[(folder.name,record)])
    atomic_json(folder/'verification.json',reviewed)
    return f"Recorded practice attempt: physics {reviewed.get('physics',{}).get('status','unconfirmed')}; potted {reviewed.get('actual_potted_numbers',[])}. One trial does not certify the shot."
