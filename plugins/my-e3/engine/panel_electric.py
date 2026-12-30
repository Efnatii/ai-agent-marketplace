"""Power-family solver for AC cabinets. Consumer roles bind to compiled service identities, phase and ratings.
Fundamental phasors and conservative unsigned harmonic residuals are carried independently.
"""
from __future__ import annotations
from collections import defaultdict, Counter
from itertools import product
from math import sqrt,pi,hypot
import cmath
from types import SimpleNamespace
import numpy as np
from .common import ensure,digest
def inputs(m):
    return {k:SimpleNamespace(**v['values'])for k,v in m['measures'].items()}
def values(m,cat):
    return [SimpleNamespace(id=v['id'],label=v['title'],**v['values'])for v in m['modes'].values()if v['category']==cat]
def zero():return np.zeros((4,3),float)
ROT=[cmath.exp(-2j*pi*i/3)for i in range(3)]
class Bundle:
    def __init__(self,line,t):self.v=line.V*t;self.vl=line.VL*t;self.s=zero();self.p=0.;self.q=0.;self.va=0.
    def add(self,ph,p,pf,distortion=0):
        if not p:return
        displacement=pf*sqrt(1+distortion**2)
        ensure(0<pf<=displacement<=1.00000001 and p>=0,'Недопустимый cos φ или λ')
        displacement=min(1.,displacement)
        s=p/pf
        self.p+=p;self.q+=p*sqrt(max(0.,1/displacement**2-1));self.va+=s
        modulus=s/((self.vl*sqrt(3) if ph=='3L'else self.vl if ph=='L23'else self.v)*sqrt(1+distortion**2))
        u=modulus*complex(displacement,-sqrt(max(0.,1-displacement**2)))
        h=modulus*distortion
        def put(index,value,th=h):
            self.s[index,0]+=value.real;self.s[index,1]+=value.imag;self.s[index,2]+=th
        if ph=='3L':
            for j in range(3):put(j,u)
        elif ph=='L23':
            ensure(not distortion,'Задайте отдельно гармоники межфазной ветви')
            put(1,u*cmath.exp(1j*pi/6));put(2,u*cmath.exp(-1j*pi/6))
        else:
            i=['L1','L2','L3'].index(ph)
            put(i,u);put(3,u*ROT[i])
    def rms(self):return np.linalg.norm(self.s,axis=-1)
    def row(self):return dict(w=round(self.p,4),va=round(self.va,4),cos=round(self.p/hypot(self.p,self.q),5)if self.p else None,
                                 I=np.round(self.rms(),5).tolist())
