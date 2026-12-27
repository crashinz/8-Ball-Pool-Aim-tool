"""One online rack, Player 1 only, no entry spending and no arbitrary shot cap."""
import copy,json,os,time
from pathlib import Path
from measurement_host import atomic_json
from tab_practice_control import read_current,run_once
from tab_practice_observer import ChromeObserver
from tab_practice_session import settled,cancelled_outcome,cancelled_turn,cancelled_transport
from tab_shot_bridge import shot_balls
from match_control import PreparationClock
from background_turn_budget import online_search_budget
from background_aim_retry import before_pull as stopped_before_pull


def candidate_rack(data):
    return ((data.get('controls') or {}).get('opponentCue',{}).get('gameMode')==5
        and data.get('sceneStatus')=='running' and len(data.get('balls',[]))==16
        and any(b['number']==8 and b['state']==1 for b in data['balls']))


def run(output,*,progress=lambda _:None,cancelled=lambda:False,on_state=lambda _:None,on_end=lambda _:None,on_preparing=lambda _:None):
    reason='Background rack controller ended'
    try:return _run(output,progress=progress,cancelled=cancelled,on_state=on_state,on_end=on_end,on_preparing=on_preparing)
    except Exception as error:
        reason=f'{type(error).__name__}: {error}'
        raise
    finally:
        on_preparing(False)
        on_state(None)
        with (Path(output)/'events.jsonl').open('a') as f:
            f.write(json.dumps(dict(at=time.time(),event='stopped',reason=reason))+'\n')


