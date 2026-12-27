"""Bounded forward correction when the game's press origin differs from ours."""
import math


def correction(origin, angle, attempt):
    # The engine clamps signed forward travel to zero power. Its event-loop
    # press can occur after our immediate native cursor sample: repeatedly
    # sending the same sampled origin cannot cancel that residual pull.
    # These are desktop pixels, independent of the full-power calibration.
    if not 0 <= attempt < 8 or not math.isfinite(angle):
        return None
    distance = 4 * (attempt + 1)
    return (origin[0] + distance * math.cos(angle),
            origin[1] - distance * math.sin(angle))


def feedback_step(point,angle,power,span,attempt):
    """Move forward from an attained command using fresh positive feedback.

    The estimate only chooses a bounded move. It never substitutes for the
    subsequent exact-zero reading required to release the button.
    """
    if (not isinstance(point,(tuple,list)) or len(point)!=2 or not 0<=attempt<8
            or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (*point,angle,power,span))
            or not 0<power<=100 or span<=0):return None
    distance=max(4.,min(48.,span*power/100+4.))
    return point[0]+distance*math.cos(angle),point[1]-distance*math.sin(angle)


def displaced(command,cursor):
    return (isinstance(command,(tuple,list)) and isinstance(cursor,(tuple,list))
        and len(command)==len(cursor)==2
        and all(isinstance(v,(int,float)) and math.isfinite(v) for v in (*command,*cursor))
        and math.dist(command,cursor)>3.)
