"""Cover useful defensive spin directions in the bounded proposal phase."""


def trials(options):
    result=[('pots',(0.,0.)),('defense',(0.,0.))]
    if not options:return result
    # Retuning already revisits potting rays with the supplied spin choices.
    # Early defensive proposals need draw and both lateral signs too: leaving
    # them until final angle refinement can exhaust the turn's search budget.
    tests=(lambda s:s[0]==0 and s[1]<0,
           lambda s:s[0]>0 and s[1]==0,
           lambda s:s[0]<0 and s[1]==0)
    preferred=[]
    for predicate in tests:
        choices=[s for s in options if predicate(s)]
        if not choices:break
        preferred.append(min(choices,key=lambda s:abs(abs(s[0])+abs(s[1])-.6)))
    if len(preferred)==3:
        follow=[s for s in options if s[0]==0 and s[1]>0]
        return (result+[('pots',options[0])]+[('defense',s) for s in preferred]+
                ([('defense',min(follow,key=lambda s:abs(s[1]-.6)))] if follow else []))
    return result+[(family,s) for s in options[:2] for family in ('pots','defense')]
