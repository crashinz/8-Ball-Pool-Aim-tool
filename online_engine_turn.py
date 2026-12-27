"""Maintain a confirmed online turn with fresh, same-table engine evidence."""
import copy


def local_progress(rgb,table,player=0):
    """Read one current timer stroke, independent of the other avatar."""
    import cv2
    import numpy as np
    from avatar_frame import visible
    from urgent_timer import orange_corner
    center=.375+.25*player
    if not visible(rgb,table,center,allow_orange=True):return False
    x,y,w,_=table
    boxes=((.350,-.173,.400,-.164,1,'bottom'),
        (.320,-.253,.329,-.186,1,'side'),
        (.421,-.253,.430,-.186,1,'side'),
        (.348,-.278,.402,-.268,0,'top'))
    for left,top,right,bottom,axis,kind in boxes:
        left+=.25*player;right+=.25*player
        l,t,r,b=round(x+w*left),round(y+w*top),round(x+w*right),round(y+w*bottom)
        if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0] or l>=r or t>=b:continue
        h,s,v=cv2.split(cv2.cvtColor(rgb[t:b,l:r],cv2.COLOR_RGB2HSV))
        green=(h>=35)&(h<=85)&(s>60)&(v>180)
        if kind=='bottom':
            if np.count_nonzero(green.mean(axis=1)>.7)>=2:return True
        else:
            edges=np.diff(np.r_[False,green.any(axis=axis),False].astype(np.int8))
            runs=np.flatnonzero(edges==-1)-np.flatnonzero(edges==1)
            if len(runs) and max(runs)>=max(5,round(.023*w)):return True
    return orange_corner(rgb,table,center)


def unopposed_progress(rgb,table):
    # A readable opposing active stroke is a conflict; an absent/covered
    # opposing avatar supplies no veto and is not required to be classified.
    return local_progress(rgb,table) and not local_progress(rgb,table,player=1)


class OnlineEngineTurn:
    """A covered avatar cannot erase a still-current confirmed own turn.

    This does not infer initial ownership or retain a timer across shots. A
    fresh visual/engine agreement starts the interval. Every later reading
    must independently retain the authenticated engine's local ready state.
    """
    def __init__(self):
        from online_countdown import Countdown
        self.anchor=None;self.countdown=Countdown()

    def resolve(self,data,visual,key,now,*,progress=False):
        if self.anchor is not None and self.anchor[0]!=key:self.anchor=None
        c=data.get('controls') or {};state=c.get('turnState') or {}
        age=now-data.get('at',-1e20)
        valid=(data.get('build')=='4.4.3_8602f' and data.get('sceneStatus')=='running'
            and data.get('status')=='stationary' and 0<=age<=.75
            and c.get('opponentCue',{}).get('gameMode')==5
            and c.get('visible')==1 and c.get('phase')==6 and not c.get('diagnosticOnly')
            and state.get('status')=='observed-turn-state' and state.get('source')=='game-state-stack'
            and state.get('stackDepth')==1 and state.get('stateId') in (4,7)
            and state.get('role')=={4:'local',7:'opponent'}.get(state.get('stateId')))
        if not valid:
            self.anchor=None;self.countdown.previous=None;self.countdown.ticked_at=None
            return visual,'visual'
        engine={4:0,7:1}[state['stateId']]
        remaining,ticking=self.countdown.observe(data,engine,key,now)
        if visual in (0,1) and visual!=engine:
            self.anchor=None;return None,'conflicting-turn-readings'
        if engine==1:
            # Opponent evidence can revoke our authority and reset the turn
            # clock even when its avatar is covered; it never permits a shot.
            self.anchor=None;return 1,'visual-and-engine' if visual==1 else 'observed-opponent-engine'
        if remaining is not None and remaining<=.35:
            self.anchor=None;return None,'expired-online-countdown'
        if visual==0:
            if self.anchor is None:self.anchor=(copy.deepcopy(key),now)
            return 0,'visual-and-engine'
        # A measured, decreasing countdown distinguishes live local readiness
        # from the engine's delayed ready state after its timer has expired.
        # Initial ownership still needs a current independent local stroke.
        if ticking and remaining>.35 and (self.anchor is not None or progress):
            if self.anchor is None:self.anchor=(copy.deepcopy(key),now)
            return 0,'verified-online-countdown'
        # The fixed interval never extends when visibility returns. A failed
        # read, shot/motion/hidden-controls transition or changed binding
        # clears it; a later visual agreement must establish a new interval.
        # Engine ready states can briefly outlast their visible timer while
        # waiting for the server. Require a CURRENT local progress stroke;
        # an unreadable opposing frame alone cannot veto that independent pair.
        if progress and self.anchor is not None and 0<=now-self.anchor[1]<=27.:
            return 0,'verified-online-engine'
        self.anchor=None
        return visual,'visual'
