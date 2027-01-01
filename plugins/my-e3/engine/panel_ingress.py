"""Compile isolated communication outputs from already proven switching paths.

This stage emits an alternative, never a field change. A computed
predicate is distinct from a bus register and from the isolation contact.
Both the health of a frame and its value participate in the test.
"""
from collections import Counter,defaultdict
from functools import lru_cache
import json
import z3

from .common import ROOT,digest,ensure
from .panel_control import query
from .panel_equivalence import path
from .panel_wired import Compiled


@lru_cache(None)
def choices():
    d=json.loads((ROOT/'resources'/'catalogues'/'data-couplers.json').read_text('utf-8'))
    ensure(d['version']==1,'Неизвестное исполнение цифровых выходов')
    for part in d['choices']:
        pins=list(part['pins'].values())+[p for g in part['ports'] for p in g]
        ensure(len(pins)==len(set(pins)) and all(len(g)==2 for g in part['ports']),
               'Повтор вывода модуля обмена')
    return d['choices']


def evaluate(terms,frame,valid):
    """Validity is tested outside all negations. A missing fault is not a clear fault."""
    return all(s in valid and s in frame and type(frame[s]) in (bool,int) and
               frame[s] in (0,1) and bool(frame[s])==positive for s,positive in terms)


def _chains(edges,immutable):
    adj=defaultdict(list)
    for i,(a,b,*_) in enumerate(edges):
        adj[a].append(i)
        adj[b].append(i)
    ends={n for n,e in adj.items() if len(e)!=2 or n in immutable}
    used=set()
    for n in sorted(ends):
        for i in adj[n]:
            if i in used:continue
            chain=[]
            v=n
            while i not in used:
                used.add(i)
                chain.append(i)
                a,b=edges[i][:2]
                v=b if a==v else a
                if v in ends:break
                i=next(j for j in adj[v] if j!=i)
            if v!=n:yield chain


def _cut(cond,edges,names,protected,alarm):
    eligible={i for i,(_,_,s,_,inverse,_) in enumerate(edges) if s in names and not inverse}
    reserved=set(protected)|set(cond[:2])
    counts=Counter(v for e in edges for v in e[:2])
    groups=[]
    # De Morgan. Only a parallel NC alarm bank, never an ordinary command.
    if alarm:
        forks=defaultdict(list)
        for i in sorted(eligible):
            a,b,s,p,_,no=edges[i]
            if not no:forks[tuple(sorted((a,b))),p].append(i)
        for indices in forks.values():
            groups.append((indices,False))
            eligible.difference_update(indices)
    for chain in _chains(edges,reserved):
        by=defaultdict(list)
        for i in chain:
            if i in eligible:by[edges[i][3]].append(i)
        groups.extend((sorted(ids),True) for ids in by.values())
    removed=set()
    parent={}
    def root(x):
        while x in parent:x=parent[x]
        return x
    produced=[]
    for indices,positive in groups:
        terms=tuple(sorted({(edges[i][2],edges[i][5] if positive else True) for i in indices}))
        if len(set(s for s,v in terms))!=len(terms):continue
        first=indices[0]
        produced.append((first,indices,terms,positive))
        for i in indices[1:]:
            removed.add(i)
            if not positive:continue
            a,b=edges[i][:2]
            # Remove a series edge by contracting toward a real boundary.
            if a in reserved or counts[a]!=2:a,b=b,a
            if root(a)!=root(b):parent[root(a)]=root(b)
    return produced,{i:(root(a),root(b),*tail) for i,(a,b,*tail) in enumerate(edges) if i not in removed}


