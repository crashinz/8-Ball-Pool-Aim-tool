"""Conservative clear-roll preview without simulating an overlapping rack."""
from shot_physics import simulate
from trajectory import validate_map, segment_clearance


def map_problem(table, cue, centers):
    # Object-object overlap elsewhere cannot affect a roll that never reaches
    # those objects. Bounds and cue-object overlap still invalidate the input.
    problem=validate_map(table,[cue])
    if problem:return problem
    for center in centers:
        problem=validate_map(table,[cue,center])
        if problem:return problem
    return None


def preview(args):
    result=simulate(**dict(args,balls=[]))
    path=result.paths['cue']
    # Account for marker uncertainty at every leg, including later cushions
    # and the final stop. Never ignore a ball simply because it is in a cluster.
    margin=max(1.,args['table'].radius*.35)
    paths=[path]
    if result.alternate_paths:paths.append(result.alternate_paths['cue'])
    if any(segment_clearance(a,b,args['balls'],args['table'].radius)<=margin
           for possible in paths for a,b in zip(possible.points,possible.points[1:])):
        return 'A ball is near the estimated path. Geometric lines only; a clear-roll stop is not confirmed.'
    return result
