"""Explicit one-rack policy and cumulative preparation budget; no input here.

Elapsed time is measured from observation, not presented as the game's timer.
Fresh HUD ownership and measured release checks remain mandatory.
"""
class PreparationClock:
    def __init__(self):
        self.player=None
        self.started=None

    def observe(self,player,now):
        if player not in (0,1):return
        if player!=self.player:
            self.player=player;self.started=now

    def settled(self,player,now):
        # A completed shot starts another preparation even when a pot retains
        # the turn. Transient HUD gaps and input retries cannot renew it.
        self.player=player;self.started=now

    def search_budget(self,now,maximum=6.):
        if self.started is None:return maximum
        # Reserve ten seconds for measured pointer/spin/power transactions,
        # with four additional seconds outside our 26-second local window.
        return max(0.,min(maximum,16.-max(0.,now-self.started)))

    def can_prepare(self,now):
        return self.started is None or now-self.started<18.


def rack_identity(data):
    return data['session'],tuple((b['address'],b['number']) for b in data['balls'])


def match_reading(data):
    value=data.get('controls',{}).get('matchState',{})
    if value.get('status')!='observed-match-state':return None
    if type(value.get('nominatedPocket')) is not int or not -1<=value['nominatedPocket']<=5:return None
    return value


def pocket_rules(data,fallback_eight=False):
    value=data.get('controls',{}).get('matchState',{}).get('pocketRules',{})
    if (value.get('status')=='observed-pocket-rules' and
        type(value.get('regular')) is bool and type(value.get('eight')) is bool):
        return dict(regular=value['regular'],eight=value['eight'],source='game')
    if fallback_eight:return dict(regular=False,eight=True,source='manual fallback')
    raise ValueError('Waiting for automatic pocket rules from the Exact Measurements companion')


def rules_unchanged(data,expected):
    try:current=pocket_rules(data,expected.get('source')=='manual fallback')
    except ValueError:return False
    return all(current[k]==expected[k] for k in ('regular','eight'))


def required_pocket(plan,call_eight):
    rules=call_eight if isinstance(call_eight,dict) else dict(regular=False,eight=call_eight)
    if plan.get('trial_goal')=='break':return None
    number=plan.get('pot_number',plan.get('number'))
    # The all-shots eight-ball predicate (15380) applies to assigned groups
    # 1/2, not the still-open group. Calling here would wait for nomination
    # controls the game has not enabled. Eight-ball legality remains separate.
    if number!=8 and plan.get('group')=='open':return None
    if not rules.get('eight' if number==8 else 'regular'):return None
    pocket=plan.get('pocket')
    goal=plan.get('trial_goal','pot')
    if goal=='defense' or (goal=='contact' and (number!=8 or plan.get('contact_outcome_checked') is True)) or (number!=8 and goal=='emergency_foul'):
        # Nomination also precedes a legal safety. It is a declaration, not a
        # promise of a pot; retain the planner's pocket when it supplies one.
        # This includes the legal final-eight safety. Measured defense release
        # checks require zero potted balls, legal first contact and a cushion.
        return pocket if type(pocket) is int and 0<=pocket<6 else 0
    if plan.get('trial_goal','pot')!='pot' or type(pocket) is not int or not 0<=pocket<6:
        raise ValueError('A called pot needs a checked shot and its intended pocket')
    return pocket


def nomination_checked(plan):
    """A legal contact is not a promised pot; it must leave the eight on cloth."""
    if plan.get('trial_goal')=='contact':
        return (plan.get('contact_outcome_checked') is True and
                not any(str(n) in ('8','cue','0') for n in plan.get('expected_pockets',{})))
    return plan.get('outcome_checked') is True


def pocket_confirmed(data,pocket):
    reading=match_reading(data)
    # createTableSprites (45504) binds TL/TM/TR/BL/BM/BR sprites to
    # nomination slots 5/4/3/0/1/2, unlike our top-to-bottom row ordering.
    return reading is not None and reading['nominatedPocket']==(5,4,3,0,1,2)[pocket]


def declared_pocket(data,group):
    """The game's first declaration is locked for this turn, including retries."""
    reading=match_reading(data)
    if reading is None or reading['nominatedPocket']<0 or group not in ('solids','stripes'):return None
    try:rules=pocket_rules(data)
    except ValueError:return None
    from auto_target import allowed_numbers
    legal=allowed_numbers(group,{b['number'] for b in data.get('balls',[]) if b['state']==4})
    if not rules['eight' if legal=={8} else 'regular']:return None
    return (5,4,3,0,1,2).index(reading['nominatedPocket'])
