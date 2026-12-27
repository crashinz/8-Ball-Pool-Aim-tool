"""Saved online leaves for planning, separate from moving path geometry."""
import copy,math
from measurement_host import BUILD
from network_rest import RADIUS,saved_layout

def context(data):
    mode=(data.get('controls') or {}).get('opponentCue',{}).get('gameMode')
    if data.get('build')!=BUILD or type(mode) is not int or mode!=5:return None
    balls=data.get('balls',[])
    if len(balls)!=16 or any(b.get('index')!=i or b.get('state') not in (1,4) for i,b in enumerate(balls)):return None
    return [dict(point=tuple(b['position']),state=b['state'],radius=RADIUS) for b in balls]

def serialize(point):
    # Include the verified jaw contour (furthest x138.2). Engine43289's
    # large-number branch starts at10**(6-2), well outside this table bound.
    if not all(math.isfinite(v) and abs(v)<=140 for v in point):return None
    return tuple(float(format(v,'.6f')[:6+(v<0)]) for v in point)

def layout(args,result):
    initial=args.get('profile',{}).get('_online_rest')
    if initial is None:return None
    table=args['table'];width=table.right-table.left;scale=254/width
    if abs((table.bottom-table.top)*scale-127)>1e-8 or abs(table.radius*scale-RADIUS)>1e-8:return None
    raw=lambda p:((p[0]-table.left)*scale-127,63.5-(p[1]-table.top)*scale)
    project=lambda p:(table.left+(p[0]+127)/scale,table.top+(63.5-p[1])/scale)
    active={'cue':args['cue'],**dict(args['balls'])};balls=copy.deepcopy(initial)
    for i,b in enumerate(balls):
        key='cue' if i==0 else 'engine-'+str(i)
        if key not in active:b['state']=4;continue
        b['state']=4 if key in result.pockets else 1
        path=result.paths.get(key);b['point']=raw(path.points[-1] if path else active[key])
    saved=saved_layout(balls,serialize)
    if saved is None:return None
    return {('cue' if i==0 else 'engine-'+str(i)):project(b['point']) for i,b in enumerate(saved['balls']) if b['state']==1}

def points(args,result):
    """Unsupported/unresolved proposals retain raw leaves; validation gates them."""
    value=layout(args,result)
    if value is not None and 'cue' in value:return value
    return {k:result.paths[k].points[-1] if k in result.paths else p
            for k,p in [('cue',result.paths['cue'].points[-1]),*args['balls']] if k=='cue' or k not in result.pockets}
