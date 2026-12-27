"""Online saved-position legality in engine world coordinates (positive Y up).

Independent geometry implementation checked against the original arithmetic.
This is a post-shot network correction, never an extra motion/physics step.
"""
import math,sys

BOUNDS=(-127.,-63.5,254.,127.)
POCKETS=((-130.8,-67.3),(0.,-72.),(130.8,-67.3),(-130.8,67.3),(0.,72.),(130.8,67.3))
RADIUS=3.800475
EPS=1e-11


def radius(ball):return ball.get('radius',RADIUS)


def distance2(a,b):
    dx,dy=a[0]-b[0],a[1]-b[1]
    return dx*dx+dy*dy


def inset(bounds,r):
    x,y,w,h=bounds
    return x+r,y+r,x+w-r,y+h-r


def inside(point,bounds):
    l,b,r,t=bounds
    return l<=point[0]<=r and b<=point[1]<=t


def in_pocket(ball,point,pockets=POCKETS,pocket_radius=8.):
    return ball.get('state',1)==1 and any(distance2(point,p)<=(pocket_radius+radius(ball))**2 for p in pockets)


def legal(balls,target,point,*,bounds=BOUNDS,pockets=POCKETS,pocket_radius=8.,
          table_bounds=True,respot=False,respot_bounds=BOUNDS):
    ball=balls[target];r=radius(ball)
    if not all(math.isfinite(v) for v in point):return False
    if respot and not inside(point,inset(respot_bounds,r)):return False
    if table_bounds and not inside(point,inset(bounds,r)):
        # The original routine returns immediately for a pocket overlap here.
        return in_pocket(ball,point,pockets,pocket_radius)
    return not any(i!=target and b.get('state',1)==1 and
                   distance2(point,b['point'])<=(r+radius(b))**2 for i,b in enumerate(balls))


def best_fit(balls,target,*,bounds=BOUNDS,pockets=POCKETS,pocket_radius=8.,
             respot=False,respot_bounds=BOUNDS,active_pairs=False):
    ball=balls[target];origin=ball['point'];r=radius(ball)
    x,y,w,h=respot_bounds if respot else bounds
    left,bottom=x+r,y+r
    # Best-fit shrinks a rectangle; legality separately computes max-radius.
    # Preserve that arithmetic order at exact floating-point boundaries.
    right,top=left+(w-2*r),bottom+(h-2*r)
    candidates=[]
    if not inside(origin,(left,bottom,right,top)):
        candidates.append((min(right,max(left,origin[0])),min(top,max(bottom,origin[1]))))
    for i,other in enumerate(balls):
        if i==target or other.get('state',1)!=1:continue
        p=other['point'];s=radius(other);reach=r+s+EPS
        dx,dy=p[0]-origin[0],p[1]-origin[1];length=math.hypot(dx,dy)
        if length:
            scale=(length-(reach+EPS))/length
            candidates.append((origin[0]+dx*scale,origin[1]+dy*scale))
        for x in (left,right):
            delta=p[0]-x
            if abs(delta)<reach:
                offset=math.sqrt(max(0.,reach*reach-delta*delta))
                candidates.extend(((x,p[1]+offset),(x,p[1]-offset)))
        for y in (bottom,top):
            delta=p[1]-y
            if abs(delta)<reach:
                offset=math.sqrt(max(0.,reach*reach-delta*delta))
                candidates.extend(((p[0]+offset,y),(p[0]-offset,y)))
        for j in range(i,len(balls)):
            neighbor=balls[j]
            if j==target or (active_pairs and neighbor.get('state',1)!=1):continue
            q=neighbor['point'];dx,dy=q[0]-p[0],q[1]-p[1];d2=dx*dx+dy*dy
            if not d2 or d2>(2*(r+s))**2:continue
            d=math.sqrt(d2);a=(d2+(r+s)**2+EPS-(r+radius(neighbor))**2)/(2*d)
            h2=(r+s)**2+EPS-a*a
            if h2<0:continue
            height=math.sqrt(h2)+EPS
            x,y=p[0]+dx*a/d,p[1]+dy*a/d
            candidates.extend(((x+dy*height/d,y-dx*height/d),(x-dy*height/d,y+dx*height/d)))
    best=tuple(origin);nearest=sys.float_info.max
    for point in candidates:
        distance=distance2(origin,point)
        if distance<nearest and legal(balls,target,point,bounds=bounds,pockets=pockets,
                pocket_radius=pocket_radius,respot=respot,respot_bounds=respot_bounds):
            best=point;nearest=distance
    return best


def saved_layout(balls,serialize):
    """Apply update order from45435/45426, without consulting observed stops.

    getBallUpdates walks the ball collection. setBallUpdates first makes all
    active incoming bodies temporarily inactive, then restores them in that
    same order. A later ball must avoid earlier restored balls, not vice versa.
    None means the modeled correction did not yield a legal saved map.
    """
    incoming=[serialize(b['point']) if b.get('state',1)==1 else None for b in balls]
    if any(p is None and b.get('state',1)==1 for p,b in zip(incoming,balls)):return None
    working=[dict(b,point=(sys.float_info.max,sys.float_info.max),state=0)
             if b.get('state',1)==1 else dict(b) for b in balls]
    corrections=[]
    for i,point in enumerate(incoming):
        if point is None:continue
        working[i]=dict(working[i],point=tuple(point),state=1)
        if legal(working,i,point):continue
        fixed=best_fit(working,i)
        # Captured-body animation positions are not part of our motion model.
        # Refuse a correction whose result depends on those inactive bodies.
        without_inactive=best_fit(working,i,active_pairs=True)
        if distance2(fixed,without_inactive)>1e-16 or not legal(working,i,fixed):return None
        working[i]['point']=fixed
        corrections.append(dict(index=i,serialized=tuple(point),saved=fixed))
    return dict(balls=working,corrections=corrections)
