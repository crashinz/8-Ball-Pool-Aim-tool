"""Present a checked alternative as one selected route with its actual path."""
import copy,math
from PyQt5 import QtCore
from trajectory import Route,sub,unit,dot,length
from power_spin import power_text

NAMES=['top left','top middle','top right','bottom left','bottom middle','bottom right']


def contact_point(route,target,radius):
    """Physics paths include the first contact; stop at its earliest sample."""
    cue=getattr(route,'checked_cue',None)
    if cue and target:
        for point in cue.points:
            if abs(math.dist(point,target)-2*radius)<radius*.02:return point
    return None


def impact_cut(cue_path,target,radius,fallback):
    """Use the incoming segment at contact, including a prior cue bank."""
    if cue_path:
        for previous,current in zip(cue_path.points,cue_path.points[1:]):
            if abs(math.dist(current,target)-2*radius)>radius*.02:continue
            incoming=unit(sub(current,previous)) if math.dist(current,previous)>1e-8 else fallback
            normal=unit(sub(target,current))
            return math.degrees(math.acos(max(-1.,min(1.,dot(incoming,normal)))))
    return 0.


def spin_text(top,side=0.):
    from power_spin import spin_description
    return spin_description(side,top)+'; match the pink dot' if side or top else 'centered spin'


def destination(route):
    if getattr(route,'strategy_goal',None)=='defense':
        from defense_summary import label
        return label(getattr(route,'defense',None) or {})
    goal=getattr(route,'pot_number',None)
    return (f'pot #{goal} → ' if goal is not None and goal!=getattr(route,'first_number',goal) else '')+NAMES[route.pocket]


def instructions(planner,route):
    if not getattr(route,'physical_checked',False):return None
    kicks=getattr(route,'cue_banks',0)
    first=(f"Kick off {kicks} cushion"+('s' if kicks!=1 else '')+f" before first hitting {planner.target_name()}. "
           if kicks else f"First hit: {planner.target_name()}. ")
    if getattr(route,'strategy_goal',None)=='defense':
        reply=getattr(route,'defense',{}) or {}
        from defense_summary import label,reply_text
        return (first+f"Green: {label(reply)}; pale green: cue leave.\n"
                f'Use {power_text(route.checked_power)}% power with {spin_text(route.checked_top,route.checked_side)}. Legal contact checked at ±3%.\n'
                +reply_text(reply))
    chain=getattr(route,'continuation',None) or {}
    next_shots=' → '.join('#'+str(s['number']) for s in chain.get('sequence',[])[:3])
    position=getattr(route,'position_plan',None) or {}
    if not next_shots and position.get('common_routes'):
        next_shots='#'+str(position['common_routes'][0]['number'])
    opened=', '.join('#'+str(n) for n in position.get('opened_balls',[]))
    return (first+('Follow the cue path through the cushions.\n' if kicks else 'Aim along green into the contact circle.\n')+
            (f'Then pot #{route.pot_number} in the {NAMES[route.pocket]} pocket; follow both green object paths.\n'
             if getattr(route,'checked_pot',None) else
             f'Follow green to the {NAMES[route.pocket]} pocket, including the shown cushion/jaw rebounds.\n')+
            f'Use {power_text(route.checked_power)}% power with {spin_text(getattr(route,"checked_top",0.),getattr(route,"checked_side",0.))}. Pot checked at ±3%; stops approximate.'+
            (' Next: '+next_shots+' (recheck after shot).' if next_shots else
             ' Next-shot options remain; choose after shot.' if position.get('flexible_next') else '')+
            (' Opens '+opened+'.' if opened and position.get('breakout_bonus',0)>0 else '')+
            (' Later contacts vary; dotted cue leave is uncertain.' if getattr(route,'position_sensitive',False) else ''))


def adopt(ui,result):
    """Caller already matched the immutable search key and excluded a pull."""
    p=ui.planner;target=p.target
    path=copy.deepcopy(result['result'].paths['target'])
    ghost=tuple(result['aim']);incoming=unit(sub(ghost,p.cue))
    cut=impact_cut(result['result'].paths.get('cue'),target,ui.model_table().radius,incoming)
    distance=length(sub(ghost,p.cue))+sum(math.dist(a,b) for a,b in zip(path.points,path.points[1:]))
    label='Physical direct path' if not path.banks else f'{path.banks} cushion/jaw rebound'+('s' if path.banks!=1 else '')
    kicks=result.get('cue_banks',0)
    if kicks:label=f'{kicks}-cushion cue kick; '+label
    route=Route(result['pocket'],label,ghost,path,distance,cut)
    route.cue_banks=kicks
    route.first_number=result.get('first_number');route.pot_number=result.get('pot_number')
    goal_path=result.get('pot_path_key','target')
    route.checked_pot=copy.deepcopy(result['result'].paths.get(goal_path)) if goal_path!='target' else None
    if route.checked_pot:route.rail='Two-ball pot; '+label
    route.physical_checked=True;route.checked_power=result['power'];route.checked_top=result.get('top',0.)
    route.checked_side=result.get('side',0.)
    route.strategy_goal=result.get('strategy_goal','pot');route.continuation=result.get('continuation')
    route.position_plan=result.get('position_plan')
    route.miss_outcomes=result.get('miss_outcomes')
    route.defense=result.get('defense');route.checked_cue=copy.deepcopy(result['result'].paths.get('cue'))
    route.position_spread=result['result'].position_spread
    route.position_sensitive=result.get('position_sensitive',False)
    finish=destination(route)
    p.routes.insert(0,route)
    p.choices.insertItem(1,f'Hit {p.target_name()} → {finish} · {route.rail}')
    from pot_miss_outcomes import description
    contingency=description(route.miss_outcomes)
    p.choices.setItemData(1,instructions(p,route)+('\n'+contingency if contingency else ''),QtCore.Qt.ToolTipRole)
    p.choices.setCurrentIndex(1)
    p.selected_route=route;p.route_help.setText(instructions(p,route))
    p.update_match();p.overlay.update()
    p.auto_target.status.setText(f'Checked alternative for {p.target_name()} → {finish}. Use {power_text(result["power"])}% power with {spin_text(result.get("top",0.),result.get("side",0.))}. Next-shot position remains approximate.')
    ui.advice_context=ui.advice_context_key()
    snap=ui.snapshot(True)
    if snap:
        args=snap[1]
        ui.auto_key=repr((args['table'],args['cue'],args['aim'],args['balls'],args['profile'],p.revision))
