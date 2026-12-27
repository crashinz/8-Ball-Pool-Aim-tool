"""Bounded local detection of stationary ball centers and conservative appearance identities."""
from dataclasses import dataclass, field
import cv2
import numpy as np
from cue_visibility import white_occlusion


@dataclass
class BallMap:
    centers: list
    cue: object
    radius: float
    identities: list = field(default_factory=list)
    cue_from_hint: bool = False


def retain_occluded_cue(rgb, result, center):
    """Bridge a brief hand occlusion at a recently observed cue position."""
    if result.cue is not None or center is None:return result
    if (not white_occlusion(rgb,center,result.radius)
            or mapped_balls_departed(rgb,[center],result.radius,0)):return result
    from ball_identity import Identity
    keep=[i for i,c in enumerate(result.centers) if np.linalg.norm(np.subtract(center,c))>result.radius*1.3]
    centers=[result.centers[i] for i in keep]+[center]
    identities=[result.identities[i] for i in keep]+[Identity((0,),0,.90)]
    centers,identities,cue=remove_cue_artifacts(centers,identities,len(centers)-1,result.radius,rgb)
    return BallMap(centers,cue,result.radius,identities,True)


def mapped_balls_departed(rgb, centers, radius, cue=None):
    """Watch occupancy at known positions without finding or identifying balls.

    New hand/guide graphics elsewhere cannot alter a scanned map. A departure
    must be observed twice by the caller before starting a post-shot scan.
    """
    if rgb is None or not rgb.size or not centers:return False
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(float)
    cloth_hsv=np.median(hsv.reshape(-1,3),axis=0)
    cloth_lab=np.median(lab.reshape(-1,3),axis=0)
    for i,(x,y) in enumerate(centers):
        l,t=max(0,int(x-radius*1.9)),max(0,int(y-radius*1.9))
        r,b=min(rgb.shape[1],int(x+radius*1.9+1)),min(rgb.shape[0],int(y+radius*1.9+1))
        yy,xx=np.mgrid[t:b,l:r];distance=np.hypot(xx-x,yy-y)
        core=distance<radius*.6
        colors=hsv[t:b,l:r][core]
        if not len(colors):return True
        # Cloth lighting varies across the table. Comparing an empty bright
        # patch with the global median can falsely keep a phantom marker alive.
        patch=hsv[t:b,l:r]
        gap=np.abs(patch[:,:,0].astype(float)-cloth_hsv[0]);gap=np.minimum(gap,180-gap)
        ring=(distance>radius*1.3)&(distance<radius*1.85)&(gap<6)&(patch[:,:,1]>cloth_hsv[1]*.5)
        local_cloth=np.median(lab[t:b,l:r][ring],axis=0) if ring.sum()>=12 else cloth_lab
        if i==cue:
            present=np.mean((colors[:,1]<85)&(colors[:,2]>140))>=.25
            # A dark pointer over the placement hand can cover the white core.
            # Occlusion at an already mapped center is not a ball departure;
            # it must never create or relocate a cue at an unknown position.
            present=present or white_occlusion(rgb,(x,y),radius)
            body=patch[distance<radius*.98]
            body_gap=gap[distance<radius*.98]
            pigment=(body[:,1]>95)&(body[:,2]>35)&(body_gap>6)
            if np.mean(pigment)>.20:present=False
        else:
            gap=np.abs(colors[:,0].astype(float)-cloth_hsv[0]);gap=np.minimum(gap,180-gap)
            filled=(np.linalg.norm(lab[t:b,l:r][core]-local_cloth,axis=1)>25)|((gap>8)&(colors[:,1]>80)&(colors[:,2]>70))
            present=np.mean(filled)>=.35
        if not present:return True
    return False


