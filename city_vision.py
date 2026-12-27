"""Recognize navigation and results, never infer an entry from card position."""
import base64,zlib
from functools import lru_cache
import cv2
import numpy as np
from city_ui_reference import REFERENCES

from city_catalogue_data import AUTOMATIC_CITIES as CITIES
ORDER=('London','Sydney','Moscow')


@lru_cache(None)
def patch(name):
    item=REFERENCES[name]
    return np.frombuffer(zlib.decompress(base64.b64decode(item['pixels'])),np.uint8).reshape(item['shape'])


def locate(gray,name):
    template=patch(name);best=None
    # Navigation runs only between games, not on a player's shot clock.
    for scale in np.arange(.5,1.61,.04):
        w,h=round(template.shape[1]*scale),round(template.shape[0]*scale)
        if w>=gray.shape[1] or h>=gray.shape[0]:continue
        t=cv2.resize(template,(w,h),interpolation=cv2.INTER_AREA)
        _,score,_,point=cv2.minMaxLoc(cv2.matchTemplate(gray,t,cv2.TM_CCOEFF_NORMED))
        if best is None or score>best[0]:best=(score,point,scale)
    if best is None or best[0]<.80:return None
    # Refine scale; coarse scale alone drifts far from the anchor.
    peak=best[2]
    for scale in np.arange(max(.45,peak-.04),peak+.041,.005):
        w,h=round(template.shape[1]*scale),round(template.shape[0]*scale)
        if w>=gray.shape[1] or h>=gray.shape[0]:continue
        t=cv2.resize(template,(w,h),interpolation=cv2.INTER_AREA)
        _,score,_,point=cv2.minMaxLoc(cv2.matchTemplate(gray,t,cv2.TM_CCOEFF_NORMED))
        if score>best[0]:best=(score,point,scale)
    if best[0]<.91:return None
    score,(x,y),scale=best;rx,ry,_,_=REFERENCES[name]['rect']
    return (x-rx*scale,y-ry*scale,scale)


def score_at(gray,name,frame,reference=None):
    ox,oy,s=frame;rx,ry,w,h=reference or REFERENCES[name]['rect']
    x,y=round(ox+rx*s),round(oy+ry*s);w,h=round(w*s),round(h*s)
    pad=max(3,round(5*s));l,t=max(0,x-pad),max(0,y-pad)
    r,b=min(gray.shape[1],x+w+pad),min(gray.shape[0],y+h+pad)
    template=cv2.resize(patch(name),(w,h),interpolation=cv2.INTER_AREA)
    crop=gray[t:b,l:r]
    if crop.shape[0]<h or crop.shape[1]<w:return 0.
    return float(cv2.minMaxLoc(cv2.matchTemplate(crop,template,cv2.TM_CCOEFF_NORMED))[1])


def point(frame,xy):
    x,y,s=frame;return (round(x+xy[0]*s),round(y+xy[1]*s))


def arrow_frame(gray,frame):
    """Use the widely separated arrows to resolve scale beyond icon rounding."""
    ox,oy,s=frame;points=[]
    for name in ('left_arrow','right_arrow'):
        x,y,w,h=REFERENCES[name]['rect'];px,py=point(frame,(x,y))
        w,h=round(w*s),round(h*s);pad=round(40*s)
        l,t=max(0,px-pad),max(0,py-pad);r,b=min(gray.shape[1],px+w+pad),min(gray.shape[0],py+h+pad)
        if r-l<w or b-t<h:return None
        template=cv2.resize(patch(name),(w,h),interpolation=cv2.INTER_AREA)
        _,score,_,loc=cv2.minMaxLoc(cv2.matchTemplate(gray[t:b,l:r],template,cv2.TM_CCOEFF_NORMED))
        if score<.89:return None
        points.append((l+loc[0],t+loc[1]))
    scale=(points[1][0]-points[0][0])/(1000-271)
    if abs(scale-s)>.055 or abs(points[1][1]-points[0][1])>3*scale:return None
    result=(points[0][0]-271*scale,points[0][1]-354*scale,scale)
    return result if score_at(gray,'back_lobby',result)>=.85 else None


def winner_score(gray,frame,left):
    ox,oy,s=frame;x1=380 if left else 705;x2=x1+245
    l,t=point(frame,(x1,237));r,b=point(frame,(x2,305))
    if l<0 or t<0 or r>gray.shape[1] or b>gray.shape[0]:return 0.
    return max(float(cv2.minMaxLoc(cv2.matchTemplate(gray[t:b,l:r],
        cv2.resize(template,(round(180*s),round(42*s)),interpolation=cv2.INTER_AREA),
        cv2.TM_CCOEFF_NORMED))[1]) for template in winner_templates())


@lru_cache(None)
def winner_templates():
    from city_winner_reference import PIXELS
    alternate=np.frombuffer(zlib.decompress(base64.b64decode(PIXELS)),np.uint8).reshape(42,180)
    return patch('winner'),alternate


def result_frame(gray,frame):
    ox,oy,s=frame;x,y,w,h=REFERENCES['versus']['rect'];px,py=point(frame,(x,y))
    w,h=round(w*s),round(h*s);pad=round(40*s)
    l,t=max(0,px-pad),max(0,py-pad);r,b=min(gray.shape[1],px+w+pad),min(gray.shape[0],py+h+pad)
    if r-l<w or b-t<h:return None
    template=cv2.resize(patch('versus'),(w,h),interpolation=cv2.INTER_AREA)
    _,score,_,loc=cv2.minMaxLoc(cv2.matchTemplate(gray[t:b,l:r],template,cv2.TM_CCOEFF_NORMED))
    if score<.88:return None
    ax,ay=point(frame,(238,629));vx,vy=l+loc[0],t+loc[1]
    dx,dy=x-238,y-629;scale=((vx-ax)*dx+(vy-ay)*dy)/(dx*dx+dy*dy)
    if abs(scale-s)>.055:return None
    result=(ax-238*scale,ay-629*scale,scale)
    return result if score_at(gray,'back_result',result)>=.85 else None


def read(rgb,*,prefer_result=False):
    if rgb is None:return None
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    # Match/result observation should not spend its freshness allowance on
    # the expensive full-frame lobby search before checking the winner.
    # Only the order changes; every independent anchor and threshold remains.
    for kind in (('result','lobby') if prefer_result else ('lobby','result')):
        if kind=='lobby':
            frame=locate(gray,'back_lobby')
            frame=arrow_frame(gray,frame) if frame else None
            if frame:
                found=[c for c in CITIES if min(score_at(gray,c,frame),score_at(gray,c+'_fee',frame))>=.92]
                return dict(kind='lobby',city=found[0] if len(found)==1 else None,frame=frame,
                            left=point(frame,(287,396)),right=point(frame,(1015,396)),entry=point(frame,(650,427)))
        else:
            frame=locate(gray,'back_result')
            frame=result_frame(gray,frame) if frame else None
            if frame and score_at(gray,'versus',frame)>=.90:
                right=winner_score(gray,frame,False)
                left=winner_score(gray,frame,True)
                if max(left,right)>=.91 and min(left,right)<.8:
                    return dict(kind='result',won=left>right,frame=frame,back=point(frame,(261,651)))
    frame=locate(gray,'home_play')
    if frame:return dict(kind='home',frame=frame,play=point(frame,(447,414)))
    return None
