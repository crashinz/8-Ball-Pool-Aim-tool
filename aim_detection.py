"""Read a visible game guideline from local pixels; never send game input."""
from dataclasses import dataclass
import cv2
import numpy as np
from cue_visibility import white_occlusion


@dataclass
class AimReading:
    direction: tuple
    span: float
    contact: object = None
    cue: object = None
    placement_hand: bool = False
    object_center: object = None
    object_direction: object = None
    precise_direction: bool = False
    ray_origin: object = None
    ray_refined: bool = False


def cue_circle_candidates(rgb, cue, radius, allow_occluded=False, votes=8):
    """Local white-circle evidence; a hand's elongated body is not a ball."""
    if rgb is None or not rgb.size or radius <= 0:return []
    if cue is None:
        if rgb.shape[1]>900:
            scale=900/rgb.shape[1]
            return [(x/scale,y/scale) for x,y in cue_circle_candidates(cv2.resize(rgb,None,fx=scale,fy=scale),None,radius*scale,allow_occluded,votes)]
        l,t,rr,b=0,0,rgb.shape[1],rgb.shape[0]
    else:
        x,y=cue;reach=radius*4
        l,t=max(0,int(x-reach)),max(0,int(y-reach))
        rr,b=min(rgb.shape[1],int(x+reach+1)),min(rgb.shape[0],int(y+reach+1))
    patch=rgb[t:b,l:rr]
    if not patch.size:return []
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    white=((hsv[:,:,1]<65)&(hsv[:,:,2]>185)).astype(np.uint8)*255
    circles=cv2.HoughCircles(white,cv2.HOUGH_GRADIENT,1,max(4,radius*.65),
                            param1=80,param2=votes,minRadius=max(3,round(radius*.78)),
                            maxRadius=max(4,round(radius*1.24)))
    if circles is None:
        return cue_circle_candidates(rgb,cue,radius,allow_occluded,7) if allow_occluded and votes==8 else []
    yy,xx=np.ogrid[:patch.shape[0],:patch.shape[1]]
    result=[]
    for cx,cy,r in circles[0]:
        center=(float(cx+l),float(cy+t))
        if cue is not None and np.linalg.norm(np.subtract(center,cue))>radius*2:continue
        if not allow_occluded and white_occlusion(rgb,center,radius):continue
        core=(xx-cx)**2+(yy-cy)**2<(radius*.6)**2
        if core.sum()<8 or np.mean(white[core]>0)<.42:continue
        # A white-faced stripe still has colored pigment around its surface.
        from ball_identity import identify
        if identify(rgb,[center],radius)[0].number!=0:continue
        if allow_occluded:
            band=((xx-cx)**2+(yy-cy)**2>(radius*.55)**2)&((xx-cx)**2+(yy-cy)**2<(radius*.85)**2)
            pale=(hsv[:,:,1]<75)&(hsv[:,:,2]>150)
            if not band.any() or np.mean(pale[band])<.75:continue
        result.append(center)
    if not result and allow_occluded and votes==8:return cue_circle_candidates(rgb,cue,radius,True,7)
    return result


def guided_cue(rgb,cue,radius,balls=()):
    """A visible ball circle plus its connected guideline can disambiguate a hand."""
    recovered=[]
    for center in cue_circle_candidates(rgb,cue,radius,allow_occluded=True):
        if any(np.linalg.norm(np.subtract(center,b))<radius*1.5 for b in balls):continue
        candidate=_detect_aim(rgb,center,radius,balls,allow_occluded=True)
        if candidate is not None:
            candidate.cue=center;recovered.append(candidate)
    if recovered:return recovered[0] if len(recovered)==1 else None
    return outline_guided_cue(rgb,cue,radius,balls)


