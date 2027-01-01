"""Find a coordinated trial across the declared radial paths.

The search variable is an available catalogue characteristic of a complete
device. It is shared by every regime. Current, poles and existing electronic
setpoints stay fixed. An article identity in this output is never a BOM edit.
"""
from collections import defaultdict
from math import prod
import z3

from .panel_mcb import catalogue
from .panel_rules import VOLTAGES


def options(p):
    if p['candidate_only'] or len(p['options'])!=1:return []
    plate=p['options'][0]
    volts=VOLTAGES.get(p['domain'])
    def match(q):
        if q['article']==plate['article']:return True
        v=q.get('ratings')
        if not v or not volts or not v[0]<=volts<=v[-1]:return False
        return all(q[k]==plate[k] for k in ('poles','frequency','amps','platform')) and \
            q['curve']!=plate['curve']
    return sorted((q for q in catalogue().values()if match(q)),
                  key=lambda q:(q['article']!=plate['article'],q['article']))


def region(study):
    cases=study['checks']
    vertices={a for p in cases if p['gap_a']<=0 for a in (p['first'],p['last'])}
    if not vertices:return {},[]
    choices={q['id']:options(q)for q in study['devices']}
    neighbours=defaultdict(set)
    for p in cases:
        for start,end in (('first','last'),('last','first')):
            neighbours[p[start]].add(p[end])
    moving={}
    while vertices:
        v=vertices.pop()
        if v not in moving and len(choices.get(v,()))>1:
            moving[v]=choices[v]
            vertices.update(neighbours[v])
    touched=[r for r in cases if r['first']in moving or r['last']in moving]
    return dict(sorted(moving.items())),touched


def design(study):
    moving,touched=region(study)
    if not moving or not touched:return
    if any(not r['radial'] for r in touched):
        return dict(status='multi_source',solution=None,approval=False)
    if any(set(pair)&moving.keys()for pair in study['unsupported']):
        return dict(status='neighbour_unknown',solution=None,approval=False)
    dec={k:z3.Int('characteristic_'+str(i)) for i,k in enumerate(moving)}
    def value(n,side,default):
        if n not in moving:return z3.RealVal(str(default))
        return z3.Sum([z3.If(dec[n]==j,z3.RealVal(str(c['magnetic_a'][side])),0)
                       for j,c in enumerate(moving[n])])
    hard=[z3.And(d>=0,d<len(moving[k])) for k,d in dec.items()]
    gaps=[value(p['first'],0,p['up_first_a'])-value(p['last'],1,p['down_pickup_a'][1]) for p in touched]
    switches=z3.Sum([z3.If(d==0,0,1)for d in dec.values()])
    groups=[]
    # Bound the number of changes via solver assumptions. A one-device
    # replacement may move the collision rather than remove it.
    z=z3.Solver()
    z.set(timeout=2000)
    z.add(*hard)
    for i,gap in enumerate(gaps):
        z.assert_and_track(gap>0,'band_'+str(i))
    baseline=dict(approval=False,applied=False,solution=None,attempts=groups,
        domain=prod(len(v)for v in moving.values()),options={k:[q['article']for q in v]for k,v in moving.items()},
        scope='Сравнение порогов при общих токах. Номиналы, полюса и установки электронных аппаратов фиксированы. '
              'Условия пуска и полная селективность требуют отдельной проверки.')
    for n in range(len(moving)+1):
        status=z.check(switches<=n)
        keys={str(v)for v in z.unsat_core()} if status==z3.unsat else set()
        groups.append(dict(changes=n,result=str(status),
                      bottleneck=[[p['first'],p['last']]for i,p in enumerate(touched)if 'band_'+str(i) in keys]))
        if status==z3.sat:break
        if status==z3.unknown:return dict(baseline,status='indeterminate')
    else:return dict(baseline,status='no_window')
    opt=z3.Optimize()
    opt.set(timeout=3500)
    minimum=z3.Real('minimum_gap')
    opt.add(*hard,switches==n,minimum>0,*[g>=minimum for g in gaps])
    objective=opt.maximize(minimum)
    # Retain the greatest downstream tolerance for cold-start current
    # after maximising the guaranteed separation of pickup intervals.
    cold=z3.Sum([value(k,0,0) for k in moving])
    secondary=opt.maximize(cold)
    for v in dec.values():opt.minimize(v)
    if opt.check()!=z3.sat or any(str(o.lower())!=str(o.upper()) for o in (objective,secondary)):
        return dict(baseline,status='indeterminate')
    indices={k:opt.model().eval(eq).as_long()for k,eq in dec.items()}
    # Recompute from catalogue data without symbolic expressions.
    changed=[dict(device=k,original=records[0],proposal=records[indices[k]])
             for k,records in moving.items()if indices[k]]
    table=[]
    for p in touched:
        a,b=p['first'],p['last']
        upstream=moving[a][indices[a]]['magnetic_a'][0] if a in moving else p['up_first_a']
        downstream=moving[b][indices[b]]['magnetic_a'][1] if b in moving else p['down_pickup_a'][1]
        table.append(dict(first=a,last=b,up=p['up'],down=p['down'],profiles=sorted({r['profile']for r in p['paths']}),
                     paths=len(p['paths']),before=p['gap_a'],after=round(upstream-downstream,6),
                     up_first_a=upstream,down_upper_a=downstream,provisional=p['provisional']))
    lower=min(r['after']for r in table)
    if lower<=0 or len(changed)!=n or not z3.is_true(z3.simplify(objective.lower()==z3.RealVal(str(lower)))):
        return dict(baseline,status='mismatch')
    return dict(baseline,status='trial',solution=dict(changes=changed,minimum_a=lower,pairs=table,
          open=['time_current','minimum_fault','maximum_fault','let_through','start_current','temperature',
                'mechanical_fit','accessories','certificates','protection_table','owner']))
