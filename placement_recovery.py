"""Only a released, stationary placement may return to fresh shot planning."""
import math


class PlacementRecovered(ValueError):
    pass


def can_replan(before,after,result):
    from practice_runner import same_input_view
    from cue_attributes import identity
    from cue_placement import metadata
    try:
        if (result.get('held') is not False or type(result.get('pressAttempted')) is not bool or
                (result['pressAttempted'] and result.get('releaseConfirmed') is not True)):
            return False
        c=after['controls'];previous=before['controls']
        if (after['session']!=before['session'] or after['at']<=result['finished'] or
                after.get('sceneStatus')!='running' or after.get('status')!='stationary' or
                c.get('visible')!=1 or c.get('diagnosticOnly') or c['power']!=0 or
                identity(c)!=identity(previous) or not same_input_view(before,after) or
                c.get('matchState')!=previous.get('matchState') or
                c.get('turnState',{}).get('stateId')!=previous.get('turnState',{}).get('stateId') or
                c.get('turnState',{}).get('stateId') not in (4,7) or
                metadata(after) is None or metadata(after).get('movable') is not True or
                metadata(before)!=metadata(after)):
            return False
        old=before['balls'];new=after['balls']
        if len(old)!=16 or len(new)!=16:return False
        for index,(a,b) in enumerate(zip(old,new)):
            if any(a[k]!=b[k] for k in ('address','number','state')):return False
            if b['state']==1:
                if b['velocity']!=[0,0] or b['angular']!=[0,0,0]:return False
                if index and a['position']!=b['position']:return False
        cue=new[0];point=cue['position'];radius=cue['radius']
        if radius!=3.800475 or not all(math.isfinite(x) for x in point):return False
        # Actual game endpoints can touch the cushion; proposal margins are
        # intentionally larger and are inappropriate for observing that fact.
        for name in ('tableBounds','respotBounds'):
            rect=metadata(after)[name]
            if any(not rect[i]+radius-.02<=point[i]<=rect[i]+rect[i+2]-radius+.02 for i in (0,1)):return False
        return all(b['state']==4 or math.dist(point,b['position'])>=2*radius-.02 for b in new[1:])
    except (KeyError,TypeError,ValueError):return False
