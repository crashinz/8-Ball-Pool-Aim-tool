"""Explicit current-rack background practice; no entries, purchases or native input."""
import json
import os
import time
from pathlib import Path
from measurement_host import atomic_json
from tab_practice_control import read_current,run_once
from tab_practice_observer import ChromeObserver
from tab_shot_bridge import shot_balls
from match_control import PreparationClock
from background_turn_budget import search_budget


def wait_ready(root,*,cancelled=lambda:False,progress=lambda _:None,timeout=60):
    """Wait for a new sample at startup; never relax freshness or practice mode."""
    deadline=time.monotonic()+timeout
    while True:
        if cancelled():raise InterruptedError('Background practice cancelled before startup')
        try:data=read_current(root)
        except (OSError,ValueError,KeyError) as error:
            if time.monotonic()>=deadline:raise ValueError('Practice startup timed out: '+str(error)) from error
            progress('Waiting for fresh companion measurements before starting practice')
            time.sleep(.15);continue
        controls=data.get('controls') or {}
        mode=(controls.get('opponentCue') or {}).get('gameMode')
        if mode is not None and mode!=7:raise ValueError('Background practice requires an ordinary practice table')
        # Game Over still exposes the old mode/session. Bind only once a live
        # rack is visible, so Play Again can replace the recorder beforehand.
        balls=data.get('balls') or []
        live_rack=(data.get('sceneStatus')=='running' and controls.get('visible')==1
            and len(balls)==16 and any(b.get('number')==8 and b.get('state')==1 for b in balls))
        if (controls.get('tabInputBridge',0)>=5 and controls.get('tabInputVersion')=='0.10.30' and mode==7 and live_rack):
            return data
        if time.monotonic()>=deadline:raise ValueError('Start the companion on an ordinary practice table first')
        progress('Waiting for a live practice rack before connecting control')
        time.sleep(.15)


def settled(data,allow_spin=False,online=False):
    c=data.get('controls') or {}
    g=c.get('geometry') or {}
    return (data.get('sceneStatus')=='running' and c.get('visible')==1 and c.get('power')==0
            and isinstance(g.get('layout'),dict) and isinstance(g.get('canvas'),dict)
            and (allow_spin or c.get('spin')==[0,0]) and c.get('opponentCue',{}).get('gameMode')==(5 if online else 7)
            and len(data.get('balls',[]))==16 and data['balls'][0]['state']==1
            and all(b['state']==4 or (b['state']==1 and b['velocity']==[0,0]
                                     and all(v==0 for v in b['angular'])) for b in data['balls']))


def cancelled_turn(result,review):
    """Retry only a rejected turn with proven zero-power release, never a shot."""
    return (review.get('reason')=='Practice turn not confirmed before release' and
            result.get('status')=='stopped' and result.get('held') is False and
            not result.get('releaseAttempted') and not result.get('launch') and
            any(s.get('kind')=='zero-release' and s.get('power')==0 for s in result.get('steps',[])))


def cancelled_transport(result,review=None):
    """Retry a known input failure only after proven zero-power cancellation."""
    return (result.get('status')=='stopped' and result.get('held') is False
        and not result.get('releaseAttempted') and not result.get('launch')
        and (result.get('reason') in ('Fresh unchanged practice geometry and controls required',
            'Game did not confirm the requested pointer position','No timely physics approval; cancelling',
            'Power overshot the plan; cancelling','Inputs changed during physics check',
            'Approved inputs changed','Held-point recheck changed approved inputs',
            'Release approval expired','Measured aim differs from planned shot',
            'Practice spin or cue settings changed','Game did not confirm the aim click',
            'Game did not confirm the zero-power aim release','Game did not confirm the hold',
            'Cue pull did not respond after 36 pixels; cancelling','Pull exceeded its bounded travel',
            'Planned power was not reached','Online rule context changed',
            'Pointer and measured input did not settle together')
            or (result.get('reason')=='Release rejected or stale' and isinstance(review,dict)
                and (review.get('accepted') is True or review.get('reason') in
                    ('Measured scene or inputs changed','Held input cannot use a new physics check')
                    or (review.get('reason') in
                        ('One complete practice cloth or unchanged six-ring pocket prompt required',
                         'Background game image unavailable')
                        and any(s.get('kind')=='zero-release' and s.get('power')==0
                                and s.get('confirmed') is True for s in result.get('steps',[]))))))
        and any(s.get('kind')=='zero-release' and s.get('power')==0 for s in result.get('steps',[])))


