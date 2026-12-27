"""Keep diverse nominal safety inputs available for the full checker."""


def key(candidate):
    return candidate['target'],candidate['power'],tuple(candidate['spin'])


def retain(choices,candidate):
    identity=key(candidate)
    prior=choices.get(identity)
    if prior is None or candidate['defense']['threat_score']<prior['defense']['threat_score']:
        choices[identity]=candidate


def alternatives(choices,selected):
    values=sorted((c for c in choices.values() if key(c)!=key(selected)),
                  key=lambda c:c['defense']['threat_score'])
    # Include another power on the leading target and a different target;
    # neither a fragile nominal winner nor many cuts may erase them.
    result=[]
    for predicate in (lambda c:c['target']==selected['target'],lambda c:c['target']!=selected['target']):
        candidate=next((c for c in values if predicate(c)),None)
        if candidate is not None:result.append(candidate)
    result.extend(c for c in values if not any(c is v for v in result))
    return [dict(c) for c in result[:6]]


def validation_order(candidates,utility):
    """Compare each target/power/spin before repeating cuts of one input."""
    groups={}
    for candidate in sorted(candidates,key=utility,reverse=True):
        groups.setdefault(key(candidate),[]).append(candidate)
    return [group[i] for i in range(max(map(len,groups.values()),default=0))
            for group in groups.values() if i<len(group)]
