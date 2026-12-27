"""Validate the pinned game's HUD countdown; never send input."""
import math


def remaining(data,player,now):
    try:
        c=data['controls'];t=c['turnTimer'];age=now-data['at']
        if (data['build']!='4.4.3_8602f' or c.get('tabInputBuild') not in ('0.10.54','0.10.55')
            or t.get('status')!='observed-turn-timer' or t.get('source')!='game-hud-progress'
            or t.get('diagnosticOnly') is not True or player not in (0,1) or not 0<=age<=.75):return None
        duration=t['duration'];p=t['progress'];r=t['remaining']
        if len(p)!=2 or len(r)!=2:return None
        if any(type(v) not in (float,int) or not math.isfinite(v) for v in [duration,*p,*r]):return None
        if not 1<=duration<=180 or any(not 0<=v<=1 for v in p):return None
        if any(not 0<=v<=duration for v in r) or any(abs(a*duration-b)>.0001 for a,b in zip(p,r)):return None
        return max(0.,r[player]-age)
    except (KeyError,TypeError,ValueError):return None


class Countdown:
    def __init__(self):self.previous=None;self.ticked_at=None

    def observe(self,data,player,key,now):
        value=remaining(data,player,now)
        if value is None:self.previous=None;self.ticked_at=None;return None,False
        at=data['at'];raw=data['controls']['turnTimer']['remaining'][player]
        binding=(key,player,data['controls']['turnTimer']['duration'])
        if self.previous and self.previous[0]==binding:
            _,old_at,old_raw=self.previous;dt=at-old_at;delta=old_raw-raw
            if .05<=dt<=2 and abs(delta-dt)<=.1 and delta>0:self.ticked_at=at
            elif dt!=0:self.ticked_at=None
        else:self.ticked_at=None
        self.previous=(binding,at,raw)
        return value,self.ticked_at is not None and 0<=now-self.ticked_at<=.75
