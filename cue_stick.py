"""Measure visible wooden cue movement from captured pixels, without input."""
from dataclasses import dataclass,field
import cv2
import numpy as np

# Bearpaw full-pull video 20260925-132536-658053; independent return clips
# Fractional correlation of the same retained full-pull texture. The matching
# recorded power curve is migrated in recorded_calibration, preserving speed
# as a function of shaft travel rather than changing collision coefficients.
BEARPAW_VISUAL_SPAN=104.31742476812425/660.


class VisiblePull:
    def __init__(self):
        self.rest=None;self.reset()

    def reset(self):
        self.baseline=None;self.delta=None;self.at=0.;self.peak=0.;self.history=[];self.started=0.

    def begin(self,direction,now):
        self.reset()
        self.started=now
        if self.rest is not None:
            reading,at=self.rest
            if now-at<=.65 and np.dot(direction,reading.direction)>.9996:self.baseline=reading
        self.rest=None

    def observe(self,reading,at):
        if at<self.started or at<self.at:return
        if self.baseline is None or reading is None:
            self.delta=None;self.history=[];return
        if np.dot(reading.direction,self.baseline.direction)<.9996:
            self.delta=None;self.history=[];return
        movement=fractional_shaft_translation(self.baseline.pattern,reading.pattern)
        if movement is None:
            self.delta=None;self.history=[];return
        delta=movement/660.
        if delta < -3/660. or delta>.24:
            self.delta=None;self.history=[];return
        self.delta=max(0.,delta);self.at=at;self.peak=max(self.peak,self.delta)
        self.history=[item for item in self.history if 0<=at-item[0]<=.75]
        if not self.history or at>self.history[-1][0]:self.history.append((at,self.delta))

    def percent(self,span,now):
        if span<=0 or self.delta is None or not 0<=now-self.at<=.5:return None
        return min(100.,100*self.delta/span)

    def stable(self,now):
        """A target confirmation needs distinct, recent frames of the held cue."""
        if self.delta is None or not 0<=now-self.at<=.4:return False
        held=[]
        for item in reversed(self.history):
            if abs(item[1]-self.delta)>.5/660.:break
            held.append(item)
        return len(held)>=3 and held[0][0]-held[-1][0]>=.18


@dataclass
class StickReading:
    offset: float  # Table widths behind the cue ball, to a shaft color feature.
    direction: tuple
    pattern: object = field(default=None,repr=False,compare=False)


def _shaft_matches(baseline,held):
    if baseline is None or held is None:return None
    if baseline.shape!=(330,17,3) or held.shape!=baseline.shape:return None
    signal=held[:,7:10].mean(axis=1).astype(np.float32)
    shifts=np.arange(-3,159)
    matches=[]
    for start in (20,35,100):
        template=baseline[start:start+65,7:10].mean(axis=1).astype(np.float32)
        template-=template.mean(axis=0)
        magnitude=np.linalg.norm(template)
        if magnitude<200:return None
        windows=signal[start+shifts[:,None]+np.arange(65)]
        present=np.count_nonzero(np.max(windows,axis=2)>10,axis=1)>=60
        windows-=windows.mean(axis=1,keepdims=True)
        scores=np.sum(windows*template,axis=(1,2))/(np.linalg.norm(windows,axis=(1,2))*magnitude+1e-8)
        scores[~present]=-1
        best=int(np.argmax(scores));shift=int(shifts[best])
        rivals=scores[np.abs(shifts-shift)>4]
        accepted=scores[best]>=(.88 if start==20 else .93) and scores[best]-max(rivals)>=.08
        if start==20:
            if accepted:return [(start,shift)]
        elif not accepted:return None
        else:matches.append((start,shift))
    # The hand can cover the resting tip, then disappear during pullback.
    # Two disjoint, farther shaft sections must independently agree. A single
    # remaining patch or an ambiguous/clipped shaft must not supply power.
    return matches if abs(matches[0][1]-matches[1][1])<=1 else None


def shaft_translation(baseline,held):
    """Read a unique shaft shift, with a two-section fallback for a covered tip."""
    matches=_shaft_matches(baseline,held)
    return float(matches[0][1]) if matches else None


def fractional_shaft_translation(baseline,held):
    """Refine a unique texture match; retain all integer-reader rejection gates.

    A local correlation parabola resolves movement between normalized pixels.
    Flat/asymmetric peaks retain the integer estimate, never another peak.
    Exact texture alignment stays exact, including returning to zero pull.
    """
    matches=_shaft_matches(baseline,held)
    if matches is None:return None
    readings=[_fractional_shaft_match(baseline,held,start,integer) for start,integer in matches]
    if max(readings)-min(readings)>.35:return None
    return float(np.mean(readings))


