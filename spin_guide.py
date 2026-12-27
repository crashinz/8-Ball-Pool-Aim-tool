from input_quantization import spin_matches
"""Read the visible spin control and show a separate click-through target."""
import math,time
import cv2
import numpy as np
from PyQt5 import QtCore,QtGui


def fit_spin_outline(points):
    """Trim a minority of cue/pointer edges without moving clean HUD fits."""
    result=cv2.fitEllipse(points);xy=points.reshape(-1,2).astype(float)
    for _ in range(4):
        (cx,cy),(width,height),degrees=result
        if min(width,height)<=0:return result
        angle=math.radians(degrees);dx=xy[:,0]-cx;dy=xy[:,1]-cy
        u=dx*math.cos(angle)+dy*math.sin(angle)
        v=-dx*math.sin(angle)+dy*math.cos(angle)
        residual=abs(np.sqrt((u/(width/2))**2+(v/(height/2))**2)-1)*(width+height)/4
        keep=residual<max(.65,float(np.percentile(residual,75)))
        if keep.sum()==len(points) or keep.sum()<max(20,len(points)*.7):break
        result=cv2.fitEllipse(points[keep])
    from spin_outline import consensus
    return consensus(points,result)


def read_spin(rgb,table):
    if rgb is None or table is None:return None
    x,y,w,h=table
    if w<250:return None
    l,t=max(0,round(x+w*.98)),max(0,round(y-w*.34))
    r,b=min(rgb.shape[1],round(x+w*1.25)),min(rgb.shape[0],round(y-w*.12))
    patch=rgb[t:b,l:r]
    if min(patch.shape[:2],default=0)<20:return None
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    gray=cv2.cvtColor(patch,cv2.COLOR_RGB2GRAY)
    circles=cv2.HoughCircles(gray,cv2.HOUGH_GRADIENT,1,w*.07,param1=90,param2=18,
        minRadius=round(w*.03),maxRadius=round(w*.052))
    if circles is None:return None
    yy,xx=np.mgrid[:patch.shape[0],:patch.shape[1]]
    choices=[]
    for cx,cy,radius in circles[0]:
        distance=np.hypot(xx-cx,yy-cy)/radius
        core=distance<.7
        white=(hsv[:,:,1]<65)&(hsv[:,:,2]>140)
        if not core.any() or white[core].mean()<.80:continue
        red=(((hsv[:,:,0]<10)|(hsv[:,:,0]>170))&(hsv[:,:,1]>70)&
             (hsv[:,:,2]>100)&(distance<1.10)).astype(np.uint8)
        n,labels,stats,centers=cv2.connectedComponentsWithStats(red)
        dots=[i for i in range(1,n) if 3<=stats[i,4]<=radius*radius*.20
              and .10*radius<=stats[i,2]<=.50*radius and .10*radius<=stats[i,3]<=.50*radius]
        if len(dots)!=1:continue
        dx,dy=centers[dots[0]]
        # At full spin the ring reaches the white sprite's boundary. Clipping
        # its pixels to .85 radius biases its centroid inward. Refine the body
        # separately, excluding the red marker and any pointer touching it.
        body=((hsv[:,:,2]>100)&(distance<1.15)).astype(np.uint8)
        contours,_=cv2.findContours(body,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
        candidates=[c for c in contours if len(c)>=20 and cv2.pointPolygonTest(c,(float(cx),float(cy)),False)>=0]
        span=None
        if candidates:
            contour=max(candidates,key=cv2.contourArea)
            pts=contour[:,0,:]
            keep=(np.hypot(pts[:,0]-dx,pts[:,1]-dy)>.38*radius)&(hsv[pts[:,1],pts[:,0],1]<65)
            if keep.sum()>=20:
                (fx,fy),axes,_=fit_spin_outline(pts[keep].reshape(-1,1,2))
                if (max(axes)/min(axes)<1.07 and math.hypot(fx-cx,fy-cy)<.15*radius
                        and .8*radius<sum(axes)/4<1.1*radius):
                    # Numeric silhouette of the 70px HUD sprite at V>100,
                    # with the one-pixel contour sampling inset accounted for.
                    scale=(sum(axes)/2+1)/(68.48589706420898+1)
                    cx=fx+.096256256103516*scale;cy=fy+.3258171081543*scale
                    radius=35*scale
                    # Engine HUD maxRadius=(70px body - 14px marker)/2.
                    span=28*scale
        observation=dict(center=(float(cx+l),float(cy+t)),radius=float(radius),
            dot=(float(dx+l),float(dy+t)),offset=(float(dx-cx),float(cy-dy)),
            range_calibrated=False,centered=bool(math.hypot(dx-cx,dy-cy)<=max(1.5,radius*.075)))
        if span:
            raw=((dx-cx)/span,(cy-dy)/span);norm=max(1.,math.hypot(*raw))
            observation.update(control_range_pixels=span,
                control_coordinates=tuple(float(v) for v in raw),
                clamped_control_coordinates=tuple(float(v/norm) for v in raw),
                range_source='Inspected HUD sprite geometry; nonzero shot mapping under validation')
        choices.append(observation)
    return choices[0] if len(choices)==1 else None


class SpinGuide:
    def __init__(self,physics):
        self.physics=physics;self.reading=None;self.at=0.;self.context=None
        self.box=QtCore.QRect();self.advice=None;self.advice_key=None
        self.mapped=None;self.mapping_key=None

    def observe(self,reading,scale,context):
        self.at=time.monotonic();self.context=context
        self.reading=None
        if reading:
            sx,sy=scale
            self.reading=dict(reading,center=(reading['center'][0]/sx,reading['center'][1]/sy),
                dot=(reading['dot'][0]/sx,reading['dot'][1]/sy),radius=reading['radius']/max(sx,sy))
            self.reading['offset']=(reading['offset'][0]/sx,reading['offset'][1]/sy)
            if 'control_range_pixels' in reading:
                self.reading['control_range_pixels']=reading['control_range_pixels']/max(sx,sy)
        self.refresh()

    def current(self):
        w=self.physics.overlay;game=getattr(w,'game_window',None)
        age_limit=3.5 if self.physics.show_spin_target.isChecked() else 1.0
        if (self.reading is None or time.monotonic()-self.at>age_limit or not game or game.hidden
                or self.context!=(game.handle,tuple(w.table_rect.getRect()))):return None
        return self.reading

    def target(self):
        p=self.physics.planner
        if self.physics.show_spin_target.isChecked():
            return (self.physics.disk.side,self.physics.disk.top)
        if self.advice_current():return self.advice
        if self.physics.source.currentIndex()==0:
            exact=self.physics.exact_current()
            if exact and any(abs(v)>1e-9 for v in exact[0]['controls']['spin']):
                # The current-shot preview already uses the game's measured
                # nonzero spin. Do not simultaneously tell the player to
                # center it; this is observation, not a spin recommendation.
                return None
        if self.physics.engine_trial() and (p.selected_route is not None or self.physics.enabled.isChecked()):return (0.,0.)
        return None

    def advice_current(self):
        return (self.advice_key==self.physics.route_key() and self.advice is not None and
                (not getattr(self,'advice_checked',False) or self.physics.recommended_power() is not None))

    def mapping_enabled(self):
        return (self.physics.show_spin_target.isChecked() or
                (getattr(self,'advice_checked',False) and self.advice_current()
                 and self.advice is not None and any(abs(v)>1e-9 for v in self.advice)))

    def attainable_options(self):
        if self.physics.show_spin_target.isChecked():return []
        reading=self.current()
        if not reading:return []
        values=[]
        from spin_route_power import supported_spin
        for requested in ((0.,.6),(0.,-.6),(.6,0.),(-.6,0.),
                          (0.,.3),(0.,-.3),(.3,0.),(-.3,0.),
                          (.3,.3),(-.3,.3),(.3,-.3),(-.3,-.3),
                          (.6,.6),(-.6,.6),(.6,-.6),(-.6,-.6),
                          (0.,1.),(0.,-1.),(.9,0.),(-.9,0.)):
            mapped=self.mapped_target(reading,requested,for_advice=True)
            if mapped and supported_spin(*mapped['attainable']):
                value=tuple(mapped['attainable'])
                if value not in values:values.append(value)
        return values

    def mapped_target(self,reading,target,for_advice=False):
        """Click position differs from the game's visible red-marker travel."""
        w=self.physics.overlay;game=w.game_window
        if (not (for_advice or self.mapping_enabled()) or w.edit_mode or
                w.devicePixelRatioF()!=1 or not game.user or
                game.user.GetForegroundWindow()!=game.handle):return None
        exact=self.physics.exact_current()
        if exact is None:return None
        sample=exact[0]['controls'].get('geometry')
        if not sample:return None
        from spin_target_geometry import content_rect,bound_geometry
        origin=game.desktop_point(QtCore.QPointF(0,0))
        center=tuple(reading['center'][i]+origin[i] for i in range(2))
        content=content_rect(game.handle)
        geometry=bound_geometry(content,sample,center,reading['radius'])
        if geometry is None:return None
        key=(geometry,tuple(target),origin)
        if key!=self.mapping_key:
            result=geometry.target(target)
            result['point']=[result['point'][i]-origin[i] for i in range(2)]
            self.mapped=result;self.mapping_key=key
        if (not for_advice and not self.physics.show_spin_target.isChecked()
                and math.dist(self.mapped['attainable'],target)>1e-7):return None
        return dict(self.mapped,matched=spin_matches(self.mapped['attainable'],exact[0]['controls']['spin']))

    def refresh(self):
        w=self.physics.overlay;reading=self.current();target=self.target()
        box=QtCore.QRect()
        if reading and target is not None and not w.edit_mode:
            mapped=self.mapped_target(reading,target)
            if not self.mapping_enabled() or mapped:
                x,y=reading['center'];r=reading['radius']
                box=QtCore.QRectF(x-r-95,y-r-8,2*r+190,2*r+34).toAlignedRect()
        if box!=self.box:
            self.box=box
            w.update_input_region()
        w.update()

    def paint(self,painter):
        reading=self.current();target=self.target()
        if not reading or target is None or self.box.isEmpty():return
        if self.mapping_enabled():
            mapped=self.mapped_target(reading,target)
            if mapped is None:return
            x,y=mapped['point'];center=reading['center'];r=reading['radius']
            color=QtGui.QColor('#76ff91' if mapped['matched'] else '#ff65df')
            painter.save();painter.setBrush(color)
            painter.setPen(QtGui.QPen(QtGui.QColor('#121923'),2))
            painter.drawEllipse(QtCore.QPointF(x,y),4,4)
            painter.setBrush(QtCore.Qt.NoBrush);painter.setPen(QtGui.QPen(color,1))
            painter.drawEllipse(QtCore.QPointF(x,y),7,7)
            label=QtCore.QRectF(center[0]-r-94,center[1]+r+3,2*r+188,20)
            font=painter.font();font.setPixelSize(11);painter.setFont(font)
            painter.fillRect(label,QtGui.QColor(22,33,43,235));painter.setPen(color)
            painter.drawText(label,QtCore.Qt.AlignCenter,
                'Spin matched · game confirmed' if mapped['matched'] else 'Drag spin to pink dot · nearest setting')
            painter.restore();return
        # Nonzero advice requires the exact mapped branch above. Never draw a
        # precise-looking target using only the visual fallback scale.
        if any(abs(v)>1e-9 for v in target):return
        x,y=reading['center'];r=reading['radius'];point=QtCore.QPointF(x,y)
        from observed_spin import near_center
        offset=near_center(reading)
        close=offset is not None
        centered=close and math.hypot(*offset)<=.01
        color=QtGui.QColor('#76ff91' if centered else '#ffd166' if close else '#ff65df')
        painter.save();painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(QtGui.QColor('#121923'),4));painter.drawEllipse(point,7,7)
        painter.setPen(QtGui.QPen(color,2));painter.drawEllipse(point,7,7)
        text=('Spin near center' if centered else 'Small spin detected' if close
              else 'Match pink ring · center spin')
        font=painter.font();font.setPixelSize(11);painter.setFont(font)
        label=QtCore.QRectF(x-r-58,y+r+3,2*r+116,20)
        painter.fillRect(label,QtGui.QColor(22,33,43,235));painter.setPen(color)
        painter.drawText(label,QtCore.Qt.AlignCenter,text);painter.restore()
