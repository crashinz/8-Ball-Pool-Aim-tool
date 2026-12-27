"""Keep geometric route clearance in the physical frame of its ball map."""
import math


def scene(planner):
    visual=planner.table()
    if not planner.physics.engine_trial():return visual,()
    try:table=planner.physics.model_table()
    except ValueError:return visual,()
    saved=getattr(planner,'verified_route_scene',None)
    if saved is None or planner.stale or not planner.scanned:return table,()
    key,physical,centers=saved
    if key!=planner.physics.frame_key() or physical!=table:return table,()
    current=([planner.cue] if planner.cue is not None else [])+planner.obstacles+([planner.target] if planner.target is not None else [])
    # A selection may reorder the same stationary scene. A removed, added or
    # manually displaced marker invalidates its measured-position exception.
    remaining=list(centers)
    for p in current:
        match=next((i for i,q in enumerate(remaining) if math.dist(p,q)<.1),None)
        if match is None:return table,()
        remaining.pop(match)
    if remaining:return table,()
    # Only measured in-play centers near pocket mouths need admission beyond
    # the rectangle. Keep every such ball in obstruction and physics checks.
    permitted=tuple(p for p in current if min(math.dist(p,q) for q in table.pockets)<3*table.radius)
    return table,permitted
