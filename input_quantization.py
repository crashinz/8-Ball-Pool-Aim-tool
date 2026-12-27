"""Recognize observed decimal readback without substituting it for physics input."""
import math


def spin_matches(wanted, observed):
    """Accept the same HUD value or its four-decimal game readback.

    London retains four decimal places where practice retains the HUD float.
    Require a specific decimal representation, not a general looser tolerance.
    Simulation and final release still use the actual observed values.
    """
    if len(wanted)!=2 or len(observed)!=2:return False
    if not all(math.isfinite(v) for v in (*wanted,*observed)):return False
    if max(math.hypot(*wanted),math.hypot(*observed))>1.000001:return False
    if math.dist(wanted,observed)<1e-6:return True
    return all(abs(a-b)<1e-6 or any(abs(b-q)<1e-9 for q in
        (math.trunc(a*10000)/10000,round(a,4))) for a,b in zip(wanted,observed))


def small_readback_change(checked, newer):
    """Only a tiny downward power normalization with unchanged aim/spin.

    This permits another simulation, never a release with an old result.
    Live samples changed 34.5968246 to 34.5899999 percent at a fixed pointer.
    """
    return (checked['angle']==newer['angle'] and checked['spin']==newer['spin']
        and all(math.isfinite(c['power']) and 0<=c['power']<=100 for c in (checked,newer))
        and 0<checked['power']-newer['power']<=.01001)
