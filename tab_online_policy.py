"""Explicit Player 1 online authority, separate from practice requests."""


def uncalled(data,group):
    m=data.get('controls',{}).get('matchState') or {};r=m.get('pocketRules') or {}
    if (m.get('status')!='unsupported-nomination-state' or r.get('status')!='observed-pocket-rules' or
            r.get('source')!='authenticated-rule-registry' or r.get('regular') is not False):return False
    if m.get('ruleKind')==0 and r.get('eight') is False:return True
    # Moscow initializes its unused ordinary-shot field to9001. The sentinel
    # never confirms an eight-ball pocket once the assigned group is cleared.
    return (m.get('ruleKind')==1 and m.get('nominatedPocket')==9001 and r.get('eight') is True and
        (group=='open' or any(b.get('state')==1 and b.get('number') in
            (range(1,8) if group=='solids' else range(9,16)) for b in data.get('balls',[]))))


def context(data,group):
    c=data.get('controls') or {}
    if c.get('opponentCue',{}).get('gameMode')!=5:
        raise ValueError('Online eight-ball table required')
    if group not in ('open','solids','stripes'):raise ValueError('Player 1 group must be confirmed')
    reading=c.get('matchState') or {};rules=reading.get('pocketRules') or {}
    # Rule kind zero does not initialize the nomination field (+132). London
    # authenticates its no-call rules through the independent rule registry.
    # Normalize that unused integer; never use it as a pocket confirmation.
    if uncalled(data,group):return dict(player=0,mode=5,group=group,regular=False,eight=rules['eight'],nominated=-1)
    if (reading.get('status')!='observed-match-state' or
        type(reading.get('nominatedPocket')) is not int or not -1<=reading['nominatedPocket']<=5 or
        rules.get('status')!='observed-pocket-rules' or
        type(rules.get('regular')) is not bool or type(rules.get('eight')) is not bool):
        raise ValueError('Fresh online rule state required')
    return dict(player=0,mode=5,group=group,regular=rules['regular'],eight=rules['eight'],
                nominated=reading['nominatedPocket'])


def valid(value):
    return (isinstance(value,dict) and set(value)=={'player','mode','group','regular','eight','nominated'}
        and type(value['player']) is int and value['player']==0
        and type(value['mode']) is int and value['mode']==5
        and value['group'] in ('open','solids','stripes')
        and type(value['regular']) is bool and type(value['eight']) is bool
        and type(value['nominated']) is int and -1<=value['nominated']<=5)
