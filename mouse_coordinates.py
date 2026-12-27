"""Map physical desktop pixels to the middle of Windows absolute-input cells."""
import math


def absolute(point,desktop):
    # Windows input uses 65536 bins over the virtual desktop. Aim inside the
    # pixel's bin instead of scaling its edge by 65535/(dimension-1).
    # Reference explanation: Microsoft WPF AutomationProxies/Input.cs,
    # https://source.dot.net/UIAutomationClientSideProviders/MS/Internal/AutomationProxies/Input.cs.html
    left,top,width,height=desktop
    if (not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (*point,*desktop))
            or width<1 or height<1):raise ValueError('Virtual desktop geometry unavailable')
    pixels=(max(0,min(width-1,round(point[0])-left)),max(0,min(height-1,round(point[1])-top)))
    return tuple(max(0,min(65535,int((pixel+.5)*65536/size))) for pixel,size in zip(pixels,(width,height)))
