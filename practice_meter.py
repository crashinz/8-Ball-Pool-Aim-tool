"""Read-only practice status; never borrow the ordinary advice's target."""
import math
from power_spin import power_text

PREPARED={'prepare_spin','spin_move','spin_down','spin_finished','aim_move',
          'aim_down','verify_aim','pull','verify_release'}


def state(runner,observed_power):
    if runner is None or not runner.running:return None
    phase=runner.phase
    plan=getattr(runner,'plan',None)
    entry=getattr(runner,'entry',None)
    active=phase in PREPARED and entry is not None and plan is not None
    power=observed_power if isinstance(observed_power,(int,float)) and math.isfinite(observed_power) else None
    target=float(plan['power']) if active else None
    title=f'Practice · game power {power:.1f}%' if power is not None else 'Practice · power unavailable'
    if active:
        goal={'defense':'defensive trial','contact':'contact trial','break':'opening break',
              'emergency_foul':'last-resort foul trial'}.get(plan.get('trial_goal'))
        if goal is None:
            pocket=plan.get('pocket')
            names=('top left','top middle','top right','bottom left','bottom middle','bottom right')
            goal=names[pocket] if isinstance(pocket,int) and 0<=pocket<6 else 'pot trial'
        from shot_goal import contact_text
        detail=f"{contact_text(plan)} · {goal} · target {power_text(target)}%"
        status=('Setting spin' if phase.startswith('spin') or phase=='prepare_spin' else
                'Aiming' if phase in ('aim_move','aim_down','verify_aim') else
                'Pulling to measured target' if phase=='pull' else 'Checking measured shot before release')
    else:
        detail='No active shot target'
        status=('Shot released · waiting for result' if phase=='settling' else
                'Planning next practice shot' if phase in ('planning','plan_ready') else
                'Returning held pull to zero' if phase in ('cancel','retry_cancel') else
                'Preparing cue position' if phase.startswith('cue') else
                'Uncovering spin control' if phase.startswith('reveal') else
                'Waiting for a usable practice turn')
    return dict(title=title,detail=detail,status=status,power=power,target=target)
