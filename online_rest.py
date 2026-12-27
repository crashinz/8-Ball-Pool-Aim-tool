"""Predict post-shot online saved positions independently of observed stops."""
from network_rest import saved_layout


def predict(record,model,serialize):
    from measurement_host import BUILD
    launch=record['launch']
    mode=launch.get('cueContext',{}).get('opponentCue',{}).get('gameMode')
    if record.get('build')!=BUILD or type(mode) is not int or mode!=5:return None
    initial=launch['balls'];balls=[]
    for b in initial:
        key='cue' if b['index']==0 else b['index']
        path=model.paths.get(key)
        point=(path.points[-1][0]-127,63.5-path.points[-1][1]) if path else tuple(b['position'])
        balls.append(dict(point=point,radius=launch['radius'],state=4 if key in model.pockets else b['state']))
    def saved(point):
        value=serialize(record,(point[0]+127,63.5-point[1]))
        return (value[0]-127,63.5-value[1]) if value is not None else None
    return saved_layout(balls,saved)