def _synth(m,d,names,*,nominal=False):
    cp=Compiled(m,d)
    fixed=set()
    for row in cp.lines.values():fixed.update(row.get('pair',()))
    for row in cp.rows.values():
        fixed.update(row.get(k) for k in ('request','reset','trigger','source','back') if row.get(k))
    for q in cp.coils.values():fixed.update([q['start'],q['back']])
    ownership=defaultdict(set)
    groups=defaultdict(set)
    for key,rows in cp.legs.items():
        for i,(u,v,*_) in enumerate(rows):
            ownership[u].add(key)
            ownership[v].add(key)
            groups[cp.contact_ids[key][i]].add(key)
    fixed.update(v for v,keys in ownership.items() if len(keys)>1)
    programs={}
    circuits=[]
    not_used=set(names)
    for key,rows in sorted(cp.legs.items()):
        sink,branch=key
        logic=m['logic'].get(sink,{})
        ids=cp.contact_ids[key]
        cond=cp.conditions[key]
        rail=cond[2]
        targets={r[2] for r in rows}&names
        if not targets or branch!='SET' or logic.get('behavior','comb')!='comb':continue
        if cp.lines.get(rail,{}).get('domain')!='DC24' or not cp.lines[rail].get('found'):continue
        if any(len(groups[k])>1 for k in ids):continue
        if any(r[2] in names and (r[4] or r[3] not in (None,rail)) for r in rows):continue
        alarm=logic.get('role')=='alarm'
        requests,output=_cut(cond,rows,names,fixed,alarm)
        if not requests:continue
        selected={}
        entries=[]
        for i,indices,terms,positive in requests:
            a,b,_,p,_,_=output[i]
            node='TX.'+digest([terms,rail])[:16]
            if node in m['inputs'] or node in m['logic']:raise ValueError('Коллизия имени цифровой функции')
            output[i]=(a,b,node,p,False,positive)
            selected[node]=terms
            entries.append(dict(id=node,removed=[ids[j] for j in indices],load=sink,
                             contact='no' if positive else 'nc',left=a,right=b,rail=rail,
                             at=ids[i],powered=p))
        if any(y[2] in names for y in output.values()):continue
        sym={n:z3.Bool(n) for n in cond[3]}
        derived={n:z3.And(*(sym[s] if v else z3.Not(sym[s]) for s,v in terms))
                 for n,terms in selected.items()}
        wires=list(output.values())
        before=path(cond,rows,sym.__getitem__)
        after=path(cond,wires,{**sym,**derived}.__getitem__)
        status,example=query(before!=after,sym)
        if status!='unsat':
            circuits.append(dict(id=sink,proof=status,counterexample=example,accepted=False))
            continue
        # Cut every communication output in turn. A loss may only remove a
        # command, or assert an alarm. Also check the common-mode failure.
        failures=[]
        trials=[] if nominal else [[s]for s in sorted(selected)]+([sorted(selected)] if len(selected)>1 else [])
        for missing in trials:
            invalid=dict(derived)
            invalid.update({s:z3.BoolVal(False) for s in missing})
            off=path(cond,wires,{**sym,**invalid}.__getitem__)
            bad,example=query(z3.And(before,z3.Not(off)) if alarm else z3.And(z3.Not(before),off),sym)
            fail_target,stuck=query(z3.And(sym[rail],z3.Not(off)) if alarm else off,sym)
            failures.append(dict(channels=missing,unsafe=bad,example=example,
                            forced=fail_target=='unsat',witness=stuck))
        not_used.difference_update(targets)
        for e in entries:
            n=e['id']
            program=programs.setdefault(n,dict(id=n,terms=selected[n],rail=rail,connections=[]))
            program['connections'].append(e)
        circuits.append(dict(id=sink,role=logic.get('role'),condition=cond,original=len(rows),
            electrical=[dict(id=ids[i],edge=wire) for i,wire in output.items()],
            contacts=entries,proof=status,accepted=True,loss=failures,
            hardwired=[ids[i] for i,e in output.items() if e[2] not in selected],
            signature=digest([cond,rows,ids,wires,selected])))
    return [programs[k]for k in sorted(programs)],circuits,sorted(not_used)


def _couple(m,d,items):
    from .panel_hardware import inventory
    stock=inventory(m['settings'],m)
    permitted=m['settings'].get('catalog') or list(stock)
    coils=defaultdict(list)
    for row in d.get('coils',[]):coils[row['driver']].append(row)
    for item in items:
        wires=item['connections']
        rail=item['rail']
        # For an NC or dual output use one feedback interface. Do not
        # emulate NC by reversing the transmitted bit (loss must assert).
        targets=coils[wires[0]['load']]
        direct=(len(wires)==1 and wires[0]['contact']=='no' and targets and
                all(q.get('ma') and q['supply']==rail and not q.get('timed') for q in targets))
        if direct:
            item.update(method='series',ma=round(sum(q['ma'] for q in targets),6),
                current_basis='nominal_coils',receivers=[q['id'] for q in targets])
            continue
        # Use a known isolated contact for externally unspecified loads.
        eligible=[q for code,q in stock.items() if code in permitted and q.get('voltage')==24 and
                 q.get('ma') and q.get('mm') and q.get('coil') and q.get('groups') and
                 len(q['groups'])>=len(wires) and all(len(g)==3 and all(g) for g in q['groups'])
                 and q.get('minimum') and q['minimum']<=24<=q['maximum']]
        if not eligible:
            item.update(method='unresolved',ma=None)
            continue
        kit=min(eligible,key=lambda q:(q['mm'],q['ma'],q['code']))
        item.update(method='isolate',ma=kit['ma'],current_basis='nominal_interface',
           kit={k:kit.get(k) for k in ('code','article','coil','mm','ma','minimum','maximum','basis','make','release')})
        for wire,g in zip(wires,kit['groups']):
            wire['pins']=[g[0],g[2] if wire['contact']=='no' else g[1]]
            wire['load_verified']=False
        item['supply_pair']=cpair=d['supply_map'][rail]['pair']
        ensure(len(cpair)==2 and cpair[0]!=cpair[1],'Для сопряжения нужна собственная пара питания')