def outline_guided_cue(rgb,cue,radius,balls=()):
    """Recover a partly covered body only when two outlines and its ray agree."""
    if rgb is None or not rgb.size or radius<=0:return None
    scale=min(1.,900/rgb.shape[1])
    if scale<1:
        reading=outline_guided_cue(cv2.resize(rgb,None,fx=scale,fy=scale),
            tuple(np.array(cue)*scale) if cue is not None else None,radius*scale,
            [tuple(np.array(b)*scale) for b in balls])
        if reading is not None:
            reading.cue=tuple(np.array(reading.cue)/scale);reading.span/=scale
            if reading.contact is not None:reading.contact=tuple(np.array(reading.contact)/scale)
            if reading.ray_origin is not None:reading.ray_origin=tuple(np.array(reading.ray_origin)/scale)
        return reading
    from ball_identity import identify
    channels=(cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY),cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)[:,:,2])
    groups=[]
    for channel in channels:
        circles=cv2.HoughCircles(channel,cv2.HOUGH_GRADIENT,1,max(4,radius*.45),
            param1=80,param2=8,minRadius=max(3,round(radius*.78)),maxRadius=max(4,round(radius*1.24)))
        candidates=[]
        for x,y,_ in (() if circles is None else circles[0]):
            center=(float(x),float(y))
            if cue is not None and np.linalg.norm(np.subtract(center,cue))>radius*2:continue
            if any(np.linalg.norm(np.subtract(center,b))<radius*1.5 for b in balls):continue
            if identify(rgb,[center],radius)[0].number!=0:continue
            reading=_detect_aim(rgb,center,radius,balls,allow_occluded=True)
            if reading is not None:candidates.append((center,reading.direction))
        groups.append(candidates)
    matches=[]
    for a,ad in groups[0]:
        for b,bd in groups[1]:
            if np.linalg.norm(np.subtract(a,b))>radius*.4 or np.dot(ad,bd)<.995:continue
            center=tuple((np.array(a)+b)/2)
            if all(np.linalg.norm(np.subtract(center,old))>radius*.4 for old in matches):matches.append(center)
    if len(matches)!=1:return None
    center=matches[0]
    white=[c for c in cue_circle_candidates(rgb,center,radius,allow_occluded=True)
           if np.linalg.norm(np.subtract(c,center))<radius*.4]
    if len(white)==1:center=tuple((np.array(center)+white[0])/2)
    reading=_detect_aim(rgb,center,radius,balls,allow_occluded=True)
    if reading is not None:reading.cue=center
    return reading


def detect_aim(rgb, cue, radius, balls=(), known_cue=False):
    reading=_detect_aim(rgb,cue,radius,balls,known_cue=known_cue)
    if reading is not None:return reading
    if known_cue:
        reading=_detect_aim(rgb,cue,radius,balls,known_cue=True,short_contact=True)
        if reading is not None:return reading
    if known_cue and white_occlusion(rgb,cue,radius):
        reading=_detect_aim(rgb,cue,radius,balls,allow_occluded=True,known_cue=True)
        if reading is not None:return reading
    recovered=guided_cue(rgb,cue,radius,balls)
    # A nearby filled circle AND a connected guideline must agree. The UI
    # waits for a second observation before changing this one mapped center.
    if recovered is not None:
        if cue is not None and np.linalg.norm(np.subtract(recovered.cue,cue))<radius*.35:recovered.cue=None
        return recovered
    # Keep a previously established stationary center through hand animation.
    # A connected guideline is still required; this never creates a new cue.
    if known_cue:return _detect_aim(rgb,cue,radius,balls,allow_occluded=True,known_cue=True)
    return None


