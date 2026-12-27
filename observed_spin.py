"""Small observed offsets around center; this does not select spin advice."""
import math

MAX_CENTER_OFFSET = .05
# The centered HUD ring has subpixel raster/segmentation offsets. Below one
# percent of marker travel (about .21px in the measured control), treat this
# image noise as centered instead of injecting tiny physical spin.
CENTER_NOISE_RADIUS = .01


def near_center(reading):
    if not isinstance(reading,dict):return None
    values=reading.get('control_coordinates')
    try:
        if len(values)!=2:return None
        side,top=map(float,values)
        if not all(math.isfinite(v) for v in (side,top)):return None
        if math.hypot(side,top)>MAX_CENTER_OFFSET:return None
        if math.hypot(side,top)<=CENTER_NOISE_RADIUS:return 0.,0.
    except (TypeError,ValueError,OverflowError):return None
    return side,top
