"""Recognize the timer shell independently of its avatar artwork."""
import cv2
import numpy as np


def visible(rgb,table,center,require_exposure=True,allow_orange=False):
    x,y,w,_=table
    def patch(l,t,r,b):
        l,t,r,b=round(x+w*l),round(y+w*t),round(x+w*r),round(y+w*b)
        if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0] or r<=l or b<=t:return None
        return cv2.cvtColor(rgb[t:b,l:r],cv2.COLOR_RGB2HSV)
    # Portraits may legitimately be flat, dark, bright or partly animated.
    # Only the four outer frame segments establish HUD presence. Ownership
    # and exposure still require the separate bright timer-border signal.
    edges=((center-.056,-.251,center-.045,-.190,1),
           (center+.045,-.251,center+.056,-.190,1),
           (center-.030,-.279,center+.030,-.264,0),
           (center-.030,-.175,center+.030,-.161,0))
    matched=0;exposed=0;dim_green=0;neutral=0;coverage=[];progress=[];dim_coverage=[]
    for l,t,r,b,axis in edges:
        p=patch(l,t,r,b)
        if p is None:return False
        h,s,v=cv2.split(p)
        shell=(((h>=35)&(h<=85)&(s>40)&(v>=35))|((s<80)&(v>=45)))
        if allow_orange:shell|=(h>=8)&(h<=30)&(s>=160)&(v>=225)
        # Each long segment needs a continuous shell across nearly its length.
        matched+=np.mean(shell.any(axis=axis))>=.90
        exposed+=np.mean((shell&(v>=110)).any(axis=axis))>=.25
        dim_green+=np.mean(((h>=35)&(h<=85)&(s>40)&(v>=55)&(v<=140)).any(axis=axis))>=.90
        neutral+=np.mean(((s<80)&(v>=65)).any(axis=axis))>=.90
        coverage.append(float(np.mean(shell.any(axis=axis))))
        progress.append(float(np.mean(((h>=35)&(h<=85)&(s>60)&(v>=245)).any(axis=axis))))
        dim_shell=((h>=35)&(h<=85)&(s>40)&(v>=55)&(v<=140))|((s<80)&(v>=65))
        dim_coverage.append(float(np.mean(dim_shell.any(axis=axis))))
    # A complete dim green or gray shell establishes inactive HUD presence.
    # Gray is common after an opponent's pot; demanding bright portrait pixels
    # makes ownership depend on artwork. This fallback never establishes an
    # owner: turn_detection still requires separate bright timer progress.
    # A thin cue shaft can cross one edge of the ACTIVE frame. Three intact
    # edges, at least three quarters of the fourth, and bright green progress
    # on two separate edges establish it without reading portrait pixels.
    partial_active=(matched>=3 and min(coverage)>=.75 and max(progress)>=.90
                    and sum(value>=.25 for value in progress)>=2)
    # A cue can also cross the INACTIVE frame. Three long intact edges,
    # at least70% of the remaining edge,90% total coverage, an intact neutral
    # edge and the normal exposed-shell check establish presence only. This
    # branch requires a separate bright
    # timer on the other avatar in turn_detection; it cannot retain an owner
    # after the timer vanishes or authorize a dark/missing HUD.
    partial_inactive=(not require_exposure and matched>=3 and
                      min(coverage)>=.70 and np.mean(coverage)>=.90 and neutral>=1 and exposed>=1)
    # During online play the inactive shell can mix dim green and gray edges.
    # A narrow stick crossing need not leave a bright portrait/frame pixel.
    # Require all four complete shell segments plus three long dim/gray runs;
    # this establishes presence only, never ownership or cached timer credit.
    mixed_inactive=(not require_exposure and matched==4 and dim_green>=1 and neutral>=1
                    and sum(v>=.90 for v in dim_coverage)>=3
                    and min(dim_coverage)>=.85 and np.mean(dim_coverage)>=.93)
    return partial_active or partial_inactive or mixed_inactive or (matched==4 and (exposed>=1 or
        (not require_exposure and (dim_green==4 or neutral==4))))