def _run(output,*,progress=lambda _:None,cancelled=lambda:False,on_state=lambda _:None,on_end=lambda _:None,on_preparing=lambda _:None):
    root=Path(os.environ['LOCALAPPDATA'])/'8 Ball Pool Aim/Engine Measurements'
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    observer=ChromeObserver(online=True);clock=PreparationClock();results=[]
    from online_turn_evidence import OwnTurnEvidence
    turn_evidence=OwnTurnEvidence(out)
    session=None;rack=None;last=None;excluded=[];excluded_scene=None;turn_start=None;retries=0;search_state={}
    def log(event,**value):
        with (out/'events.jsonl').open('a') as f:f.write(json.dumps(dict(at=time.time(),event=event,**value))+'\n')
    def stop():return cancelled() or observer.escaped() or (out/'stop').exists()
    from app_version import VERSION
    log('start',mode='background-online-player-one',app_version=VERSION)
    observed_player=None;anchor=None;hidden_evidence=None;placement_retry=False
    hidden_probe=None;read_error=None;connection_anchor=None
    progress('Background online: waiting for Player 1 and a stationary table')
    while not stop():
        try:
            data=read_current(root)
            if session is None:
                if not candidate_rack(data):
                    time.sleep(.15);continue
                session=data['session'];rack=tuple(b['address'] for b in data['balls'])
                log('rack-bound',session=session,bodies=list(rack))
            if data['session']!=session:
                from online_reconnection import ready
                if connection_anchor is None or not ready(connection_anchor,data,time.time()):
                    time.sleep(.15);continue
                # A fresh independent HUD/table reading must establish the new
                # binding. Old plans, group cache and held input are not replayed.
                hud=observer.read(data)
                if hud.get('player') not in (0,1):time.sleep(.15);continue
                from online_countdown import remaining
                seconds=remaining(data,hud['player'],time.time())
                if seconds is None:time.sleep(.15);continue
                old_session=session;session=data['session']
                clock=PreparationClock();clock.observe(hud['player'],time.monotonic())
                clock.started-=max(0.,30.-seconds)
                last=None;excluded=[];excluded_scene=None;turn_start=None;retries=0;search_state={}
                anchor=None;hidden_evidence=None;hidden_probe=None;placement_retry=False
                log('automatic-reconnected',previous_session=old_session,session=session,remaining=seconds)
            if (data.get('status')=='stationary' and (data.get('controls') or {}).get('geometry')):
                connection_anchor=copy.deepcopy(data)
            reason=('rack-changed' if tuple(b['address'] for b in data['balls'])!=rack else
                    'scene-exited' if data.get('sceneStatus')=='exited' else
                    'eight-potted' if any(b['number']==8 and b['state']==4 for b in data['balls']) else None)
            if reason:
                log('rack-ended',reason=reason);on_end(reason);return results
            stable=settled(data,allow_spin=True,online=True)
            hidden=(data.get('controls') or {}).get('diagnosticOnly') is True
            capture={}
            if hidden and data['controls'].get('turnState',{}).get('stateId')==4:
                key=(data['session'],shot_balls(data),str(data['controls'].get('matchState')))
                if key!=hidden_probe:
                    hidden_probe=key
                    index=len(list(out.glob('hidden-read-*.json')))+1
                    atomic_json(out/f'hidden-read-{index:03d}.json',dict(data=data,anchor=anchor))
                    capture={'save':out/f'hidden-read-{index:03d}.png'}
            # The opponent can have a timer while our cue controls are hidden.
            # Observing only shot-ready scenes would miss that ownership change
            # and leave the next own turn on an expired preparation clock.
            hud=turn_evidence.read(observer,data,turn_only=not stable and not hidden,**({'pocket_prompt':True} if hidden else {}),**capture)
            read_error=None
            player=hud['player'];clock.observe(player,time.monotonic())
            if player in (0,1) and player!=observed_player:
                log('turn-ready',player=player);observed_player=player
            from tab_pocket_control import prompt,call_pocket
            nomination=hidden and prompt(data,anchor,hud.get('group'),hud)
            if hidden and player==0 and not nomination:
                # Keep the actual reason a hidden own turn cannot advance.
                # One capture per changed state avoids silent full-turn waits.
                from pocket_prompt import eligible
                evidence=(hud.get('group'),eligible(data,anchor,hud.get('group')),
                    hud.get('rings') is not None,str(data['controls'].get('matchState')),
                    str(data['controls'].get('hiddenCandidates')))
                if evidence!=hidden_evidence:
                    hidden_evidence=evidence
                    index=len(list(out.glob('hidden-turn-*.json')))+1
                    atomic_json(out/f'hidden-turn-{index:03d}.json',dict(data=data,hud=hud,anchor=anchor,
                        eligible=evidence[1],prompt=nomination))
                    try:observer.read(data,save=out/f'hidden-turn-{index:03d}.png',pocket_prompt=True)
                    except (ValueError,KeyError,OSError) as error:log('capture-warning',reason=str(error))
                    log('hidden-own-turn',eligible=evidence[1],rings=evidence[2],prompt=nomination)
            if stable and player==0:anchor=copy.deepcopy(data)
            if not stable and not nomination:time.sleep(.15);continue
            if player!=0:
                search_state.pop('skip_placement',None);placement_retry=False
                last=None;turn_start=None;time.sleep(.15);continue
            if turn_start is None:
                turn_start=time.time();log('own-turn',group=hud['group'],scene=shot_balls(data))
            if hud['group'] is None:time.sleep(.1);continue
            scene=(hud['group'],shot_balls(data))
            if scene!=last:last=scene;time.sleep(.1);continue
            if scene!=excluded_scene:
                excluded=[];excluded_scene=scene;retries=0
                search_state={'skip_placement':True} if search_state.get('skip_placement') else {}
            # Use the larger compared search window. The shared clock still
            # clips late observations and reserves measured-input time; a
            # cancelled pull only receives the existing two-second recovery.
            group=hud['group'];budget=online_search_budget(clock,time.monotonic(),retry=retries>0 and not placement_retry)
            placement_retry=False
            if budget<1:
                # Do not reuse stale turn authority. Keep observing the actual
                # next turn; log a missed opportunity instead of claiming play.
                progress('Background online: current preparation window elapsed; watching turn change')
                time.sleep(.2);continue
            folder=out/f'shot-{len(results)+1:03d}-try-{retries+1}'
            # A skipped turn has no release and therefore the same shot number
            # next turn. Never overwrite the failure evidence on that retry.
            while folder.exists():
                retries+=1;folder=out/f'shot-{len(results)+1:03d}-try-{retries+1}'
            folder.mkdir();atomic_json(folder/'turn.json',hud)
            authorization_count=0
            def authorize(sample):
                nonlocal authorization_count
                if stop():return False
                authorization_count+=1
                evidence=folder/f'authorization-{authorization_count:03d}'
                fresh=observer.read(sample,save_unconfirmed=str(evidence)+'.png')
                atomic_json(evidence.with_suffix('.json'),fresh)
                atomic_json(folder/'latest-turn.json',fresh)
                return fresh['player']==0 and fresh['group']==group
            meter_plan=None
            def planned(plan):
                nonlocal meter_plan
                meter_plan={k:copy.deepcopy(plan[k]) for k in
                    ('number','pot_number','pocket','trial_goal','power','spin') if k in plan}
                on_state(dict(plan=meter_plan,phase='preparing-shot',power=None,at=time.time()))
                progress(f"Background online: {plan['trial_goal']}, hit #{plan['number']}, power {plan['power']:.0f}%; checking measured input")
            def input_state(sample):
                # Read-only presentation of this request's actual measurements.
                # Planning and release authority remain in their existing paths.
                on_state(dict(plan=meter_plan,
                    phase=sample['controls']['tabInputProbe']['status'],power=sample['controls']['power'],at=sample['at']))
            progress('Background online: Player 1, comparing shots')
            on_preparing(True)
            try:
                called=None
                if nomination:
                    called=call_pocket(root,folder,data,anchor,hud,observer,budget,stop,progress)
                result=run_once(group,folder,root,authorize=authorize,strategy=True,cancel=stop,
                    on_plan=planned,on_input=input_state,online=True,budget=budget,exclude_trials=excluded,
                    search_state=search_state,
                    **({'prepared_input':called} if called else {}))
            except ValueError as error:
                from placement_recovery import PlacementRecovered
                if isinstance(error,PlacementRecovered):
                    search_state['skip_placement']=True;placement_retry=True
                log('no-input',reason=str(error),seconds=time.time()-turn_start)
                retries+=1;last=None;time.sleep(.1);continue
            finally:
                on_preparing(False)
                on_state(None)
            r=result.get('result') or {};review_path=folder/'release-review.json'
            review=json.loads(review_path.read_bytes()) if review_path.exists() else {}
            if r.get('status')!='shot-launch-observed':
                try:atomic_json(folder/'stopped-scene.json',read_current(root))
                except (OSError,ValueError,KeyError):pass
            if stopped_before_pull(r) or cancelled_transport(r,review):
                # The next iteration rechecks stationary balls, own timer,
                # group, cue and measured inputs. It cannot renew the clock.
                search_state['retry_checked']=cancelled_transport(r,review)
                retries+=1;last=None
                log('preparation-retry',reason=r.get('reason'),seconds=time.time()-turn_start)
                continue
            if cancelled_outcome(r,review) or cancelled_turn(r,review):
                prepared=json.loads((folder/'plan.json').read_bytes())
                excluded.append({**{k:prepared[k] for k in ('target','power','spin')},'angle':prepared.get('nominal_angle',prepared['angle'])})
                retries+=1;last=None;log('cancelled-replan',reason=review.get('reason'));continue
            results.append(dict(player=0,group=group,result=r));atomic_json(out/'session.json',dict(session=session,shots=results))
            log('shot-result',status=r.get('status'),seconds=time.time()-turn_start,folder=str(folder))
            if r.get('held') or r.get('status')!='shot-launch-observed':raise InterruptedError('Unconfirmed input result; inspect before another shot')
            log('released',launch_at=r['launch']['at'])
            from online_evidence import save_attempt
            try:save_attempt(folder,out,len(results),r)
            except (ValueError,KeyError,OSError) as error:log('evidence-error',reason=str(error))
            deadline=time.monotonic()+30;recorded=None
            while time.monotonic()<deadline and not stop():
                for path in sorted(root.glob('shot-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:3]:
                    try:saved=json.loads(path.read_bytes())
                    except (OSError,ValueError):continue
                    if saved.get('session')==session and abs(saved.get('started',0)-r['launch']['at'])<.3:recorded=saved;break
                if recorded:break
                time.sleep(.1)
            if recorded:atomic_json(folder/'shot.json',recorded)
            else:log('recording-missing',folder=str(folder))
            clock.settled(0,time.monotonic());turn_start=None;last=None;retries=0;search_state={}
            progress('Background online: shot completed; watching the next turn')
        except InterruptedError:raise
        except (ValueError,KeyError,OSError) as error:
            message=f'{type(error).__name__}: {error}'
            if message!=read_error:
                log('observation-rejected',reason=message);read_error=message
            progress('Background online: '+str(error));time.sleep(.2)
    return results