def remove_cue_artifacts(centers, identities, cue, radius, rgb=None):
    """Reject an unidentified UI fragment physically overlapping a known cue."""
    if cue is None: return centers,identities,cue
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV) if rgb is not None else None
    cloth=np.median(hsv.reshape(-1,3),axis=0) if hsv is not None else None
    keep=[]
    for i,c in enumerate(centers):
        distance=np.linalg.norm(np.array(c)-centers[cue])
        if i!=cue and not identities[i].candidates and distance<radius*1.9:continue
        if i!=cue and hsv is not None and distance<radius*3 and identities[i].candidates in ((),(0,),(2,10)):
            x,y=c;left,top=max(0,int(x-radius)),max(0,int(y-radius))
            right,bottom=min(hsv.shape[1],int(x+radius+1)),min(hsv.shape[0],int(y+radius+1))
            yy,xx=np.mgrid[top:bottom,left:right]
            pixels=hsv[top:bottom,left:right][np.hypot(xx-x,yy-y)<radius*.98]
            hue_gap=np.abs(pixels[:,0].astype(float)-cloth[0]);hue_gap=np.minimum(hue_gap,180-hue_gap)
            # The gray-white hand has no ball-colored surface: its apparent
            # blue is exposed cloth. A real nearby 2/10 retains blue pigment.
            pigment=(pixels[:,1]>95)&(pixels[:,2]>35)&(hue_gap>6)
            white=(pixels[:,1]<75)&(pixels[:,2]>150)
            if np.mean(white)>.45 and np.mean(pigment)<.06:continue
        keep.append(i)
    return [centers[i] for i in keep],[identities[i] for i in keep],keep.index(cue)


def cue_from_white_candidates(rgb, centers, identities, radius):
    original=[i for i,v in enumerate(identities) if v.number==0]
    if len(original)>1 and any(np.linalg.norm(np.subtract(centers[i],centers[j]))>radius*2.5 for i in original for j in original):return None
    candidates=[i for i,v in enumerate(identities) if v.number==0 and not white_occlusion(rgb,centers[i],radius)]
    if len(candidates)==1:return candidates[0]
    if len(candidates)!=2 or np.linalg.norm(np.array(centers[candidates[0]])-centers[candidates[1]])>radius*2.5:
        return None
    # The white drag hand may be detected alongside the cue. The cue retains
    # a filled circular band; the tapered hand does not. Leave tied fits alone.
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV);scores=[]
    for i in candidates:
        x,y=centers[i];l,t=max(0,int(x-radius)),max(0,int(y-radius))
        r,b=min(rgb.shape[1],int(x+radius+1)),min(rgb.shape[0],int(y+radius+1))
        yy,xx=np.mgrid[t:b,l:r];d=np.hypot(xx-x,yy-y)/radius
        band=hsv[t:b,l:r][(d>.55)&(d<.85)]
        scores.append(float(np.mean((band[:,1]<75)&(band[:,2]>150))) if len(band) else 0.)
    return candidates[int(np.argmax(scores))] if max(scores)>.65 and abs(scores[0]-scores[1])>.08 else None


