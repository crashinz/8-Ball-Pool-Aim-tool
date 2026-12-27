"""Verified DPR-1 inline spin input geometry; no game inputs or writes."""
import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
import math
import struct


def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]


@dataclass(frozen=True)
class Geometry:
    frame_x: float
    frame_y: float
    frame_scale: float
    canvas_x: float
    canvas_y: float
    css_width: float
    css_height: float
    width: int
    height: int
    center_x: float
    center_y: float
    radius_x: float
    radius_y: float

    def cursor(self, point):
        if self.frame_scale<=0 or min(self.css_width,self.css_height)<1:
            raise ValueError('Unsupported canvas geometry')
        x=int((point[0]-self.frame_x)/self.frame_scale-self.canvas_x)
        y=int((point[1]-self.frame_y)/self.frame_scale-self.canvas_y)
        return int(x/int(self.css_width)*self.width), self.height-int(y/int(self.css_height)*self.height)

    def spin(self, point):
        if min(self.radius_x,self.radius_y)<=0:raise ValueError('Invalid input radius')
        x,y=self.cursor(point)
        return (f32(max(-1.,min(1.,f32(x-self.center_x)/self.radius_x))),
                f32(max(-1.,min(1.,f32(y-self.center_y)/self.radius_y))))

    def target(self, spin):
        """Nearest attainable integer viewport point inside the circular HUD.

        Report the actual attainable spin and its error, never imply an
        arbitrary requested percentage is exactly representable.
        """
        if len(spin)!=2 or not all(math.isfinite(v) for v in spin) or math.hypot(*spin)>1:
            raise ValueError('Spin must be inside the unit circle')
        center=(self.frame_x+(self.canvas_x+self.center_x/self.width*int(self.css_width))*self.frame_scale,
                self.frame_y+(self.canvas_y+(self.height-self.center_y)/self.height*int(self.css_height))*self.frame_scale)
        span=max(self.radius_x/self.width*self.css_width,self.radius_y/self.height*self.css_height)*self.frame_scale
        choices=[]
        for x in range(math.floor(center[0]-span)-2,math.ceil(center[0]+span)+3):
            for y in range(math.floor(center[1]-span)-2,math.ceil(center[1]+span)+3):
                actual=self.spin((x,y))
                if math.hypot(*actual)>1:continue
                choices.append((math.dist(spin,actual),math.dist(center,(x,y)),x,y,actual))
        error,_,x,y,actual=min(choices)
        return dict(point=[x,y],requested=list(spin),attainable=list(actual),error=error)


def content_rect(handle):
    """Read one visible renderer belonging to this already-selected HWND."""
    if os.name != 'nt':return None
    user=ctypes.windll.user32
    user.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    found=[]
    callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    def visit(child,_):
        name=ctypes.create_unicode_buffer(256)
        user.GetClassNameW(child,name,256)
        if name.value=='Chrome_RenderWidgetHostHWND' and user.IsWindowVisible(child):
            rect=wintypes.RECT()
            if user.GetWindowRect(child,ctypes.byref(rect)):
                found.append((rect.left,rect.top,rect.right,rect.bottom))
        return True
    user.EnumChildWindows(wintypes.HWND(handle),callback(visit),0)
    if len(found)!=1:return None
    left,top,right,bottom=found[0]
    # Chrome can expose its renderer HWND at client Y=0 while its web view is
    # below the toolbar. Anchor its independently matching size to the native
    # client bottom; bound_geometry must also match the visible HUD. Devtools,
    # occlusion and other layouts therefore cannot silently offset the target.
    user.GetClientRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    user.ClientToScreen.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.POINT)]
    rect=wintypes.RECT()
    if not user.GetClientRect(wintypes.HWND(handle),ctypes.byref(rect)):return None
    start=wintypes.POINT(rect.left,rect.top);end=wintypes.POINT(rect.right,rect.bottom)
    if not user.ClientToScreen(wintypes.HWND(handle),ctypes.byref(start)):return None
    if not user.ClientToScreen(wintypes.HWND(handle),ctypes.byref(end)):return None
    if left!=start.x or right!=end.x or bottom-top>end.y-start.y:return None
    return left,end.y-(bottom-top),right,end.y


def geometry(content,layout,pointer,center=(1110.,707.),radii=(35.,35.)):
    """Only admit the tested DPR=1, uniformly transformed inline HUD layout.

    Caller must bind the content HWND to the selected game and independently
    verify fresh DOM geometry; saved pointer dimensions are evidence, not a
    live layout authorization. Nonunit DPI remains explicitly unsupported.
    """
    if layout['dpr']!=1 or pointer['dpr']!=1:
        raise ValueError('Physical targets at this DPI need verification')
    left,top,right,bottom=content
    if max(abs((right-left)-layout['viewport'][0]),abs((bottom-top)-layout['viewport'][1]))>1:
        raise ValueError('Browser content size does not match the selected page')
    if layout['size']!=pointer['viewport']:
        raise ValueError('Game frame viewport changed')
    x,y,w,h=layout['rect'];fw,fh=layout['size']
    sx,sy=w/fw,h/fh
    if sx<=0 or not math.isclose(sx,sy,abs_tol=1e-6):
        raise ValueError('Nonuniform game transform')
    cx,cy,cw,ch=pointer['canvasRect'];iw,ih=pointer['canvasSize']
    return Geometry(left+x,top+y,sx,cx,cy,cw,ch,iw,ih,*center,*radii)


def bound_geometry(content, sample, visible_center, visible_radius, now=None):
    """Require fresh matching native, DOM, pinned canvas and visible HUD data."""
    now=time.time() if now is None else now
    try:
        if not content or not isinstance(sample,dict):return None
        layout,canvas=sample['layout'],sample['canvas']
        def finite_vector(value,count):
            return isinstance(value,(list,tuple)) and len(value)==count and all(
                type(v) in (int,float) and math.isfinite(v) and abs(v)<65536 for v in value)
        if not all(finite_vector(v,n) for v,n in (
                (content,4),(visible_center,2),(layout['rect'],4),(layout['size'],2),
                (layout['viewport'],2),(canvas['canvasRect'],4),(canvas['canvasSize'],2),
                (canvas['viewport'],2))):return None
        if not math.isfinite(visible_radius) or visible_radius<=0:return None
        if any(v<=0 for v in layout['size']+layout['viewport']+canvas['canvasSize']+canvas['viewport']+canvas['canvasRect'][2:]):return None
        if any(not 0<=now-part['at']<=.8 for part in (sample,layout,canvas)):return None
        if canvas['canvasSize']!=[1154,768]:return None
        # This anchor belongs to the independently exercised inline HUD.
        value=geometry(content,layout,canvas)
        center=(value.frame_x+(value.canvas_x+1110/1154*value.css_width)*value.frame_scale,
                value.frame_y+(value.canvas_y+61/768*value.css_height)*value.frame_scale)
        radius=35/1154*value.css_width*value.frame_scale
        if math.dist(center,visible_center)>2 or abs(radius-visible_radius)>2:return None
        return value
    except (KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError):return None
