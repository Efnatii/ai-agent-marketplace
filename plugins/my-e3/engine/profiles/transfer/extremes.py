"""Independent extreme loads. Minkowski sums are pruned on actual 3D conductor current vectors.
Alternate socket λ=.70 is an independent stress case, never concurrent with the active socket itself.
"""
from __future__ import annotations
from functools import lru_cache
from itertools import product
from math import sqrt
from types import SimpleNamespace as NS
import numpy as np
from scipy.spatial import ConvexHull,QhullError
from ...common import ensure
from ...panel_electric import Bundle,zero,values

def nearest_vertices(raw):
    a=raw.reshape((-1,3))
    if len(a)<2:return np.arange(len(a))
    _,i=np.unique(a.round(10),axis=0,return_index=True)
    if len(i)<5:return i
    u=a[i]-a[i[0]]
    _,d,r=np.linalg.svd(u,full_matrices=False)
    rank=int((d>1.e-9).sum())
    if not rank:return i[:1]
    if rank==1:
        x=u@r[0]
        return i[[np.argmin(x),np.argmax(x)]]
    try:return i[ConvexHull(u@r[:rank].T).vertices]
    except QhullError:return i
def combine(x,y):
    xa,xi=x;ya,yi=y
    h=(xa[:,None]+ya).reshape(-1,3)
    ix=nearest_vertices(h)
    return h[ix],np.hstack((xi[ix//len(ya)],yi[ix%len(ya)]))
def small(u):
    i=nearest_vertices(u)
    return u[i],i[:,None]
def at_max(c,ambient,direct=np.zeros(3)):
    v,i=c;w,j=ambient
    sq=np.sum((v[:,None]+w+direct)**2,axis=-1)
    k,l=np.unravel_index(sq.argmax(),sq.shape)
    return sqrt(sq[k,l]),[int(a)for a in i[k]]+[int(j[l][0])]

class Limits:
    def __init__(self,x):
        self.x=x
        self.loads=list(product([False,True],[False,True],sorted({a.IT_W for a in x.profiles}),['line','static','own','repair'],(0.,x.u.MAX_NORMAL)))
        self.loads=[q for q in self.loads if q[-1]==0 or q[-2]in ('line','static')]
        self.extra=list(product((0.,1.,.7),(0.,1.,.7),(0,1),(0,1),('off','R','P'),(False,True)))
        self.charges=list(product([0.,x.e.PS_CHARGE],[0.,1.]))
        self.hvac=[]
        for z in values(x.m,'climate'):
            for ice in ((True,False)if z.ICE else(False,)):
                for dr,room in product([0.,x.air.DRAIN_A] if ice else[0.],[x.air.ROOM_V,400]if z.ROOM else[x.air.ROOM_V]):
                    for pf,pfi in (product((.7,.9),repeat=2)if z.AC!='-'else[(.9,.9)]):
                        cases=[(0.,0.,pfi)]
                        if z.AC!='-':
                            cases.extend([(0.,10.,pfi),(23.7,10.,pfi),(23.7,0.,pfi)])
                            if pfi==.90:cases.append((23.7,10.,1.))
                        for io,ii,fi in cases:
                            f=NS(OUT_A=io,IN_A=ii,PF=.9,OUT_PF=pf,IN_PF=fi,ICE=ice,DRAIN=dr,ROOM_V=room)
                            self.hvac.append((z,f,bool(ii or io)))
        self.core=[j for j in range(len(self.hvac))if not self.hvac[j][2]]
    def inputs(self,t):
        x=self.x;u=x.u;p=x.p
        base=NS(HEAT=False,SOCKET=False,IT_W=1000,SPARE=False,REPAIR=False,EP_A=0.)
        ref=NS(PRIMARY=True)
        s=[]
        for fire,io,gs,way,charge in self.loads:
            d=NS(**{**vars(base),'IT_W':gs})
            grid=NS(PRIMARY=io)
            a,b,raw=x.distributive(t,grid,d,charge,.5)
            if fire!=io:
                for k,sign in [('FIRE_A',1 if io else -1),('FIRE_B',-1 if io else 1)]:
                    item=x.load(k);temp=Bundle(p,t)
                    temp.add(item['phase'],item['kw']*1000,item['factor'],.15)
                    (a if item['zone']=='A'else b).s[:]+=sign*temp.s
            if way!='line':
                # Separate contribution of a single-phase inverter vs. transfer via a bypass.
                ext=Bundle(p,t);feed=x.d[p.UPS_INPUT]['phase'];w=raw.p+u.SHUNT_W
                ext.add(feed,w/u.ETA_T/u.ETA_INV+u.VCHARGE*charge/u.ETA_Z,u.POWER_FACTOR,u.HARMONICS)
                a.s-=ext.s
                r=x.protected(grid,d,True,t)
                r.add('L1',u.SHUNT_W,.7,.3)
                if way!='repair':r.add('L1',w*(1/u.ETA_T-1),1.)
                if way=='static'and charge:r.add('L1',u.VCHARGE*charge/u.ETA_Z,u.POWER_FACTOR,u.HARMONICS)
                ensure(feed=='L1','Для перемещённого ввода пересчитайте фазовые углы обхода')
                a.s+=r.s
            s.append([a.s,b.s])
        e=[]
        for xs1,xs2,ra,rb,typ,load in self.extra:
            a=Bundle(p,t);b=Bundle(p,t)
            if typ!='off':
                d=x.load('HEATER')
                a.add(d['phase'],1000*d['kw']*(t*t if typ=='R'else 1.),d['factor'])
            if load:
                d=x.load('TEST');a.add(d['phase'],1000*d['kw']-10.,d['factor'])
            for ar,k,kind in [(a,'SOCK1',xs1),(b,'SOCK2',xs2)]:
                if kind:
                    d=x.load(k);ar.add(d['phase'],min(d['kw']*1000,p.SOCKET_A*a.v)*kind,kind)
            for d in x.d.values():
                if d['class']=='spare' and (ra if d['zone']=='A'else rb):
                    (a if d['zone']=='A'else b).add(d['phase'],1000*d['kw'],d['factor'])
            e.append([a.s,b.s])
        ps=[]
        for amp,share in self.charges:
            g=[]
            for leg,sh in [('PSU_A',share),('PSU_B',1-share)]:
                k=x.load(leg)
                h=Bundle(p,t);h.add(k['phase'],x.e.PS_W+sh*x.buffer(amp)[2],.85,.2)
                r=Bundle(p,t);r.add(k['phase'],x.e.PS_W+.5*x.buffer(0.)[2],.85,.2)
                g.append(h.s-r.s)
            ps.append(g)
        h=np.stack([x.climate(t,f,z).s for z,f,_ in self.hvac])
        return np.array(s),np.array(e),np.array(ps),h
    def run(self):
        x=self.x
        pivot=x.load('SOCK1')['kw']*1000/(x.p.V*x.p.SOCKET_A)
        grid={}
        for lo,hi in [(x.p.USHORT,pivot),(pivot,x.p.UMAX)]:
            times=np.array([lo,(lo+hi)/2,hi])
            coefficients=np.linalg.inv(np.array([times,1/times,times*0+1]).T)
            arrays=[np.tensordot(coefficients,np.stack(items),axes=([1],[0]))for items in zip(*map(self.inputs,times))]
            grid[lo>=pivot]=arrays
        @lru_cache(None)
        def sample(t):
            d,e,g,h=[np.tensordot(np.array([t,1/t,1.]),v,axes=([0],[0]))for v in grid[t>=pivot]]
            ports=x.meter(t).s
            score=np.zeros((2,4,4));picks={}
            for j in range(4):
                empty=(np.zeros((1,3)),np.zeros((1,1),dtype=int))
                combinations=[]
                for section in (0,1,2):
                    def base(v):return v[:,section,j] if section<2 else v[:,:,j].sum(axis=1)
                    combinations.append(combine(combine(small(base(d)),small(base(e))),small(base(g))))
                for f,idx in enumerate((self.core,range(len(h)))):
                    air=small(h[idx,j]);air=(air[0],np.array(idx)[air[1]])
                    def best(ix,plus=0):
                        if ix==3:return (*at_max(empty,air),3)
                        return (*at_max(combinations[ix],empty if ix==0 else air,ports[j]if plus else np.zeros(3)),ix)
                    normal=[best(a)for a in (0,1,2)]
                    option=[max(normal),max(normal[:2]),best(3),max(best(a,1)for a in (0,1,2))]
                    for k,(v,choice,area)in enumerate(option):
                        score[f,k,j]=v;picks[f,k,j]=(choice,area)
            return score,picks
        def bound(vec):
            # For y=A*u+B/u+C the chord in 1/u has error at most |A|*(sqrt(b)-sqrt(a))².
            maximum=np.zeros((4,4))
            for v in vec[:3]:
                a=v[0]
                maximum+=np.max(np.linalg.norm(np.stack((a[:,0],a[:,1],a[:,0]+a[:,1])),axis=-1),axis=(0,1))
            maximum[2,:]=0.
            maximum+=np.linalg.norm(vec[3][0],axis=-1).max(axis=0)
            return maximum
        limits={k:bound(v)for k,v in grid.items()}
        out=[]
        for region,edges in [('Длительно',[x.p.ULOW,pivot,1.,x.p.UHIGH]),('До 1,5 с',[x.p.USHORT,x.p.ULOW,pivot,1.,x.p.UHIGH,x.p.UMAX])]:
            stack=list(zip(edges,edges[1:]));best=np.stack([sample(t)[0]for t in edges]).max(axis=0)
            points=set(edges);eps=.00018
            while stack:
                a,b=stack.pop()
                extra=limits[a>=pivot]*(sqrt(b)-sqrt(a))**2
                upper=np.maximum(sample(a)[0],sample(b)[0])+extra
                if (upper-best).max()>eps:
                    mid=(a+b)/2;best=np.maximum(best,sample(mid)[0])
                    stack.extend([(a,mid),(mid,b)]);points.add(mid)
                ensure(len(points)<=300,'Предел итераций расчёта огибающей')
            for (f,k,j),value in np.ndenumerate(best):
                t=max(sorted(points),key=lambda u:sample(u)[0][f,k,j])
                ix,area=sample(t)[1][f,k,j]
                z,fac,_=self.hvac[ix[-1]]
                if area==0:zcode=None
                else:zcode=z.CODE
                witness={}if area==3 else dict(source=list(self.loads[ix[0]]),options=list(self.extra[ix[1]]),ep=list(self.charges[ix[2]]))
                bound_a=[x.limits[0],x.limits[2],x.limits[3],x.p.I_GRID][k]
                out.append(dict(region=region,family=['ГЧ','Граница'][f],asset=[' / '.join(x.refs[:2]),x.refs[2],x.refs[3],'Сеть'][k],
                  conductor=x.cnames[j],amp=round(float(value),7),limit=bound_a,ratio=round(float(t),7),headroom=round(float(bound_a-value),6),
                  supply=['I','II','I + II','Внешняя нагрузка'][area],climate=zcode,profile=vars(fac)if zcode else {},selection=witness,points=len(points),error=eps))
        return out