def refine_packed_rack(found, radius):
    """Regularize a complete detected rack; reject a uniquely proven extra fit."""
    if len(found) == 17:
        # Touching highlights can create an overlapping Hough circle. Remove
        # one only when exactly one omission leaves a verified 15-ball rack.
        # Multiple plausible omissions stay reviewable, never discard a guess.
        candidates = []
        for i in range(len(found)):
            trial = found[:i] + found[i+1:]
            fitted = refine_packed_rack(trial, radius)
            if fitted is not trial: candidates.append(fitted)
        return candidates[0] if len(candidates) == 1 else found
    if not 15 <= len(found) <= 16: return found
    # Separate the cue from the touching cluster without relying on its color.
    groups, unseen = [], set(range(len(found)))
    while unseen:
        group, todo = [], [unseen.pop()]
        while todo:
            i = todo.pop(); group.append(i)
            neighbors = [j for j in unseen if np.hypot(found[i][0]-found[j][0],found[i][1]-found[j][1]) < radius*2.8]
            unseen.difference_update(neighbors); todo.extend(neighbors)
        groups.append(group)
    cluster = next((g for g in groups if len(g) == 15), None)
    if cluster is None: return found
    for direction in (1,-1):
        ordered = sorted(cluster, key=lambda i: found[i][0]*direction)
        columns, rows, indices = [], [], []
        offset = 0
        for col in range(5):
            band = sorted(ordered[offset:offset+col+1], key=lambda i: found[i][1])
            offset += col+1
            for row,i in enumerate(band):
                columns.append(col); rows.append(row-col/2); indices.append(i)
        columns, rows = np.array(columns), np.array(rows)
        xs, ys = np.array([[found[i][0],found[i][1]] for i in indices]).T
        # Robust slopes/intercepts tolerate one badly biased dark-ball center.
        xmed = [np.median(xs[columns == c]) for c in range(5)]
        dx = float((xmed[4]-xmed[0])/4)
        dy = float(np.median([(ys[b]-ys[a])/(rows[b]-rows[a]) for a in range(15) for b in range(a+1,15)
                              if columns[a] == columns[b] and rows[b] != rows[a]]))
        if not (radius*1.5 < abs(dx) < radius*2.2 and 1.05 < dy/abs(dx) < 1.25): continue
        px = xmed[0] + dx*columns
        py = np.median(ys-dy*rows) + dy*rows
        errors = np.hypot(px-xs,py-ys)
        if np.max(errors) > radius*.9 or np.median(errors) > radius*.3: continue
        result = list(found)
        for i,x,y in zip(indices,px,py): result[i] = (float(x),float(y),*found[i][2:])
        return result
    return found


def refine_pigment_centers(rgb, centers, identities, radius, candidates, hue_range, isolated=False,minimum_hue_gap=6):
    """Reject a shadow-biased fit when the visible colored body is stable.

    Two brightness cutoffs must agree on a round, physical-size body. This
    adjusts only an existing center, never adds balls or changes the radius.
    """
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    cloth_hue=float(np.median(hsv[:,:,0]))
    result=list(centers)
    for i,((x,y),identity) in enumerate(zip(centers,identities)):
        if identity.candidates!=candidates:continue
        # The sampled disk extends 1.5 radii. A neighboring body within
        # another radius can contaminate the white/pigment contour.
        if isolated and any(j!=i and np.hypot(x-c[0],y-c[1])<radius*2.5 for j,c in enumerate(centers)):continue
        left,top=max(0,int(x-radius*1.6)),max(0,int(y-radius*1.6))
        right,bottom=min(rgb.shape[1],int(x+radius*1.6+1)),min(rgb.shape[0],int(y+radius*1.6+1))
        patch=hsv[top:bottom,left:right]
        yy,xx=np.mgrid[top:bottom,left:right]
        near=np.hypot(xx-x,yy-y)<radius*1.5
        h,s,v=cv2.split(patch)
        gap=np.abs(h.astype(float)-cloth_hue);gap=np.minimum(gap,180-gap)
        # Red crosses the circular OpenCV hue boundary at 179/0.
        hue=((h>hue_range[0])&(h<hue_range[1]) if hue_range[0]<hue_range[1]
             else (h>hue_range[0])|(h<hue_range[1]))
        pigment=hue&(s>90)&(gap>minimum_hue_gap)
        white=(s<90)&(v>150)
        fits=[]
        for cutoff in (110,130):
            mask=(((pigment&(v>cutoff))|white)&near).astype(np.uint8)
            contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
            if not contours:break
            contour=max(contours,key=cv2.contourArea)
            (cx,cy),r=cv2.minEnclosingCircle(contour)
            if not radius*.85<r<radius*1.15 or cv2.contourArea(contour)<np.pi*r*r*.78:break
            disk=(xx-left-cx)**2+(yy-top-cy)**2<r*r
            if np.count_nonzero(mask[disk])<np.pi*r*r*.68:break
            cx+=left;cy+=top
            if np.hypot(cx-x,cy-y)>radius*.6:break
            fits.append((cx,cy))
        if len(fits)==2 and np.linalg.norm(np.subtract(*fits))<radius*.12:
            result[i]=tuple(float(v) for v in np.mean(fits,axis=0))
    return result


