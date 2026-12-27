"""Refine isolated dark brown bodies without including the blue cloth shadow."""
import cv2
import numpy as np
from ball_identity import identify
from cue_visibility import prohibition_marker,white_occlusion


def refine(rgb,centers,identities,radius):
    result=list(centers)
    if rgb is None or not rgb.size or radius<4:return result
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    for i,((x,y),identity) in enumerate(zip(centers,identities)):
        if identity.candidates not in ((),(7,15)):continue
        if any(j!=i and np.hypot(x-c[0],y-c[1])<radius*2.7 for j,c in enumerate(centers)):continue
        if white_occlusion(rgb,(x,y),radius) or prohibition_marker(rgb,(x,y),radius):continue
        left,top=int(x-radius*1.6),int(y-radius*1.6)
        right,bottom=int(x+radius*1.6+1),int(y+radius*1.6+1)
        if left<0 or top<0 or right>rgb.shape[1] or bottom>rgb.shape[0]:continue
        h,s,v=cv2.split(hsv[top:bottom,left:right]);yy,xx=np.mgrid[top:bottom,left:right]
        near=np.hypot(xx-x,yy-y)<radius*1.5
        pigment=((h>165)|(h<19))&(s>90)
        white=(s<90)&(v>150)
        fits=[]
        for cutoff in (55,75):
            mask=(((pigment&(v>cutoff))|white)&near).astype(np.uint8)
            contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
            if not contours:break
            contour=max(contours,key=cv2.contourArea);(cx,cy),r=cv2.minEnclosingCircle(contour)
            # Dark stripe gaps may remove half the filled contour, but the
            # enclosing outline must still occupy a nearly circular body.
            area=np.pi*r*r
            if (not radius*.85<r<radius*1.15 or cv2.contourArea(contour)<area*.50
                    or cv2.contourArea(cv2.convexHull(contour))<area*.78):break
            disk=(xx-left-cx)**2+(yy-top-cy)**2<r*r
            if (np.count_nonzero(mask[disk])<area*.45
                    or np.count_nonzero((pigment&(v>55)&(v<155))[disk])<area*.10):break
            point=(cx+left,cy+top)
            if np.hypot(point[0]-x,point[1]-y)>radius*.6:break
            fits.append(point)
        if len(fits)!=2 or np.linalg.norm(np.subtract(*fits))>=radius*.12:continue
        point=tuple(float(v) for v in np.mean(fits,axis=0))
        if identify(rgb,[point],radius)[0].candidates!=(7,15):continue
        result[i]=point
    return result
