"""One measured, zero-power spin correction; never relax release matching."""
import copy,math
from input_quantization import spin_matches
from practice_runner import same_shot,same_input_view


def retry(runner,data):
    controls=data['controls'];wanted=runner.plan['spin'];observed=controls['spin']
    if (not runner.running or runner.held or runner.phase!='verify_aim'
            or controls['power']!=0 or not same_shot(runner.before,data)
            or not same_input_view(runner.before,data)
            or not runner.plan.get('experimental')
            or spin_matches(wanted,observed)
            or any(abs(a-b)>1/35+1e-6 for a,b in zip(wanted,observed))):return False
    if getattr(runner,'spin_click_retries',0):
        runner.entry['rejected_controls']=copy.deepcopy(controls)
        runner.reject_trial(data,runner.player)
        runner.defer('Spin correction did not attain the requested input; trying another trial')
        return True
    proof=controls.get('spinInput') or {};pointer=proof.get('pointer') or {}
    if (not proof.get('pointerMatchesCursor') or pointer.get('kind')!='mouseup'
            or proof.get('rawSpin')!=observed
            or not runner.entry['planned_at']<=pointer.get('at',0)<=data['at']
            or not 0<=data['at']-pointer['at']<=3):return False
    # The recorded click must belong to this exact visible canvas/layout.
    echoed=dict(data,controls=dict(controls,geometry=dict(layout=proof.get('layout'),canvas=pointer)))
    if not same_input_view(data,echoed):return False
    guide=runner.p.physics.spin_guide;reading=guide.current()
    base=guide.mapped_target(reading,wanted,for_advice=True) if reading else None
    if not base:
        # Re-aiming can put the shaft back across the HUD after its first
        # uncover action. Expose it once for this verification stage, at
        # zero power; all proof and mapping checks run again afterward.
        return runner.reveal_spin(data,runner.table,runner.player,'verify_aim')
    if math.dist(base['attainable'],wanted)>1e-6:return False
    point=runner.local_point(base['point'])
    actual_point=runner.entry.get('spin_release_point',runner.entry.get('spin_last_point',point))
    if actual_point is None:return False
    if 'spin_release_point' in runner.entry:
        pressed=runner.entry.get('spin_press_point')
        if pressed is None or math.dist(pressed,actual_point)>.1:return False
    if math.dist(actual_point,point)>2.1:return False
    if math.dist(pointer.get('screen',(math.inf,math.inf)),actual_point)>.1:return False
    adjusted=[2*a-b for a,b in zip(wanted,observed)]
    if math.hypot(*adjusted)>1:return False
    mapped=guide.mapped_target(reading,adjusted,for_advice=True)
    if not mapped:return False
    corrected=runner.local_point(mapped['point'])
    if not 0<math.dist(point,corrected)<=2.1:return False
    runner.spin_click_retries=1
    runner.entry['spin_click_retry']=dict(requested=list(wanted),observed=list(observed),
        original_point=list(point),corrected_point=list(corrected),pointer_at=pointer['at'])
    runner.save_entry();runner.log('spin-click-retry',**runner.entry['spin_click_retry'])
    # Normal stationary click, fine aim and fresh spin matching run afterward.
    # A correction request is never itself evidence of the requested spin.
    runner.move(corrected)
    runner.entry['spin_last_point']=list(runner.last_point)
    runner.phase='spin_move'
    runner.tell('Correcting one spin input step, then rechecking before pulling.')
    return True


def replan_unmatched(runner,data):
    """Discard valid mismatched spin at zero power; never shoot or adopt it."""
    controls=data['controls'];wanted=runner.plan['spin'];observed=controls['spin']
    if (not runner.running or runner.held or runner.phase!='verify_aim'
            or controls['power']!=0 or not same_shot(runner.before,data)
            or not same_input_view(runner.before,data)
            or len(wanted)!=2 or len(observed)!=2
            or not all(math.isfinite(v) for v in (*wanted,*observed))
            or math.hypot(*wanted)>1.000001 or math.hypot(*observed)>1.000001
            or spin_matches(wanted,observed)
            ):return False
    runner.entry['rejected_controls']=copy.deepcopy(controls)
    runner.reject_trial(data,runner.player)
    # Existing defer() bounds retries. Fresh context, planning, spin and final
    # release checks are required again; this function sends no mouse input.
    runner.defer('Spin did not match the prepared shot; preparing another trial')
    return True
