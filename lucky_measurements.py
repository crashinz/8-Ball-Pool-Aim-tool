"""Separate, diagnostic-only protocol for the pinned Lucky Shot reader."""
import math


def valid(value):
    if value is None:
        return True
    def number(n, low, high):
        return type(n) in (int, float) and math.isfinite(n) and low <= n <= high
    def vec(v, size, bound):
        return isinstance(v, list) and len(v) == size and all(number(n, -bound, bound) for n in v)
    def ptr(p):
        return type(p) is int and 0 < p < 2**32 and p % 4 == 0
    if not isinstance(value, dict) or value.get('mode') != 'lucky-shot' or value.get('diagnosticOnly') is not True:
        return False
    if not ptr(value.get('engine')) or not ptr(value.get('properties')):
        return False
    balls = value.get('balls')
    if not isinstance(balls, list) or not 2 <= len(balls) <= 17:
        return False
    seen = set()
    for i, ball in enumerate(balls):
        if not isinstance(ball, dict):return False
        address, kind = ball.get('address'), ball.get('type')
        if (ball.get('index') != i or not ptr(address) or address in seen or type(kind) is not int or kind not in (0,6,7) or
                ball.get('number') != {0:0,6:1000,7:1001}[kind] or
                not number(ball.get('radius'),3.800475-1e-9,3.800475+1e-9) or
                type(ball.get('state')) is not int or not 0 <= ball['state'] <= 16 or
                not vec(ball.get('position'),2,1024) or not vec(ball.get('velocity'),2,2000) or not vec(ball.get('angular'),3,2000)):
            return False
        seen.add(address)
    if balls[0]['type'] != 0 or sum(b['type']==0 for b in balls)!=1 or sum(b['type']==6 for b in balls)!=1:return False
    target = value.get('target')
    if not isinstance(target,dict) or not vec(target.get('position'),2,1024) or not number(target.get('scale'),1e-9,1024):return False
    rings=target.get('rings')
    if not isinstance(rings,list) or not 1 <= len(rings) <= 8:return False
    for ring in rings:
        if (not isinstance(ring,dict) or not isinstance(ring.get('id'),str) or not 1<=len(ring['id'])<=64 or
                any(ord(c)<32 or ord(c)>126 for c in ring['id']) or not number(ring.get('baseRadius'),1e-9,1024)):return False
    cue=value.get('cue')
    spin=value.get('spin')
    if spin is not None and (not vec(spin,2,1.000001) or math.hypot(*spin)>1.000001):return False
    return (isinstance(cue,dict) and ptr(cue.get('address')) and number(cue.get('power'),0,100) and
        number(cue.get('angle'),-100,100) and type(cue.get('visible')) is int and cue['visible'] in (0,1) and type(cue.get('phase')) is int and 0<=cue['phase']<=16 and
        number(value.get('maxStrength'),100,1100) and number(value.get('maxSpin'),.1,2) and vec(value.get('tableOrigin'),2,1e5))
