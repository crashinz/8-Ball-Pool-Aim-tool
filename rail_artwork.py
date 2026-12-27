"""Subpixel physical table frame from independently calibrated rail artwork.

The coarse detector still establishes table identity. Unknown or covered artwork
declines this refinement. Reference calibration is documented per sample;
runtime matching uses rails only, never shot outcomes or live ball positions.
"""
import math
import numpy as np
from trajectory import Table
from engine_screen import calibrated_table, WORLD_RADIUS
from rail_artwork_sample import REFERENCE_WIDTH, REFERENCES as RECORDED_REFERENCES
from rail_lossless_sample import REFERENCE_WIDTH as RAW_WIDTH, PHYSICAL_WIDTH as RAW_PHYSICAL_WIDTH, PROFILES as RAW_PROFILES
from engine_screen import REFERENCE_BOUNDS
from rail_sydney_sample import REFERENCE_WIDTH as SYDNEY_WIDTH, PHYSICAL_WIDTH as SYDNEY_PHYSICAL_WIDTH, PROFILES as SYDNEY_PROFILES
from rail_moscow_sample import REFERENCE_WIDTH as MOSCOW_WIDTH, PHYSICAL_WIDTH as MOSCOW_PHYSICAL_WIDTH, PROFILES as MOSCOW_PROFILES

REFERENCES=(RECORDED_REFERENCES[0],(RAW_WIDTH,RAW_PROFILES),(SYDNEY_WIDTH,SYDNEY_PROFILES),(MOSCOW_WIDTH,MOSCOW_PROFILES))
_l,_t,_r,_b=REFERENCE_BOUNDS
_rx,_ry=127-WORLD_RADIUS,63.5-WORLD_RADIUS
PHYSICAL_WIDTHS=(254*((_r-_l)*_rx+(_b-_t)*_ry)/(2*(_rx*_rx+_ry*_ry)),
                 RAW_PHYSICAL_WIDTH,SYDNEY_PHYSICAL_WIDTH,MOSCOW_PHYSICAL_WIDTH)


def _normalize(values):
    centered=values-values.mean(axis=0)
    return centered/np.maximum(np.std(centered,axis=0),1.)


def fit_profiles(table, profiles, reference=None, _scale=None, _pass=0):
    guess=calibrated_table(table)
    width=table.right-table.left
    if reference is None:
        # Different skins can have identical dimensions. Width cannot identify
        # artwork: all four rails must pass the original match threshold.
        matches=[value for i in range(len(REFERENCES))
                 if (value:=fit_profiles(table,profiles,i)) is not None]
        if not matches:return None
        best=min(matches,key=lambda row:max(row[1]))
        if any(max(abs(a-b) for a,b in zip(best[0].bounds,row[0].bounds))>.1 for row in matches):return None
        return best
    reference_index=reference
    reference_width,reference_profiles=REFERENCES[reference]
    scale=width/reference_width if _scale is None else _scale
    edges=[];scores=[]
    for index,((start,reference),(offset,current)) in enumerate(zip(reference_profiles,profiles)):
        reference=np.asarray(reference);current=np.asarray(current)
        if len(current)<12 or not np.isfinite(current).all():return None
        steps=np.arange(-30,7,.25)*(1 if index<2 else -1)
        target=_normalize(np.column_stack([np.interp(steps,start+np.arange(len(reference)),reference[:,c]) for c in range(3)]))
        grid=offset+np.arange(len(current))
        def loss(shift):
            at=shift+steps*scale
            if at.min()<grid[0] or at.max()>grid[-1]:return float('inf')
            values=np.column_stack([np.interp(at,grid,current[:,c]) for c in range(3)])
            return float(np.mean((target-_normalize(values))**2))
        limit=max(1.,min(4.,guess.radius*.35))
        shifts=np.arange(-limit,limit+.025,.05)
        errors=[loss(s) for s in shifts];best=int(np.argmin(errors))
        if best in (0,len(shifts)-1):return None
        shifts=shifts[best]+np.arange(-.05,.051,.005)
        errors=[loss(s) for s in shifts];best=int(np.argmin(errors))
        # Every cushion must independently match the known artwork. A single
        # good rail must not authorize a frame on a different skin or obstruction.
        if errors[best]>.04:return None
        # Refine continuously; a .005-pixel grid can matter at a rounded jaw.
        left,right=float(shifts[best]-.005),float(shifts[best]+.005)
        for _ in range(14):
            a=left+(right-left)/3;b=right-(right-left)/3
            if loss(a)<loss(b):right=b
            else:left=a
        shift=(left+right)/2
        edges.append(guess.bounds[index]+shift);scores.append(loss(shift))
    if len(edges)!=4:return None
    left,top,right,bottom=edges
    sx=(right-left)/(254-2*WORLD_RADIUS)
    sy=(bottom-top)/(127-2*WORLD_RADIUS)
    if min(sx,sy)<=0 or abs(sx/sy-1)>.0015:return None
    # Equal per-edge pixel error calls for a least-squares uniform scale.
    # Averaging X/Y scales gives the shorter vertical baseline excess weight.
    scale=((right-left)*_rx+(bottom-top)*_ry)/(2*(_rx*_rx+_ry*_ry))
    cx=(left+right)/2;cy=(top+bottom)/2
    physical=Table(cx-127*scale,cy-63.5*scale,cx+127*scale,cy+63.5*scale,WORLD_RADIUS*scale)
    # Rough cloth detection supplies a search region, not the final artwork
    # magnification. Infer magnification from the four measured physical rails.
    artwork_scale=(physical.right-physical.left)/PHYSICAL_WIDTHS[reference_index]
    prior_scale=width/reference_width if _scale is None else _scale
    if _pass<3 and abs(artwork_scale-prior_scale)>1e-7:
        return fit_profiles(table,profiles,reference_index,artwork_scale,_pass+1)
    return physical,scores


def fit(rgb, table):
    if rgb is None or rgb.ndim!=3 or rgb.shape[2]!=3:return None
    guess=calibrated_table(table)
    width=table.right-table.left;height=table.bottom-table.top
    scale=width/REFERENCE_WIDTH;profiles=[]
    for index,bound in enumerate(guess.bounds):
        axis=index%2;lo=math.floor(bound-38*scale-5);hi=math.ceil(bound+38*scale+5)
        if lo<0 or hi>rgb.shape[1-axis]:return None
        if axis==0:
            a=round(table.top+height*.25);b=round(table.top+height*.75)
            if a<0 or b>rgb.shape[0]:return None
            patch=rgb[a:b,lo:hi]
        else:
            a=round(table.left+width*.25);b=round(table.left+width*.75)
            if a<0 or b>rgb.shape[1]:return None
            patch=rgb[lo:hi,a:b]
        if not patch.size:return None
        profiles.append((lo-bound,np.median(patch,axis=axis)))
    return fit_profiles(table,profiles)


class StableFrame:
    """Require two matching observations; never transport an old layout's fit."""
    def __init__(self):
        self.pending=None;self.accepted=None

    def observe(self,key,physical):
        if physical is None:return False
        previous=self.pending;self.pending=(key,physical)
        if previous is None or previous[0]!=key:return False
        if max(abs(a-b) for a,b in zip(previous[1].bounds,physical.bounds))>.15:return False
        if self.accepted is not None and self.accepted[0]==key:
            if max(abs(a-b) for a,b in zip(self.accepted[1].bounds,physical.bounds))<.1:return False
        self.accepted=(key,physical)
        return True

    def get(self,key):
        return self.accepted[1] if self.accepted is not None and self.accepted[0]==key else None
