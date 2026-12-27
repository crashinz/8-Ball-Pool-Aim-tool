"""Subpixel brightness fit inside an already validated white aiming ray."""
import cv2
import numpy as np


def refine(rgb,origin,direction,begin,end,radius):
    origin=np.asarray(origin,dtype=float);direction=np.asarray(direction,dtype=float)
    normal=np.array([-direction[1],direction[0]])
    along=np.arange(max(begin,4*radius),end,.5)
    if len(along)<50:return None
    across=np.arange(-3.5,3.501,.2)
    points=origin+along[:,None,None]*direction+across[None,:,None]*normal
    signal=cv2.remap((rgb.min(axis=2).astype(np.float32)-.8*np.ptp(rgb.astype(np.float32),axis=2)),points[:,:,0].astype(np.float32),
        points[:,:,1].astype(np.float32),cv2.INTER_LINEAR)
    # Chromatic pixels lose weight before interpolation, excluding bright
    # blue cloth while retaining the anti-aliased white core. A brightness-
    # only cutoff can bias the centroid toward the sampling band's edge.
    weight=np.maximum(0,signal-100)
    mass=weight.sum(axis=1);valid=mass>100
    if valid.mean()<.9:return None
    center=(weight@across)/np.maximum(mass,1e-9)
    slope,intercept=np.polyfit(along[valid],center[valid],1)
    for _ in range(3):
        valid &= abs(center-slope*along-intercept)<.5
        if valid.sum()<50 or np.ptp(along[valid])<radius*3:return None
        slope,intercept=np.polyfit(along[valid],center[valid],1)
    if abs(intercept)>1.5 or abs(slope)>.01:return None
    if np.sqrt(np.mean((center[valid]-slope*along[valid]-intercept)**2))>.25:return None
    result=direction+normal*slope;result/=np.linalg.norm(result)
    return tuple(result),tuple(origin+normal*intercept)
