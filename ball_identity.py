"""Conservative digit/color/stripe identification and short-frame matching.

Visible digit badges are read within the game's standard color pairs.
Ambiguous appearances stay unknown instead of assigning by rack position.
"""
from dataclasses import dataclass
import math
import cv2
import numpy as np


@dataclass
class Identity:
    candidates: tuple = ()
    number: object = None
    confidence: float = 0.


def identify(rgb, centers, radius, cue=None):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    cloth = np.median(hsv.reshape(-1,3),axis=0)
    def pigment(values):
        gap=np.abs(values[:,0].astype(float)-cloth[0]);gap=np.minimum(gap,180-gap)
        background=(gap<6)&(np.abs(values[:,1].astype(float)-cloth[1])<45)&(np.abs(values[:,2].astype(float)-cloth[2])<60)
        return values[(values[:,1]>95)&(values[:,2]>35)&~background]
    result = []
    whites = []
    white_caps = []
    for i,(x,y) in enumerate(centers):
        white_caps.append(0.)
        if i == cue:
            result.append(Identity((0,),0,1.)); whites.append(0.); continue
        left,top = max(0,int(x-radius*1.2)),max(0,int(y-radius*1.2))
        right,bottom = min(rgb.shape[1],int(x+radius*1.2+1)),min(rgb.shape[0],int(y+radius*1.2+1))
        yy,xx = np.mgrid[top:bottom,left:right]
        d = np.hypot(xx-x,yy-y)/radius
        pixels = hsv[top:bottom,left:right]
        # Outer color is more useful than the white number disc in the center.
        band = pixels[(d > .7) & (d < .98)]
        if len(band) < 12:
            result.append(Identity()); whites.append(0.); continue
        white = np.mean((band[:,1] < 75) & (band[:,2] > 150))
        whites.append(float(white))
        interior = pixels[d < .82]
        colored = pigment(interior)
        surface = pixels[d < .98]
        edge_colored = pigment(surface)
        dark = np.mean(band[:,2] < 85)
        if white>.50 and len(edge_colored)<len(surface)*.08 and dark<.30:
            result.append(Identity((0,),0,.9));continue
        if dark > .55 and len(colored) < len(interior)*.2:
            result.append(Identity((8,),8,.9)); continue
        if len(colored) < len(interior)*.13:
            # A stripe viewed face-on can leave only a narrow colored rim.
            # Check that rim before confusing its white face with the cue.
            # A narrow rim needs pigment distinct from cloth. Otherwise a
            # cloth shadow can trigger blue-ball refinement onto a white cap.
            gap=np.abs(edge_colored[:,0].astype(float)-cloth[0]);gap=np.minimum(gap,180-gap)
            threshold=.11 if white>.34 and np.count_nonzero(gap>=6)>=20 else .13
            if len(edge_colored) < len(surface)*threshold:
                result.append(Identity()); continue
            colored = edge_colored
        # Shadowed cloth beside a face-on stripe can darken its color median.
        # Exclude it only from the palette estimate, never from the pigment
        # coverage used to distinguish a white stripe from a cue or hand.
        gap=np.abs(colored[:,0].astype(float)-cloth[0]);gap=np.minimum(gap,180-gap)
        palette=colored[~((gap<6)&(colored[:,2]<cloth[2]*.65))]
        if white>.34 and len(palette)>=20:colored=palette
        hue = colored[:,0].astype(float)
        # Red wraps around zero. Brown is the dark, desaturated red/orange pair.
        hue[hue > 165] -= 180
        h = float(np.median(hue)); v = float(np.median(colored[:,2]))
        if h < 9: family = 7 if v < 155 else 3
        elif h < 19: family = 5 if v > 145 else 7
        elif h < 40: family = 1
        elif h < 88: family = 6
        elif h < 126: family = 2
        elif h < 165: family = 4
        else: family = 3
        if family in (5,7) and h >= 12:
            # A brown cue shaft over a yellow stripe can dominate the median
            # hue. Require a visible yellow patch at two brightness cutoffs;
            # orange highlights alone must not manufacture another 9.
            bright = colored[colored[:,2] > 190]
            lit = colored[colored[:,2] > 170]
            yellow = lambda values: np.mean((values[:,0] >= 19) & (values[:,0] < 40)) if len(values) else 0.
            if (len(bright) >= max(4, len(interior)*.05)
                    and yellow(bright) > .80 and yellow(lit) > .65):
                family = 1
        candidates = (family, family+8)
        if family == 2:
            # A blue stripe can face the camera: most of its white cap then
            # lies inside the outer ring. Separate this broad connected area
            # from a solid's small highlight or central number badge.
            mask=((pixels[:,:,1]<45)&(pixels[:,:,2]>205)&(d<.98)).astype(np.uint8)
            count,labels,components,_=cv2.connectedComponentsWithStats(mask)
            for label in range(1,count):
                _,_,width,height,area=components[label]
                distances=d[labels==label]
                if max(width,height)>radius*.95 and distances.min()<.6 and distances.max()>.75:
                    white_caps[-1]=max(white_caps[-1],area/(math.pi*radius*radius))
        solid_limit = {2:.32,5:.30,6:.28}.get(family,.18)
        number = family+8 if white > .34 else family if white < solid_limit else None
        if family == 7:
            # A shiny brown solid can have as much white as a stripe, split
            # between its small badge and highlight. Require a broad connected
            # white cap; absence of a visible cap alone cannot prove a solid.
            mask = ((pixels[:,:,1] < 45) & (pixels[:,:,2] > 205) & (d < 1.15)).astype(np.uint8)
            _,_,components,_ = cv2.connectedComponentsWithStats(mask)
            broad = any(area > math.pi*radius*radius*.23 and max(width,height) > radius*1.25
                        for _,_,width,height,area in components[1:])
            number = 15 if broad else None
        result.append(Identity(candidates,number,.82 if number is not None else .4))
    from ball_numbers import read_number
    for center,value in zip(centers,result):
        if len(value.candidates)!=2:continue
        number,confidence=read_number(rgb,center,radius,value.candidates)
        if number is not None and (value.number in (None,number) or confidence>.82 or value.candidates==(7,15)):
            value.number=number;value.confidence=float(confidence)
    # Compare the visible surfaces AFTER digit recognition. A tiny/rotated
    # badge must not turn a clear solid/stripe pair into duplicate numbers.
    # Promote this paired evidence so short-frame tracking cannot overwrite
    # it with an older color-only reading. No rack ordering is assumed.
    for family in range(1,8):
        pair = [i for i,v in enumerate(result) if v.candidates == (family,family+8)]
        if len(pair) == 2:
            lo,hi = sorted(pair,key=lambda i:whites[i])
            edge_pair=family != 7 and whites[hi]-whites[lo] > .12 and whites[hi] > .27
            if family == 7:
                # Only a clearly dark-edged solid beside a broad white stripe
                # overrides a weak digit read. Two shiny brown balls remain
                # ambiguous; their relative brightness alone proves nothing.
                edge_pair=whites[lo]<.24 and whites[hi]>.32 and whites[hi]-whites[lo]>.14
            if family == 2 and not edge_pair:
                lo,hi=sorted(pair,key=lambda i:white_caps[i])
                edge_pair=(white_caps[hi]>.22 and white_caps[lo]<.18
                           and white_caps[hi]-white_caps[lo]>.14 and whites[lo]<.32)
            if edge_pair:
                result[lo].number = family; result[hi].number = family+8
                result[lo].confidence = result[hi].confidence = .95
    for family in range(1,8):
        pair=[v for v in result if v.candidates==(family,family+8)]
        if len(pair)==2:
            known=[v.number for v in pair if v.number is not None]
            if len(known)==1:
                next(v for v in pair if v.number is None).number=family+8 if known[0]==family else family
    # A visible table cannot contain two copies of one number. Keep uncertain
    # duplicates available for review instead of silently overwriting one.
    for number in range(1,16):
        matches = [v for v in result if v.number == number]
        if len(matches) > 1:
            for v in matches: v.number = None; v.confidence = .3
    # Every identity pass must retain the gray-sphere proof, including the
    # padded pocket-lip pass that re-reads the full visible ball surface.
    from black_center import recover_isolated
    return recover_isolated(rgb,centers,result,radius)