def refine_blue_centers(rgb, centers, identities, radius):
    return refine_pigment_centers(rgb,centers,identities,radius,(2,10),(103,126))


def refine_green_centers(rgb, centers, identities, radius):
    return refine_pigment_centers(rgb,centers,identities,radius,(6,14),(35,90),isolated=True)


def refine_yellow_centers(rgb, centers, identities, radius):
    return refine_pigment_centers(rgb,centers,identities,radius,(1,9),(19,40),isolated=True)


def refine_red_centers(rgb, centers, identities, radius):
    from cue_visibility import prohibition_marker
    refined=refine_pigment_centers(rgb,centers,identities,radius,(3,11),(165,15),isolated=True)
    # Do not move a no-entry hand marker before its later rejection check.
    return [old if old!=new and prohibition_marker(rgb,old,radius) else new
            for old,new in zip(centers,refined)]


def detect_balls(rgb, cloth_width=None, *, recover_cue=True):
    if rgb is None or rgb.size == 0: return BallMap([], None, 9.)
    # Fixed processing size keeps turn-time cost independent of monitor resolution.
    scale = min(1.5, 900 / rgb.shape[1])
    img = cv2.resize(rgb, None, fx=scale, fy=scale)
    h, w = img.shape[:2]
    expected = (w if cloth_width is None else cloth_width*scale) / 74
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2LAB).astype(float)
    cloth_color = np.median(lab.reshape(-1,3), axis=0)
    # Color distance retains edges when a red/blue ball has cloth-like luminance.
    gray = np.clip(np.linalg.norm(lab-cloth_color, axis=2)*2, 0, 255).astype(np.uint8)
    gray = cv2.GaussianBlur(gray, (3, 3), .7)
    circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, 1, expected*1.45,
                               param1=65, param2=12,
                               minRadius=max(3, round(expected*.65)), maxRadius=round(expected*1.35))
    if circles is None: return BallMap([], None, expected/scale)
    # A broad radius range can fit two touching balls plus their shadows. Use
    # physical-size circle fits to refine those centers before classifying them.
    precise = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, 1, expected*1.5,
                              param1=65, param2=10,
                              minRadius=max(3, round(expected*.8)), maxRadius=round(expected*1.05))
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    cloth_hsv = np.median(hsv.reshape(-1,3), axis=0)
    found = []
    for x, y, r in circles[0]:
        if precise is not None:
            candidate = min(precise[0], key=lambda c: np.hypot(c[0]-x,c[1]-y))
            if np.hypot(candidate[0]-x,candidate[1]-y) < expected*.8:
                x,y,r = candidate
        if any(np.hypot(x-c[0],y-c[1]) < expected for c in found): continue
        if x < r*.6 or y < r*.6 or x > w-r*.6 or y > h-r*.6: continue
        near_pocket = min(y, h-y) < expected*1.5 and min(x, abs(x-w/2), w-x) < expected*2
        left, top = max(0, int(x-2*r)), max(0, int(y-2*r))
        right, bottom = min(w, int(x+2*r+1)), min(h, int(y+2*r+1))
        yy, xx = np.mgrid[top:bottom, left:right]
        d = np.hypot(xx-x, yy-y)
        inner = d < r*.72
        ring = (d > r*1.3) & (d < r*1.85)
        if inner.sum() < 8 or ring.sum() < 8: continue
        cloth = np.median(lab[top:bottom,left:right][ring], axis=0)
        # Touching racks contaminate the local ring with neighboring balls.
        # Use the table-wide cloth estimate when that sample is displaced.
        if np.linalg.norm(cloth-cloth_color) > 18: cloth = cloth_color
        inside = lab[top:bottom,left:right][inner]
        contrast = np.linalg.norm(inside-cloth, axis=1)
        # Hollow game aim rings have cloth-colored interiors.
        if np.mean(contrast > 25) < .4: continue
        # Filled balls retain color around the number patch. Hollow guide rings
        # and a cue shaft crossing a circular tip do not fill both annuli.
        rejected = False
        for lo, hi in ((.5,.8), (.7,1.0)):
            band = (d > expected*lo) & (d < expected*hi)
            values = lab[top:bottom,left:right][band]
            colors = hsv[top:bottom,left:right][band]
            hue_gap = np.abs(colors[:,0].astype(float)-cloth_hsv[0])
            hue_gap = np.minimum(hue_gap,180-hue_gap)
            filled = (np.linalg.norm(values-cloth, axis=1) > 25) | ((hue_gap > 8) & (colors[:,1] > 80) & (colors[:,2] > 70))
            minimum = .72 if lo < .7 else .62
            if not len(values) or np.mean(filled) < minimum:
                rejected = True; break
        if rejected: continue
        patch = hsv[top:bottom,left:right][inner]
        # A bright filled ball may sit immediately beside a pocket. Position
        # alone cannot reject it; dark pocket openings still fail this gate.
        if near_pocket and np.mean(patch[:,2] > 140) < .55: continue
        # A game guide can darken the cloth inside its white ring. Brightness
        # contrast alone then looks like a filled ball; its cloth hue remains.
        hue_delta = np.abs(patch[:,0].astype(float)-cloth_hsv[0])
        hue_delta = np.minimum(hue_delta, 180-hue_delta)
        cloth_inside = (hue_delta < 6) & (patch[:,1] > cloth_hsv[1]*.6) & (patch[:,2] > cloth_hsv[2]*.45)
        if np.mean(cloth_inside) > .45: continue
        # The aim line and its black outline can fill most of a small hollow
        # ring's annulus, especially when Hough shifts the fit by 2 pixels.
        # Its central disk still exposes saturated cloth. A numbered ball has
        # a pale number patch here; cue balls have a pale filled core.
        core = hsv[top:bottom,left:right][d < expected*.5]
        if len(core):
            delta = np.abs(core[:,0].astype(float)-cloth_hsv[0])
            delta = np.minimum(delta,180-delta)
            cloth_core = (delta < 6) & (core[:,1] > cloth_hsv[1]*.5) & (core[:,2] > cloth_hsv[2]*.35)
            if np.mean(cloth_core) > .20: continue
        whiteness = float(np.mean((patch[:,1] < 60) & (patch[:,2] > 165)))
        band = hsv[top:bottom,left:right][(d > expected*.55) & (d < expected*.95)]
        if len(band):
            # Number patches can be almost entirely white. A cue ball is white
            # around its edge too, unlike a numbered solid or striped ball.
            whiteness = (whiteness + float(np.mean((band[:,1] < 60) & (band[:,2] > 165)))) / 2
        found.append((float(x), float(y), float(r), whiteness))
    found = refine_packed_rack(found, expected)
    found.sort(key=lambda c: (c[1], c[0]))
    # Keep a slightly overfull map reviewable instead of discarding real balls
    # because one guide graphic slipped through. Reject grossly noisy captures.
    if len(found) > 24: return BallMap([], None, expected/scale)
    cue = None
    # Hough can fit the outer shadow/guide glow. Cap it at this game's physical
    # ball/table scale. Crowded, imperfect centers must not shrink every marker.
    radius = min(float(np.median([c[2] for c in found])), expected) if found else expected
    radius /= scale
    centers = [(c[0]/scale, c[1]/scale) for c in found]
    from ball_identity import identify
    # Whiteness alone can promote a face-on stripe when the cue is covered.
    # Require the same pigment check used for all other ball identities first.
    identities = identify(rgb,centers,radius)
    from aim_detection import cue_circle_candidates
    white_fits=sum(identity.number==0 for identity in identities)
    for i,identity in enumerate(identities):
        if identity.number!=0:continue
        candidates=cue_circle_candidates(rgb,centers[i],radius)
        if len(candidates)==1 and (white_fits>1 or np.linalg.norm(np.subtract(candidates[0],centers[i]))>radius*.35):
            centers[i]=candidates[0]
    # The hand and cue may have produced two fits of the same physical ball.
    keep=[]
    for i,c in enumerate(centers):
        if identities[i].number==0 and any(identities[j].number==0 and np.linalg.norm(np.subtract(c,centers[j]))<radius*.7 for j in keep):continue
        keep.append(i)
    centers=[centers[i] for i in keep]
    identities=identify(rgb,centers,radius)
    refined=refine_blue_centers(rgb,centers,identities,radius)
    refined=refine_green_centers(rgb,refined,identities,radius)
    # A tight Hough fit can understate the visible body's radius. Use the
    # table-derived size for surface validation without changing marker sizes.
    refined=refine_yellow_centers(rgb,refined,identities,expected/scale)
    refined=refine_red_centers(rgb,refined,identities,expected/scale)
    from brown_center import refine as refine_brown_centers
    refined=refine_brown_centers(rgb,refined,identities,expected/scale)
    if refined!=centers:
        centers=refined
        identities=identify(rgb,centers,radius)
    from black_center import refine_known as refine_black_centers
    centers=refine_black_centers(rgb,centers,identities,radius)
    from cue_visibility import prohibition_marker
    markers=[c for c,v in zip(centers,identities)
             if v.candidates in ((3,11),(7,15)) and prohibition_marker(rgb,c,radius)]
    if markers:
        # The red no-entry graphic covers the cue and the white palm extends
        # beside it. Neither is an object ball or fresh evidence of a cue.
        keep=[i for i,c in enumerate(centers) if c not in markers and not
              (identities[i].candidates in ((),(0,)) and white_occlusion(rgb,c,radius)
               and any(np.linalg.norm(np.subtract(c,m))<radius*3 for m in markers))]
        centers=[centers[i] for i in keep]
        identities=[identities[i] for i in keep]
    occluded=[c for c,v in zip(centers,identities) if v.number==0 and white_occlusion(rgb,c,radius)]
    for center in occluded:
        if center in centers:
            centers,identities,_=remove_cue_artifacts(centers,identities,centers.index(center),radius,rgb)
    keep=[i for i,c in enumerate(centers) if c not in occluded]
    centers=[centers[i] for i in keep]
    identities=[identities[i] for i in keep]
    if cue is None:
        cue=cue_from_white_candidates(rgb,centers,identities,radius)
    if cue is None and recover_cue:
        from aim_detection import guided_cue
        from ball_identity import Identity
        reading=guided_cue(rgb,None,radius,[c for c,v in zip(centers,identities) if v.number not in (None,0)])
        supported=reading.cue if reading is not None else None
        if supported is None:
            # Short contact guidelines can be mostly hidden by the hand.
            # A unique filled circular band is still evidence of the ball;
            # the tapered palm must not be selected from whiteness alone.
            candidates=cue_circle_candidates(rgb,None,radius,allow_occluded=True)
            if len(candidates)==1:
                cx,cy=candidates[0]
                l,t=max(0,int(cx-radius)),max(0,int(cy-radius))
                rr,bb=min(rgb.shape[1],int(cx+radius+1)),min(rgb.shape[0],int(cy+radius+1))
                yy,xx=np.mgrid[t:bb,l:rr];d=np.hypot(xx-cx,yy-cy)/radius
                band=cv2.cvtColor(rgb[t:bb,l:rr],cv2.COLOR_RGB2HSV)[(d>.55)&(d<.85)]
                if len(band) and np.mean((band[:,1]<75)&(band[:,2]>150))>=.85:supported=(cx,cy)
        if supported is not None:
            keep=[i for i,c in enumerate(centers) if np.linalg.norm(np.subtract(c,supported))>radius*1.3]
            centers=[centers[i] for i in keep]+[supported]
            identities=[identities[i] for i in keep]+[Identity((0,),0,.95)]
            cue=len(centers)-1
    centers,identities,cue=remove_cue_artifacts(centers,identities,cue,radius,rgb)
    # UI fragments can make the initial candidate count too large to prove a
    # complete rack. Retry the geometric fit after removing them, then read
    # identities at the corrected centers rather than at biased highlights.
    packed=[(*c,radius,0.) for c in centers]
    fitted=refine_packed_rack(packed,radius)
    if fitted is not packed and len(fitted)==len(packed):
        centers=[c[:2] for c in fitted]
        identities=identify(rgb,centers,radius,cue)
    return BallMap(centers, cue, radius, identities)


