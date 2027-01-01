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

def generate(pools,seed,large_pct,density,limit=64):
    rng=random.Random(seed)
    slots=[]
    for idx,(pool,area) in enumerate(pools):
        usable=[(p,v,c-.17) for p,v,c in pool if c>=.38]
        if not usable: continue
        n=area*len(usable)/len(pool)*(18+1.64*density)*.0058
        slots.extend([(idx,usable)]*min(30,max(1,int(n+rng.random()))))
    rng.shuffle(slots)
    total=min(len(slots),limit)
    big=(total*large_pct+50)//100
    spacing=.30-.00085*(18+1.64*density)
    used=[]
    # Reserve room for large openings first. Never silently change bands.
    for large,count in ((True,big),(False,total-big)):
        lo,hi=(.48,.75) if large else (.21,.36)
        for _ in range(count):
            r=rng.uniform(lo,hi)
            seen=set()
            winner=None
            for k,(idx,pool) in enumerate(slots):
                if idx in seen: continue
                seen.add(idx)
                best=-1
                for p,v,c in rng.sample(pool,min(len(pool),115)):
                    gap=min((math.dist(p,h[0])-h[2]-spacing for h in used),default=3.)
                    actual=min(r,c,gap)
                    if actual<lo: continue
                    score=actual+min(gap,1.8)*(.32 if large else .06)+rng.random()*.18
                    if score>best:
                        best=score
                        winner=(p,v,actual,min(.24,actual*.65),idx)
                if winner:
                    slots.pop(k)
                    used.append(winner)
                    break
            if not winner: break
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

def adapt(h,t):
    p,v,r,d,j=h
    depth=min(t-.09,.55*t,r*.52,d)
    return (p,v,r,depth,j) if depth>=.025 else None