def _fractional_shaft_match(baseline,held,start,integer):
    template=baseline[start:start+65,7:10].mean(axis=1).astype(float)
    template-=template.mean(axis=0)
    signal=held[:,7:10].mean(axis=1).astype(float)
    shifts=np.arange(int(integer)-1,int(integer)+2)
    windows=signal[start+shifts[:,None]+np.arange(65)]
    windows-=windows.mean(axis=1,keepdims=True)
    scores=np.sum(windows*template,axis=(1,2))/(np.linalg.norm(windows,axis=(1,2))*np.linalg.norm(template)+1e-8)
    if scores[1]>.99999:return integer
    curvature=scores[0]-2*scores[1]+scores[2]
    if curvature>=-.002:return integer
    correction=.5*(scores[0]-scores[2])/curvature
    if abs(correction)>.5:return integer
    return float(integer+correction)


def stick_strip(rgb,cue,direction,width):
    """Normalize resolution so the narrow shaft has consistent pixel support."""
    if rgb is None or not rgb.size or width<=0:return None
    scale=width/660.
    backward=-np.asarray(direction,dtype=float)
    length=np.linalg.norm(backward)
    if length<.1:return None
    backward/=length;normal=np.array((-backward[1],backward[0]))
    xy=np.asarray(cue)+scale*(np.arange(330)[:,None,None]*backward+
                             np.arange(-8,9)[None,:,None]*normal)
    return cv2.remap(rgb,xy[:,:,0].astype(np.float32),xy[:,:,1].astype(np.float32),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)


def shaft_offset(strip):
    """A narrow brown/gold shaft must continue behind its leading feature.

    This reader deliberately declines other cue designs. Lateral subtraction
    rejects a broad brown rail; black padding declines off-screen evidence.
    """
    if strip is None or strip.shape!=(330,17,3):return None
    h,s,v=cv2.split(cv2.cvtColor(strip,cv2.COLOR_RGB2HSV))
    wood=(h>5)&(h<43)&(s>65)&(v>55)
    center=wood[:,6:11].mean(axis=1)
    outside=wood[:,[0,1,2,14,15,16]].mean(axis=1)
    support=np.convolve(np.maximum(0,center-outside),np.ones(7)/7,'valid')
    for i in np.flatnonzero(support>.20):
        if i<25 or i>240:continue
        if np.count_nonzero(support[i:i+50]>.12)<20:continue
        return float(i)/660.
    return None


def shaft_direction(strip,direction):
    """Refine a slightly biased guide axis using a long, narrow wooden shaft.

    A close object leaves too little incoming guideline for a precise angle.
    Only texture sampling uses this bounded correction; aim and session locks
    keep the independently detected game direction.
    """
    if strip is None or strip.shape!=(330,17,3):return direction
    h,s,v=cv2.split(cv2.cvtColor(strip,cv2.COLOR_RGB2HSV))
    wood=(h>5)&(h<43)&(s>65)&(v>55)
    count=wood.sum(axis=1);distance=np.arange(330)
    keep=(distance>25)&(distance<180)&(count>0)&(count<8)
    x=distance[keep];y=(wood@np.arange(-8,9)/np.maximum(1,count))[keep]
    initial=len(x)
    for _ in range(3):
        if len(x)<45 or np.ptp(x)<70:return direction
        slope,intercept=np.polyfit(x,y,1)
        good=abs(y-(slope*x+intercept))<2
        x,y=x[good],y[good]
    if len(x)<45 or np.ptp(x)<70 or len(x)<initial*.65:return direction
    slope,intercept=np.polyfit(x,y,1)
    if not .012<abs(slope)<.06 or abs(intercept)>3.5:return direction
    if np.sqrt(np.mean((y-slope*x-intercept)**2))>.8:return direction
    d=np.asarray(direction,dtype=float);d=d/np.linalg.norm(d)
    refined=d+np.array([-d[1],d[0]])*slope
    return refined/np.linalg.norm(refined)


def read_stick(rgb,cue,direction,width):
    pattern=stick_strip(rgb,cue,direction,width)
    refined=shaft_direction(pattern,direction)
    if not np.allclose(refined,direction):pattern=stick_strip(rgb,cue,refined,width)
    offset=shaft_offset(pattern)
    return StickReading(offset,tuple(direction),pattern) if offset is not None else None