def cancelled_outcome(result,review):
    """Replan a rejected outcome only after proof that no shot was released."""
    return (review.get('accepted') is False and
            review.get('reason')=='Measured pull changes the intended trial or scratch outcome' and
            result.get('status')=='stopped' and result.get('held') is False and
            not result.get('releaseAttempted') and not result.get('launch') and
            any(s.get('kind')=='zero-release' and s.get('power')==0 for s in result.get('steps',[])))


def capture_after(observer,data,folder):
    """Optional evidence capture cannot invalidate a recorded, completed shot."""
    try:observer.read(data,folder/'after.png')
    except InterruptedError:raise
    except (ValueError,KeyError,OSError) as error:
        atomic_json(folder/'capture-warning.json',dict(reason=str(error),at=time.time(),
            scope='After-shot screenshot only; next shot still requires fresh table and turn checks'))


def run(count,output,*,family='pots',progress=lambda _:None,cancelled=lambda:False):
    if not 0<=count<=30 or family not in ('pots','mixed','strategy'):raise ValueError('Choose 0 for the current game or 1-30 practice shots and pots, mixed spin or strategy')
    root=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Engine Measurements'
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    observer=ChromeObserver()
    initial=wait_ready(root,cancelled=lambda:cancelled() or observer.escaped() or (out/'stop').exists(),progress=progress)
    session=initial['session'];results=[]
    def current():
        if cancelled():raise InterruptedError('Background practice cancelled')
        if observer.escaped():raise InterruptedError('Escape stopped background practice')
        if (out/'stop').exists():raise InterruptedError('Stop file ended background practice')
        s=read_current(root)
        if s['session']!=session:raise InterruptedError('Companion session changed')
        return s
    retries=0;excluded=[];excluded_scene=None;clock=PreparationClock();search_state={}
    while count==0 or len(results)<count:
        index=len(results)
        shot_label=f'{index+1}/{count}' if count else str(index+1)
        progress(f'Background shot {shot_label}: reading the table and active player')
        folder=out/('shot-'+str(index+1)+(f'-retry-{retries}' if retries else ''));folder.mkdir(exist_ok=True)
        deadline=time.monotonic()+40;last=None;hud=None;reason='Waiting for stationary practice table'
        while time.monotonic()<deadline:
            try:
                data=current()
                if not settled(data,allow_spin=True):time.sleep(.15);continue
                if any(b['number']==8 and b['state']==4 for b in data['balls']):return results
                hud=observer.read(data)
                clock.observe(hud['player'],time.monotonic())
                key=(hud['player'],hud['group'],shot_balls(data))
                if hud['group'] and last==key:
                    confirmed=current()
                    pictured=observer.read(confirmed,folder/'before.png')
                    if (pictured['player'],pictured['group'],shot_balls(confirmed))==key:
                        data=confirmed;hud=pictured;break
                    last=None;continue
                last=key;reason='Waiting for two matching turn and inventory observations'
            except InterruptedError:raise
            except (ValueError,KeyError,OSError) as e:reason=str(e);last=None
            time.sleep(.15)
        else:raise ValueError(reason)
        player,group=hud['player'],hud['group']
        scene=(player,group,shot_balls(data))
        if scene!=excluded_scene:excluded=[];excluded_scene=scene;retries=0;search_state={}
        # Saved turns with exposed safeties recover checked pots with the same
        # 11-second allowance as native strategy. The original turn clock still
        # clips late starts and reserves input time; retries remain <=2 seconds.
        budget=search_budget(clock,time.monotonic(),retry=retries>0,maximum=11. if family=='strategy' else 3.)
        if budget<.7:
            progress('Practice preparation time elapsed; watching for the next turn')
            time.sleep(.15);continue
        def authorized(data):
            current() # Checks session, Escape and Stop before every approval.
            fresh=observer.read(data)
            atomic_json(folder/'latest-turn.json',fresh)
            return fresh['player']==player and fresh['group']==group
        atomic_json(folder/'turn.json',hud)
        from practice_break import break_setup
        spin=([(.3,.3),(-.3,-.3),(.3,-.3),(-.3,.3)][index%4] if family=='mixed' else (0.,0.))
        if break_setup(data) is not None:spin=(0.,0.)
        progress(f'Background shot {shot_label}: Player {player+1}, {group}; planning and checking input')
        def planning_cancelled():
            return cancelled() or observer.escaped() or (out/'stop').exists()
        def planned(candidate):
            goal=candidate['trial_goal'];power=candidate['power'];side,top=candidate['spin']
            progress(f"Background shot {shot_label}: Player {player+1}, {goal} — "
                f"first hit #{candidate['number']}, power {power:.0f}%, spin {side:+.2f}, {top:+.2f}; checking measured pull")
        try:result=run_once(group,folder,root,authorize=authorized,spin=spin,exclude_trials=excluded,
            strategy=family=='strategy',cancel=planning_cancelled,on_plan=planned,budget=budget,search_state=search_state)
        except ValueError as error:
            if str(error) in ('Practice turn not confirmed after planning; no input sent',
                              'Scene changed while planning; no input sent',
                              'Fresh practice geometry unavailable; no input sent') and retries<3:
                retries+=1;progress('Table or turn changed before input; reading the next opportunity');continue
            raise
        r=result.get('result') or {}
        review_path=folder/'release-review.json'
        review=json.loads(review_path.read_text()) if review_path.exists() else {}
        if cancelled_turn(r,review) and retries<3:
            retries+=1;progress('Turn changed; pull cancelled at zero power. Reading the next turn.');continue
        if cancelled_transport(r,review) and retries<3:
            search_state['retry_checked']=True
            retries+=1;progress('Input cancelled at zero power; checking the table before retrying.');continue
        from background_aim_retry import before_pull
        if before_pull(r) and retries<3:
            prepared=json.loads((folder/'plan.json').read_bytes())
            excluded.append({**{k:prepared[k] for k in ('target','power','spin')},'angle':prepared.get('nominal_angle',prepared['angle'])})
            retries+=1;progress('Aim preparation could not be confirmed; choosing another checked shot.');continue
        if cancelled_outcome(r,review) and retries<3:
            prepared=json.loads((folder/'plan.json').read_text())
            rejected={k:prepared[k] for k in ('target','angle','power','spin')}
            rejected['angle']=prepared.get('nominal_angle',prepared['angle'])
            excluded.append(rejected);retries+=1
            atomic_json(folder/'replan.json',dict(reason=review['reason'],excluded=rejected,attempt=retries))
            progress('Measured shot would miss its goal; cancelled at zero power. Choosing another candidate.');continue
        results.append(dict(player=player,group=group,result=r))
        atomic_json(out/'session.json',dict(session=session,shots=results))
        print(json.dumps(dict(shot=index+1,player=player,group=group,status=r.get('status'))),flush=True)
        if r.get('held') or r.get('status')!='shot-launch-observed':
            raise ValueError('Shot did not finish with a confirmed matching launch; inspect saved result')
        retries=0;excluded=[];excluded_scene=None
        progress(f'Background shot {shot_label} released; waiting for the recorded result')
        # Wait for the recorder's independently observed settled result, not a
        # guessed delay or the return of the cue controls alone.
        deadline=time.monotonic()+25;recorded=None
        while time.monotonic()<deadline:
            current()
            recent=sorted(root.glob('shot-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:3]
            for path in recent:
                try:saved=json.loads(path.read_text())
                except (OSError,ValueError):continue
                if saved.get('session')==session and abs(saved.get('started',0)-r['launch']['at'])<.3:
                    recorded=saved;break
            if recorded:break
            time.sleep(.15)
        if recorded is None:raise ValueError('Recorded settled shot missing')
        after=current()
        clock.settled(player,time.monotonic())
        atomic_json(folder/'shot.json',recorded);atomic_json(folder/'after.json',after)
        if any(b['number']==8 and b['state']==4 for b in recorded['settled']):return results
        capture_after(observer,after,folder)
    return results


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count',type=int,required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--family',choices=['pots','mixed','strategy'],default='strategy')
    args=parser.parse_args()
    if not 0<=args.count<=30:parser.error('Choose 0 for the current game or 1 to 30 shots')
    run(args.count,args.output,family=args.family)
