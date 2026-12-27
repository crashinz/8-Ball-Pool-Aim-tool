"""City-owned tab input and a durable budget shared across app restarts."""
import json,time
from pathlib import Path
from measurement_host import atomic_json

from companion_compatibility import CITY_BUILDS as SUPPORTED_COMPANION_BUILDS


def restore_budget(path,budget):
    path=Path(path)
    if not path.exists():return budget
    old=json.loads(path.read_bytes())
    if old['fee']!=budget.fee:raise ValueError('Saved city entry fee changed')
    for name in ('entries','wins','unconfirmed'):
        value=old[name]
        if type(value) is not int or value<0:raise ValueError('Invalid saved city budget')
        setattr(budget,name,value)
    if budget.wins>budget.entries or budget.unconfirmed>budget.entries-budget.wins:
        raise ValueError('Invalid saved result totals')
    if type(old['pending']) is not bool:raise ValueError('Invalid saved entry reservation')
    budget.pending=old['pending']
    return budget


class BackgroundCity:
    def __init__(self,owner):
        self.owner=owner;self.worker=None;self.pending=None;self.message='Background city off';self.meter_state=None

    @property
    def active(self):return bool(self.worker and self.worker.isRunning())

    def initialize(self,base,city,budget):
        # Stop can arrive after the companion completed a menu click but
        # before the owner's next poll. A new explicit Start may retire that
        # acknowledgement without sending input or starting the old worker.
        if not self.active and self.pending:
            try:
                status=json.loads((self.root/'Tab Input/status.json').read_bytes())
                result=status.get('result') or {}
                if (status.get('request')==self.pending and status.get('status')=='complete'
                        and result.get('status')=='menu-clicked' and result.get('held') is False
                        and result.get('requestId')==self.pending['id']):
                    self.pending=None
            except (OSError,ValueError,KeyError):pass
        if self.active or self.pending:raise ValueError('Background input is still finishing')
        if city not in ('London','Sydney','Moscow'):raise ValueError('Background control supports London, Sydney and Moscow')
        self.root=Path(base)/'Engine Measurements'
        state=json.loads((self.root/'tab.json').read_bytes())
        if not 0<=time.time()-state['at']<1 or state.get('build') not in SUPPORTED_COMPANION_BUILDS:
            raise ValueError(f'Start the installed Exact Measurements companion on the game tab first (supported builds {SUPPORTED_COMPANION_BUILDS[0]}-{SUPPORTED_COMPANION_BUILDS[-1]})')
        self.ledger=Path(base)/'City Sessions'/f'{city.lower()}-background-budget.json'
        restore_budget(self.ledger,budget)

    def persist(self):atomic_json(self.ledger,self.owner.budget.snapshot())

    def stop(self):
        if self.active:self.worker.requestInterruption()

    def shutdown(self):
        self.stop()
        if self.active:self.worker.wait()

    def start_match(self):
        from background_online_worker import OnlineWorker
        o=self.owner
        if self.active:return
        if self.worker:self.worker.deleteLater()
        self.worker=OnlineWorker(o.folder/f'match-{o.budget.entries:03d}',o)
        self.worker.progress.connect(self.tell);self.worker.outcome.connect(self.tell)
        self.worker.meter.connect(self.show_meter)
        folder=self.worker.folder
        self.worker.finished.connect(lambda:o.runner.queue_review(folder))
        self.worker.start()

    def show_meter(self,value):
        self.meter_state=value
        self.owner.runner.p.overlay.update()

    def tell(self,message):
        self.message=message
        if self.owner.active:self.owner.tell(message)

    def click(self,point,bounds,kind,*,before_send=None):
        if self.active or self.pending:return False
        from tab_menu_bridge import request
        o=self.owner
        reserved=False
        def commit():
            nonlocal reserved
            if before_send is not None:
                reserved=True;before_send()
        try:self.pending=request(self.root,o.handle,bounds,point,o.chosen,kind,before_send=commit)
        except (OSError,ValueError,KeyError) as error:
            if not reserved and str(error)=='Waiting for exited-scene input recovery':
                self.tell('Background city: finishing input recovery after the game ended');return False
            if not reserved and str(error)=='Fresh selected-tab geometry required':
                self.tell('Background city: waiting for fresh tab geometry');return False
            o.stop('Background menu unavailable: '+str(error));return False
        o.log('tab-menu-request',request=self.pending)
        return True

    def poll(self):
        """Never retry an entry after an ambiguous click outcome."""
        if not self.pending:
            # During a match the shot worker owns its freshness checks. A
            # replaceable menu-heartbeat gap must not overwrite its current
            # planning/pull status with a stale navigation-wait message.
            # click() still forbids menu input while that worker is active.
            if self.active:return True
            # Delay pre-input navigation on a replaceable heartbeat gap. This
            # happens BEFORE reserving an entry and sends no request. A pending
            # click still requires its original acknowledgement below.
            from tab_menu_bridge import selected_tab
            try:selected_tab(self.root)
            except (OSError,ValueError,KeyError):
                self.tell('Background city: waiting for fresh tab geometry');return False
            return True
        o=self.owner;q=self.pending
        try:status=json.loads((self.root/'Tab Input/status.json').read_bytes())
        except (OSError,ValueError):status={}
        if status.get('request',{}).get('id')==q['id'] and status.get('status')!='sent':
            self.pending=None;r=status.get('result') or {}
            o.log('tab-menu-result',result=r)
            if r.get('held') or r.get('status')!='menu-clicked':
                o.stop('Menu click could not be confirmed; reserved entry was retained');return False
            o.last_key=None;o.next_scan=time.monotonic()+1.2
            if q['menu']['kind']=='entry':
                o.stage='match';o.stage_at=time.monotonic();self.start_match()
            return True
        if time.time()>q['expires']+3:
            o.stop('Menu input acknowledgement missing; reserved entry was retained')
        return False
