"""Small, local number-badge template reader constrained by ball color."""
from functools import lru_cache
import cv2
import numpy as np
from number_templates import TEMPLATES


@lru_cache(maxsize=16)
def templates(number):
    result=[]
    for n,w,h,data in TEMPLATES:
        if n!=number:continue
        raw=np.unpackbits(np.frombuffer(bytes.fromhex(data),np.uint8))[:w*h].reshape(h,w).astype(np.float32)
        result.append((w/h,cv2.resize(raw,(16,24),interpolation=cv2.INTER_AREA)))
    return result


def read_number(rgb,center,radius,candidates):
    x,y=center;r=radius
    left,top=max(0,int(x-r-1)),max(0,int(y-r-1))
    right,bottom=min(rgb.shape[1],int(x+r+2)),min(rgb.shape[0],int(y+r+2))
    patch=cv2.resize(rgb[top:bottom,left:right],None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    yy,xx=np.mgrid[:patch.shape[0],:patch.shape[1]]
    distance=np.hypot(xx-(x-left)*4,yy-(y-top)*4)/(4*r)
    white=((hsv[:,:,1]<110)&(hsv[:,:,2]>145)).astype(np.uint8)*255
    filled=cv2.morphologyEx(white,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(13,13)))
    ink=((hsv[:,:,1]<110)&(hsv[:,:,2]<145)&(filled>0)&(distance<.67)).astype(np.uint8)
    count,labels,stats,_=cv2.connectedComponentsWithStats(ink)
    keep=[i for i in range(1,count) if stats[i,4]>=7]
    if not keep:return None,0.
    ink=np.isin(labels,keep).astype(np.float32)
    ys,xs=np.nonzero(ink)
    if not len(xs):return None,0.
    ink=ink[ys.min():ys.max()+1,xs.min():xs.max()+1]
    h,w=ink.shape;ratio=w/h
    if not .27*r*4<h<1.05*r*4 or w>1.3*r*4:return None,0.
    normalized=cv2.resize(ink,(16,24),interpolation=cv2.INTER_AREA)
    scores=[]
    for number in candidates:
        best=min((float(np.mean(abs(normalized-template)))+.20*abs(np.log(ratio/aspect))
                  for aspect,template in templates(number)),default=1.)
        scores.append((best,number))
    scores.sort()
    margin=scores[1][0]-scores[0][0] if len(scores)>1 else 1
    if scores[0][0]<.29 and margin>.035:return scores[0][1],1-scores[0][0]
    return None,1-scores[0][0]