class Power:
    def __init__(self,m,b):
        self.m=m;data=inputs(m)
        self.p=data['AC_LINE'];self.air=data['AIR_LOAD'];self.e=data['BUFFER'];self.u=data['UPS_UNIT']
        self.keys=data['LOAD_NAMES'];self.data=data
        self.conditioner_idle_w=sum(d.get('idle_w',0) for d in b['devices'] if d['kind']=='stabilizer')
        self.d=m['duties'];self.hvac=[(f,z)for f,z in product(values(m,'duty'),values(m,'climate'))]
        self.grids=values(m,'grid');self.profiles=values(m,'panel');self.rate=values(m,'charge')
        self.spec=list(product(self.grids,self.profiles,self.rate))
        self.legs=[self.p.A_IN,self.p.B_IN,self.p.TIE,self.p.SERVICE]
        self.refs=[self.d[k]['tag'] for k in self.legs]+['Сеть I','Сеть II']
        self.limits=[self.d[k].get('trip',self.d[k]['amps']) for k in self.legs]+[self.p.I_GRID]*2
        self.nlim=[self.d[k].get('neutral',self.d[k]['amps']) for k in self.legs]+[self.p.I_GRID]*2
        self.cnames=['L1','L2','L3','N']
        for k in self.legs+list(vars(self.keys).values()):
            ensure(any(a['service']==k for a in b['devices']),'Разорвана связь расчёта с аппаратом '+k)
        self.memo={}
        self.cfg_names={x.CODE:x for x in self.profiles}
    def climate(self,t,f,j):
        a=Bundle(self.p,t)
        p=self.air
        if j.VENT:
            for w,i in ((p.FAN_P_W,p.FAN_P_A),(p.FAN_V_W,p.FAN_V_A)):a.add('3L',w,w/(sqrt(3)*p.FAN_V*i),.05)
        if j.DUCT:a.add('3L',p.HEAT_W*j.DUCT*(a.vl/p.HEAT_V)**2,1.)
        if j.ROOM:a.add('3L',p.ROOM_W*j.ROOM*(a.vl/getattr(f,'ROOM_V',p.ROOM_V))**2,1.)
        for k in j.AC:
            if k=='-':continue
            opf=getattr(f,'OUT_PF',f.PF);ipf=getattr(f,'IN_PF',f.PF)
            a.add('3L',p.OUT_W if not f.OUT_A else f.OUT_A*a.vl*sqrt(3)*opf,opf,.2 if opf>.80 else .35)
            a.add('L'+k,p.IN_FLOW/3600*p.PRESSURE_PA/p.IN_ETA if not f.IN_A else f.IN_A*a.v*ipf,ipf,0 if ipf>.98 else .2 if ipf>.8 else .5)
        if j.ICE and getattr(f,'ICE',True):
            for s in ('L1','L2','L3'):a.add(s,p.ICE*(a.v/p.ICE_V)**2,1.)
            a.add('L3',getattr(f,'DRAIN',p.DRAIN_A)*a.v,1.)
        if j.PC:a.add('L1',p.AUX_PC,.7)
        a.add('L2',p.AUX_GV,.90,.2);a.add('L23',p.AUX_TV,.8);a.add('3L',p.AUX_KV,.8)
        return a
    def meter(self,t):
        out=Bundle(self.p,t)
        for k in ['L1','L2','L3']:out.add(k,self.p.PRE_PHASE_W,self.p.PRE_PF)
        out.add('L1',self.p.UV_VA*self.p.PRE_PF,self.p.PRE_PF)
        return out
    def buffer(self,charge=0):
        f=self.e
        load=f.FIXED_W+f.KM_W+f.BP_W+f.SAFETY_W+f.AUX_COILS*f.COIL_MA*f.V/1000
        src=(load+f.RES_W)/f.ETA
        current=src/((f.V-f.VDROP)*f.ETA_DC)+charge+f.LEAK
        return load,current,current*f.V/f.ETA_AC,(src+f.UPS_W)
    def load(self,key):return self.d[getattr(self.keys,key)]
    def protected(self,c,r,bypass=False,t=1.):
        x=Bundle(self.p,t if bypass else 1.)
        for name,h in [('MAIN1',.3),('MAIN2',.3),('UOP',.2),('UPC',.2),('IO_U',.3)]:
            if name=='IO_U'and c.PRIMARY:continue
            d=self.load(name)
            x.add('L1',r.IT_W if name=='UPC'else 1000*d['kw'],d['factor'],h)
        x.add('L1',self.u.SENSE_W,.7,.3)
        if self.conditioner_idle_w:x.add('L1',self.conditioner_idle_w,.9,.2)
        return x
    def distributive(self,t,c,r,amps,portion,extra=None):
        extra=extra or {}
        u=self.u;p=self.p;a=Bundle(p,t);b=Bundle(p,t)
        def add(d,watts=None,pf=None,h=0.):
            phase=extra.get(d['id'],d['phase']);target=a if d['zone']=='A'else b
            target.add(phase,watts if watts!=None else 1000*d['kw'],pf if pf!=None else d['factor'],h)
        for item in self.d.values():
            if item['class']in ('bus_meter','residual'):add(item)
        if r.HEAT:add(self.load('HEATER'),self.load('HEATER')['kw']*1000*t*t)
        add(self.load('LIGHT'),h=.2)
        add(self.load('TEST'),None if r.REPAIR else 10.)
        if r.SOCKET:
            for key in ('SOCK1','SOCK2'):
                d=self.load(key)
                # A branch cap is an experiment on the demand, never a change to the breaker or phase.
                cap=extra.get('outlet_caps',{}).get(key,p.SOCKET_A)
                add(d,min(1000*d['kw'],cap*a.v*d['factor']))
        if r.SPARE:
            for d in self.d.values():
                if d['class']=='spare':add(d)
        add(self.load('FIRE_B'if c.PRIMARY else'FIRE_A'),h=.15)
        if c.PRIMARY:add(self.load('IO_B'),h=.3)
        add(self.load('COMM'),h=.30)
        add(self.load('COLD'),p.COLD_W,.60,1.)
        v=self.protected(c,r)
        w=extra.get('real_w',v.p+u.SHUNT_W)
        feed=self.d[p.UPS_INPUT]
        add(feed,p.SWITCH_W,.60)
        add(feed,w/u.ETA_T/u.ETA_INV+u.VCHARGE*amps/u.ETA_Z,u.POWER_FACTOR,u.HARMONICS)
        delta=self.buffer(r.EP_A)[2]
        for k,z in [('PSU_A',portion),('PSU_B',1-portion)]:
            add(self.load(k),self.e.PS_W+delta*z,.85,.2)
        return a,b,v
    def single(self,t,f,z,c,r,amps,portion=.5,extra=None):
        a,b,v=self.distributive(t,c,r,amps,portion,extra)
        h=self.climate(t,f,z);meas=self.meter(t).s
        x=a.s;y=b.s+h.s
        both=x+y
        a1=x if c.A and c.B else both if c.A else zero()
        b1=y if c.A and c.B else both if c.B else zero()
        section=zero() if not c.TRANSFER else (y if c.A else x)
        return np.stack((a1,b1,section,h.s,a1+meas if c.A else a1,b1+meas if c.B else b1))
    def grid(self,t,cfgs):
        h=np.stack([self.climate(t,f,z).s for f,z in self.hvac])[:,None]

        m=self.meter(t).s
        out=np.zeros((len(self.hvac),len(cfgs),6,4,3),dtype=float)
        for j,(c,r,amps,portion) in enumerate(cfgs):
            a,b,u=self.distributive(t,c,r,amps,portion)
            x=a.s;y=b.s+h[:,0]
            q=out[:,j]
            if c.A and c.B:q[:,0]=x;q[:,1]=y
            elif c.A:q[:,0]=y+x;q[:,2]=y
            else:q[:,1]=y+x;q[:,2]=x
            q[:,3]=h[:,0]
            if c.A:q[:,4]=q[:,0]+m
            if c.B:q[:,5]=q[:,1]+m
        return out
    def envelopes(self,lo,hi,cfgs,*,sample=None,pivots=None):
        if sample is None:sample=lambda t:self.grid(t,cfgs)
        if pivots is None:
            pivots=[1000*q['kw']/(self.p.SOCKET_A*self.p.V*q['factor'])
                    for q in (self.load('SOCK1'),self.load('SOCK2'))]
        ensure(0<lo<hi,'Не задан рабочий интервал напряжения')
        bounds=[lo]
        for t in sorted(set(pivots)):
            if bounds[-1]+1.e-9<t<hi-1.e-9:bounds.append(t)
        bounds.append(hi)
        val=None;at=None;interior=0
        for low,high in zip(bounds,bounds[1:]):
            norm=lambda x:np.sqrt(np.einsum('...i,...i->...',x,x))
            a=sample(low);b=sample(high)
            left,right=norm(a),norm(b)
            if val is None:val=left.copy();at=np.full(val.shape,low)
            at=np.where(left>val,low,at);val=np.maximum(left,val)
            at=np.where(right>val,high,at);val=np.maximum(right,val)
            t=(low+high)/2
            mid=sample(t)
            # Inside each interval every component is A*u + B/u + C. Bound the second derivative.
            B=((mid-a)/(t-low)-(b-mid)/(high-t))*low*t*high/(low-high)
            A=(b-a)/(high-low)+B/(low*high)
            C=mid-A*t-B/t
            dot=lambda a,b:np.einsum('...i,...i->...',a,b)
            aa=dot(A,A);bb=dot(B,B);bc=dot(B,C)
            use=aa*low**4+3*bb+2*np.minimum(bc*low,bc*high)<-1.e-8
            for addr in zip(*np.nonzero(use)):
                interior+=1
                for root in np.roots([aa[addr],np.dot(A[addr],C[addr]),0.,-bc[addr],-bb[addr]]):
                    if abs(root.imag)>1.e-7 or not low<root.real<high:continue
                    p=root.real
                    n=np.linalg.norm(A[addr]*p+B[addr]/p+C[addr])
                    if n>val[addr]:val[addr]=n;at[addr]=p
        return val,at,interior
    def sweep(self,lo,hi):
        specs=[(c,r,h.ONE*2,part)for c,r,h in self.spec for part in (0.,1.)]
        slices=[];where=[];counter=0
        for j in range(0,len(specs),30):
            data,when,roots=self.envelopes(lo,hi,specs[j:j+30])
            slices.append(data);where.append(when);counter+=roots
        val=np.concatenate(slices,axis=1).reshape(len(self.hvac),len(self.spec),2,6,4)
        pos=np.concatenate(where,axis=1).reshape(val.shape)
        share=val.argmax(axis=2)
        out=np.take_along_axis(pos,share[:,:,None],axis=2).squeeze(2)
        return val.max(axis=2),out,share,counter
    def summary(self):
        val,at,portion,extra=self.sweep(self.p.ULOW,self.p.UHIGH)
        limits=np.array([[a]*3+[b]for a,b in zip(self.limits,self.nlim)])
        over=val>limits+1e-8
        scenarios=[];peak=[];bank=[];summaries=[]
        ccols=['Ввод I','Ввод II','Связь','Климат','Сеть I','Сеть II']
        for k,(f,z)in enumerate(self.hvac):
            for i,(c,r,h) in enumerate(self.spec):
                row=val[k,i];v=row.max(axis=1)
                addr=np.unravel_index((row-limits).argmax(),row.shape)
                diff=float(limits[addr]-row[addr])
                scenarios.append(dict(family=f.label,mode=z.CODE,area=c.label,profile=r.CODE,unit=h.ONE,spare=bool(r.SPARE),
                    peak=np.round(v,6).tolist(),line=self.refs[addr[0]],pole=self.cnames[addr[1]],ratio=round(float(at[k,i][addr]),7),
                    delta=round(diff,6),current_a=round(float(row[addr]),6),limit_a=float(limits[addr]),
                    exceeded=[self.refs[x]for x in np.flatnonzero(over[k,i].any(axis=1))],
                    allowed=h.ONE*2<=(self.u.MAX_SINGLE if c.TRANSFER else self.u.MAX_NORMAL),
                    phases=np.round(row,4).tolist(),passed=not over[k,i].any().item()))
        for f in values(self.m,'duty'):
            rows=[s for s in scenarios if s['family']==f.label]
            bad=[s for s in rows if not s['passed']]
            summaries.append(dict(family=f.label,base=f.BASE,total=len(rows),over=len(bad),no_charge=sum(s['unit']==0 for s in bad),
                             not_spare=sum(not s['spare'] for s in bad),with_policy=sum(s['allowed'] and not s['spare'] for s in bad)))
            for g,d in product(self.grids,self.profiles):
                for _,z in self.hvac:
                    if _!=f:continue
                    ss=[s for s in rows if s['area']==g.label and s['mode']==z.CODE and s['profile']==d.CODE]
                    accepted=[s for s in ss if s['allowed']and s['passed']]
                    best=max(accepted,key=lambda q:q['unit']) if accepted else None
                    off=next(q for q in ss if not q['unit'])
                    bank.append(dict(family=f.label,mode=z.CODE,grid=g.label,load=d.CODE,total=2*best['unit']if best else None,
                            safe=bool(accepted),base_margin=off['delta'],key=off['line']+' · '+off['pole'],
                            margin=best['delta']if best else None))
        for k in range(6):
            sub=val[:,:,k,:]
            for f in values(self.m,'duty'):
                ii=[i for i,(a,_)in enumerate(self.hvac)if a==f]
                ss=sub[ii]
                ix,jx,hx=map(int,np.unravel_index(ss[:,:,:3].argmax(),ss[:,:,:3].shape))
                ctr=np.unravel_index(ss[:,:,3].argmax(),ss[:,:,3].shape)
                grid,profile,charge=self.spec[jx]
                peak.append(dict(family=f.label,branch=self.refs[k],label=ccols[k],phase=self.cnames[hx],mode=self.hvac[ii[ix]][1].CODE,
                      line=grid.label,profile=profile.CODE,charge=charge.ONE,limit=self.limits[k],current=round(float(ss[ix,jx,hx]),5),
                      neutral=round(float(ss[ctr[0],ctr[1],3]),5),ratio=round(float(at[ii[ix],jx,k,hx]),6)))
        return dict(electrical=scenarios,electric_limits=bank,electric_peaks=peak,loading=summaries,electric_meta=dict(
            refs=self.refs,limits=self.limits,neutral=self.nlim,roots=extra,share_tests=2,u_min=self.p.ULOW,u_max=self.p.UHIGH,
            label='Наибольший RMS по каждой фазе и N независимо, непрерывное U, крайние доли источников EPO'))
    def reference(self):
        """Select by role. Reordering modes must not select another contingency."""
        k=self.data.get('SEARCH_LIMIT')
        if not k:return None
        def one(items,title):
            matches=list(items)
            ensure(len(matches)==1,'Неоднозначный режим проверки · '+title)
            return matches[0]
        side=getattr(k,'SOURCE','A')
        ensure(side in ('A','B'),'Для SEARCH_LIMIT.SOURCE укажите A или B')
        f=one((a for a in values(self.m,'duty')if a.BASE),'основное исполнение')
        z=one((a for a in values(self.m,'climate')if a.CODE==k.BLOCK),k.BLOCK)
        c=one((a for a in self.grids if a.TRANSFER and bool(a.A)==(side=='A') and bool(a.B)==(side=='B')),'работает '+side)
        d=one((r for r in self.profiles if r.CODE==k.PROFILE),k.PROFILE)
        return f,z,c,d,4 if side=='A'else 5
    def checks(self):
        ref=self.reference()
        if not ref:return []
        f,z,g,d,index=ref
        # Hold the same service mix through each comparison. The last row adds the two outlets.
        base=SimpleNamespace(**{**vars(d),'SOCKET':False})
        u=self.u
        work=self.protected(g,base).p+u.SHUNT_W
        out=[]
        for power,current,socket in [(work,u.MAX_SINGLE,0),(work,u.MAX_NORMAL,0),
              (u.RATED_W,0,0),(u.RATED_W,u.MAX_SINGLE,0),(work,0,0),(work,0,self.p.SOCKET_A)]:
            service=SimpleNamespace(**{**vars(base),'SOCKET':bool(socket)})
            def sample(t):
                return np.stack([self.single(t,f,z,g,service,current,share,{'real_w':power}) for share in (0.,1.)])
            values0,at,_=self.envelopes(self.p.ULOW,self.p.UHIGH,[],sample=sample)
            a=values0.max(axis=0)
            pole=int(a[index].argmax())
            share=int(values0[:,index,pole].argmax())
            out.append(dict(w=power,charge=current,socket=socket,source=round(float(a[index].max()),5),
                  pole=self.cnames[pole],tie=round(float(a[2].max()),5),line=np.round(a[index],5).tolist(),
                  grid=g.id,branch=self.refs[index],source_index=index,family=f.id,climate=z.id,profile=d.id,
                  ratio=round(float(at[share,index,pole]),8),share=share,
                  load=round(float(a[3].max()),5)))
        return out
def electric(m,b):
    if not {'AC_LINE','AIR_LOAD','BUFFER','UPS_UNIT','LOAD_NAMES'}<=m['measures'].keys():return {}
    if not {'duty','climate','grid','panel','charge'}<={x['category'] for x in m['modes'].values()}:return {}
    x=Power(m,b)
    from .panel_extremes import Limits
    return dict(**x.summary(),reference_cases=x.checks(),extremes=Limits(x).run())
