"""Artwork-independent frame measurement from numbered, visible ball bodies.

Only a well spread, stationary constellation can initialize this fallback.
Game coordinates seed a bounded search; image contours supply the measured
centers. No shot outcome, renderer cache or missing ball is treated as evidence.
"""
import math
import numpy as np
from trajectory import Table
from engine_screen import calibrated_table,WORLD_RADIUS
from exact_measurements import project,numbered_map,spread_out
from ball_identity import Identity


def solve(world,pixels):
    if len(world)<5 or len(world)!=len(pixels):return None
    if not all(len(p)==2 and all(math.isfinite(v) for v in p) for p in list(world)+list(pixels)):return None
    if max(math.dist(a,b) for a in pixels for b in pixels)<1:return None
    a=[];b=[]
    for (x,y),(px,py) in zip(world,pixels):
        a.extend(((x,1,0),(-y,0,1)));b.extend((px,py))
    a=np.asarray(a);b=np.asarray(b)
    fitted=np.linalg.lstsq(a,b,rcond=None)[0]
    scale,cx,cy=map(float,fitted)
    if not math.isfinite(scale) or not .5<scale<10:return None
    if not spread_out(pixels,254*scale):return None
    residual=np.linalg.norm((a@fitted-b).reshape(-1,2),axis=1)
    if max(residual)>.7 or np.sqrt(np.mean(residual**2))>.45:return None
    table=Table(cx-127*scale,cy-63.5*scale,cx+127*scale,cy+63.5*scale,WORLD_RADIUS*scale)
    # A single poorly placed body must not determine a far corner. Withhold
    # each body and measure the change at every table corner independently.
    corners=np.array([[-127,1,0],[127,1,0],[-63.5,0,1],[63.5,0,1]])
    uncertainty=0.
    for index in range(len(world)):
        keep=np.ones(len(b),dtype=bool);keep[index*2:index*2+2]=False
        held=np.linalg.lstsq(a[keep],b[keep],rcond=None)[0]
        uncertainty=max(uncertainty,float(np.max(abs(corners@(held-fitted)))))
    if uncertainty>.55:return None
    return table,dict(count=len(world),max_residual=float(max(residual)),
        rms_residual=float(np.sqrt(np.mean(residual**2))),corner_sensitivity=uncertainty)


def native_prior(table,sx,sy):
    """Invert the watcher's native-to-logical frame conversion exactly."""
    if table is None or not all(math.isfinite(v) and v>0 for v in (sx,sy)) or abs(sx/sy-1)>=.001:return None
    return Table(table.left*sx,table.top*sy,table.right*sx,table.bottom*sy,table.radius*(sx+sy)/2)


def fit(rgb,coarse,data,prior=None):
    # Color and occupancy helpers estimate cloth color from their image. Feed
    # only the table and a small cushion margin, never desktop/browser chrome.
    # Keep the margin so cushion-adjacent bodies still have complete contours.
    if rgb is None or not rgb.size:return None
    margin=2*coarse.radius
    left=max(0,math.floor(coarse.left-margin));top=max(0,math.floor(coarse.top-margin))
    right=min(rgb.shape[1],math.ceil(coarse.right+margin));bottom=min(rgb.shape[0],math.ceil(coarse.bottom+margin))
    if right<=left or bottom<=top:return None
    def shifted(table,dx,dy):
        return Table(table.left+dx,table.top+dy,table.right+dx,table.bottom+dy,table.radius)
    local_prior=shifted(prior,-left,-top) if prior is not None else None
    result=_fit(rgb[top:bottom,left:right],shifted(coarse,-left,-top),data,local_prior)
    if result is None:return None
    table,centers,cue,quality=result
    return (prior if table is local_prior else shifted(table,left,top),
            [(x+left,y+top) for x,y in centers],cue,quality)


def _fit(rgb,coarse,data,prior=None):
    if data is None or numbered_map(data,coarse) is None:return None
    balls=[b for b in data['balls'] if b['state']==1]
    if len(balls)<2 or any(b['velocity']!=[0,0] or b['angular']!=[0,0,0] for b in balls):return None
    guess=calibrated_table(coarse)
    # Caller supplies prior only for the same bound rack/window/frame key.
    if prior is not None and max(abs(a-b) for a,b in zip(prior.bounds,guess.bounds))<=max(3.,guess.radius*.6):
        guess=prior
    else:prior=None
    points=[project(b,guess) for b in balls]
    from ball_detection import refine_green_centers,refine_red_centers,refine_yellow_centers,refine_pigment_centers,mapped_balls_departed
    from brown_center import refine as brown
    from black_center import refine as black
    from cue_center import refine as cue
    fits={}
    for pair,refine in (((6,14),refine_green_centers),((3,11),refine_red_centers),((1,9),refine_yellow_centers),((7,15),brown)):
        ids=[Identity(pair,b['number'],1.) if b['number'] in pair else Identity((b['number'],)) for b in balls]
        refined=refine(rgb,points,ids,guess.radius)
        if pair==(6,14):
            # Sydney green bodies are only a few hue units from the cloth.
            # Existing identities seed these fits; the same two-cutoff round
            # contour, isolation and subpixel frame checks still apply.
            refined=refine_pigment_centers(rgb,points,ids,guess.radius,pair,(35,90),
                isolated=True,minimum_hue_gap=3)
        for i,(b,p,q) in enumerate(zip(balls,points,refined)):
            if b['number'] in pair and math.dist(p,q)>1e-8:fits[i]=q
    # Purple/orange bodies also need isolation; a neighboring sphere or a white
    # game marker cannot provide a whole-body contour for the frame.
    for pair,hue in (((4,12),(128,165)),((5,13),(2,24))):
        ids=[Identity(pair,b['number'],1.) if b['number'] in pair else Identity((b['number'],)) for b in balls]
        refined=refine_pigment_centers(rgb,points,ids,guess.radius,pair,hue,isolated=True)
        for i,(b,p,q) in enumerate(zip(balls,points,refined)):
            if b['number'] in pair and math.dist(p,q)>1e-8:fits[i]=q
    for i,(b,p) in enumerate(zip(balls,points)):
        if b['number'] not in (0,8):continue
        if any(j!=i and math.dist(p,q)<2.7*guess.radius for j,q in enumerate(points)):continue
        q=(cue if b['number']==0 else black)(rgb,p,guess.radius)
        if q is not None:fits[i]=q
    indices=sorted(fits);centers=[tuple(map(float,fits[i])) for i in indices]
    if prior is not None and len(fits)>=min(3,len(balls)):
        errors=[math.dist(points[i],fits[i]) for i in indices]
        if max(errors)<=.7 and not mapped_balls_departed(rgb,points,prior.radius,0):
            return prior,centers,indices.index(0) if 0 in indices else None,dict(
                count=len(fits),max_residual=max(errors),retained=True,numbers=[balls[i]['number'] for i in indices])
    if len(fits)<5:return None
    solved=solve([balls[i]['position'] for i in indices],centers)
    if solved is None:return None
    table,quality=solved
    if max(abs(a-b) for a,b in zip(table.bounds,guess.bounds))>max(3.,guess.radius*.6):return None
    # Reject contradictory occupancy for ANY expected body, even if a subset
    # matches. Remote-turn snapshots can retain old locations for some balls.
    projected=[project(b,table) for b in balls]
    if mapped_balls_departed(rgb,projected,table.radius,0):return None
    cue_index=indices.index(0) if 0 in indices else None
    return table,centers,cue_index,dict(quality,numbers=[balls[i]['number'] for i in indices])
