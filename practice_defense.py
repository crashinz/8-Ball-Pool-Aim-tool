"""Experimental safety ranking; geometric replies are not win probabilities."""
from auto_target import allowed_numbers
from practice_position import options
from trajectory import Table,trace,unit,sub


def legacy_reply_options(table,cue,balls,opponent,potted):
    if opponent not in ('solids','stripes'):return None
    routes=options(table,cue,balls,opponent,potted)
    legal=allowed_numbers(opponent,set(potted))
    visible=[]
    for number,center in balls:
        if number not in legal:continue
        path=trace(table,cue,unit(sub(center,cue)),balls,max_banks=0)
        if path.end=='ball' and path.index==number:visible.append(number)
    width=table.right-table.left
    # Clear easy pots dominate; few/no direct contacts are useful secondary
    # evidence. Banks, kicks and opponent spin replies are not searched here.
    threats=[max(.05,1-r['cut']/90)/(1+r['distance']/width) for r in routes]
    score=(max(threats,default=0)*100+sum(threats)*15+len(visible)*2)
    return dict(opponent_group=opponent,clear_pots=len(routes),
                direct_contact_balls=visible,easiest_reply=routes[0] if routes else None,
                threat_score=score,scope='geometric direct opponent replies; banks, kicks and spin replies not searched',
                certified=False)


def reply_options(table,cue,balls,opponent,potted,*,version=4):
    from opponent_replies import geometry
    value=geometry(table,cue,balls,opponent,potted,contact_edges=version>=3,score_version=version)
    if value is not None:
        value.pop('routes',None);value.pop('contact_aims',None)
        value['review_version']=version
    return value


def prediction(result,args,numbers,group,potted):
    if group not in ('solids','stripes'):return None
    opponent='stripes' if group=='solids' else 'solids'
    captured=set(potted)|{numbers[k] for k in result.pockets if k in numbers}
    from online_leave import points
    end=points(args,result)
    balls=[(numbers[k],end[k])
           for k,point in args['balls'] if k not in result.pockets]
    return reply_options(args['table'],end['cue'],balls,opponent,captured)


def review(predicted,record):
    if not predicted:return None
    settled=record['settled']
    if settled[0]['state']!=1 or any(b['state'] not in (1,4) for b in settled):
        return dict(status='unavailable',reason='No settled defensive leave')
    point=lambda b:[b['position'][0]+127,63.5-b['position'][1]]
    table=Table(0,0,254,127,record['launch']['radius'])
    reader=(lambda *args:reply_options(*args,version=predicted['review_version'])) if predicted.get('review_version',1)>=2 else legacy_reply_options
    observed=reader(table,point(settled[0]),
        [(b['number'],point(b)) for b in settled[1:] if b['state']==1],
        predicted['opponent_group'],{b['number'] for b in settled[1:] if b['state']==4})
    return dict(status='reviewed',predicted=predicted,observed=observed,
                clear_pots_match=predicted['clear_pots']==observed['clear_pots'],
                threat_error=abs(predicted['threat_score']-observed['threat_score']),certified=False)
