"""Map the fitted cloth rectangle to the engine's physical table frame.

Measured from independent stationary cushion contact rings, not shot endpoints.
The visible ball outline and the physical collision radius are separate.
"""
import math
from trajectory import Table

# Four cushion center bounds, 435 retained observations in two recordings.
# See calibration_evidence/v1859-rail-measurements.json. Both axis scales
# independently agree within 0.013 percent; enforce one uniform world scale.
REFERENCE_RECT=(755.6571428571428,438.8571428571429,661.0285714285715,330.51428571428573)
REFERENCE_BOUNDS=(763.6525911551194,446.7124592862299,1406.9349646141736,758.4705757818912)
WORLD_RADIUS=3.800475


def calibrated_table(table):
    x,y,w,h=REFERENCE_RECT;l,t,r,b=REFERENCE_BOUNDS
    width=table.right-table.left;height=table.bottom-table.top
    if not all(math.isfinite(v) for v in (table.left,table.top,width,height)) or width<=0 or abs(height/width-.5)>.015:
        raise ValueError('Engine screen mapping needs the narrow 8-ball table')
    scale=((r-l)/(254-2*WORLD_RADIUS)+(b-t)/(127-2*WORLD_RADIUS))/2
    current_scale=scale*width/w
    cx=(table.left+table.right)/2+((l+r)/2-(x+w/2))*width/w
    cy=(table.top+table.bottom)/2+((t+b)/2-(y+h/2))*width/w
    return Table(cx-127*current_scale,cy-63.5*current_scale,
                 cx+127*current_scale,cy+63.5*current_scale,WORLD_RADIUS*current_scale)
