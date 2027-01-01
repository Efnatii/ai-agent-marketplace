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
def __getattr__(name):
    # Import compatibility with readers of the previous power model.
    if name in ('Power','electric'):
        from .profiles.transfer import energy
        return getattr(energy,name)
    raise AttributeError(name)
