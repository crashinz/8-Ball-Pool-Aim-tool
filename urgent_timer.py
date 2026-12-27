"""Fresh orange progress can corroborate an already bound online own turn."""
import cv2
import numpy as np
from turn_detection import _turn_border,active_turn


def orange_corner(rgb,table,center):
    """Connected top stroke and rounded outer corner, outside avatar artwork."""
    x,y,w,_=table
    l,t,r,b=(round(v) for v in (x+w*(center-.057),y-w*.282,
                               x+w*(center+.057),y-w*.254))
    if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0]:return False
    h,s,v=cv2.split(cv2.cvtColor(rgb[t:b,l:r],cv2.COLOR_RGB2HSV))
    mask=((h>=8)&(h<=30)&(s>=160)&(v>=225)).astype(np.uint8)
    count,labels=cv2.connectedComponents(mask,8)
    yy,xx=np.indices(mask.shape);xx=(xx+l-x)/w-center;yy=(yy+t-y)/w
    top=(abs(xx)<=.027)&(yy>=-.278)&(yy<=-.268)
    corners=(abs(xx)>=.034)&(abs(xx)<=.055)&(yy>=-.268)&(yy<=-.256)
    for label in range(1,count):
        connected=labels==label
        if (np.count_nonzero((connected&top).any(axis=0))>=max(5,round(.018*w))
                and np.count_nonzero((connected&corners).any(axis=1))>=max(2,round(.004*w))):
            return True
    return False


def orange_owner(rgb,table):
    # Preserve missing/ambiguous HUD rejection and any ordinary green owner.
    if active_turn(rgb,table,allow_orange_presence=True) not in (-1,None):return None
    if _turn_border(rgb,table,allow_dim_depletion=True,allow_orange_presence=True) not in (-1,-2):return None
    x,y,w,_=table;owners=[]
    for center in (.375,.625):
        arms=[]
        for left,top,right,bottom,axis in (
            (center-.055,-.253,center-.046,-.186,1),
            (center+.046,-.253,center+.055,-.186,1),
            (center-.027,-.278,center+.027,-.268,0)):
            l,t,r,b=round(x+w*left),round(y+w*top),round(x+w*right),round(y+w*bottom)
            if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0]:return None
            h,s,v=cv2.split(cv2.cvtColor(rgb[t:b,l:r],cv2.COLOR_RGB2HSV))
            orange=(h>=8)&(h<=30)&(s>=160)&(v>=225)
            progress=orange.any(axis=axis)
            edges=np.diff(np.r_[False,progress,False].astype(np.int8))
            lengths=np.flatnonzero(edges==-1)-np.flatnonzero(edges==1)
            arms.append(bool(len(lengths) and max(lengths)>=max(5,round(.018*w))))
        owners.append(((arms[0] or arms[1]) and arms[2]) or orange_corner(rgb,table,center))
    return owners.index(True) if sum(owners)==1 else None


def own_turn(rgb,table,data,anchor,identity):
    """Diagnostic state gates fresh connected progress, never replaces it."""
    c=data.get('controls') or {};turn=c.get('turnState') or {}
    if (anchor.table is None or anchor.key!=identity or tuple(table)!=tuple(anchor.table) or
        data.get('sceneStatus')!='running' or data.get('status')!='stationary' or
        c.get('visible')!=1 or c.get('phase')!=6 or c.get('diagnosticOnly') or
        c.get('opponentCue',{}).get('gameMode')!=5 or
        turn.get('status')!='observed-turn-state' or turn.get('source')!='game-state-stack' or
        turn.get('role')!='local' or turn.get('stateId')!=4):return None
    return 0 if orange_owner(rgb,table)==0 else None
