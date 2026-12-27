"""Bounded diagnostics for engine/HUD ownership disagreement; no input authority."""
import time
from pathlib import Path
from measurement_host import atomic_json


def own_ready(data):
    c=data.get('controls') or {};t=c.get('turnState') or {}
    return (data.get('sceneStatus')=='running' and data.get('status')=='stationary'
        and c.get('visible')==1 and c.get('phase')==6 and not c.get('diagnosticOnly')
        and c.get('opponentCue',{}).get('gameMode')==5
        and t.get('status')=='observed-turn-state' and t.get('source')=='game-state-stack'
        and t.get('role')=='local' and t.get('stateId')==4)


class OwnTurnEvidence:
    """Save the same rejected frame and sample, at most 24 pairs per rack.

    The observer still decides ownership. Diagnostics never substitute the
    engine state, retry input, change a clock, or call the observer twice.
    """
    def __init__(self,folder):
        self.folder=Path(folder);self.count=0;self.last=-float('inf')

    def read(self,observer,data,**kwargs):
        now=time.monotonic()
        if not own_ready(data) or self.count>=24 or now-self.last<4:
            return observer.read(data,**kwargs)
        path=self.folder/f'owner-disagreement-{self.count+1:03d}'
        try:
            hud=observer.read(data,save_unconfirmed=path.with_suffix('.png'),**kwargs)
        except (ValueError,KeyError,OSError) as error:
            self.save(path,data,now,error=f'{type(error).__name__}: {error}')
            raise
        if hud.get('player')!=0:self.save(path,data,now,hud=hud)
        return hud

    def save(self,path,data,now,**result):
        # Observation failures remain failures even if diagnostics cannot write.
        self.count+=1;self.last=now
        try:
            atomic_json(path.with_suffix('.json'),dict(at=time.time(),data=data,**result))
        except OSError:pass
