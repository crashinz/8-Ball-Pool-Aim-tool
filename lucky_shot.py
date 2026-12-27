"""Visual Lucky Shot recognition, independent of standard rack/number rules."""
from dataclasses import dataclass
import math
import cv2
import numpy as np
from ball_detection import BallMap
from ball_identity import Identity


@dataclass
class LuckyTable:
    rect: tuple
    balls: BallMap
    target: tuple  # table-local x, y, outer scoring radius


def detect(rgb):
    if rgb is None or rgb.ndim != 3 or min(rgb.shape[:2]) < 160:return None
    # Bound work independently of desktop resolution.
    scale=min(1.,1400/max(rgb.shape[:2]))
    pic=cv2.resize(rgb,None,fx=scale,fy=scale) if scale<1 else rgb
    hsv=cv2.cvtColor(pic,cv2.COLOR_RGB2HSV)
    hue,sat,val=cv2.split(hsv)
    red=(((hue<12)|(hue>170))&(sat>110)&(val>35)).astype(np.uint8)
    count,_,stats,_=cv2.connectedComponentsWithStats(red)
    pockets=[]
    for x,y,w,h,area in stats[1:]:
        # A cue can split the lower pocket's red rim. Keep the same physical
        # fragments after desktop downsampling; six-ring geometry below still
        # rejects unrelated small red artwork.
        if (max(4,12*scale)<=w<=90 and max(4,10*scale)<=h<=90
                and .65<w/h<1.7 and area>max(8,60*scale*scale)):
            pockets.append((x+w/2,y+h/2,w,h))
    if len(pockets)>60:return None
    matches=[]
    for a in pockets:
        for b in pockets:
            width=b[0]-a[0]
            if width<220 or abs(a[1]-b[1])>width*.015:continue
            if not .035<min(a[2],b[2])/width<.085:continue
            if scale<1:
                # Top corners only propose a crop. This avoids losing a split
                # lower rim to resize rounding; the full-resolution recursion
                # must still find all six pockets and concentric target rings.
                margin=width*.10
                left=max(0,math.floor((a[0]-margin)/scale));top=max(0,math.floor((a[1]-margin)/scale))
                right=min(rgb.shape[1],math.ceil((b[0]+margin)/scale))
                bottom=min(rgb.shape[0],math.ceil((a[1]+width*.56+margin)/scale))
                if max(right-left,bottom-top)<=1400:
                    full=detect(rgb[top:bottom,left:right])
                    if full is not None:
                        rect=(full.rect[0]+left,full.rect[1]+top,*full.rect[2:])
                        if not any(math.dist(rect[:2],v.rect[:2])<4 for v in matches):
                            matches.append(LuckyTable(rect,full.balls,full.target))
                    continue
            for c in pockets:
                height=c[1]-a[1]
                if abs(c[0]-a[0])>width*.02 or not 1.8<width/max(1,height)<2.05:continue
                expected=[(b[0],c[1]),((a[0]+b[0])/2,a[1]),((a[0]+b[0])/2,c[1])]
                # Cue shafts/cursors split a rim and shift its component center.
                # Accept fragments within one pocket radius of the six expected
                # locations; refined cushion edges still determine the geometry.
                present=sum(any(math.dist(p[:2],e)<width*.035 for p in pockets) for e in expected)
                if present!=3:
                    # Five coarse rims propose a bounded full-resolution crop;
                    # only its complete six-rim detector can accept a table.
                    if scale<1 and present==2:
                        margin=width*.10
                        left=max(0,math.floor((a[0]-margin)/scale));top=max(0,math.floor((a[1]-margin)/scale))
                        right=min(rgb.shape[1],math.ceil((b[0]+margin)/scale));bottom=min(rgb.shape[0],math.ceil((c[1]+margin)/scale))
                        if max(right-left,bottom-top)<=1400:
                            full=detect(rgb[top:bottom,left:right])
                            if full is not None:
                                rect=(full.rect[0]+left,full.rect[1]+top,*full.rect[2:])
                                if not any(math.dist(rect[:2],v.rect[:2])<4 for v in matches):
                                    matches.append(LuckyTable(rect,full.balls,full.target))
                    continue
                from table_detection import _refine_edges
                bounds=_refine_edges(pic,(round(a[0]+width*.02),round(a[1]+height*.04),
                                          round(b[0]-width*.02),round(c[1]-height*.04)))
                l,t,r,bot=map(int,bounds);w,h=r-l,bot-t
                if l<0 or t<0 or r>=pic.shape[1] or bot>=pic.shape[0] or not 1.96<w/h<2.04:continue
                cloth=hsv[t:bot,l:r]
                if np.mean((cloth[:,:,1]<65)&(cloth[:,:,2]<115))<.78:continue
                target=find_target(cloth,w)
                if target is None:continue
                rect=tuple(v/scale for v in (l,t,w,h))
                if any(math.dist(rect[:2],v.rect[:2])<4 for v in matches):continue
                x,y,ww,hh=map(lambda v:int(round(v)),rect)
                target=tuple(v/scale for v in target)
                balls=find_balls(rgb[y:y+hh,x:x+ww],ww,target)
                matches.append(LuckyTable(rect,balls,target))
    return matches[0] if len(matches)==1 else None


