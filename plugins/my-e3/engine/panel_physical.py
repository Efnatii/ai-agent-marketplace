"""Lowering from typed contact logic into supply-referenced circuits and physical component groups.
No project may specify an arc, terminal, gate or allocation. All names below are compiler-owned.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from itertools import permutations,product
from functools import lru_cache
import z3
from . import formula as F,formal,library
from .common import digest,ensure
from .panel_control import parse,stage,body,query,closed,traverses,alloc_stock
from .panel_power import bar,poles,LP,DC,AC
from .panel_rules import VOLTAGES

def feeds(m,b):
    # Only declared supplies can energise an output. Sensing has a separate
    # path in panel_pickup, including for a measurement on a live conductor.
    from .panel_pickup import DOMAINS
    pins={t['id']:t['conductors']for t in b['ports']}
    volts={t['id']:t['domain'] for t in b['ports']}
    rails={v['zone']:v['domain']for v in m['duties'].values()if v['class']=='entry'}
    refs={}
    def match(kind,zone=None,mode=None):
        items=[k for k,q in m['duties'].items()if q['class']==kind and (zone is None or q['zone']==zone) and(mode is None or q.get('mode')==mode)]
        ensure(len(items)==1,'Неоднозначная служба '+str((kind,zone,mode)))
        return items[0]
    def add(n,q,pair,src,ok=True,note=''):
        ensure(len(pair)==len(set(pair))==2,'Отсутствует рабочая пара для '+n)
        if ok and q.get('kind')=='supply':
            got=volts.get(src,rails.get(src,DOMAINS.get(src)))
            ensure(got is not None and got==q.get('domain','DC24'),'Напряжение реального источника не совпадает с '+n+' · '+src)
        refs[n]=dict(signal=n,domain=q.get('domain','DC24'),pair=list(pair),source=src,found=ok,limit=note)
    def measurement(name, service, phase, kind):
        duty=m['duties'].get(service,{})
        ensure(duty.get('class')==kind and duty.get('voltage_ref') and duty.get('phase')=='3L'
               and duty.get('domain')=='AC415' and len(pins.get(service,()))==4 and
               (kind!='premeasure' or duty.get('mode')=='line'),
               'Требуется защищённая измерительная цепь 3L и N для '+name)
        terminals=pins[service]
        idx=('L1','L2','L3').index(phase)
        # The circuit recipe chooses the physical conductors after protection.
        # Do not expose graph pin IDs in the project API or take a dry result as power.
        ensure(any(a['right']==terminals[idx] and a['service']==service and a.get('gate') and a['kind'] in ('breaker','fuse')
                   for a in b['arcs']),'Не найдена защита канала индикации '+name)
        add(name,dict(domain='AC240'),[terminals[idx],terminals[3]],service,
            note='Измерительная цепь '+phase+'–N. Проверить нагрузку и защиту.')
        refs[name]['measurement']=True
    if any('indicator_phase' in q for q in m['inputs'].values()):
        from .panel_pickup import catalog
        detected=catalog(m,b)
    for n,q in sorted(m['inputs'].items()):
        if 'indicator_phase' in q:
            ensure(n in detected and detected[n]['role']=='bus_voltage' and not detected[n]['inferred'],
                   'Нужен собственный измеритель напряжения шин '+n)
            measurement(n,detected[n]['service'],q['indicator_phase'],'bus_meter')
            continue
        z=q.get('source')
        if q['kind']=='supply':
            if 'meter_phase' in q:
                measurement(n,z,q['meter_phase'],'premeasure')
            elif not z or not m['duties']:
                add(n,dict(domain=q.get('domain','DC24')),['PORT.'+n+'.+','PORT.'+n+'.0'],z or 'Отдельный источник',False,'Открыт физический источник и контроль его независимости')
            elif z in pins and z in m['duties']:
                add(n,q,pins[z],z)
            elif z.startswith('MEASURE_'):
                k=match('release',z);add(n,q,pins[k],k)
            elif z in ('START','WORK'):
                add(n,q,poles('MODE.'+('B'if z=='START'else'U'),DC),z)
            elif z=='RETURN':
                k=match('ups_out')+'.TRIP';add(n,q,pins[k],k)
            elif z=='BYPASS_ACT':
                k=match('ups_in')+'.ACT';add(n,q,pins[k],k)
            else:
                add(n,q,poles(bar(z),DC if q.get('domain','DC24')=='DC24'else LP),z)
    points={t for arc in b['arcs']for t in (arc['left'],arc['right'])}
    for t in b['actions']:points.update(t.get('output',[]))
    for k,v in refs.items():
        if v['found']:ensure(set(v['pair'])<=points,'Привязка питания вне источника '+k)
    return refs

def source_for(q,feeds):
    if q.get('supply'):return q['supply']
    if q['role']!='indicator' or q.get('behavior','comb')!='comb':return None
    # A direct presence lamp can be fed by the very rail it displays. An
    # inverted condition or frequency/phase detector cannot power the lamp.
    raw=parse(q['expr'])
    if (isinstance(raw,str) and raw in feeds and q.get('domain')==feeds[raw]['domain']
            and not q.get('reset') and not q.get('required')):
        return raw
    return None


def exclusive(m):
    # Search for a one-hot switch tree among same-service indications sharing a supply.
    families=defaultdict(list);out=[]
    for n,q in sorted(m['logic'].items()):
        if q['role']not in ('indicator','alarm')or q.get('behavior','comb')!='comb'or not q.get('supply'):continue
        if q.get('required') or q.get('reset') or any(n in g for g in m['settings'].get('separate',[])):continue
        leaves=F.names(parse(q['expr']))
        if not leaves<=m['inputs'].keys():continue
        if not all(m['inputs'][k]['kind']=='feedback'and m['inputs'][k].get('sensing') for k in leaves):continue
        duty={m['inputs'][k]['sensing']for k in leaves}
        if len(duty)==1:families[(next(iter(duty)),q['supply'])].append(n)
    for (subject,source),names in sorted(families.items()):
        if len(names)<3:continue
        data={k:parse(m['logic'][k]['expr'])for k in names}
        keys=sorted(set().union(*(F.names(t) for t in data.values())))
        if len(keys)>5:continue
        table={}
        for bits in product((False,True),repeat=len(keys)):
            table[bits]=[n for n,t in data.items() if F.ref(t,dict(zip(keys,bits)))]
        if any(len(v)!=1 for v in table.values()):continue
        candidates=[]
        def build(seq,tags,vals):
            results={table[k][0]for k in vals}
            if len(results)==1:return next(iter(results)),0
            key=keys.index(seq[0])
            aa,na=build(seq[1:],tags,[v for v in vals if not v[key]])
            bb,nb=build(seq[1:],tags,[v for v in vals if v[key]])
            if aa==bb:return aa,na
            return [seq[0],aa,bb],na+nb+1
        for seq in permutations(keys):
            tree,size=build(seq,names,list(table))
            candidates.append((size,seq,tree))
        size,seq,tree=min(candidates)
        out.append(dict(id=subject,source=source,names=names,tree=tree,size=size,order=list(seq),variants=len(candidates),
            tried=[dict(order=list(t[1]),size=t[0])for t in candidates],table=[dict(inputs=dict(zip(keys,bb)),output=v[0])for bb,v in sorted(table.items())]))
    return out

def lower(m,b,ctrl,run=None):
    from .panel_jobs import stage as step
    feed=feeds(m,b);batch=[]
    points=[];rows=[];valid=[];choices=[];count=Counter();share='share'in m['settings']['passes']
    groups=exclusive(m)if share else []
    shared={n:family for family in groups for n in family['names']}
    for group in groups:
        pos,neg=feed[group['source']]['pair']
        def expand(path,root):
            if isinstance(path,str):raise ValueError('Ожидался переключатель')
            name=path[0];unit='SW.'+group['id']+'.'+str(len(points)+1)
            for i,branch in enumerate(path[1:]):
                k=unit+'.'+str(i)
                dest='A.'+branch if isinstance(branch,str)else 'J.'+k
                points.append(dict(id=k,output=group['id'],branch='TREE',drive=name,kind='no'if i else 'nc',left=root,right=dest,pair=unit,supply=group['source']))
                if not isinstance(branch,str):expand(branch,dest)
        start=len(points)
        expand(group['tree'],pos)
        group['contacts']=[a['id']for a in points[start:]]
        for tt in group['table']:
            enabled=closed(points[start:],tt['inputs'])
            got=[n for n in group['names']if traverses(enabled,pos,'A.'+n)]
            tt['actual']=got;tt['passed']=got==[tt['output']]
        group['passed']=all(z['passed']for z in group['table'])
        for n in group['names']:
            rows.append(dict(signal=n,supply=group['source'],source=pos,back=neg,request='A.'+n,reset=None,role=m['logic'][n]['role'],kind='indicator',group=group['id'],
                 points=group['contacts'],behavior='comb',closed_supply=True,proof=group['passed'],refs=m['logic'][n]['refs']))
    passive={n for n,x in m['logic'].items()if not x.get('supply') and x.get('behavior','comb')=='comb'}
    # A passive predicate consumed by a branch stays inside that branch; no spare dry output is invented.
    sinks={n for n,x in m['logic'].items() if x.get('target')or x['role']in('indicator','dry')}
    used={u for u,v in m['arcs']}
    @lru_cache(None)
    def replace(node):
        if isinstance(node,str):return replace(body(node,m['logic'][node]))if node in passive else node
        return (node[0],*(replace(x)for x in node[1:]))
    def select(n,branch,tree):
        from .panel_search import for_functions
        settings,_=for_functions(m,n)
        direct=F.normalize(tree);opts=[('Прямой',direct)]
        if 'factor'in settings['passes']:opts.append(('Факторизация',F.simplify(direct)))
        if 'absorb'in settings['passes']:
            try:opts.append(('Поглощение',F.simplify(F.expand(direct))))
            except OverflowError:pass
        names=sorted(F.names(tree));env={k:z3.Bool(k)for k in names}
        quality=[]
        def cost(t):
            if t[0]in('no','nc'):return (1,1)
            vals=[cost(x)for x in t[1:]]
            return sum(x[0]for x in vals),(sum if t[0]=='&'else max)(x[1]for x in vals)
        for label,t in opts[:settings['budget']]:
            if any(z[1]==t for z in quality):continue
            state,example=query(formal.expr(t,env)!=formal.expr(tree,env),env)
            sz,w=cost(t)
            q=dict(function=n,branch=branch,method=label,contacts=sz,depth=w,eligible=state=='unsat',reason=state,selected=False,digest=digest(t))
            choices.append(q)
            if q['eligible']:
                order=settings['objectives']
                faster='delay'in order and ('count'not in order or order.index('delay')<order.index('count'))
                cost_key=(w,sz) if faster else (sz,w)
                quality.append(((*cost_key,digest([settings['seed'],digest(t)])),t,q))
        ensure(quality,'Нет эквивалентного варианта '+n)
        _,selected,win=min(quality,key=lambda z:z[0]);win['selected']=True
        return selected
    def prove_network(n,a,z,items,tree):
        # Symbolic undirected reachability. Proves the conductor sequence as emitted, including reverse paths.
        vertices=sorted({a,z}|{x[k]for x in items for k in ('left','right')})
        edges=[(u,v,s['drive'],s['kind'])for s in items for u,v in [(s['left'],s['right']),(s['right'],s['left'])]]
        env={k:z3.Bool(k)for k in sorted(F.names(tree)|{s['drive']for s in items})}
        reached={u:z3.BoolVal(u==a) for u in vertices}
        for rep in range(len(vertices)-1):
            step=defaultdict(list)
            for u,v,drive,kind in edges:
                step[v].append(z3.And(reached[u],env[drive]if kind=='no'else z3.Not(env[drive])))
            reached={u:z3.simplify(z3.Or(reached[u],*step[u])) for u in vertices}
        status,ex=query(reached[z]!=formal.expr(tree,env),env)
        return dict(name=n,inputs=len(env),points=len(items),solver=status,counterexample=ex,passed=status=='unsat')
    for n in m['order']:
        if n in shared:continue
        q=m['logic'][n]
        if n in passive and n not in sinks and n in used:continue
        line=source_for(q,feed)
        missing=not line and q.get('domain','DRY')!='DRY' and q['role'] not in ('dry','contact')
        powered=bool(line)
        if powered:
            ensure(line in feed,'Источник не объявлен '+line)
            positive,negative=feed[line]['pair']
        else:
            positive,negative=('OPEN.' if missing else 'DRY.')+n+'.in',None
        raw=body(n,{k:v for k,v in q.items()if k!='supply'})
        final=replace(raw)
        legs=[('SET',final,'A.'+n)]
        raw_edge=replace(parse(q['expr'])) if q.get('behavior','comb')in ('hold','edge') else None
        separate_edge=raw_edge is not None and raw_edge!=final
        if separate_edge:legs.append(('TRIGGER',raw_edge,'EDGE.'+n))
        if 'reset'in q:legs.append(('RESET',replace(parse(q['reset'])),'RESET.'+n))
        ok=True;start=len(points)
        for branch,tree,z in legs:
            if tree==line and branch=='SET':
                continue
            t=select(n,branch,tree)
            batch.append(dict(signal=n,supply=line or 'DRY',branch=branch,origin=positive,end=z,
                      parts=list(t[1:]) if t[0]=='&'else[t],expected=tree))
        kind='condition' if missing else 'dry'if not powered else q['strategy']if q.get('strategy')else q['role']
        rows.append(dict(signal=n,supply=line or 'DRY',source=positive,back=negative,request=positive if final==line else'A.'+n,reset='RESET.'+n if 'reset'in q else None,
            trigger=('EDGE.'+n if separate_edge else (positive if final==line else 'A.'+n) if raw_edge is not None else None),
            role=q['role'],kind=kind,group=None,points=[x['id']for x in points[start:]],behavior=q.get('behavior','comb'),
            supply_unassigned=missing,closed_supply=not missing and (not powered or feed[line]['found']),
            proof=ok,refs=q['refs']))
    # Reuse a complete series prefix only on the same positive rail.
    # A branch can only fork outwards. No merging of two outputs, no reuse of safety/actuator groups.
    bundles=defaultdict(list);folded=[]
    module_lookup={s:code for code,d in m['modules'].items()for s in d['functions']}
    for record in batch:
        q=m['logic'][record['signal']]
        rail=record['supply']
        allowed=rail!='DRY' and 'prefix'in m['settings']['passes'] and not (q.get('critical') or q.get('target')or
                 q.get('group') or any(record['signal'] in x for x in m['settings'].get('separate',[])) or q.get('role')in ('command','trip','interlock','dry'))
        key=(rail,record['branch'],module_lookup.get(record['signal'],record['signal']) if allowed else record['signal'])
        if allowed:key=key+(q['role'],)
        bundles[key].append(record)
    byname={t['signal']:t for t in rows}
    def make(items,origin,prev,rail,branch):
        left=list(items)
        # Split recursively by useful common series terms. Every load keeps a private suffix.
        while left:
            before=len(left)
            weights=Counter(d for r in left if len(r['parts'])>1 for d in set(r['parts']))
            key=min((k for k in weights if weights[k]>1),
                key=lambda k:(-(weights[k]-1)*len(F.names(k)),digest([k,m['settings']['seed']])),default=None)
            if key is None:break
            picked=[r for r in left if len(r['parts'])>1 and key in r['parts']]
            left=[r for r in left if r not in picked]
            ensure(len(left)<before,'Пустая общая группа')
            label='TAP'+str(len(folded)+1)
            end='J.'+label;group=[]
            stage(count,label,origin,end,key,group,branch)
            for s in group:s.update(supply=rail,shared_by=[x['signal']for x in picked])
            points.extend(group)
            folded.append(dict(id=label,source=origin,output=end,branch=branch,supply=rail,signals=[r['signal'] for r in picked],
                contacts=[q['id']for q in group],saved=(len(picked)-1)*len(group)))
            for r in picked:r['parts'].remove(key)
            make(picked,end,prev+group,rail,branch)
        for r in left:
            n=r['signal'];bt=r['parts'];tail=bt[0]if len(bt)==1 else ('&',*bt)
            own=[];stage(count,n,origin,r['end'],tail,own,branch)
            for s in own:s.update(supply=rail)
            path=prev+own
            v=step(run,'conductive',[n,r['origin'],r['end'],path,r['expected']],
                   lambda:prove_network(n,r['origin'],r['end'],path,r['expected']),n+'.'+branch)
            v['branch']=branch
            valid.append(v);points.extend(own)
            row=byname[n];row['proof']=row['proof']and v['passed']
            row['points']+=[s['id'] for s in path]
            row.setdefault('branches',{})[branch]=[s['id']for s in path]
    for key,vs in bundles.items():
        ensure(len({q['origin']for q in vs})==1,'Расхождение начальных точек контуров')
        make(vs,vs[0]['origin'],[],key[0],key[1])
    ensure(len({p['id']for p in points})==len(points),'Повтор контактов в общем контуре')
    return dict(supply_map=feed,wire_contacts=points,circuits=rows,wire_proof=valid,shared_lamps=groups,wire_choices=choices,prefixes=folded,
                embedded=[dict(signal=n,parents=sorted({v for u,v in m['arcs']if u==n}))for n in sorted(passive-set(x['signal'] for x in rows))])
