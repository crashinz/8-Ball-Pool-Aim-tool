"""Recognize two complete empty inventory rows, never a guessed ball group."""
import cv2
import numpy as np
from ball_inventory import slot_rows
from turn_detection import active_turn


def unassigned_rows(rgb,table,slots=None):
    if active_turn(rgb,table) not in (0,1):return False
    slots=slot_rows(rgb,table) if slots is None else slots
    if set(slots)!={0,1}:return False
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    radius=table[2]*.010
    for row in slots.values():
        if len(row)!=7:return False
        for cx,cy,_ in row:
            l,t,r,b=int(cx-radius),int(cy-radius),int(cx+radius+1),int(cy+radius+1)
            if l<0 or t<0 or r>rgb.shape[1] or b>rgb.shape[0]:return False
            yy,xx=np.mgrid[t:b,l:r]
            core=hsv[t:b,l:r,2][(xx-cx)**2+(yy-cy)**2<radius**2]
            # Even one filled/covered slot means unknown, not unassigned.
            if core.size<8 or np.mean(core<80)<.98:return False
    return True
