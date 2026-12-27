"""Give ordinary and measured-contour routes early nominal search coverage."""


def ordered(candidates, *, contact=False, final_eight=False):
    ranked=sorted(candidates,key=lambda c:c[0])
    if contact:return ranked
    ordinary=[c for c in ranked if not getattr(c[2],'physical_seed',False)]
    contour=[c for c in ranked if getattr(c[2],'physical_seed',False)]
    # Contour seeds use zero as a placeholder bank count. Ranking those by
    # apparent cut alone can crowd out an ordinary direct pot until the
    # proposal deadline. Interleave both families; neither is a checked shot.
    # Preserve the established final-eight preference for ordinary routes.
    if final_eight:return ordinary+contour
    result=[]
    for i in range(max(len(ordinary),len(contour))):
        for family in (ordinary,contour):
            if i<len(family):result.append(family[i])
    return result