def find_target(hsv,width):
    """Require concentric yellow center, red ring, blue ring and white rim."""
    hue,sat,val=cv2.split(hsv)
    mask=((hue>18)&(hue<40)&(sat>110)&(val>110)).astype(np.uint8)
    n,_,stats,centers=cv2.connectedComponentsWithStats(mask)
    found=[]
    for i in range(1,n):
        x,y,w,h,area=stats[i];cx,cy=centers[i]
        if not .035<min(w,h)/width<.085 or not .8<w/h<1.25 or area/(w*h)<.6:continue
        radius=(w+h)/4
        yy,xx=np.indices(hue.shape);d=np.hypot(xx-cx,yy-cy)
        def coverage(lo,hi,kind):
            band=(d>radius*lo)&(d<radius*hi)
            return float(np.mean(kind[band])) if band.any() else 0.
        if (coverage(1.7,2.2,((hue<12)|(hue>170))&(sat>65)&(val>60))<.05
                or coverage(2.6,3.4,(hue>85)&(hue<120)&(sat>70)&(val>80))<.13
                or coverage(3.7,4.5,(sat<65)&(val>135))<.045):continue
        found.append((float(cx),float(cy),float(radius*4.2)))
    return found[0] if len(found)==1 else None


def find_balls(rgb,width,target):
    radius=width/68.  # visual search scale only; refined from actual ball edges
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    circles=cv2.HoughCircles(gray,cv2.HOUGH_GRADIENT,1,max(8,radius*1.5),
        param1=80,param2=min(15,max(9,radius*1.6)),minRadius=max(4,round(radius*.73)),maxRadius=round(radius*1.3))
    found=[]
    if circles is not None:
        for x,y,r in circles[0]:
            x,y,r=map(float,(x,y,r))
            l,t=max(0,int(x-r*1.5)),max(0,int(y-r*1.5))
            right,bottom=min(rgb.shape[1],math.ceil(x+r*1.5)),min(rgb.shape[0],math.ceil(y+r*1.5))
            yy,xx=np.mgrid[t:bottom,l:right];dist=np.hypot(xx-x,yy-y)
            patch=hsv[t:bottom,l:right];core=patch[dist<r*.65]
            rim=patch[(dist>r*1.15)&(dist<r*1.45)]
            if len(core)<10 or len(rim)<10:continue
            # Filled body and contrast reject the hollow guideline contact ring
            # and scoring artwork, including its bright center.
            if np.mean((core[:,2]>135)|((core[:,1]>100)&(core[:,2]>65)))<.72:continue
            if np.median(core[:,2])-np.median(rim[:,2])<65:continue
            white=float(np.mean((core[:,1]<70)&(core[:,2]>165)))
            band=patch[(dist>r*.65)&(dist<r*.90)]
            # A line crossing the cue can darken its center. The outer white
            # surface remains visible; a gold ball's number badge does not
            # extend into that band.
            if (len(band)>10 and np.median(core[:,1])<65
                    and np.mean((band[:,1]<75)&(band[:,2]>145))>.6):white=1.
            found.append((x,y,r,white))
    found.sort(key=lambda row:(row[0],row[1]))
    cue_candidates=[i for i,row in enumerate(found) if row[3]>.70]
    cue=cue_candidates[0] if len(cue_candidates)==1 else None
    identities=[Identity((0,),0,1.) if i==cue else Identity() for i in range(len(found))]
    return BallMap([(x,y) for x,y,_,_ in found],cue,
                   float(np.median([r for _,_,r,_ in found])) if found else radius,identities)
