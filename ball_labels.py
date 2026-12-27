"""Place small side labels without covering balls or neighboring labels."""
import math
from PyQt5 import QtCore


def overlaps_ball(box, center, radius):
    x,y = center
    dx = max(box.left()-x,0,x-box.right())
    dy = max(box.top()-y,0,y-box.bottom())
    return dx*dx+dy*dy < radius*radius


def side_labels(centers, sizes, radius, bounds):
    placed = []
    for (x,y),(width,height) in zip(centers,sizes):
        candidates = [QtCore.QRectF(x+radius+3,y-radius-height,width,height)]
        # Search nearby spaces first. The original upper-right position wins
        # whenever it is clear; tightly packed racks spread into nearby cloth.
        start = radius + min(width,height)/2 + 3
        good = None
        for distance in range(round(start),max(round(bounds.width()),round(bounds.height())),8):
            for degrees in (-45,0,45,90,135,180,225,270,-22,22,68,112,158,202,248,292):
                angle = math.radians(degrees)
                candidates.append(QtCore.QRectF(x+math.cos(angle)*distance-width/2,
                                               y+math.sin(angle)*distance-height/2,width,height))
            # Avoid generating a full-table grid for every small label.
            good = next((b for b in candidates if bounds.contains(b)
                         and not any(b.adjusted(-2,-2,2,2).intersects(p) for p in placed)
                         and not any(overlaps_ball(b,c,radius+2) for c in centers)),None)
            if good is not None:break
            candidates.clear()
        placed.append(good if good is not None else QtCore.QRectF(x+radius+3,y-radius-height,width,height))
    return placed