def _detect_aim(rgb, cue, radius, balls=(), allow_occluded=False, known_cue=False, short_contact=False):
    """Find a long white ray originating at the mapped cue, or decline a guess."""
    if rgb is None or not rgb.size or cue is None: return None
    if not allow_occluded and white_occlusion(rgb,cue,radius):return None
    scale = min(1., 900/rgb.shape[1])
    img = cv2.resize(rgb, None, fx=scale, fy=scale) if scale < 1 else rgb
    c = np.array(cue, dtype=float)*scale
    r = radius*scale
    h, w = img.shape[:2]
    if not (0 <= c[0] < w and 0 <= c[1] < h): return None
    if not (r<c[0]<w-r and r<c[1]<h-r):
        # A pocket opening has no straight cushion across it. A visible cue
        # there still has an inward guideline, even with part of it cropped.
        near_pocket=min(np.linalg.norm(c-np.array((px,py))) for px in (0,w/2,w) for py in (0,h))<r*2.2
        if not near_pocket:return None
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    white = ((hsv[:,:,1] < 65) & (hsv[:,:,2] > 185)).astype(np.uint8)*255
    original_white = white.copy()
    yy, xx = np.ogrid[:h,:w]
    # The cue must still be visible at the scanned position. A moving cue or
    # covered game must not leave a frozen prediction on the previous shot.
    core = (xx-c[0])**2+(yy-c[1])**2 < (r*.65)**2
    if not core.any():return None
    if np.mean(white[core] > 0) < .42:
        pointer=False
        if known_cue:
            distance=np.hypot(xx-c[0],yy-c[1])/r
            band=(distance>.6)&(distance<1.05)
            surface=hsv[distance<1.05]
            hue=float(np.median(hsv[:,:,0]))
            gap=np.abs(surface[:,0].astype(float)-hue);gap=np.minimum(gap,180-gap)
            pigment=(surface[:,1]>95)&(surface[:,2]>35)&(gap>6)
            pointer=(band.any() and np.mean(white[band]>0)>.25
                     and np.mean(hsv[:,:,2][core]<90)>.15 and np.mean(pigment)<.15)
        if not pointer and not (allow_occluded and white_occlusion(img,c,r)):return None
    margin = max(2, round(r*1.35))
    white[:margin] = white[-margin:] = 0
    white[:,:margin] = white[:,-margin:] = 0
    for ball in [cue, *balls]:
        p = tuple(np.round(np.array(ball)*scale).astype(int))
        cv2.circle(white, p, max(2, round(r*1.2)), 0, -1)
    minimum=max(12,round(r*1.6)) if short_contact else max(25,round(r*3))
    votes=max(8,round(r)) if short_contact else max(12,round(r*2))
    segments = cv2.HoughLinesP(white, 1, np.pi/720, threshold=votes,
                               minLineLength=minimum, maxLineGap=max(5,round(r*.9)))
    if segments is None: return None
    candidates = []
    for x1,y1,x2,y2 in segments.reshape(-1,4):
        a,b = np.array((x1,y1),float), np.array((x2,y2),float)
        d = b-a; size = np.linalg.norm(d)
        if size < r*(1.6 if short_contact else 3): continue
        d /= size
        if np.dot((a+b)/2-c,d) < 0: d = -d
        along = sorted((np.dot(a-c,d),np.dot(b-c,d)))
        cross = abs((a-c)[0]*d[1]-(a-c)[1]*d[0])
        if cross > r*(.3 if allow_occluded else .6) or along[0] < r*.65 or along[0] > r*4 or along[1] < r*(2.5 if short_contact else 4): continue
        # Verify white support along the ray, not just an unrelated collinear
        # segment. The narrow band accommodates both edges of the game line.
        ts = np.arange(r*1.5,along[1],1.)
        normal = np.array((-d[1],d[0]))
        samples = c[None,None,:]+ts[:,None,None]*d+np.arange(-2,3)[None,:,None]*normal
        ix = np.clip(np.round(samples[:,:,0]).astype(int),0,w-1)
        iy = np.clip(np.round(samples[:,:,1]).astype(int),0,h-1)
        support = np.mean(np.any(white[iy,ix] > 0,axis=1))
        if support < .65: continue
        candidates.append((along[1]*support,d))
    if not candidates: return None
    candidates.sort(key=lambda item:item[0],reverse=True)
    score,d = candidates[0]
    # Two comparably strong opposite/crossing rays are ambiguous.
    if any(s > score*.72 and np.dot(d,other) < .985 for s,other in candidates[1:]): return None
    # The game can draw a short deflection line after its contact ring. Hough
    # may join it to the incoming line. Fit only the early, straight segment,
    # using all white core pixels instead of one quantized edge segment.
    ys,xs = np.nonzero(white)
    offsets = np.column_stack((xs,ys))-c
    normal = np.array((-d[1],d[0]))
    along, across = offsets@d, offsets@normal
    # A shallow line is a staircase of short horizontal pixel runs. Hough
    # can return one such run instead of the whole guide. Extend its fit
    # only through consecutive supported bins, never across a missing gap.
    # Nearby ball/contact exclusions below still bound the incoming fit.
    step=max(3.,r*.5)
    connected=r*1.6
    for start in np.arange(connected,r*30,step):
        support=(along>=start)&(along<start+step)&(np.abs(across)<r*.65)
        if support.sum()<max(2,step*.5):break
        connected=start+step
    if connected>score*1.5:score=connected
    limit=min(r*30 if score>r*20 else r*13,score*.7)
    # Exclude a nearby contact ring and the outgoing object guideline. Their
    # white pixels can bend the fit even when Hough found the incoming ray.
    for ball in balls:
        delta=np.array(ball)*scale-c
        if delta@d>r*4 and abs(delta@normal)<r*2.5:
            limit=min(limit,float(delta@d)-r*4)
    begin=r*(3 if allow_occluded or white_occlusion(img,c,r) else 1.6)
    use = (along > begin) & (along < limit) & (np.abs(across) < r*.65)
    ray_origin = None
    if use.sum() >= 20 and np.ptp(along[use]) > r*3:
        # The pointer's white fingers can enter the fitting band even when
        # its palm is excluded. Reject off-line pixels instead of letting
        # their density tilt a clearly straight game guideline.
        fit_along,fit_across=along[use],across[use]
        for _ in range(3):
            slope,intercept=np.polyfit(fit_along,fit_across,1)
            keep=abs(fit_across-(slope*fit_along+intercept))<max(1.5,r*.17)
            if keep.sum()<20 or np.ptp(fit_along[keep])<r*3:break
            fit_along,fit_across=fit_along[keep],fit_across[keep]
        slope,intercept = np.polyfit(fit_along,fit_across,1)
        refined = d+normal*slope
        refined /= np.linalg.norm(refined)
        if abs(intercept) < r*.6 and np.dot(refined,d) > .995:
            ray_origin = tuple((c+normal*intercept)/scale)
            d = refined
    ray_refined = False
    if ray_origin is not None:
        from ray_precision import refine as refine_ray
        measured=refine_ray(img,np.array(ray_origin)*scale,d,begin,limit,r)
        if measured is not None:
            d=np.array(measured[0]);ray_origin=tuple(np.array(measured[1])/scale)
            ray_refined = True
    contact = None
    # Read the game's own hollow contact marker when it is visible. Its
    # location is more useful than recomputing a grazing hit from centers
    # that may each be a pixel or two off.
    possible=[]
    # The game's outlined ring can be larger than the saved ball radius.
    # Retry only when the original pass cannot establish a hollow marker;
    # keep the same ray, ball-overlap, circumference and empty-core checks.
    for votes,extent in ((12,1.35),(10,1.5)):
        rings = cv2.HoughCircles(original_white,cv2.HOUGH_GRADIENT,1,max(10,r*1.8),
                                 param1=80,param2=votes,minRadius=max(3,round(r*.8)),maxRadius=round(r*extent))
        if rings is None:continue
        angles=np.arange(48)*2*np.pi/48
        unit_ring=np.column_stack((np.cos(angles),np.sin(angles)))
        normal=np.array((-d[1],d[0]))
        for x,y,rr in rings.reshape(-1,3):
            center=np.array((x,y)); offset=center-c
            along=float(offset@d)
            if along < r*(2.5 if short_contact else 4) or along > score+r*4 or abs(offset@normal) > r*.65: continue
            if any(np.linalg.norm(center-np.array(b)*scale)<r*1.35 for b in balls): continue
            ring=center+unit_ring[:,None,:]*(rr+np.arange(-1,2))[None,:,None]
            ix=np.clip(np.round(ring[:,:,0]).astype(int),0,w-1)
            iy=np.clip(np.round(ring[:,:,1]).astype(int),0,h-1)
            support=np.mean(np.any(original_white[iy,ix]>0,axis=1))
            core=(xx-x)**2+(yy-y)**2<(rr*.65)**2
            if support >= .65 and np.mean(original_white[core]>0) < .4:
                possible.append((along,(float(x/scale),float(y/scale))))
        if possible:break
    if possible: contact=min(possible,key=lambda v:v[0])[1]
    reading=AimReading(tuple(float(v) for v in d),float(score/scale),contact)
    reading.ray_origin = ray_origin
    reading.ray_refined = ray_refined
    if contact is not None:
        # A clear outgoing line measures the impact normal more accurately
        # than subtracting two centers that can each be a pixel off.
        ring=np.array(contact)*scale
        targets=[np.array(ball)*scale for ball in balls
                 if r*1.4<np.linalg.norm(np.array(ball)*scale-ring)<r*2.8
                 and (np.array(ball)*scale-ring)@d>r*.5]
        if len(targets)==1:
            center=targets[0];axis=center-ring;axis/=np.linalg.norm(axis)
            normal=np.array([-axis[1],axis[0]])
            offset=np.column_stack((xs,ys))-center
            length=offset@axis;cross=offset@normal
            keep=(length>r*1.5)&(length<r*8)&(abs(cross)<r*.8)
            # The cue's Aim stat can leave only 2-3 radii of visible line
            # beyond the object. Keep the pigment exclusion and straightness
            # gates, but do not fall back to rounded centers for a clean line.
            # A distant bright cushion pixel can pull a short line fit toward
            # the rail. Require one connected segment of the outgoing guide.
            segments=np.zeros((h,w),np.uint8)
            segments[ys[keep],xs[keep]]=1
            _,labels,stats,_=cv2.connectedComponentsWithStats(segments,8)
            eligible=[label for label in range(1,len(stats)) if stats[label,cv2.CC_STAT_AREA]>=20]
            if eligible:
                label=max(eligible,key=lambda value:stats[value,cv2.CC_STAT_AREA])
                keep &= labels[ys,xs]==label
            else:keep[:]=False
            if keep.sum()>=20 and np.ptp(length[keep])>r*2:
                slope,intercept=np.polyfit(length[keep],cross[keep],1)
                residual=cross[keep]-(slope*length[keep]+intercept)
                outgoing=axis+normal*slope;outgoing/=np.linalg.norm(outgoing)
                if abs(intercept)<r*.45 and np.sqrt(np.mean(residual**2))<max(1.1,r*.14) and outgoing@axis>.94:
                    reading.object_center=tuple(center/scale)
                    reading.object_direction=tuple(outgoing)
    # Short rays alone are too easy to confuse with numbers or cue texture.
    # Require the game's hollow impact ring, one mapped object and a clear
    # outgoing object guideline before accepting this close-contact fallback.
    if short_contact and reading.object_direction is None:return None
    if reading.contact is not None:
        # Hough centers are quantized; a one-pixel error materially tilts a
        # thin cut. The outgoing line supplies a normal, not a precise impact
        # position. Refine fully supported rings in both cases without changing
        # either measured direction. Covered or noisy rings keep the old read.
        from contact_ring import refine_contact_ring
        refined = refine_contact_ring(img, np.array(reading.contact)*scale, r)
        if refined is not None:
            reading.contact = tuple(np.array(refined)/scale)
    if reading.ray_origin is not None:
        from cue_center import on_ray
        reading.ray_origin=on_ray(rgb,cue,radius,reading.ray_origin,reading.direction)
    return reading


def detect_table_aim(rgb, rect, cue, radius, balls, known_cue=False):
    """Read rail-crossing guides while keeping table-relative coordinates."""
    x,y,width,height = rect
    pad = int(np.ceil(8*radius))
    left,top = max(0,x-pad),max(0,y-pad)
    right,bottom = min(rgb.shape[1],x+width+pad),min(rgb.shape[0],y+height+pad)
    shift = np.array((x-left,y-top))
    reading = detect_aim(rgb[top:bottom,left:right],np.array(cue)+shift,radius,
                         [np.array(ball)+shift for ball in balls],known_cue=known_cue)
    if reading is not None:
        for name in ('cue','contact','object_center','ray_origin'):
            point = getattr(reading,name,None)
            if point is not None:setattr(reading,name,tuple(np.array(point)-shift))
    return reading
