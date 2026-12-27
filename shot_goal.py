"""Keep the legal first contact distinct from an intentional later pot."""


def pot_key(candidate):
    return candidate.get('pot_target',candidate['target'])


def pot_number(candidate):
    return candidate.get('pot_number',candidate['number'])


def valid(candidate,numbers,legal):
    first=candidate.get('target');number=candidate.get('number')
    if first not in numbers or numbers[first]!=number or number not in legal:return False
    declared=('pot_target' in candidate,'pot_number' in candidate)
    if declared[0]!=declared[1]:return False
    if not any(declared):return True
    target=pot_key(candidate);goal=pot_number(candidate)
    if target not in numbers or numbers[target]!=goal or goal not in legal:return False
    if target==first:return goal==number
    # Group establishment and the called/last-eight rules are deliberately
    # outside this additional family. They retain the existing single-ball path.
    return (candidate.get('trial_goal')=='pot' and candidate.get('group') in ('solids','stripes')
            and number!=8 and goal!=8)


def contact_text(candidate):
    first=f"Hit #{candidate['number']}"
    return first+(f" → pot #{pot_number(candidate)}" if pot_number(candidate)!=candidate['number'] else '')
