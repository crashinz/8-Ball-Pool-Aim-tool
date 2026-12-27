"""Refine an already identified, unobscured cue body without moving its map."""
import cv2
import numpy as np
from cue_visibility import white_occlusion


def refine(rgb,guess,radius):
    if rgb is None or not rgb.size or guess is None or radius<4:return None
    if white_occlusion(rgb,guess,radius):return None
    initial=np.asarray(guess,dtype=float)
    if not np.isfinite(initial).all():return None
    left,top=np.floor(initial-radius*2).astype(int)
    right,bottom=np.ceil(initial+radius*2).astype(int)
    if left<0 or top<0 or right>rgb.shape[1] or bottom>rgb.shape[0]:return None
    patch=rgb[top:bottom,left:right];center=initial-[left,top]
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    yy,xx=np.mgrid[:patch.shape[0],:patch.shape[1]]
    distance=np.hypot(xx-center[0],yy-center[1])
    white=(hsv[:,:,1]<75)&(hsv[:,:,2]>150)
    core=distance<radius*.65
    if not core.any() or white[core].mean()<.55:return None
    image=patch.astype(np.float32)
    angles=np.arange(96)*2*np.pi/96
    unit=np.column_stack((np.cos(angles),np.sin(angles)))
    distances=np.arange(radius*.82,radius*1.45,.15)
    for _ in range(3):
        coords=center+unit[:,None,:]*distances[None,:,None]
        values=cv2.remap(image,coords[:,:,0].astype(np.float32),coords[:,:,1].astype(np.float32),cv2.INTER_LINEAR)
        gradients=np.linalg.norm(values[:,2:]-values[:,:-2],axis=2)
        indexes=np.argmax(gradients,axis=1)+1
        strengths=gradients[np.arange(len(unit)),indexes-1]
        points=center+unit*distances[indexes,None]
        keep=strengths>max(10,float(np.percentile(strengths,20)))
        if keep.sum()<64:return None
        fitted=np.r_[center,np.median(distances[indexes])]
        for _ in range(8):
            offset=fitted[:2]-points;lengths=np.linalg.norm(offset,axis=1)
            if np.min(lengths)<1e-6:return None
            residual=lengths-fitted[2]
            weight=np.minimum(1,.5/np.maximum(abs(residual),1e-9))*keep
            jacobian=np.column_stack((offset/lengths[:,None],-np.ones(len(lengths))))
            fitted+=np.linalg.lstsq(jacobian*np.sqrt(weight[:,None]),-residual*np.sqrt(weight),rcond=None)[0]
        center=fitted[:2]
    result=center+[left,top]
    centered_distance=np.hypot(xx-center[0],yy-center[1])
    core=centered_distance<radius*.65
    band=(centered_distance>radius*.55)&(centered_distance<radius*.85)
    if (not np.isfinite(fitted).all() or np.linalg.norm(result-initial)>radius*.5
            or not radius*.9<fitted[2]<radius*1.2
            or white[core].mean()<.65 or not band.any() or white[band].mean()<.65
            or np.median(abs(residual[keep]))>max(.25,radius*.025)):return None
    return tuple(result)


def on_ray(rgb,cue,radius,origin,direction):
    """Use the body only along the ray; its fitted intercept stays unchanged."""
    center=refine(rgb,cue,radius)
    if center is None:return origin
    origin=np.asarray(origin,dtype=float);direction=np.asarray(direction,dtype=float)
    return tuple(origin+direction*np.dot(np.asarray(center)-origin,direction))
