"""At most three exact table crops per recording, with explicit frame provenance."""
from collections import deque
import hashlib
import cv2
import numpy as np


class TableFrames:
    def __init__(self, folder):
        self.folder=folder
        self.history=deque(maxlen=16)
        self.first=self.before=self.last=None
        self.geometry=None
        self.motion=False
        self.sample_at=None

    def add(self,rgb,state,index,motion_at=None):
        table=state.get('table');ratio=state.get('ratio',0);crop=state.get('crop')
        if not table or not crop or ratio<=0:return
        now=state.get('capture_elapsed',state.get('elapsed',0))
        values=np.array([*table,*crop,ratio,now],dtype=float)
        if not np.isfinite(values).all():return
        x,y,w,h=table;ox,oy=crop[:2]
        if w<=0 or h<=0:return
        margin=max(0,state.get('radius',0))*ratio*3
        left=max(0,int(np.floor(x*ratio-ox-margin)));top=max(0,int(np.floor(y*ratio-oy-margin)))
        right=min(rgb.shape[1],int(np.ceil((x+w)*ratio-ox+margin)))
        bottom=min(rgb.shape[0],int(np.ceil((y+h)*ratio-oy+margin)))
        if right<=left or bottom<=top:return
        geometry=(tuple(table),tuple(crop),ratio,tuple(rgb.shape))
        if self.geometry!=geometry:
            self.history.clear();self.sample_at=None
            if not self.motion:self.first=self.before=None
            self.geometry=geometry
        if state.get('cue_placement') and not self.motion:
            self.history.clear();self.first=self.before=None;self.sample_at=None
            return
        moving=bool(state.get('shot_motion_started'))
        if moving and not self.motion:
            if motion_at is not None:
                eligible=[v for v in self.history if .15<=motion_at-v[0]['capture_elapsed']<=1.]
                if eligible:self.before=eligible[-1]
            self.history.clear();self.motion=True
        # Bound memory and CPU as well as output storage. The final settled
        # frame bypasses sampling so its exact capture is always retained.
        if self.sample_at is not None and now-self.sample_at<.08 and not state.get('table_settled'):return
        pixels=rgb[top:bottom,left:right].copy()
        if pixels.nbytes>8*1024**2:return
        meta=dict(source_frame=f'frames/{index:04d}.jpg',frame_index=index,capture_elapsed=now,
            crop_pixels=[left,top,right-left,bottom-top],desktop_pixels=[ox+left,oy+top,right-left,bottom-top],
            table=list(table),ratio=ratio,metadata_age_seconds=state.get('metadata_age_seconds'),
            shot_motion_started=moving,table_settled=bool(state.get('table_settled')))
        value=(meta,pixels);self.sample_at=now;self.last=value
        if self.first is None:self.first=value
        if not self.motion:
            self.history.append(value)
            while sum(v[1].nbytes for v in self.history)>24*1024**2:self.history.popleft()

    def close(self):
        self.history.clear()
        result={}
        for role,value in [('first_table',self.first),('before_detected_motion',self.before),('last_table',self.last)]:
            if value is None:continue
            meta,pixels=value
            name=f'table-{role}.png'
            if not cv2.imwrite(str(self.folder/name),cv2.cvtColor(pixels,cv2.COLOR_RGB2BGR)):
                raise OSError('Could not save lossless table evidence')
            result[role]=dict(meta,frame=name,rgb_sha256=hashlib.sha256(pixels.tobytes()).hexdigest())
        self.first=self.before=self.last=None
        return dict(frames=result,note='Exact RGB table crops, not predictions. Before-detected-motion precedes the observed motion onset by at least 150 ms; it is not proof of release timing or rest. last_table is a settled endpoint only when table_settled is true. At most three PNGs; no duplicate AVI.')