def detect_balls_at_table(rgb, rect, *, recover_cue=True):
    """Keep surrounding pixels for a cue resting in a pocket opening."""
    x,y,w,h=map(lambda v:int(round(v)),rect)
    result=detect_balls(rgb[y:y+h,x:x+w],recover_cue=recover_cue)
    # Pocket-lip balls can extend outside the cloth crop. Reading only the
    # cropped surface removes a stripe's white cap and can turn both orange
    # balls into duplicate solids. Keep cloth as the background reference,
    # but include the complete visible bodies when assigning identities.
    from ball_identity import identify
    pad=int(np.ceil(result.radius*2))
    left,top=max(0,x-pad),max(0,y-pad)
    right,bottom=min(rgb.shape[1],x+w+pad),min(rgb.shape[0],y+h+pad)
    # A ball at the pocket lip may be rejected before identification because
    # its body crosses the cloth crop. Recover only distinct colored objects
    # near a pocket, using full pixels and the original physical table scale.
    padded=rgb[top:bottom,left:right]
    edge=detect_balls(padded,cloth_width=w,recover_cue=recover_cue)
    black_edges=[]
    for center,value in zip(edge.centers,edge.identities):
        is_black=value.candidates==(8,)
        if is_black:
            from black_center import refine
            measured=refine(padded,center,w/254*3.8)
            if measured is None:continue
            center=measured
        a,b=center[0]+left-x,center[1]+top-y
        if not (0<=a<w and 0<=b<h):continue
        if min(b,h-b)>result.radius*(1.5 if is_black else 1) or min(a,abs(a-w/2),w-a)>result.radius*2.5:continue
        if len(value.candidates)!=2:
            # A pocket-edge black sphere has one identity, unlike a colored
            # solid/stripe pair. Require its independent body contour so the
            # dark pocket opening cannot become an extra ball.
            if not is_black:continue
        if any(np.linalg.norm(np.subtract((a,b),c))<result.radius*1.5 for c in result.centers):continue
        if is_black:black_edges.append(len(result.centers))
        result.centers.append((a,b));result.identities.append(value)
    if result.centers:
        centers=[(a+x-left,b+y-top) for a,b in result.centers]
        result.identities=identify(padded,centers,result.radius,result.cue)
        if len(black_edges)==1 and not any(v.candidates==(8,) for v in result.identities):
            from ball_identity import Identity
            i=black_edges[0]
            if not result.identities[i].candidates:result.identities[i]=Identity((8,),8,.9)
    if result.cue is not None or not recover_cue:return result
    from aim_detection import cue_circle_candidates
    from ball_identity import Identity
    candidates=[]
    for py in (y,y+h):
        for px in (x,x+w/2,x+w):
            for center in cue_circle_candidates(rgb,(px,py),result.radius):
                local=(center[0]-x,center[1]-y)
                if not (0<=local[0]<w and 0<=local[1]<h):continue
                if all(np.linalg.norm(np.subtract(local,c))>result.radius for c in candidates):candidates.append(local)
    if len(candidates)!=1:return result
    center=candidates[0]
    kept=[i for i,c in enumerate(result.centers) if np.linalg.norm(np.subtract(center,c))>result.radius*1.3]
    result.centers=[result.centers[i] for i in kept]+[center]
    result.identities=[result.identities[i] for i in kept]+[Identity((0,),0,.95)]
    result.cue=len(result.centers)-1
    return result


def moving(first, second):
    if first.shape != second.shape: return True
    a = cv2.resize(first, (450, 225)).astype(np.int16)
    b = cv2.resize(second, (450, 225)).astype(np.int16)
    # A stationary table tolerates tiny glow/aim-line changes, not moving balls.
    return float(np.mean(np.max(np.abs(a-b), axis=2) > 35)) > .0015