def _assign(prog,device):
    ports=device['ports']
    result=[]
    for index,p in enumerate(prog):
        n=index%len(ports)
        checks=[]
        if p['ma'] is None:checks.append('missing_output_interface')
        elif p['ma']>device['dc_ma']:checks.append('over_current')
        elif p['ma']<(device.get('minimum_ma') or 0):checks.append('under_current')
        if not device.get('min_v',0)<=24<=device['dc_v']:checks.append('load_voltage')
        if device['style']=='npn' and p['method']=='series':
            checks.append('requires_polarity_and_low_side')
        if p.get('kit') and 24-device.get('max_loss_v',0)<p['kit']['minimum']:
            checks.append('insufficient_pickup')
        if p['method']=='isolate':
            endpoints=[p['supply_pair'][0],p['id']+'.A1+']
            back=p['supply_pair'][1]
            if device['style']=='npn':
                endpoints=[p['id']+'.A2-',back]
                back=p['supply_pair'][0]
        else:
            wire=p['connections'][0]
            endpoints=[wire['left'],wire['right']]
            back=None
        result.append(dict(id=p['id'],module=1+index//len(ports),channel=n+1,pins=ports[n],
                      ends=endpoints,return_to=back,issues=checks,ma=p['ma'],verified=False))
    return dict(model=device['model'],modules=(len(prog)+len(ports)-1)//len(ports),
                outputs=result,disqualified=sum(bool(r['issues']) for r in result),
                idle=len(ports)*((len(prog)+len(ports)-1)//len(ports))-len(prog),
                source=device['source'],profile=device,verified=False)


def propose(m,d):
    raw={name:q for name,q in m['inputs'].items() if q.get('kind') in ('telemetry','derived')
       and q.get('state') in ('pending','model','hypothesis') and q.get('domain')=='DRY'
       and not set(q).intersection(('contact_resource','contact_form','contact_capacity','observe','sensing','feedback_supply'))}
    if not raw or not d.get('wire_contacts'):return
    targets={q['drive'] for q in d['wire_contacts']} & raw.keys()
    if not targets:return
    nominal=m.get('operating_scope',{}).get('profile')=='nominal'
    programs,circuits,left=_synth(m,d,targets,nominal=nominal)
    if not programs:return
    _couple(m,d,programs)
    declared=defaultdict(list)
    for endpoint in m.get('external',{}).values():
        if endpoint.get('direction') in ('both','in'):
            for s in endpoint.get('receives',[]):declared[s].append(endpoint['id'])
    sources=[dict(signal=s,source=raw[s].get('source'),kind=raw[s]['kind'],refs=raw[s].get('refs',[]),
             ingress=sorted(declared[s]),address=None,verified=False) for s in sorted(targets)]
    for p in programs:
        p['expression']=' & '.join(('' if v else '~')+s for s,v in p['terms'])
        p['refs']=sorted({k for s,_ in p['terms'] for k in raw[s].get('refs',[])})
    devices=[_assign(programs,card) for card in choices()]
    feasible=[d for d in devices if not d['disqualified']]
    first=min(feasible,key=lambda x:(x['modules'],x['idle'],x['model'])) if feasible else {}
    from .panel_payload import exercise
    tests=exercise(m,d,programs,circuits,nominal=nominal)
    if nominal:
        projected=d.get('service_load',{})
        new=projected.get('trace')
        extra=None
        if new:
            row=dict(id=projected['config']['source'],trace=new)
            extra=exercise(m,dict(d,scenarios=[row]),programs,circuits,nominal=True)
            extra['from_ms']=projected['started_at']
        # Only declared inputs are attributed to a receiving interface.
        # A transmitter's own expression is not evidence of a receive register.
        for s in sources:
            s.update(status='local' if s['kind']=='derived' else
                     'interface' if len(s['ingress'])==1 else 'multiple' if s['ingress'] else 'unknown')
        selected={edge for p in programs for leg in p['connections'] for edge in leg['removed']}
        for s in sources:
            s['legs']=[w['id'] for w in d['wire_contacts'] if w['drive']==s['signal']]
            s['physical_left']=[k for k in s['legs'] if k not in selected]
        return dict(sources=sources,programs=programs,circuits=circuits,tests=tests,activation=extra,
                    selected=first.get('model'),options=devices,active=False,approval=False,
                    uncovered=sorted(s['signal'] for s in sources if s['physical_left']),
                    replaced=len(selected),interfaces=sum(p['method']=='isolate' for p in programs),
                    direct=sum(p['method']=='series' for p in programs),nominal=True)
    from .panel_freshness import windows
    for card in devices:card['budgets']=windows(tests,card['profile'])
    return dict(sources=sources,programs=programs,uncovered=left,circuits=circuits,options=devices,tests=tests,
         selected=first.get('model'),direct=sum(p['method']=='series' for p in programs),
         interfaces=sum(p['method']=='isolate' for p in programs),active=False,approval=False,
         limitations=['protocol_registers','frame_age','qualified_master','independent_output_port',
                      'load_and_isolation','poll_cycle','loss_time','common_mode','supply','installation'])
