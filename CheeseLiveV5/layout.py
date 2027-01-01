"""Geometry in cm. No dependency on Fusion, so the sampler can be tested offline."""
import random, math
from itertools import product

def clearance(point, grid, limit):
    cell=tuple(math.floor(t) for t in point)
    n=math.ceil(limit)
    best=limit**2
    for delta in product(range(-n,n+1),repeat=3):
        for q in grid.get(tuple(a+b for a,b in zip(cell,delta)),()):
            best=min(best, math.dist(point,q)**2)
    return math.sqrt(best)

def prepare(samples, boundary):
    grid={}
    for p in boundary:
        grid.setdefault(tuple(math.floor(t) for t in p),[]).append(p)
    return [ [(p,v,clearance(p,grid,1.95)) for p,v in pool] for pool in samples ]

def layout(pools,diam,depth,density,gap,seed,style):
    # Each face contributes usable area. All faces share one distance field.
    rng=random.Random(seed)
    scale,small,spacing=[(.73,.32,.24),(1,.41,.17),(1.38,.50,.135)][style]
    spacing=.30-.00085*density
    buckets=[]
    for i,(pool,area) in enumerate(pools):
        usable=[(p,v,c-gap-.045) for p,v,c in pool if c>=gap+.045+diam*.135]
        if not usable: continue
        n=area*len(usable)/len(pool)*density*.0058*scale*(1.5/diam)**1.65
        quota=min(30,max(1,int(n+rng.random())))
        for j in range(quota):
            # Sparse focal pits, a mid-size layer, then small satellites.
            size=0 if j<max(1,round(quota*.16)) else (1 if j<round(quota*(1-small)) else 2)
            buckets.append((size,j,rng.random(),i,usable))
    used=[]
    for band,_,_,idx,pool in sorted(buckets):
        if len(used)>=64: break
        options=rng.sample(pool,min(len(pool),115))
        for level in range(band,3):
            lo,hi=[(.77,1),(.48,.71),(.27,.43)][level]
            r=diam*.5*rng.uniform(lo,hi)
            best=-1e6
            winner=None
            cluster=level==2 and rng.random()<.68
            for p,v,c in options:
                if c<r: continue
                nearest=min((math.dist(p,h[0])-h[2]-r for h in used),default=diam*2)
                if nearest<spacing: continue
                if cluster:
                    score=-abs(nearest-spacing-.12)/diam
                else:
                    score=min(nearest/diam,1.25)*(.98 if not level else .56)
                score+=rng.random()*.42 + min((c-r)/diam,.2)*.35
                if score>best:
                    best=score
                    winner=p,v
            if winner:
                factor=rng.uniform(*[(.93,1),(.74,.96),(.52,.78)][level])
                used.append((*winner,r,min(depth*factor,r*.8),idx))
                break
    return used

def tool(h):
    p,v,r,d,_=h
    radius=(r*r+d*d)/(2*d)
    return tuple(x+(radius-d)*u for x,u in zip(p,v)),radius

def probes(h,reserve):
    # Approximate clearance along normals to the spherical floor and at the pole.
    p,v,r,d,_=h
    center,R=tool(h)
    for t in (.45*d,d,d+reserve*.5,d+reserve):
        yield tuple(x-t*u for x,u in zip(p,v))
    def cross(a,b):
        x,y,z=a
        i,j,k=b
        return y*k-z*j,z*i-x*k,x*j-y*i
    a=cross(v,(1,0,0) if abs(v[0])<.8 else (0,1,0))
    a=tuple(x/math.hypot(*a) for x in a)
    b=cross(v,a)
    for n in range(8):
        t=n*math.pi/4
        s=.69*r/R
        yield tuple(x+(R+reserve)*(s*(i*math.cos(t)+j*math.sin(t))-math.sqrt(1-s*s)*u)
                    for x,u,i,j in zip(center,v,a,b))

def generate(pools,seed,size,density):
    return layout(pools,.64+.0172*size,.24,18+1.64*density,.125,seed*101+size,1)

def adapt(h,t):
    p,v,r,d,j=h
    depth=min(t-.09,.55*t,r*.52,d)
    return (p,v,r,depth,j) if depth>=.025 else None