@dataclass
class TrackedBall:
    center: tuple
    identity: Identity
    manual: bool = False


class BallIdentities:
    def __init__(self):
        self.balls = []

    def nearest(self, center, radius):
        if center is None or not self.balls: return None
        match = min(self.balls,key=lambda b: math.dist(b.center,center))
        return match if math.dist(match.center,center) < radius else None

    def number(self, center, radius):
        match = self.nearest(center,radius)
        return match.identity.number if match else None

    def update(self, centers, identities, radius):
        previous = self.balls
        observations = identities if len(identities) == len(centers) else [Identity() for _ in centers]
        updated = [TrackedBall(tuple(c),Identity(v.candidates,v.number,v.confidence)) for c,v in zip(centers,observations)]
        used = set()
        stationary = set()
        for ball in updated:
            possible = [(math.dist(old.center,ball.center),i,old) for i,old in enumerate(previous)
                        if i not in used and (not ball.identity.candidates or not old.identity.candidates
                                             or set(ball.identity.candidates) & set(old.identity.candidates))]
            possible.sort(key=lambda v:v[0])
            if not possible: continue
            distance,index,old = possible[0]
            # A nearby unknown can be the animated placement hand. The cue
            # needs fresh visual evidence (or an explicitly validated retained
            # position), never a generic nearest-neighbor identity transfer.
            if old.identity.number==0 and ball.identity.number!=0:continue
            # Carry IDs only through a short, unique spatial match, or a fresh
            # unambiguous number. Never guess which same-color ball crossed.
            unique = len(possible) == 1 or possible[1][0]-distance > radius
            if distance < radius*2.5 and unique and old.identity.number is not None:
                if ball.identity.number in (None,old.identity.number) or old.manual or ball.identity.confidence<.9:
                    ball.identity = Identity(old.identity.candidates,old.identity.number,old.identity.confidence)
                    ball.manual = old.manual; used.add(index)
                    if distance < radius*.6:stationary.add(id(ball))
        for number in range(16):
            matches = [b for b in updated if b.identity.number == number]
            if len(matches) > 1:
                # A weak new appearance must not erase the unique unchanged
                # ball that already owns this number. Two strong/conflicting
                # observations still remain unknown instead of being guessed.
                retained=[b for b in matches if id(b) in stationary]
                if (number!=0 and len(retained)==1 and
                        all(b is retained[0] or (not b.manual and b.identity.confidence<.9)
                            for b in matches)):
                    for b in matches:
                        if b is not retained[0]:b.identity.number=None;b.manual=False
                    continue
                for b in matches: b.identity.number = None; b.manual = False
        # With exactly both members present, an established number identifies
        # its otherwise ambiguous partner without relying on relative color.
        for family in range(1,8):
            numbers={family,family+8}
            pair=[b for b in updated if b.identity.candidates and set(b.identity.candidates)<=numbers]
            if len(pair)!=2:continue
            known=[b for b in pair if b.identity.number in numbers]
            unknown=[b for b in pair if b.identity.number is None and not b.manual]
            if len(known)==1 and len(unknown)==1 and id(known[0]) in stationary:
                other=next(iter(numbers-{known[0].identity.number}))
                unknown[0].identity=Identity((family,family+8),other,min(.95,known[0].identity.confidence))
        self.balls = updated

    def correct(self, center, number, radius, manual=True):
        ball = self.nearest(center,radius)
        if ball is None:
            ball = TrackedBall(tuple(center),Identity()); self.balls.append(ball)
        for other in self.balls:
            if other is not ball and other.identity.number == number:
                other.identity.number = None; other.manual = False
        ball.identity = Identity((number,) if number is not None else (),number,1.)
        ball.manual = manual and number is not None

    def remap(self, transform):
        for ball in self.balls: ball.center = transform(ball.center)

    def resolve_inventory(self, missing):
        for ball in self.balls:
            if ball.manual or len(ball.identity.candidates)!=2: continue
            available=[n for n in ball.identity.candidates if n not in missing]
            same_family=[b for b in self.balls if b.identity.candidates==ball.identity.candidates]
            if len(available)==1 and len(same_family)==1:
                ball.identity.number=available[0];ball.identity.confidence=.95
        # Complete the last unreadable identity only when the mapped numbers
        # and confirmed pocketed inventory leave exactly one legal number.
        # An empty color candidate list is useful here: a cue shaft may cover
        # the pigment/badge even though the physical ball is still mapped.
        known={b.identity.number for b in self.balls if b.identity.number is not None}
        unknown=[b for b in self.balls if b.identity.number is None]
        if 0 in known and len(unknown)==1:
            ball=unknown[0]
            available=set(range(1,16))-known-set(missing)
            if ball.identity.candidates:available.intersection_update(ball.identity.candidates)
            if len(available)==1:
                number=available.pop()
                family=number if number<9 else number-8
                ball.identity=Identity((8,) if number==8 else (family,family+8),number,.95)

    def label(self, center, radius):
        ball = self.nearest(center,radius)
        if ball is None: return '?'
        if ball.identity.number is not None: return 'C' if ball.identity.number == 0 else str(ball.identity.number)
        return '/'.join(map(str,ball.identity.candidates))+'?' if ball.identity.candidates else '?'


