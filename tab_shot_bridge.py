"""Fixed practice-shot parameters and short-lived measured-input decisions."""
import math
import struct
from input_quantization import spin_matches

def mapped_spin(point,frame):
    rect,size,_,dpr,canvas,canvas_size,viewport,canvas_dpr=frame
    if dpr!=1 or canvas_dpr!=1 or canvas_size!=[1154,768] or size!=viewport:return None
    scale=rect[2]/size[0]
    if abs(scale-rect[3]/size[1])>1e-6:return None
    xy=[math.trunc((point[i]-rect[i])/scale-canvas[i]) for i in (0,1)]
    cursor=[math.trunc(xy[0]/math.trunc(canvas[2])*1154),768-math.trunc(xy[1]/math.trunc(canvas[3])*768)]
    spin=[struct.unpack('<f',struct.pack('<f',(cursor[i]-(1110,707)[i])/35))[0] for i in (0,1)]
    return spin if math.hypot(*spin)<=1.000001 else None

def vector(v,n,limit):
    return isinstance(v,list) and len(v)==n and all(type(x) in (float,int) and math.isfinite(x) and abs(x)<=limit for x in v)

def valid_shot(s):
    try:
        base={'angle','power','points','balls','frame'}
        spin_ok=(set(s)==base or (set(s)==base|{'spin','spinPoint'} and vector(s['spin'],2,1) and
            math.hypot(*s['spin'])<=1.000001 and vector(s['spinPoint'],2,16384) and
            mapped_spin(s['spinPoint'],s['frame']) is not None and math.dist(mapped_spin(s['spinPoint'],s['frame']),s['spin'])<1e-6))
        return (isinstance(s,dict) and spin_ok and
            vector([s['angle'],s['power']],2,100) and abs(s['angle'])<=2*math.pi and 10<=s['power']<=100 and
            isinstance(s['points'],list) and 1<=len(s['points'])<=6 and all(vector(p,2,16384) for p in s['points']) and
            isinstance(s['balls'],list) and len(s['balls'])==16 and len({b[1] for b in s['balls']})==16 and
            all(isinstance(b,list) and len(b)==5 and type(b[0]) is int and 0<b[0]<2**32 and
                type(b[1]) is int and 0<=b[1]<=15 and type(b[2]) is int and b[2] in (1,4) and
                (vector(b[3:],2,1000) if b[2]==1 else b[3:]==[None,None]) for b in s['balls']) and
            s['balls'][0][1:3]==[0,1] and isinstance(s['frame'],list) and len(s['frame'])==8 and
            all((type(v) in (float,int) and v==1) if i in (3,7) else vector(v,4 if i in (0,4) else 2,16384) for i,v in enumerate(s['frame'])))
    except (KeyError,TypeError,IndexError,ValueError,ZeroDivisionError,OverflowError):return False

def shot_balls(s):
    return [[b['address'],b['number'],b['state'],*(b['position'] if b['state']==1 else [None,None])] for b in s['balls']]

def frame_key(g):
    return [g['layout'][k] for k in ('rect','size','viewport','dpr')]+[g['canvas'][k] for k in ('canvasRect','canvasSize','viewport','dpr')]

def valid_decision(d,request,now):
    try:
        base={'id','session','issued','expires','angle','power','allow'}
        if 'adjustPower' in d:
            target=d['adjustPower']
            if (d.get('allow') is not False or d.get('revision',0)!=0 or
                    not vector([target],1,100) or not 10<=target<=100 or
                    not .02<abs(target-d['power'])<=1 or target!=request.get('shot',{}).get('power')):return False
            base.add('adjustPower')
        if 'revision' in d:
            if type(d['revision']) is not int or not 0<=d['revision']<=2:return False
            base.add('revision')
        spin=request.get('shot',{}).get('spin')
        spin_ok=(set(d)==base if spin is None else set(d)==base|{'spin'} and vector(d['spin'],2,1) and
            (spin_matches(spin,d['spin']) if request.get('action')=='match-shot' else math.dist(d['spin'],spin)<1e-6))
        return (isinstance(d,dict) and spin_ok and
            d['id']==request['id'] and d['session']==request['session'] and type(d['allow']) is bool and
            vector([d['angle'],d['power']],2,100) and abs(d['angle'])<=2*math.pi and 0<=d['power']<=100 and
            vector([d['issued'],d['expires']],2,1e11) and d['issued']<=now<d['expires'] and d['expires']-d['issued']<=2)
    except (KeyError,TypeError):return False
