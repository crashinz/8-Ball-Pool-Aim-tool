"""An unfinished opponent search must not earn defensive safety credit."""


def penalty(plan):
    known=max(0.,plan.get('penalty',0.))
    replies=plan.get('replies') or []
    # Ordinary opponent inspection samples up to three leaves. A bounded
    # search with no result has not ruled out the two-pot reply that receives
    # 80 ranking units elsewhere. Apply that same uncertainty charge until
    # all requested probes finish; stronger observed runout evidence remains.
    expected=min(3,plan.get('leaves_considered',3))
    def unfinished(reply):
        contour=reply.get('contour_probe')
        return reply.get('search_limited',True) or bool(contour and unfinished(contour))
    incomplete=(len(replies)<expected or any(unfinished(r) for r in replies))
    return max(known,80. if incomplete else 0.)
