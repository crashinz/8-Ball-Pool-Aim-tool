"""Spend small opponent budgets on diverse dangerous replies first."""
from opponent_replies import route_quality


def trials(options,width):
    routes=sorted(options['routes'],key=lambda r:route_quality(r,width)+(2 if r['number']==8 else 0),reverse=True)
    pots=[];used=set()
    for distinct in (True,False):
        for route in routes:
            item=(route['number'],tuple(route['aim']))
            if item in pots or (distinct and route['number'] in used):continue
            pots.append(item);used.add(route['number'])
            # Every opponent ball with a pot gets its best route. Four was
            # enough for some endgames but dropped legal fifth/seventh balls.
            if not distinct and len(pots)>=max(4,len(used)):break
        if len(pots)>=4:break
    contacts=[];seen=set(pots)
    for distinct in (True,False):
        for number,point,banks in sorted(options['contact_aims'],key=lambda row:row[2]):
            item=(number,tuple(point))
            if item in seen or (distinct and number in used):continue
            contacts.append(item);seen.add(item);used.add(number)
            if len(contacts)>=4:break
        if len(contacts)>=4:break
    targets=pots+contacts
    emitted=set()
    def emit(items,power,spin):
        for number,aim in items:
            key=(number,aim,power,spin)
            if key not in emitted:
                emitted.add(key)
                yield number,aim,power,spin
    # First check dangerous pots at both ordinary powers, then distinct legal
    # contacts. Spin rounds visit every target before repeating one target.
    for power in (35.,65.):yield from emit(pots,power,(0.,0.))
    yield from emit(contacts,35.,(0.,0.))
    for power in (35.,65.):
        for spin in ((.6,0.),(-.6,0.),(0.,.6),(0.,-.6),(.3,.3),(-.3,-.3),(0.,0.)):
            yield from emit(targets,power,spin)
