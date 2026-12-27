"""Small lossless control evidence, separate from compressed video frames."""
import hashlib
import math
from pathlib import Path
import cv2


class ControlFrames:
    def __init__(self,folder):
        self.folder=Path(folder)/'controls'
        self.saved={}
        self.readings={}

    def add(self,rgb,state):
        reading=state.get('game_spin_control')
        source='detected-control'
        try:
            ratio=float(state['ratio']);ox,oy=state['crop'][:2]
            if not math.isfinite(ratio) or ratio<=0:return None
            if reading:
                x,y=reading['center'];radius=float(reading['radius'])*ratio
                x=x*ratio-ox;y=y*ratio-oy
                if not all(math.isfinite(v) for v in (x,y,radius)) or not 8<=radius<=160:return None
                margin=math.ceil(radius*1.45)
                left,top=math.floor(x-margin),math.floor(y-margin)
                right,bottom=math.ceil(x+margin),math.ceil(y+margin)
            else:
                # Recording must preserve the dot even when foreground-only
                # vision is paused or the ball map has not recovered yet.
                # This is raw evidence of the expected region, not a reading.
                x,y,w,h=map(float,state['table'])
                if not all(math.isfinite(v) for v in (x,y,w,h)) or w*ratio<250 or h<=0:return None
                left=math.floor((x+.98*w)*ratio-ox);right=math.ceil((x+1.25*w)*ratio-ox)
                top=math.floor((y-.34*w)*ratio-oy);bottom=math.ceil((y-.12*w)*ratio-oy)
                source='table-region-unconfirmed'
            if left<0 or top<0 or right>rgb.shape[1] or bottom>rgb.shape[0]:return None
        except (TypeError,ValueError,KeyError):return None
        pixels=rgb[top:bottom,left:right]
        key=(pixels.shape,hashlib.sha256(pixels.tobytes()).hexdigest())
        name=self.saved.get(key)
        if name is None:
            self.folder.mkdir(exist_ok=True)
            name=f'controls/spin-{len(self.saved):04d}.png'
            if not cv2.imwrite(str(self.folder.parent/name),cv2.cvtColor(pixels,cv2.COLOR_RGB2BGR)):
                raise OSError('Could not save lossless spin-control evidence')
            self.saved[key]=name
            # Vision metadata and the recorder are separate capture streams.
            # Read each distinct control image itself, so a newly moved dot is
            # never assigned the previous frame's spin during later analysis.
            captured=None
            if state.get('table') is not None:
                from spin_guide import read_spin
                tx,ty,tw,th=state['table']
                measured=read_spin(rgb,(tx*ratio-ox,ty*ratio-oy,tw*ratio,th*ratio))
                if measured is not None:
                    captured=dict(measured,
                        center=[measured['center'][0]-left,measured['center'][1]-top],
                        dot=[measured['dot'][0]-left,measured['dot'][1]-top])
            self.readings[key]=captured
        captured=self.readings[key]
        agrees=None
        if captured and reading:
            first=captured.get('control_coordinates');second=reading.get('control_coordinates')
            if first is not None and second is not None:
                agrees=math.dist(first,second)<=.005
        return dict(frame=name,crop_pixels=[left,top,right-left,bottom-top],
                    desktop_pixels=[ox+left,oy+top,right-left,bottom-top],
                    format='lossless RGB',source=source,metadata_age_seconds=state.get('metadata_age_seconds'),
                    captured_control=captured,metadata_matches_pixels=agrees)
