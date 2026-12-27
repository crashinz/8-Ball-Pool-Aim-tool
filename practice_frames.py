"""Small lossless practice evidence from existing overlay-free window frames."""
import hashlib,json,math,time
from pathlib import Path
import cv2
from exact_measurements import scene


class Frames:
    def __init__(self,folder,*,limit=40,byte_limit=12*1024**2,rolling=False):
        self.folder=Path(folder);self.limit=limit;self.byte_limit=byte_limit
        self.count=0;self.bytes=0;self.pending=None;self.since=0.;self.saved=set();self.disabled=False
        self.rolling=rolling;self.retained=[]

    def add(self,rgb,before,after,table,bounds,*,now=None):
        now=time.time() if now is None else now
        if self.disabled or (not self.rolling and (self.count>=self.limit or self.bytes>=self.byte_limit)):return None
        try:
            return self._add(rgb,before,after,table,bounds,now)
        except Exception as error:
            # Evidence failure must never suppress the timer or cue control.
            self.disabled=True
            try:
                self.folder.mkdir(parents=True,exist_ok=True)
                (self.folder/'error.json').write_text(json.dumps({'error':str(error),'frames':self.count}))
            except OSError:pass
            return None

    def _add(self,rgb,before,after,table,bounds,now):
        valid=lambda d:(d is not None and d.get('status')=='stationary' and
            0<=now-d.get('at',0)<=.7 and d.get('controls',{}).get('visible')==1 and
            d['controls'].get('power')==0 and d['balls'][0]['state']==1 and
            all(b['state'] in (1,4) and (b['state']==4 or b['velocity']==[0,0]) for b in d['balls']))
        if rgb is None or not valid(before) or not valid(after) or scene(before)!=scene(after):
            self.pending=None;return None
        if any(before['controls'].get(k)!=after['controls'].get(k) for k in ('angle','spin')):
            self.pending=None;return None
        identity=tuple(b.get('number') for b in after['balls'])
        if identity!=tuple(b.get('number') for b in before['balls']):self.pending=None;return None
        # A stationary table can receive several spin settings before a shot.
        # Keep those distinct while ordinary aim movement remains deduplicated.
        key=(scene(after),identity,tuple(after['controls']['spin']),tuple(table),tuple(bounds),tuple(rgb.shape))
        if key in self.saved:return None
        if key!=self.pending:self.pending=key;self.since=now;return None
        if now-self.since<.35:return None
        x,y,w,h=table
        left=max(0,math.floor(x-.07*w));top=max(0,math.floor(y-.32*w))
        right=min(rgb.shape[1],math.ceil(x+1.20*w));bottom=min(rgb.shape[0],math.ceil(y+h+.08*w))
        if min(w,h)<=0 or right<=left or bottom<=top:return None
        pixels=rgb[top:bottom,left:right]
        if pixels.nbytes>8*1024**2:return None
        ok,encoded=cv2.imencode('.png',cv2.cvtColor(pixels,cv2.COLOR_RGB2BGR))
        if not ok:raise OSError('Could not encode practice table evidence')
        if self.rolling:
            if encoded.nbytes>self.byte_limit or self.limit<1:return None
            while self.retained and (len(self.retained)>=self.limit or self.bytes+encoded.nbytes>self.byte_limit):
                old_name,old_bytes,old_key=self.retained.pop(0)
                # Only files created by this writer in this exact evidence folder.
                for suffix in ('.png','.json'):
                    path=(self.folder/(old_name+suffix)).resolve()
                    if path.parent!=self.folder.resolve():raise ValueError('Evidence path escaped its folder')
                    path.unlink(missing_ok=True)
                self.bytes-=old_bytes;self.saved.discard(old_key)
        elif self.bytes+encoded.nbytes>self.byte_limit:self.disabled=True;return None
        self.folder.mkdir(parents=True,exist_ok=True)
        name=f'table-{self.count+1:03d}'
        (self.folder/(name+'.png')).write_bytes(encoded.tobytes())
        metadata=dict(frame=name+'.png',captured_at=now,before_at=before['at'],after_at=after['at'],
            crop_pixels=[left,top,right-left,bottom-top],window_bounds=list(bounds),
            table_in_window=list(table),rgb_sha256=hashlib.sha256(pixels.tobytes()).hexdigest(),
            measurement=after,stationary_pair=True,stable_seconds=now-self.since,
            scope='Existing clean browser capture; matching stationary measurements before and after capture; independent rendering checks still required')
        (self.folder/(name+'.json')).write_text(json.dumps(metadata,indent=2)+'\n')
        self.count+=1;self.bytes+=encoded.nbytes;self.saved.add(key)
        if self.rolling:self.retained.append((name,encoded.nbytes,key))
        return metadata
