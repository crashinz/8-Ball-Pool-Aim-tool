"""Explicit experimental spin coverage; never enables normal shot advice."""
FAMILIES=('pots','banks','collisions','spin','side','mixed','defense','strategy')
LABELS=('Pots','Banks','Secondary collisions','Follow / draw spin','Left / right spin — experimental','Combined spin — experimental','Defensive leaves — experimental','Pot / position / defense comparison')
SIDE_SEQUENCE=((.3,0.),(-.3,0.),(.6,0.),(-.6,0.),(.9,0.),(-.9,0.))
MIXED_SEQUENCE=tuple((side*strength,top*strength) for strength in (.3,.6) for top in (1,-1) for side in (1,-1))
DEFENSE_SEQUENCE=((0.,0.),)+SIDE_SEQUENCE+MIXED_SEQUENCE


def requested_spin(family,completed):
    if family not in FAMILIES or not isinstance(completed,int) or completed<0:
        raise ValueError('Invalid practice spin sequence')
    if family=='side':return SIDE_SEQUENCE[completed%len(SIDE_SEQUENCE)]
    if family=='mixed':return MIXED_SEQUENCE[completed%len(MIXED_SEQUENCE)]
    if family=='spin':return (0.,.6 if completed%2==0 else -.6)
    if family=='defense':return DEFENSE_SEQUENCE[completed%len(DEFENSE_SEQUENCE)]
    return (0.,0.)
