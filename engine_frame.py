"""Resolve reference-model contacts in chronological order within one frame."""
import math
from engine_geometry import circle_time,reflect
from trajectory import pocket_at_rail


def advance(pos,vel,roll,side,active,ids,points,ends,banks,pockets,events,
            radius,table,geometry,dt,clock,first_hit):
    from shot_physics import advance_to_cushion
    from engine_reference import cushion_step
    n=len(ids)
    def capture(i,pocket,at):
        pockets[ids[i]]=pocket;ends[ids[i]]='pocket';active[i]=False
        vel[i][:]=[0.,0.];roll[i][:]=[0.,0.]
        points[ids[i]].append(tuple(pos[i]));events.append(('pocket',at,ids[i],pocket))
    remaining=dt
    for iteration in range(max(64,4*n*n)):
        earliest=remaining;event=None
        travelling=[active[i] and (vel[i][0]!=0. or vel[i][1]!=0.) for i in range(n)]
        for i in range(n):
            if not active[i]:continue
            # Swept pairs include newly moving balls immediately. All centers
            # share the same event clock, including during a rail/ball chain.
            for j in range(i+1,n):
                if not active[j] or not (travelling[i] or travelling[j]):continue
                # Preserve pair order and the two-product sum, but avoid
                # allocating three generators for every pair in every frame.
                v=(vel[i][0]-vel[j][0],vel[i][1]-vel[j][1])
                dx=pos[j][0]-pos[i][0];dy=pos[j][1]-pos[i][1]
                along=v[0]*dx+v[1]*dy
                if along<=0.:continue  # circle_time rejects separating pairs.
                approaching=along>1e-14
                at=circle_time(pos[i],v,pos[j],2*radius,earliest)
                # Small mapped overlaps must resolve on approach, never get
                # rolled back before the current event or collide on separation.
                if approaching and math.hypot(dx,dy)<2*radius:at=0.
                if at is not None and (event is None or at<earliest-1e-12):
                    earliest=at;event=('ball',i,j)
            # The inspected search mutates pocket velocity after pair tests,
            # using the current collision-time limit. It runs again after a
            # contact in this frame, including entry into the capture core.
            if geometry is not None:
                pocket=geometry.pocket_step(pos[i],vel[i],earliest)
                if pocket is not None:
                    capture(i,pocket,clock-remaining);travelling[i]=False
                    continue
                travelling[i]=vel[i][0]!=0. or vel[i][1]!=0.
            if not travelling[i]:continue
            if geometry is not None:
                hit=geometry.contact(pos[i],vel[i],earliest)
                if hit is not None and (event is None or hit.time<earliest-1e-12):
                    earliest=hit.time;event=('rail',i,hit)
            else:
                probe=list(pos[i])
                at,hx,hy=advance_to_cushion(probe,vel[i],table.bounds,earliest)
                if (hx or hy) and (event is None or at<earliest-1e-12):
                    earliest=at;event=('rectangle',i,(hx,hy))
        for i in range(n):
            if travelling[i]:
                for k in (0,1):pos[i][k]+=vel[i][k]*earliest
        remaining=max(0.,remaining-earliest)
        if event is None:return first_hit
        kind,i,other=event
        at=clock-remaining;points[ids[i]].append(tuple(pos[i]))
        if kind=='ball':
            j=other;normal=[pos[j][k]-pos[i][k] for k in (0,1)]
            length=math.hypot(*normal)
            if length<1e-14:raise ValueError('Coincident mapped ball centers')
            normal=[v/length for v in normal]
            impulse=sum((vel[i][k]-vel[j][k])*normal[k] for k in (0,1))
            if impulse<=0:raise ValueError('Non-approaching reference contact')
            for k in (0,1):
                vel[i][k]-=normal[k]*impulse;vel[j][k]+=normal[k]*impulse
            points[ids[j]].append(tuple(pos[j]))
            events.append(('ball',at,ids[i],ids[j]))
            if first_hit is None and i==0:first_hit=ids[j]
        else:
            if kind=='rail':side[i]=reflect(vel[i],roll[i],side[i],other.normal)
            else:
                pocket=pocket_at_rail(table,pos[i],vel[i])
                if pocket is not None:
                    capture(i,pocket,at)
                    if remaining<=1e-12:return first_hit
                    continue
                l,t,r,b=table.bounds
                for axis,hit in enumerate(other):
                    if hit:
                        inward=1 if abs(pos[i][axis]-(l if axis==0 else t))<1e-9 else -1
                        side[i]=cushion_step(vel[i],roll[i],side[i],axis,inward)
            banks[ids[i]]+=1;events.append(('rail',at,ids[i],None))
        if remaining<=1e-12:return first_hit
    raise ValueError('Unresolved reference contact chain')
