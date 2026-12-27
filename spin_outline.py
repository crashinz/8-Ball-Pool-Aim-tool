"""Recover a circular HUD outline from a long overlapping cue contour."""
import math
import cv2,numpy as np


def consensus(points,baseline):
    # Preserve the existing clean/near-circular fit and avoid extra work in
    # the normal capture loop. Uniformly scaled HUD artwork should be round.
    if min(baseline[1])<=0 or max(baseline[1])/min(baseline[1])<1.035:return baseline
    xy=points.reshape(-1,2).astype(float);n=len(xy);radius=sum(baseline[1])/4
    rng=np.random.default_rng(172);best=None
    for _ in range(512):
        p=xy[rng.choice(n,3,replace=False)]
        a=2*(p[1:]-p[0]);b=(p[1:]**2).sum(axis=1)-(p[0]**2).sum()
        if abs(np.linalg.det(a))<radius**2*.2:continue
        center=np.linalg.solve(a,b);candidate_radius=np.linalg.norm(p[0]-center)
        if not .8*radius<candidate_radius<1.15*radius:continue
        residual=abs(np.linalg.norm(xy-center,axis=1)-candidate_radius)
        mask=residual<.65
        score=(int(mask.sum()),-float(np.minimum(residual,.65).sum()))
        if best is None or score>best[0]:best=(score,mask)
    if best is None or best[1].sum()<max(30,n*.28):return baseline
    mask=best[1];fit=cv2.fitEllipse(points[mask]);(cx,cy),(w,h),_=fit
    if min(w,h)<=0 or max(w,h)/min(w,h)>1.035:return baseline
    angles=np.sort(np.arctan2(xy[mask,1]-cy,xy[mask,0]-cx))
    if np.diff(np.r_[angles,angles[0]+2*math.pi]).max()>math.radians(140):return baseline
    if len(set(np.floor((angles+math.pi)/(math.pi/6))))<8:return baseline
    return fit
