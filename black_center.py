"""Refine an identified, isolated 8 ball without fitting its blue cloth shadow."""
import cv2
import numpy as np
from cue_visibility import white_occlusion


def refine(rgb,guess,radius):
    if rgb is None or not rgb.size or radius<4 or not np.isfinite(guess).all():return None
    if white_occlusion(rgb,guess,radius):return None
    center=np.array(guess,dtype=float)
    left,top=np.floor(center-radius*1.65).astype(int)
    right,bottom=np.ceil(center+radius*1.65).astype(int)
    if left<0 or top<0 or right>rgb.shape[1] or bottom>rgb.shape[0]:return None
    hsv=cv2.cvtColor(rgb[top:bottom,left:right],cv2.COLOR_RGB2HSV)
    yy,xx=np.mgrid[top:bottom,left:right]
    near=np.hypot(xx-center[0],yy-center[1])<radius*1.5
    core=np.hypot(xx-center[0],yy-center[1])<radius*.65
    # A white marker, cue, colored ball or empty cloth cannot supply this fit.
    if not core.any():return None
    bright_core=np.median(hsv[:,:,2][core])>100
    fits=[]
    for saturation in (60,90):
        mask=((hsv[:,:,1]<saturation)&near).astype(np.uint8)
        contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
        if not contours:return None
        contour=max(contours,key=cv2.contourArea);points=contour[:,0,:].astype(float)
        if len(points)<20:return None
        if np.max(np.linalg.norm(points+[left,top]-center,axis=1))>radius*1.48:return None
        xy,r=cv2.minEnclosingCircle(contour);fit=np.r_[xy,r]
        for _ in range(8):
            offset=fit[:2]-points;length=np.linalg.norm(offset,axis=1)
            if length.min()<1e-8:return None
            residual=length-fit[2]
            weight=np.sqrt(np.minimum(1,.5/np.maximum(abs(residual),1e-9)))
            jacobian=np.column_stack((offset/length[:,None],-np.ones(len(length))))
            fit+=np.linalg.lstsq(jacobian*weight[:,None],-residual*weight,rcond=None)[0]
        measured=fit[:2]+[left,top]
        if (not np.isfinite(fit).all() or not radius*(.8 if bright_core else .85)<fit[2]<radius*1.15
                or cv2.contourArea(contour)<np.pi*fit[2]**2*.75
                or np.median(abs(residual))>max(.3,radius*.05)
                or np.linalg.norm(measured-center)>radius*.55):return None
        if bright_core:
            # The white number disk can face the camera and fill most of
            # the core. Its surrounding dark, neutral body must still be
            # present around the fitted circle; a cue/marker cannot pass.
            distance=np.hypot(xx-measured[0],yy-measured[1])/fit[2]
            rim=(distance>.6)&(distance<.98)
            if not rim.any() or np.mean(((hsv[:,:,1]<90)&(hsv[:,:,2]<100))[rim])<.45:return None
        fits.append(measured)
    if np.linalg.norm(fits[0]-fits[1])>radius*.15:return None
    return tuple(float(v) for v in np.mean(fits,axis=0))


def refine_known(rgb,centers,identities,radius):
    result=list(centers)
    for i,(center,identity) in enumerate(zip(centers,identities)):
        if identity.candidates!=(8,):continue
        if any(i!=j and np.linalg.norm(np.subtract(center,c))<radius*2.7 for j,c in enumerate(centers)):continue
        measured=refine(rgb,center,radius)
        if measured is not None:result[i]=measured
    return result


def recover_isolated(rgb,centers,identities,radius,*,allow_colored=False):
    """Recognize one undecided dark sphere from two agreeing gray contours."""
    from ball_identity import Identity
    if any(v.candidates==(8,) for v in identities):return list(identities)
    supported=[]
    for i,(center,identity) in enumerate(zip(centers,identities)):
        if identity.candidates and (not allow_colored or identity.number==0):continue
        if any(i!=j and np.linalg.norm(np.subtract(center,c))<radius*2.7 for j,c in enumerate(centers)):continue
        if refine(rgb,center,radius) is not None:supported.append(i)
    result=list(identities)
    if len(supported)==1:result[supported[0]]=Identity((8,),8,.9)
    return result
