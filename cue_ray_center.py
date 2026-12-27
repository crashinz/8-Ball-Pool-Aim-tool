"""Conservative center recovery from distinct rays around a covered cue."""
import math
import numpy as np


class CueRayCenter:
    def __init__(self):
        self.reset()

    def reset(self):
        self.key = None
        self.samples = []
        self.last = None

    def observe(self, key, now, cue, radius, origin, direction, precise):
        if key!=self.key or self.last is None or not 0<=now-self.last<=1.:
            self.reset();self.key=key
        if radius <= 0:
            self.reset(); return None
        if not precise or origin is None or direction is None:return None
        values=np.array([*cue,*origin,*direction,now,radius],dtype=float)
        if not np.isfinite(values).all():
            self.reset(); return None
        d=np.array(direction,dtype=float);length=np.linalg.norm(d)
        if length < 1e-8:
            self.reset(); return None
        d/=length
        self.last=now
        self.samples=[s for s in self.samples if now-s[0]<=8.]
        normal=np.array([-d[1],d[0]]);offset=float(normal@origin)
        # Repeated frames at one angle provide no new geometric constraint.
        for _,old_normal,old_offset in self.samples:
            dot=float(normal@old_normal)
            if abs(dot)>math.cos(math.radians(12)):
                sign=1 if dot>=0 else -1
                delta=normal-sign*old_normal
                discrepancy=abs(offset-sign*old_offset-delta@cue)
                if discrepancy>radius*(.018+.6*np.linalg.norm(delta)):
                    self.samples=[(now,normal,offset)]
                return None
        self.samples.append((now,normal,offset));self.samples=self.samples[-8:]
        if len(self.samples)<4:return None
        normals=np.array([s[1] for s in self.samples]);offsets=np.array([s[2] for s in self.samples])
        eigenvalues=np.linalg.eigvalsh(normals.T@normals)
        if eigenvalues[0]<.08*eigenvalues[1]:return None
        center=np.linalg.lstsq(normals,offsets,rcond=None)[0]
        tolerance=radius*.018
        if np.max(abs(normals@center-offsets))>tolerance:return None
        # Each omitted direction must independently agree with the other rays.
        for i in range(len(normals)):
            keep=np.arange(len(normals))!=i
            fitted=np.linalg.lstsq(normals[keep],offsets[keep],rcond=None)[0]
            if np.linalg.norm(fitted-center)>tolerance or abs(normals[i]@fitted-offsets[i])>tolerance:
                return None
        if np.linalg.norm(center-np.array(cue))>radius*.6:return None
        return tuple(float(v) for v in center)
