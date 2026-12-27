"""Nomination-only recovery. Hidden cue power/spin never authorize a shot."""
import base64,zlib,time
from functools import lru_cache
import cv2
import numpy as np
from pocket_prompt_reference import RING
from exact_measurements import read_rack_identity_status,scene
from match_control import rack_identity


@lru_cache(None)
def template():
    return np.frombuffer(zlib.decompress(base64.b64decode(RING)),np.uint8).reshape(25,25)


def rings(rgb,table):
    if rgb is None:return None
    x,y,w,h=table
    if w<300 or abs(h/w-.5)>.03:return None
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY);points=[]
    margin=round(.055*w);size=max(13,round(25*w/620))
    # Cloth and ring sprites are rounded separately by the browser. Requiring
    # one inferred integer size can reject all six otherwise visible rings.
    templates=[(n,cv2.resize(template(),(n,n),interpolation=cv2.INTER_AREA))
        for n in range(max(13,size-3),size+4)]
    for py in (y,y+h):
        for px in (x,x+w/2,x+w):
            l,r=max(0,round(px-margin)),min(gray.shape[1],round(px+margin))
            top,bottom=max(0,round(py-margin)),min(gray.shape[0],round(py+margin))
            crop=gray[top:bottom,l:r]
            matches=[]
            for n,t in templates:
                if min(crop.shape)<n:continue
                _,score,_,p=cv2.minMaxLoc(cv2.matchTemplate(crop,t,cv2.TM_CCOEFF_NORMED))
                matches.append((score,p,n))
            if not matches:return None
            score,p,n=max(matches,key=lambda v:v[0])
            if score<.90:return None
            points.append((l+p[0]+n//2,top+p[1]+n//2))
    return tuple(points)


def eligible(data,anchor,group):
    if not data or not anchor or rack_identity(data)!=rack_identity(anchor):return False
    c=data.get('controls') or {};m=c.get('matchState') or {};rules=m.get('pocketRules') or {}
    if (data.get('sceneStatus')!='running' or data.get('status')!='stationary' or
        data.get('controlStatus')!='no-visible-control' or c.get('diagnosticOnly') is not True or
        c.get('visible')!=0 or c.get('phase')!=6 or
        m.get('nominatedPocket')!=9001 or m.get('status')!='unsupported-nomination-state' or
        rules.get('status')!='observed-pocket-rules' or rules.get('source')!='authenticated-rule-registry'):
        return False
    candidates=c.get('hiddenCandidates',[])
    matching=[v for v in candidates if v.get('matchState')==m and v.get('visible')==0 and v.get('phase')==6]
    # The companion can retain a retired cue from the previous rack for ~18s.
    # Its independently authenticated "different-table" result excludes it.
    # Two current-table candidates, or an unresolved candidate, still reject.
    if not 1<=len(candidates)<=4 or len(matching)!=1:return False
    if any(v is not matching[0] and v.get('matchState',{}).get('status')!='different-table' for v in candidates):return False
    balls=data['balls']
    if balls[0]['state']!=1 or any(b['state'] not in (1,4) or
            (b['state']==1 and (b['velocity']!=[0,0] or b['angular']!=[0,0,0])) for b in balls):return False
    if group not in ('solids','stripes'):return False
    numbers=range(1,8) if group=='solids' else range(9,16)
    eight=any(b['number']==8 and b['state']==1 for b in balls)
    cleared=all(b['state']==4 for b in balls if b['number'] in numbers)
    return eight and (rules.get('eight') is True if cleared else rules.get('regular') is True)


def observe(r,points,at,bounds):
    if not r.running or at<getattr(r,'hud_changed_at',0.):return
    previous=getattr(r,'nomination_prompt',None)
    r.nomination_prompt=(points,at,bounds,bool(points and previous and previous[0]==points and
        previous[2]==bounds and .05<=at-previous[1]<.7))


def ready(r,now):
    prompt=getattr(r,'nomination_prompt',None);turn=r.turn;game=r.p.overlay.game_window
    if (not prompt or not prompt[3] or not 0<=now-prompt[1]<.5 or prompt[2]!=r.bounds or
        not turn.readable or turn.active_player!=0 or turn.last is None or now-turn.last>.5 or
        r.held or r.io.held or r.io.pending or game.handle!=r.handle or game.rect(r.handle)!=r.bounds or
        r.io.user.GetForegroundWindow()!=r.handle or r.p.overlay.edit_mode or game.hidden or
        not r.p.overlay.locked or any(r.io.user.GetAsyncKeyState(k)&0x8000 for k in (1,2,4,0x1b))):return None
    data,_=read_rack_identity_status()
    group=r.p.auto_target.hud_groups.get(0)
    if group is None and r.player_one.currentIndex():group=('solids','stripes')[r.player_one.currentIndex()-1]
    if not eligible(data,getattr(r,'match_anchor',None),group):return None
    return data,group,prompt[0]


def recover(r,now):
    from pocket_planning import advance
    return advance(r,now)


def click_point(r,data,pocket,now):
    """Use the observed pocket sprite, not the cloth's mathematical corner."""
    centers=getattr(r,'nomination_centers',None)
    if (centers and centers[1]==r.bounds and centers[2]==rack_identity(data) and
            0<=now-centers[3]<=20 and r.p.overlay.game_window.rect(r.handle)==r.bounds):
        point=centers[0][pocket]
        return point[0]+r.bounds[0],point[1]+r.bounds[1]
    return None