def same_positions(a,b,tolerance):
    """Order-independent, one-to-one comparison; extra/missing balls differ."""
    if len(a) != len(b): return False
    unused = set(range(len(b)))
    for center in a:
        if not unused: return False
        index = min(unused,key=lambda i:math.dist(center,b[i]))
        if math.dist(center,b[index]) > tolerance: return False
        unused.remove(index)
    return True


def positions_present(a,b,tolerance):
    """Every old center has a distinct nearby observation; extras are allowed."""
    unused = set(range(len(b)))
    for center in a:
        if not unused: return False
        index = min(unused,key=lambda i:math.dist(center,b[i]))
        if math.dist(center,b[index]) > tolerance: return False
        unused.remove(index)
    return True


class SettleWatch:
    """Require real center displacement and three steady observations to refresh."""
    def __init__(self): self.reset()

    def reset(self):
        self.baseline = None; self.previous = None; self.anchor = None
        self.active = False; self.changes = 0; self.stable = 0; self.since = 0
        self.additions = None; self.addition_since = 0; self.addition_frames = 0

    def observe(self, centers, radius, now, allow_additions=False):
        if not centers:
            self.stable = 0; return None
        if self.baseline is None:
            self.baseline = list(centers); self.previous = list(centers); return None
        # Balls cannot appear while every mapped ball remains stationary.
        # Aim rings/hand graphics can, even when their colors look like balls.
        # A scratched cue being returned is the explicit exception.
        if (not self.active and not allow_additions and len(centers)>len(self.baseline)
                and positions_present(self.baseline,centers,radius*.8)):
            # Recover a previously missed ball only after a consistent map.
            # This is a quiet correction, not evidence of a shot.
            if self.additions is not None and same_positions(self.additions,centers,max(1.5,radius*.3)):
                self.addition_frames+=1
            else:
                self.additions=list(centers);self.addition_since=now;self.addition_frames=1
            self.changes=0; self.previous=list(centers)
            if self.addition_frames>=3 and now-self.addition_since>=1.2:
                self.baseline=list(centers);self.additions=None
                return 'added'
            return None
        self.additions=None;self.addition_frames=0
        changed = not same_positions(self.baseline,centers,radius*.8)
        count_only = (len(centers)<len(self.baseline)
                      and positions_present(centers,self.baseline,radius*.8))
        if count_only and self.previous is not None and not same_positions(self.previous,centers,max(1.5,radius*.3)):
            self.changes=0
        self.changes = self.changes+1 if changed else 0
        if not self.active and self.changes >= (3 if count_only else 2):
            self.active = True; self.stable = 0; self.anchor = None
        result = 'moving' if self.active else None
        if self.active:
            # Aim graphics can shift a stationary center fit by two pixels.
            # Compare with a fixed anchor, so slow motion still cannot settle.
            if self.anchor is not None and same_positions(self.anchor,centers,max(1.5,radius*.3)):
                self.stable += 1
            else:
                self.anchor = list(centers); self.stable = 1; self.since = now
            if self.stable >= 3 and now-self.since >= .6:
                self.baseline = list(centers); self.active = False; self.changes = 0
                result = 'settled'
        self.previous = list(centers)
        return result
