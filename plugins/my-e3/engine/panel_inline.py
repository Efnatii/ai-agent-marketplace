"""Trace an inlined Boolean predicate into the contacts of its consumers.

These are static cofactor witnesses. They establish neither reachability of
the input combinations in time nor real switch travel. There is no virtual
relay, external port, or added operating condition.
"""
from collections import Counter,defaultdict
from functools import lru_cache
import z3
from . import formula as F,formal
from .panel_control import body,parse
from .panel_wired import Compiled
from .panel_jobs import stage


def witness(base,outer,key,required,drivers):
    inside=set(F.names(base))
    context=set(F.names(outer))-{key}
    keys=sorted(inside|context|set(required)|set(drivers))
    left={k:z3.Bool('i0.'+k)for k in keys}
    right={k:z3.Bool('i1.'+k) if k in inside-context and k not in required else left[k]for k in keys}
    s=z3.Solver()
    s.set(random_seed=0,timeout=1200)
    for n in sorted(required):s.add(left[n])
    a,b=(formal.expr(base,r)for r in (left,right))
    low=formal.expr(outer,{**left,key:a})
    high=formal.expr(outer,{**right,key:b})
    s.add(z3.Not(a),b,low!=high)
    result=s.check()
    if result!=z3.sat:return str(result),None
    # Fix an inclusion-minimal changing set, then canonicalise every free
    # Boolean. Do not depend on Z3's internal model order across processes.
    constraints=[left[k]==right[k]for k in keys if right[k] is not left[k]]
    constraints.extend(z3.Not(v)for v in list(left.values())+
                       [right[k] for k in keys if right[k] is not left[k]])
    for choose in constraints:
        status=s.check(choose)
        if status==z3.unknown:return 'unknown',None
        s.add(choose if status==z3.sat else z3.Not(choose))
    if s.check()!=z3.sat:return 'unknown',None
    m=s.model()
    point=lambda e:int(z3.is_true(m.eval(e,model_completion=True)))
    x,y=({k:point(r[k])for k in keys}for r in (left,right))
    return 'sat',(x,y,[point(low),point(high)])


def trace(model,data,run=None):
    logic=model['logic']
    active={r['signal']:r for r in data['circuits']}
    passive={n for n,q in logic.items() if q.get('behavior','comb')=='comb' and not q.get('supply')}
    hidden=passive-active.keys()
    if not hidden:return []
    paths=Compiled(model,data)
    proof={(r['name'],r['branch']):r['passed']for r in data['wire_proof']}
    contacts={s['id']:s for s in data['wire_contacts']}
    # The boundary is the actual emitted branch before the coil. Nested
    # predicates are expanded separately, with one selected name retained.
    @lru_cache(None)
    def expand(term,stop=None):
        if isinstance(term,str):
            return expand(body(term,logic[term]),stop)if term in passive and term!=stop else term
        return (term[0],*(expand(t,stop)for t in term[1:]))
    @lru_cache(None)
    def nested(term):
        found=set()
        for k in sorted(F.names(term)&passive):
            found.add(k)
            found.update(nested(body(k,logic[k])))
        return found
    rows=[]
    for out,c in sorted(active.items()):
        if c.get('group'):continue
        q=logic[out]
        terms={'SET':body(out,{k:v for k,v in q.items()if k!='supply'})}
        if q.get('reset'):terms['RESET']=parse(q['reset'])
        if 'TRIGGER' in c.get('branches',{}):terms['TRIGGER']=parse(q['expr'])
        for leg,raw in terms.items():
            slot=(out,leg)
            for name in sorted(nested(raw)&hidden):
                record=dict(signal=name,output=out,branch=leg,supply=c['supply'],matched=False,
                            status='no_leg',contacts=[],owners=[])
                rows.append(record)
                if slot not in paths.conditions:continue
                ids=paths.contact_ids[slot]
                if not proof.get(slot):
                    record['status']='no_proof'
                    continue
                root=expand(name)
                free=set(F.names(root))
                record['contacts']=[k for k in ids if contacts[k]['drive'] in free]
                record['owners']=sorted({contacts[k]['owner']for k in record['contacts']})
                required={x[3]for x in paths.legs[slot]if x[3]}
                if c['supply']!='DRY':required.add(c['supply'])
                context=expand(raw,name)
                drivers=paths.conditions[slot][3]
                # Only the two boundary assignments are reusable. Conductivity
                # is read back from the currently assigned contact groups.
                status,pair=stage(run,'term_pair',[root,context,name,sorted(required),drivers],
                    lambda:witness(root,context,name,required,drivers),out+'.'+leg+'.'+name)
                record['solver']=status
                if not pair:
                    record['status']='coupled' if status=='unsat' else 'unknown'
                    continue
                x,y,expected=pair
                actual=[int(paths.conduct(out,leg,r))for r in (x,y)]
                record.update(expected=expected,actual=actual,change={k:[x[k],y[k]]for k in x if x[k]!=y[k]},
                              fixed={k:x[k]for k in x if x[k]==y[k]},rails=sorted(required))
                record['matched']=actual==expected and len(set(actual))==2
                record['status']='matched' if record['matched'] else 'mismatch'
    return rows


def summary(items):
    consumers=defaultdict(list)
    for row in items:consumers[row['signal']].append(row['matched'])
    return dict(terms=len(consumers),occurrences=len(items),matched=sum(all(z)for z in consumers.values()),
                states=dict(sorted(Counter(t['status']for t in items).items())),
                scope='Два статических набора сигналов на входе контактов при наличии питания. '
                      'Прочие условия ветви одинаковы. Достижимость набора во времени проверяется отдельно.')
