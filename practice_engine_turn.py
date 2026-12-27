"""Practice-only late-timer fallback from a validated, fresh game state."""
import copy

class PracticeEngineTurn:
    def __init__(self):self.anchor=None

    def resolve(self,data,visual,key,now):
        if self.anchor is not None and self.anchor[0]!=key:self.anchor=None
        c=data.get('controls') or {};s=c.get('turnState') or {}
        age=now-data.get('at',-1e20)
        valid=(data.get('build')=='4.4.3_8602f' and data.get('sceneStatus')=='running'
            and 0<=age<=.75 and c.get('opponentCue',{}).get('gameMode')==7
            and c.get('visible')==1 and not c.get('diagnosticOnly')
            and s.get('status')=='observed-turn-state' and s.get('source')=='game-state-stack'
            and s.get('stackDepth')==1 and s.get('stateId') in (4,7)
            and s.get('role')=={4:'local',7:'opponent'}.get(s.get('stateId')))
        if not valid:
            self.anchor=None;return visual,'visual'
        engine={4:0,7:1}[s['stateId']]
        if visual in (0,1):
            if visual!=engine:
                self.anchor=None;return None,'conflicting-turn-readings'
            self.anchor=(copy.deepcopy(key),engine,now)
            return visual,'visual-and-engine'
        if visual!=-1:
            self.anchor=None;return visual,'visual'
        if (self.anchor is not None and self.anchor[0]==key and self.anchor[1]==engine
                and 0<=now-self.anchor[2]<=30.):
            return engine,'verified-practice-engine'
        return visual,'visual'
