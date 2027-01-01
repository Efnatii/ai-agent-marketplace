"""Simultaneous RMS of sibling loads, calculated before maximizing."""
from collections import defaultdict
import numpy as np
from ...common import ensure


def flow(c):
    if c.A and c.B and not c.TRANSFER:return ((1,3),)
    if c.A and not c.B and c.TRANSFER:return ((0,2),(2,3))
    if c.B and not c.A and c.TRANSFER:return ((1,2),(1,3))
    return ()


def pairs(p,adjacent):
    legs={n:i for i,n in enumerate(p.legs)}
    check={}
    for x in adjacent:
        if not x.get('settings_screen') or x['source'] not in legs or x['receiver'] not in legs:continue
        ij=legs[x['source']],legs[x['receiver']]
        for g in p.grids:
            if ij not in flow(g):continue
            profile='normal' if g.A and g.B else 'from_'+p.legs[0 if g.A else 1]
            paths=[path for path in x.get('paths',()) if path['radial'] and path['profile']==profile]
            if len({path['root']for path in paths})<3:continue
            check[g.id,ij]=(x['first'],x['last'],profile)
    return check


def collect(p,adjacent,baseline=None):
    chosen=pairs(p,adjacent)
    if not chosen:return []
    # Work in the original fundamental and harmonic components. The separate
    # maxima at both breakers cannot safely be subtracted as scalar values.
    bank=defaultdict(list)
    for ix,(c,r,h)in enumerate(p.spec):
        for ij in flow(c):
            key=(c.id,ij)
            if key in chosen:
                for share in (0.,1.):
                    bank[ij].append((ix,(c,r,2*h.ONE,share)))
    rows=[]
    for (u,d),spec in sorted(bank.items()):
        peaks={}
        counts=defaultdict(int)
        for pos in range(0,len(spec),30):
            batch=spec[pos:pos+30]
            cfg=[s[1]for s in batch]
            def companion(t):
                amplitudes=p.grid(t,cfg)
                return amplitudes[:,:,u,:3,:]-amplitudes[:,:,d,:3,:]
            v,at,_=p.envelopes(p.p.ULOW,p.p.UHIGH,cfg,sample=companion)
            for ix,(source,(g,prof,amps,share)) in enumerate(batch):
                allowed=(not prof.SPARE and amps/2<=(p.u.MAX_SINGLE if g.TRANSFER else p.u.MAX_NORMAL))
                for k,(fam,mode)in enumerate(p.hvac):
                    windows=['all']
                    if allowed:
                        windows.append('permitted')
                        if baseline and baseline[k*len(p.spec)+source]['passed']:windows.append('within')
                    for scope in windows:
                        key=fam.label,g.id,scope
                        counts[key]+=1
                        phase=int(v[k,ix].argmax())
                        maximum=float(v[k,ix,phase])
                        if key in peaks and maximum<=peaks[key][0]:continue
                        peaks[key]=(maximum,k,source,phase,float(at[k,ix,phase]),share)
        for key,(limit,k,source,phase,t,share) in sorted(peaks.items()):
            fam,mode=p.hvac[k]
            g,r,h=p.spec[source]
            left,right,profile=chosen[g.id,(u,d)]
            # Scalar check at the exact witness, including its voltage and split.
            a=p.single(t,fam,mode,g,r,2*h.ONE,share)
            value=float(np.linalg.norm(a[u,phase]-a[d,phase]))
            ensure(abs(value-limit)<1e-5,'Различаются расчёты одновременной нагрузки')
            # The signed component along the observed feeder phasor supports
            # an independent directional stress check at this same witness.
            feeder=float(np.linalg.norm(a[d,phase]))
            direction=float(np.dot(a[u,phase]-a[d,phase],a[d,phase]))/feeder if feeder>1e-7 else None
            rows.append(dict(up=left,down=right,network=profile,area=g.label,mode=mode.CODE,
                 family=fam.label,base=fam.BASE,profile=r.CODE,charge=h.ONE,share=share,
                 ratio=round(t,9),phase=p.cnames[phase],scope=key[-1],samples=counts[key],
                 point_index=k*len(p.spec)+source,background_a=round(limit,8),scalar_a=round(value,8),
                 source_a=round(float(np.linalg.norm(a[u,phase])),6),
                 parallel_a=round(direction,8) if direction is not None else None,
                 feeder_a=round(feeder,6)))
    return rows
