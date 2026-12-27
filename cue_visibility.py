"""Reject broad white UI occlusion around an otherwise white cue candidate."""
import cv2
import numpy as np


# Red stroke of the game's wrong-ball/placement prohibition icon, including
# its broken outer ring and diagonal slash. Unlike a ball it accompanies the
# broad white hand. Match the visible UI shape; color alone is insufficient.
_PROHIBITION=np.array([[int(c) for c in row] for row in (
    '00000000111000000000000','00000011110000000000000',
    '00000011100000000000000','00000111000000000000000',
    '00001110000000000000000','00001100000000000000000',
    '00001100000000011000000','00001100000000111000000',
    '00011100000001110000000','00001100000011100000000',
    '00001100000111000000000','00001100001000000000000',
    '00001100010000000000000','00000110100000000000000',
    '00000111100000000000000','00000011100000000000000',
    '00000001110000000000000','00000000111110000000000',
    '00000000000111110000000','00000000000000000000000',
    '00000000000000000000000','00000000000000000000000',
    '00000000000000000000000')],dtype=np.float32)


def prohibition_marker(rgb,center,radius):
    """Recognize the hand's red UI icon without treating real red balls as UI."""
    if rgb is None or not rgb.size or radius<=0:return False
    x,y=center
    # Normalize by physical ball radius, allowing a small circle-fit offset.
    coords=np.arange(-20,21,dtype=np.float32)*(radius/8.5)
    xx,yy=np.meshgrid(coords+x,coords+y)
    patch=cv2.remap(rgb,xx,yy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    red=(((hsv[:,:,0]<9)|(hsv[:,:,0]>170))&(hsv[:,:,1]>120)&(hsv[:,:,2]>130)).astype(np.float32)
    score=cv2.matchTemplate(red,_PROHIBITION,cv2.TM_CCOEFF_NORMED)
    _,best,_,(dx,dy)=cv2.minMaxLoc(score)
    icon=(x+(dx+11-20)*radius/8.5,y+(dy+11-20)*radius/8.5)
    return best>.76 and white_occlusion(rgb,icon,radius)


def white_occlusion(rgb,center,radius,*,exclude_body=None):
    if rgb is None or not rgb.size or center is None or radius<=0:return False
    x,y=center
    left,top=max(0,int(x-radius*2.2)),max(0,int(y-radius*2.2))
    right,bottom=min(rgb.shape[1],int(x+radius*2.2+1)),min(rgb.shape[0],int(y+radius*2.2+1))
    patch=rgb[top:bottom,left:right]
    if not patch.size:return False
    yy,xx=np.mgrid[top:bottom,left:right]
    distance=np.hypot(xx-x,yy-y)/radius
    outside=(distance>1.3)&(distance<2.1)
    if outside.sum()<20:return False
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    white=(hsv[:,:,1]<75)&(hsv[:,:,2]>150)
    if exclude_body is not None:
        # A separately accepted moving cue outline may itself enter the old
        # reference's outer annulus. Remove only that physical body when
        # deciding whether a broad placement hand still covers the reference.
        bx,by=exclude_body
        white=white&(np.hypot(xx-bx,yy-by)>radius*1.15)
    # A thin guideline occupies little of this annulus. The placement hand
    # extends well beyond a ball's edge across a broad part of it. Decline
    # an occluded cue rather than locating it from the hand's white surface.
    spill=float(np.mean(white[outside]))
    band=(distance>.55)&(distance<.85)
    # The tapered palm can itself look like a small white ball. Its sparse
    # edge plus white pixels beyond the fitted circle distinguish it from a
    # slightly oversized real ball, whose inner band remains filled.
    return spill>.18 or (spill>.10 and band.any() and float(np.mean(white[band]))<.90)
