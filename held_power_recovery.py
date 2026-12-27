"""One bounded held-pull adjustment, followed by a new measured physics check."""
import copy,math


def propose(data,checked,shot,plan,table,profile,result,*,online=False):
    """A proposed correction is never permission to release the mouse."""
    from tab_practice_control import review
    c=data.get('controls') or {}
    try:
        build=tuple(map(int,c.get('tabInputBuild','').split('.')))
        target=plan['power'];power=checked['power']
        if (build<(0,10,51) or checked.get('revision',0)!=0 or
                result.get('accepted') is not False or
                result.get('reason')!='Measured pull changes the intended trial or scratch outcome' or
                not math.isfinite(target) or not 10<=target<=100 or not .02<abs(target-power)<=1 or
                c.get('tabInputProbe',{}).get('held') is not True or
                any(c.get(k)!=checked.get(k) for k in ('angle','power','spin'))):return None
        proposed=copy.deepcopy(data);proposed['controls']['power']=target
        validation=review(proposed,dict(checked,power=target),shot,plan,table,profile,online=online)
        return target if validation.get('accepted') is True else None
    except (ValueError,TypeError,KeyError):return None


def corrected(before,after,checked,target,elapsed):
    """Accept only a fresh report for the explicitly requested small change."""
    from practice_runner import same_shot,same_input_view
    try:
        a,b=before['controls'],after['controls']
        return (0<=elapsed<=3 and same_shot(before,after) and same_input_view(before,after) and
            after['session']==before['session'] and after['at']>before['at'] and
            a.get('phase')==b.get('phase') and
            checked.get('revision')==1 and checked['at']>before['at'] and
            after['controls'].get('tabInputProbe',{}).get('held') is True and
            a['angle']==b['angle']==checked['angle'] and a['spin']==b['spin']==checked['spin'] and
            b['power']==checked['power'] and math.isfinite(b['power']) and
            # A single engine input pixel can cross the requested percentage.
            # Keep the ordinary pull tolerance; only fresh physics may release.
            abs(b['power']-target)<=.6 and (b['power']-a['power'])*(target-a['power'])>0 and
            abs(b['power']-a['power'])<=1)
    except (ValueError,TypeError,KeyError):return False
