"""Read the game's seven-slot remaining-ball rows, with conservative gates."""
import cv2
import numpy as np


def slot_rows(rgb, table):
    x,y,w,h=table
    top=max(0,round(y-w*.32));bottom=max(0,round(y-w*.065))
    if bottom-top < 25: return {}
    gray=cv2.cvtColor(rgb[top:bottom],cv2.COLOR_RGB2GRAY)
    circles=cv2.HoughCircles(gray,cv2.HOUGH_GRADIENT,1,max(10,w*.025),
                             param1=80,param2=14,minRadius=max(5,round(w*.012)),maxRadius=round(w*.023))
    if circles is None: return {}
    circles=[(float(a),float(b+top),float(r)) for a,b,r in circles[0]]
    result={}
    for side,lo,hi in ((0,-.02,.07),(1,.66,.77)):
        best=None
        for ax,ay,ar in circles:
            if not x+w*lo <= ax <= x+w*hi: continue
            for step in np.linspace(w*.040,w*.045,9):
                matches=[]
                for slot in range(7):
                    px=ax+step*slot
                    near=min(circles,key=lambda c:(c[0]-px)**2+(c[1]-ay)**2)
                    if abs(near[0]-px)>w*.009 or abs(near[1]-ay)>w*.009: break
                    matches.append(near)
                if len(matches)!=7: continue
                error=sum(abs(c[0]-(ax+step*i))+abs(c[1]-ay) for i,c in enumerate(matches))
                if best is None or error<best[0]:best=(error,matches)
        if best is None: continue
        result[side]=best[1]
    return result


def remaining_rows(rgb, table, slots=None):
    x,y,w,h=table
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    result={};read_families={}
    for side,matches in (slot_rows(rgb,table) if slots is None else slots).items():
        # Fit all slots, including empty holes; partial/covered rows are ignored.
        step=float(np.median(np.diff([c[0] for c in matches])))
        ox=float(np.median([c[0]-i*step for i,c in enumerate(matches)]))
        oy=float(np.median([c[1] for c in matches]));r=w*.018
        # The inactive player's entire row is dimmed. Normalize its value
        # channel using the badge cores before judging filled vs empty slots.
        samples=[]
        for slot in range(7):
            cx,cy=round(ox+slot*step),round(oy);rr=max(2,round(r*.5))
            samples.extend(hsv[max(0,cy-rr):cy+rr+1,max(0,cx-rr):cx+rr+1,2].ravel())
        gain=min(3.,max(1.,235/max(1.,float(np.percentile(samples,90))))) if samples else 1.
        families=[];digits=[];valid=True
        for slot in range(7):
            cx=ox+slot*step;cy=oy
            left,upper=int(cx-r),int(cy-r);right,lower=int(cx+r+1),int(cy+r+1)
            if left<0 or upper<0 or right>rgb.shape[1] or lower>rgb.shape[0]:valid=False;break
            yy,xx=np.mgrid[upper:lower,left:right];d=np.hypot(xx-cx,yy-cy)/r
            patch=hsv[upper:lower,left:right].copy()
            patch[:,:,2]=np.clip(patch[:,:,2].astype(float)*gain,0,255).astype(np.uint8)
            core=patch[d<.65]
            pale=(core[:,1]<95)&(core[:,2]>145)
            if np.mean(pale)<.09:
                if np.percentile(core[:,2],85)<135:continue # Empty dark slot.
                valid=False;break
            band=patch[(d>.4)&(d<.82)]
            colored=band[(band[:,1]>95)&(band[:,2]>40)]
            if len(colored)<8:valid=False;break
            hue=colored[:,0].astype(float);hue[hue>165]-=180
            hu=float(np.median(hue));v=float(np.median(colored[:,2]))
            if hu<9:family=7 if v<155 else 3
            elif hu<19:family=5 if v>145 else 7
            elif hu<40:family=1
            elif hu<88:family=6
            elif hu<126:family=2
            else:family=4
            if family in families:valid=False;break
            families.append(family)
            ink=(d<.56)&(patch[:,:,1]<100)&(patch[:,:,2]<135)
            ys,xs=np.nonzero(ink)
            if len(xs)>=3:
                width,height=np.ptp(xs)+1,np.ptp(ys)+1
                if height>=r*.3:digits.append(width/height)
        if not valid or len(families)<2:continue
        read_families[side]=families
        # Two clearly wide number glyphs establish the striped row. A single
        # ambiguous glyph cannot turn an empty/unassigned row into potted balls.
        if sum(v>1.05 for v in digits)>=2:
            result[side]=(True,tuple(sorted(f+8 for f in families)))
        elif len(digits)>=3 and not any(v>1.05 for v in digits) and sum(v<=1.0 for v in digits)/len(digits)>=.8:
            result[side]=(False,tuple(sorted(families)))
    # Players have opposite groups. A fully verified but dim row need not
    # independently resolve its tiny two-digit badges when the other row is
    # clear. Partial/covered rows still cannot contribute pocketed inventory.
    if len(result)==1:
        side=next(iter(result));other=1-side
        if other in read_families:
            striped=not result[side][0]
            result[other]=(striped,tuple(sorted(n+(8 if striped else 0) for n in read_families[other])))
    elif len(result)==2 and result[0][0]==result[1][0]:
        return {}
    return result


def absent_numbers(rows):
    missing=set()
    for striped,remaining in rows.values():
        group=set(range(9,16) if striped else range(1,8))
        missing.update(group-set(remaining))
    return missing
