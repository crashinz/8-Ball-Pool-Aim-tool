"""Recover short, nearly head-on guides using independent ring/ray/shaft evidence."""
import math
import cv2
import numpy as np
from aim_detection import AimReading
from cue_stick import stick_strip, read_stick


def shaft_axis(rgb, cue, direction, width):
    strip=stick_strip(rgb,cue,direction,width)
    hsv=cv2.cvtColor(strip,cv2.COLOR_RGB2HSV)
    h,s,v=cv2.split(hsv)
    wood=(h>5)&(h<43)&(s>65)&(v>55)
    count=wood.sum(axis=1);distance=np.arange(330)
    keep=(distance>25)&(distance<180)&(count>0)&(count<8)
    x=distance[keep];y=(wood@np.arange(-8,9)/np.maximum(1,count))[keep]
    initial=len(x)
    for _ in range(3):
        if len(x)<45 or np.ptp(x)<70:return None
        slope,intercept=np.polyfit(x,y,1)
        good=abs(y-slope*x-intercept)<2
        x,y=x[good],y[good]
    if len(x)<45 or np.ptp(x)<70 or len(x)<initial*.65:return None
    slope,intercept=np.polyfit(x,y,1)
    if abs(slope)>.06 or abs(intercept)>3.5:return None
    if np.sqrt(np.mean((y-slope*x-intercept)**2))>.8:return None
    d=np.asarray(direction);d=d+np.array([-d[1],d[0]])*slope
    return d/np.linalg.norm(d)


def detect(rgb, rect, cue, radius, balls):
    """Known stationary cue only; never create or reposition a ball identity."""
    x,y,w,h=rect;r=radius;c=np.asarray(cue)
    if not balls or r<3:return None
    if not any(3.9*r<np.linalg.norm(np.asarray(b)-c)<8.8*r for b in balls):return None
    crop=rgb[y:y+h,x:x+w]
    if crop.size==0:return None
    h,w=crop.shape[:2]
    hsv=cv2.cvtColor(crop,cv2.COLOR_RGB2HSV)
    white=((hsv[:,:,1]<65)&(hsv[:,:,2]>185)).astype(np.uint8)*255
    yy,xx=np.ogrid[:h,:w]
    core=(xx-c[0])**2+(yy-c[1])**2<(r*.65)**2
    if not core.any() or np.mean(white[core]>0)<.42:return None
    rings=cv2.HoughCircles(white,cv2.HOUGH_GRADIENT,1,max(10,r*1.8),
        param1=80,param2=10,minRadius=max(3,round(r*.8)),maxRadius=round(r*1.5))
    if rings is None:return None
    angles=np.arange(48)*2*np.pi/48
    unit_ring=np.column_stack((np.cos(angles),np.sin(angles)))
    ys,xs=np.nonzero(white);pixels=np.column_stack((xs,ys))
    readings=[]
    for cx,cy,rr in rings[0]:
        ring=np.array([cx,cy]);delta=ring-c;distance=np.linalg.norm(delta)
        if not 2.5*r<distance<6*r:continue
        incoming=delta/distance
        hollow=(xx-cx)**2+(yy-cy)**2<(rr*.65)**2
        if np.mean(white[hollow]>0)>=.4:continue
        rim=ring+unit_ring[:,None,:]*(rr+np.arange(-1,2))[None,:,None]
        ix=np.clip(np.round(rim[:,:,0]).astype(int),0,w-1)
        iy=np.clip(np.round(rim[:,:,1]).astype(int),0,h-1)
        if np.mean(np.any(white[iy,ix]>0,axis=1))<.65:continue
        targets=[np.asarray(b) for b in balls if 1.4*r<np.linalg.norm(np.asarray(b)-ring)<2.8*r
                 and (np.asarray(b)-ring)@incoming>1.2*r]
        if len(targets)!=1:continue
        target=targets[0];axis=target-ring;axis/=np.linalg.norm(axis)
        normal=np.array([-axis[1],axis[0]])
        offsets=pixels-target;along=offsets@axis;across=offsets@normal
        use=(along>1.5*r)&(along<8*r)&(abs(across)<r)
        if use.sum()<20 or np.ptp(along[use])<3*r:continue
        slope,intercept=np.polyfit(along[use],across[use],1)
        residual=across[use]-slope*along[use]-intercept
        if abs(intercept)>.65*r or np.sqrt(np.mean(residual**2))>max(1.1,r*.14):continue
        outgoing=axis+normal*slope;outgoing/=np.linalg.norm(outgoing)
        if outgoing@incoming<math.cos(math.radians(6)):continue
        # A real shaft behind the known cue must agree with this short ray.
        absolute=c+[x,y]
        shaft=shaft_axis(rgb,absolute,outgoing,w)
        if shaft is None or shaft@outgoing<math.cos(math.radians(2)):continue
        shaft=shaft_axis(rgb,absolute,shaft,w)
        if shaft is None or shaft@outgoing<math.cos(math.radians(2)):continue
        if read_stick(rgb,absolute,shaft,w) is None:continue
        side=np.array([-shaft[1],shaft[0]])
        if abs(delta@side)>.4*r:continue
        # Confirm the small visible segment between the body and impact ring.
        ts=np.arange(1.3*r,distance-.85*rr)
        if len(ts)<4:continue
        points=c+ts[:,None,None]*shaft+np.arange(-2,3)[None,:,None]*side
        ix=np.clip(np.round(points[:,:,0]).astype(int),0,w-1)
        iy=np.clip(np.round(points[:,:,1]).astype(int),0,h-1)
        if np.mean(np.any(white[iy,ix]>0,axis=1))<.65:continue
        readings.append(AimReading(tuple(map(float,shaft)),float(distance),tuple(map(float,ring)),
            object_center=tuple(map(float,target)),object_direction=tuple(map(float,outgoing)),precise_direction=True))
    return readings[0] if len(readings)==1 else None
