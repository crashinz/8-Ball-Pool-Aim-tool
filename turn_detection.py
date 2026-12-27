"""Read the web game's lower avatar timer borders, without scanning the table."""
import cv2
import numpy as np


def _turn_border(rgb, table, allow_dim_depletion=False,allow_orange_presence=False):
    """Return left/right (0/1), depleted (-1), or unreadable (None).

    Both avatar frames must be visible before absence means depleted.
    Only a broad green/white timer border counts as a new turn; the outgoing
    player's orange flash does not. Other HUD layouts remain unreadable.
    """
    x,y,w,_=table
    if w<200:return None
    def strip(center,top,bottom,span=.025):
        left,right=round(x+w*(center-span)),round(x+w*(center+span))
        a,b=round(y+w*top),round(y+w*bottom)
        if left<0 or a<0 or right>rgb.shape[1] or b>rgb.shape[0] or b<=a:return None
        return cv2.cvtColor(rgb[a:b,left:right],cv2.COLOR_RGB2HSV)
    active=[]
    strong=[]
    peaks=[]
    dim_shell=False
    for center in (.375,.625):
        base=strip(center,-.180,-.175)
        border=strip(center,-.173,-.164)
        if base is None or border is None:return None
        def blue_fraction(pixels):
            if pixels is None:return 0.
            h,s,v=cv2.split(pixels)
            return np.mean((h>=90)&(h<=120)&(s>80)&(v>130))
        if blue_fraction(base)<.45:
            # A diagonal stick can cover the thin lower blue strip of the
            # INACTIVE avatar while the other player's timer remains clear.
            # Require two separated blue interior bands; never infer ownership
            # from a missing avatar, the stick itself, or an old timer reading.
            bands=[strip(center,a,b,.035) for a,b in
                   ((-.235,-.221),(-.212,-.198),(-.190,-.178))]
            if sum(blue_fraction(p)>=.6 for p in bands)<2:
                from avatar_frame import visible
                if not visible(rgb,table,center,allow_orange=allow_orange_presence):
                    # Online play dims the inactive avatar after our pot. Its
                    # complete shell still establishes presence; ownership
                    # requires a separate bright timer on the other side.
                    if not visible(rgb,table,center,require_exposure=False,allow_orange=allow_orange_presence):return None
                    dim_shell=True
        h,s,v=cv2.split(border)
        bright=((h>=35)&(h<=85)&(s>40)&(v>180))|((s<80)&(v>215))
        active.append(bool(np.count_nonzero(bright.mean(axis=1)>.7)>=2))
        strong.append(bool(np.count_nonzero((bright&(v>=245)).mean(axis=1)>.7)>=2))
        peaks.append(float(np.max(np.quantile(v,.3,axis=1))))
    if all(active):
        # Online avatars can retain a dim green shell after their turn. Only
        # resolve the conflict when one broad timer is near full brightness
        # and the other border remains distinctly dim. Equal bright borders,
        # uncertain exposure, and missing shells still decline ownership.
        if sum(strong)==1:
            owner=strong.index(True)
            if peaks[1-owner]<=235 and peaks[owner]-peaks[1-owner]>=20:
                return owner
        return None
    if not any(active) and dim_shell:return -2 if allow_dim_depletion else None
    return active.index(True) if any(active) else -1


def turn_border(rgb,table):
    return _turn_border(rgb,table)


def active_turn(rgb,table,*,allow_orange_presence=False):
    """Practice owner read, including the timer sides after its bottom empties.

    Preserve the lower-border signal for held-pull timeout detection. Here we
    can recover an owner on mid-turn startup from broad green side/top runs.
    Both avatar bases must still be readable; a dim/covered HUD never qualifies.
    """
    lower=_turn_border(rgb,table,allow_dim_depletion=True,allow_orange_presence=allow_orange_presence)
    if lower not in (-1,-2):return lower
    x,y,w,_=table;active=[]
    for center in (.375,.625):
        boxes=[(center-.055,-.253,center-.046,-.186,'vertical'),
               (center+.046,-.253,center+.055,-.186,'vertical'),
               (center-.027,-.278,center+.027,-.268,'horizontal')]
        found=False
        for left,top,right,bottom,axis in boxes:
            l,t,r,b=round(x+w*left),round(y+w*top),round(x+w*right),round(y+w*bottom)
            if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0]:continue
            hsv=cv2.cvtColor(rgb[t:b,l:r],cv2.COLOR_RGB2HSV);h,s,v=cv2.split(hsv)
            green=(h>=35)&(h<=85)&(s>60)&(v>180)
            progress=green.any(axis=1 if axis=='vertical' else 0)
            # A contiguous run, not unrelated green pixels in avatar artwork.
            edges=np.diff(np.r_[False,progress,False].astype(np.int8))
            starts=np.flatnonzero(edges==1);ends=np.flatnonzero(edges==-1)
            if len(starts) and max(ends-starts)>=max(5,round(.023*w)):found=True
        active.append(found)
    if all(active):return None
    # Dim inactive frames prove presence, never ownership. When the bottom
    # has emptied, only separate bright side/top progress can recover owner.
    return active.index(True) if any(active) else (None if lower==-2 else -1)


class TurnResetWatch:
    """Confirm a fresh timer during one held pull; never infer from a blank HUD."""
    def __init__(self):self.reset()
    def reset(self):
        self.baseline=None;self.pending=None;self.count=0;self.at=None
    def observe(self,reading,now):
        if self.at is not None and now-self.at>1:
            self.reset()  # A capture gap cannot establish a turn transition.
        if reading is None:
            self.pending=None;self.count=0
            return False
        self.at=now
        self.count=self.count+1 if self.pending==reading else 1
        self.pending=reading
        if self.count<2:return False
        previous=self.baseline;self.baseline=reading
        # Disappearing timer progress is normal. Reappearing at the bottom
        # after depletion, or lighting the other player, starts a new turn.
        return previous is not None and reading>=0 and previous!=reading


class PlayerTurnWatch:
    """Debounce the visible HUD; never treat an unreadable HUD as our turn."""
    def __init__(self):self.reset()
    def reset(self):
        self.player=None;self.active_player=None;self.pending=None;self.count=0;self.last=None;self.readable=False
    def observe(self,reading,now):
        if self.last is not None and now-self.last>1.5:
            # A slow vision job loses continuity, not the last confirmed owner.
            # Require two new readings before allowing scans, but do not invent
            # another turn when the same player's timer is seen again.
            self.pending=None;self.count=0;self.readable=False
        self.last=now
        if reading is None:
            self.readable=False;self.pending=None;self.count=0;return False
        self.count=self.count+1 if self.pending==reading else 1;self.pending=reading
        self.readable=self.count>=2
        if self.count<2:return False
        previous=self.player;self.player=reading
        if reading>=0:self.active_player=reading
        return reading==0 and previous!=0
