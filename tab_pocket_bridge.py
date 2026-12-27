"""Narrow nomination protocol; never permits pulling a hidden cue."""
from tab_shot_bridge import valid_shot
from tab_menu_bridge import valid_menu


def valid(value):
    try:
        s=value['shot']
        return (set(value)=={'shot','point','slot','group','regular','eight'} and valid_shot(s)
            and type(value['slot']) is int and 0<=value['slot']<=5
            and value['group'] in ('solids','stripes')
            and type(value['regular']) is bool and type(value['eight']) is bool
            and valid_menu(dict(city='Moscow',kind='home',point=value['point'],layout=s['frame'][:4])))
    except (KeyError,TypeError,ValueError):return False
