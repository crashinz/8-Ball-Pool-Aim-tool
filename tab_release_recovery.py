"""Persist a proven cancellation even after the original input relay finished."""
import math


def recovered(previous,session,report,now):
    """Return replacement status only for the same held request and later mouse-up."""
    try:
        request=previous['request'];old=previous['result']
        if (previous.get('status')!='complete' or old.get('held') is not True
                or request['session']!=session or report.get('requestId')!=request['id']
                or request.get('action') not in ('match-shot','practice-shot','practice-break','probe-pull-cancel')
                or report.get('status')!='cancelled' or report.get('held') is not False
                or old.get('launch') or old.get('releaseAttempted')
                or report.get('launch') or report.get('releaseAttempted')):return None
        steps=report.get('steps',[])
        proof=next((s for s in reversed(steps) if s.get('confirmed') is True and
            ((s.get('kind')=='zero-release' and s.get('power')==0) or
             (request['action']=='match-shot' and s.get('kind')=='exited-scene-release'
              and s.get('shotsAllowed') is False))),None)
        at=proof['at'] if proof else None
        if (type(at) not in (int,float) or not math.isfinite(at)
                or not previous['at']<at<=now or now-at>10):return None
        return dict(previous,at=now,result=report,recovery=dict(at=at,kind=proof['kind'],session=session))
    except (KeyError,TypeError,AttributeError):return None
