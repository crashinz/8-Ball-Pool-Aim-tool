"""Revalidate a nearby measurable pot before pull; never weaken input margins."""
import copy,math,time
from dataclasses import asdict
from PyQt5 import QtCore
from practice_runner import same_shot,same_input_view,input_matches,spin_matches


def eligible(before,data,plan):
    controls=data['controls']
    error=abs(math.remainder(controls['angle']-plan['angle'],math.tau))
    return (plan.get('outcome_checked') is True and plan.get('trial_goal')=='pot'
        and same_shot(before,data) and same_input_view(before,data)
        and controls.get('visible')==1 and not controls.get('diagnosticOnly')
        and not controls.get('planningOnly') and controls['power']==0
        and spin_matches(plan['spin'],controls['spin']) and .0015<error<=.02)


def recheck(data,table,profile,plan,*,budget=.7,cancel=lambda:False):
    from strategy_choice import validate
    if not eligible(data,data,plan) or cancel():return None
    angle=data['controls']['angle'];direction=[math.cos(angle),-math.sin(angle)]
    length=math.dist(plan['cue'],plan['aim'])
    candidate=copy.deepcopy(plan)
    for key in ('position','nominal_position','position_plan','nominal_strategy_base_rank',
                'strategy_base_rank','continuation','miss_outcomes','strategy_utility'):
        candidate.pop(key,None)
    candidate.update(angle=angle,direction=direction,
        aim=[plan['cue'][i]+length*direction[i] for i in (0,1)])
    checked=validate(data,table,profile,candidate,budget=budget,cancel=cancel)
    if checked is None or cancel():return None
    result=checked.pop('checked_result')
    numbers={f"engine-{b['index']}":b['number'] for b in data['balls']}
    from exact_measurements import physics_args
    from practice_position import prediction
    from position_plan import apply
    from shot_goal import pot_number
    args=physics_args(data,table,profile)
    args.update(aim=candidate['aim'],power=candidate['power'],side=candidate['spin'][0],top=candidate['spin'][1])
    nominal=prediction(result,args,numbers,candidate['group'],
        {b['number'] for b in data['balls'] if b['state']==4},pot_number(candidate))
    checked.pop('nominal_position',None);checked.pop('nominal_strategy_base_rank',None)
    checked['position']=nominal;checked['strategy_base_rank']=nominal['penalty']
    checked=apply(checked,checked.get('position_plan'))
    checked.update(paths={str(k):asdict(v) for k,v in result.paths.items()},events=result.events,
        expected_pockets={str(numbers[k]):p for k,p in result.pockets.items()},
        prediction_pending=False,attainable_pot_rechecked=True,allow_contact_fallback=False)
    return checked


class Worker(QtCore.QThread):
    def __init__(self,entry,data,table,profile,plan,parent):
        super().__init__(parent);self.entry=entry;self.data=copy.deepcopy(data)
        self.table=table;self.profile=copy.deepcopy(profile);self.plan=copy.deepcopy(plan)
        self.result=None
    def run(self):
        try:self.result=recheck(self.data,self.table,self.profile,self.plan,cancel=self.isInterruptionRequested)
        except Exception:self.result=None


def advance(runner,data,table,*,now=None,wall=None):
    """True means wait for validation/fresh readback, with no pointer input."""
    now=time.monotonic() if now is None else now;wall=time.time() if wall is None else wall
    if (not runner.running or runner.held or runner.phase!='verify_aim'
            or runner.aim_adjustments<2 or now-runner.input_started>5.
            or not 0<=wall-data['at']<=.6 or not eligible(runner.before,data,runner.plan)):
        return False
    worker=getattr(runner,'attainable_worker',None)
    if worker and worker.entry is runner.entry:
        if worker.isRunning():return True
        if runner.entry.get('attainable_pot_completed'):return False
        runner.entry['attainable_pot_completed']=True
        adapted=worker.result
        if (adapted is None or not same_shot(worker.data,data) or not same_input_view(worker.data,data)
                or table!=worker.table or runner.profile!=worker.profile
                or not input_matches(dict(adapted,power=0.),data)):
            runner.save_entry();return False
        runner.entry['requested_plan']=copy.deepcopy(runner.plan)
        runner.plan=adapted;runner.entry['plan']=adapted
        runner.axis=tuple(-v for v in adapted['direction'])
        runner.aim_angle=-adapted['angle']
        runner.sent_at=wall # Another fresh context/angle read is required before pull.
        runner.log('attainable-pot-rechecked',number=adapted['number'],pocket=adapted['pocket'],
            requested=worker.plan['angle'],observed=adapted['angle'])
        runner.save_entry();return True
    if runner.entry.get('attainable_pot_started'):return False
    if worker and worker.isRunning():return False
    if worker:worker.deleteLater()
    runner.entry['attainable_pot_started']=True
    runner.attainable_worker=Worker(runner.entry,data,table,runner.profile,runner.plan,runner)
    runner.attainable_worker.start();runner.save_entry();return True
