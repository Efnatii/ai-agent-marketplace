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

def guard_trunk(config,rule,record,source):
    """Only a passive series before the split. Reserve a private tail.

    A common precondition is a shared dependency. Never share safety,
    independent contacts, terminal commands or opposing feeds. Identical
    requirements, supply pair and role are the domain of one comparison.
    """
    if (rule.get('role') not in ('interlock','permit') or rule.get('behavior','comb')!='comb'
            or not rule.get('refs') or not source.get('found') or not source.get('pair')
            or record['branch']!='SET' or not rule.get('supply')
            or rule['supply']!=record['supply'] or record['origin']!=source['pair'][0]
            or len(record['parts'])<2 or 'prefix' not in config['passes']
            or any(rule.get(k) for k in ('critical','target','strategy','group','required','reset','admit'))):
        return
    split={x for pair in config.get('separate',()) for x in pair}
    if record['signal'] in split or set(F.names(record['expected']))&split:return
    return (record['supply'],'SET',tuple(source['pair']),'permissive',rule['role'],tuple(sorted(rule['refs'])))


def lower(m,b,ctrl,run=None,*,inline=(),reuse=None,factors=None,technology=None,prior=None,preserve_cells=()):
    from .panel_jobs import stage as step
    from .panel_channels import outputs
    feed=feeds(m,b);batch=[]
    protocols=outputs(m,feed)
    points=[];rows=[];valid=[];choices=[];count=Counter();share='share'in m['settings']['passes']
    groups=exclusive(m)if share else []
    shared={n:family for family in groups for n in family['names']}
    extensions={}
    for group in groups:
        aux=None;visits=Counter()
        if 'side_indication' in (technology or ()):
            from .panel_indication import propose,exercise
            aux=propose(m,b,group)
        if not aux and m.get('operating_scope',{}).get('profile')=='nominal':
            from .panel_startup import choose as startup
            startup(m,group,prior or ctrl)
        pos,neg=feed[group['source']]['pair']
        def expand(path,root):
            if isinstance(path,str):raise ValueError('Ожидался переключатель')
            name=path[0];unit='SW.'+group['id']+'.'+str(len(points)+1)
            visits[name]+=1
            split=aux and aux['signal']==name and visits[name]==2
            for i,branch in enumerate(path[1:]):
                k=unit+'.'+str(i)
                dest='A.'+branch if isinstance(branch,str)else 'J.'+k
                points.append(dict(id=k,output=group['id'],branch='TREE',drive=name,kind='no'if i else 'nc',left=root,right=dest,supply=group['source']))
                if split:aux['points'].append(k)
                else:points[-1]['pair']=unit
                if not isinstance(branch,str):expand(branch,dest)
        start=len(points)
        expand(group['tree'],pos)
        group['contacts']=[a['id']for a in points[start:]]
        if aux:
            aux['trials']=exercise(aux,group,points[start:],pos,rated=bool(m.get('operating_scope')))
            extensions[aux['signal']]=aux
        for tt in group['table']:
            enabled=closed(points[start:],tt['inputs'])
            got=[n for n in group['names']if traverses(enabled,pos,'A.'+n)]
            tt['actual']=got;tt['passed']=got==[tt['output']]
        group['passed']=all(z['passed']for z in group['table'])
        for n in group['names']:
            rows.append(dict(signal=n,supply=group['source'],source=pos,back=neg,request='A.'+n,reset=None,role=m['logic'][n]['role'],kind='indicator',group=group['id'],
                 points=group['contacts'],behavior='comb',closed_supply=True,proof=group['passed'],refs=m['logic'][n]['refs']))
    passive={n for n,x in m['logic'].items()if not x.get('supply') and x.get('behavior','comb')=='comb'}
    injected=frozenset(inline)
    ensure(not injected & set(shared),'Общий переключатель сохраняет собственную группу')
    passive.update(injected)
    # A passive predicate consumed by a branch stays inside that branch; no spare dry output is invented.
    sinks={n for n,x in m['logic'].items() if x.get('target')or x['role']in('indicator','dry')}
    used={u for u,v in m['arcs']}
    from .panel_ir import expander_for
    factors=factors or {}
    ensure(set(factors)<=passive-injected,'Вынести можно только ранее встроенное условие')
    from .panel_technology import instruments,simplify_rail,feedback_origins
    rail_proofs=[]
    ready_proofs=[]
    early='ready_gate' in m['settings'].get('synthesis',{}).get('technology',())
    methods=technology or ()
    qualifiers={}
    compact='changeover_reset' in methods
    if compact:
        from .panel_reset_selector import request as pickup_request,compile_cells
        ensure('dual_reset' not in methods,'Независимый сброс требует собственных групп')
    # This implementation replaces an abstract memory and therefore must
    # participate in the baseline, the optimization and the full replay.
    seal_enabled='self_hold' in m['settings'].get('synthesis',{}).get('technology',())
    release_poles={change['ready']:change['after'] for change in m.get('edge_seals',())}
    # The interval start includes R. Reuse the upstream permission in
    # the retention branch without consuming a second R pole.
    release_poles.update({c['ready']:c['before'] for c in m.get('interval_arms',())})
    held_by={c['ready']:next(iter(c['permission'])) for c in m.get('interval_arms',()) if c.get('permission')}
    interval_inputs={c['signal'] for c in m.get('interval_arms',()) if c['proof']['inductive']}
    diverse=[]
    if 'dual_reset' in methods:
        from .panel_dual_reset import targets,synthesize,branches
        diverse=targets(m,prior or ctrl)
        ensure(diverse,'Нет воспроизведённого отказа второго звена сброса')
    devices=instruments(m,feed) if 'instrument' in methods else {}
    origins=feedback_origins(m,feed,factors,cascade='cascade_feedback' in methods) if 'feedback_rail' in methods else {}
    ensure(not set(devices)&(set(factors)|injected),'Повторная реализация функции прибора')
    expand=expander_for(m,passive-devices.keys(),factors)
    def select(n,branch,tree):
        if reuse is None:
            return solve_gate(n,branch,tree)
        key=(n,branch,tree,'partition' in methods)
        if key in reuse:
            term,prior=reuse[key]
            choices.extend(prior)
            return term
        idx=len(choices)
        term=solve_gate(n,branch,tree)
        reuse[key]=(term,tuple(choices[idx:]))
        return term
    def solve_gate(n,branch,tree):
        from .panel_search import for_functions
        settings,_=for_functions(m,n)
        direct=F.normalize(tree);opts=[('Прямой',direct)]
        if 'factor'in settings['passes']:opts.append(('Факторизация',F.simplify(direct)))
        if 'absorb'in settings['passes']:
            try:opts.append(('Поглощение',F.simplify(F.expand(direct))))
            except OverflowError:pass
        order=settings['objectives']
        faster='delay'in order and ('count'not in order or order.index('delay')<order.index('count'))
        extra={}
        if 'partition' in methods and 'factor'in settings['passes']:
            from .panel_partition import partition
            for label,rep in tuple(opts):
                if len(opts)>=settings['budget']:break
                term,proof=partition(rep,budget=min(128,settings['budget']),fast=faster)
                if proof['removed'] and term not in (p[1] for p in opts):
                    key='Общие участки · '+label
                    extra[key]=proof
                    opts.append((key,term))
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
            if label in extra:q['partition']=extra[label]
            choices.append(q)
            if q['eligible']:
                cost_key=(w,sz) if faster else (sz,w)
                quality.append(((*cost_key,digest([settings['seed'],digest(t)])),t,q))
        ensure(quality,'Нет эквивалентного варианта '+n)
        _,selected,win=min(quality,key=lambda z:z[0]);win['selected']=True
        return selected
    def prove_network(n,a,z,items,tree):
        # A walk can have reverse steps. Eliminate each internal node once,
        # preserving parallel legs and common poles, then prove the result
        # against the formal objective. The time simulator still traverses
        # the physical edges independently.
        from .panel_equivalence import path as path_condition
        env={k:z3.Bool(k)for k in sorted(F.names(tree)|{s['drive']for s in items})}
        actual=path_condition((a,z,'DRY',()),[(s['left'],s['right'],s['drive'],None,False,s['kind']=='no')
                                                for s in items],env.__getitem__)
        status,ex=query(actual!=formal.expr(tree,env),env)
        return dict(name=n,inputs=len(env),points=len(items),solver=status,counterexample=ex,passed=status=='unsat')
    for n in m['order']:
        if n in shared or n in injected or n in protocols:continue
        q=m['logic'][n]
        if n not in factors and n in passive and n not in sinks and n in used:continue
        line=origins[n]['power'] if n in origins else factors[n] if n in factors else source_for(q,feed)
        replace=expand(n,line)
        missing=not line and q.get('domain','DRY')!='DRY' and q['role'] not in ('dry','contact')
        powered=bool(line)
        if powered:
            ensure(line in feed,'Источник не объявлен '+line)
            positive,negative=feed[line]['pair']
        else:
            positive,negative=('OPEN.' if missing else 'DRY.')+n+'.in',None
        raw=body(n,{k:v for k,v in q.items()if k!='supply'})
        if early:
            from .panel_prearmed import prepare
            raw=prepare(m,n,feed,ready_proofs)
        final=replace(raw)
        if compact and n not in preserve_cells and powered and q.get('behavior')=='hold' and q.get('reset'):
            pickup=pickup_request(raw)
            if pickup is not None:qualifiers[n]=replace(pickup)
        if 'rail_gate' in methods:
            final=simplify_rail(n,q,line,final,feed,rail_proofs)
        seal=bool(seal_enabled and q.get('behavior')=='latch' and line and q.get('reset')
                  and not q.get('release_ms') and feed.get(line,{}).get('found'))
        if seal:
            # One normally-open contact of this very output parallels only
            # the request. The reset cut remains in series with BOTH paths.
            request=replace(body(n,{k:v for k,v in q.items()if k not in ('supply','reset')}))
            enabled=('!',replace(parse(q['reset'])))
            final=('&',enabled,('|',request,n))
        legs=[('SET',final,'A.'+n)]
        raw_edge=replace(parse(q['expr'])) if q.get('behavior','comb')in ('hold','edge') else None
        separate_edge=raw_edge is not None and raw_edge!=final and n not in interval_inputs
        if separate_edge:legs.append(('TRIGGER',raw_edge,'EDGE.'+n))
        if 'reset'in q and not seal:legs.append(('RESET',replace(parse(q['reset'])),'RESET.'+n))
        ok=True;start=len(points)
        for branch,tree,z in legs:
            if tree==line and branch=='SET':
                continue
            if seal and n in release_poles:
                # Deenergisation before a press must not depend on a delayed
                # contact of the command itself. The release pole bypasses
                # only R's own holding path. Never join it to the H supply.
                original=release_poles[n]
                gate=('!',parse(original['reset']))
                if original.get('required'):gate=('&',gate,parse(original['required']))
                if n in held_by:gate=held_by[n]
                permitted=select(n,'HOLD_PERMIT',replace(gate))
                t=('|',select(n,'RELEASE',request),('&',permitted,('no',n)))
            elif seal:
                t=('&',select(n,'PERMIT',enabled),('|',select(n,'PICKUP',request),('no',n)))
            else:t=select(n,branch,tree)
            if diverse and branch=='RESET':t=synthesize(n,t,diverse)
            batch.append(dict(signal=n,supply=line or 'DRY',branch=branch,origin=positive,end=z,
                      parts=list(t[1:]) if t[0]=='&'else[t],expected=tree))
        kind='condition' if missing else 'dry'if not powered else q['strategy']if q.get('strategy')else q['role']
        rows.append(dict(signal=n,supply=line or 'DRY',source=positive,back=negative,request=positive if final==line else'A.'+n,reset='RESET.'+n if 'reset'in q and not seal else None,
            trigger=('EDGE.'+n if separate_edge else (positive if final==line else 'A.'+n) if raw_edge is not None else None),
            role=q['role'],kind=kind,group=None,points=[x['id']for x in points[start:]],behavior=q.get('behavior','comb'),
            supply_unassigned=missing,closed_supply=not missing and (not powered or feed[line]['found']),
            proof=ok,refs=q['refs']))
        if seal:rows[-1]['self_hold']=True
        if n in factors:
            rows[-1].update(predicate=True,branch_domain=feed[line]['domain'],consumer_supply=factors[n])
    # Reuse a complete series prefix only on the same positive rail.
    # A branch can only fork outwards. No merging of two outputs, no reuse of safety/actuator groups.
    bundles=defaultdict(list);folded=[]
    module_lookup={s:code for code,d in m['modules'].items()for s in d['functions']}
    sealed={r['signal'] for r in rows if r.get('self_hold')}
    byname={t['signal']:t for t in rows}
    from .panel_edge_projection import pressed_taps
    pressed=pressed_taps(m,batch)
    selectors={}
    from .panel_timer_isolation import input_candidates
    local_inputs=input_candidates(m)
    if compact:
        selectors=compile_cells(m,batch,qualifiers,pressed,select,prove_network,byname,points,valid,
                               feedback='changeover_feedback' in methods)
        ensure(selectors,'Нет подходящих групп сброса')
    for record in batch:
        if record['signal'] in selectors and record['branch'] in ('SET','RESET'):continue
        q=m['logic'][record['signal']]
        rail=record['supply']
        allowed=record['signal'] not in local_inputs and record['signal'] not in sealed and rail!='DRY' and 'prefix'in m['settings']['passes'] and not (q.get('critical') or q.get('target')or
                 q.get('group') or any(record['signal'] in x for x in m['settings'].get('separate',[])) or q.get('role')in ('command','trip','interlock','dry'))
        key=(rail,record['branch'],module_lookup.get(record['signal'],record['signal']) if allowed else record['signal'])
        if allowed:key=key+(q['role'],)
        if ('common_monitor' in methods and allowed and record['branch']=='SET'
            and q.get('behavior','comb')=='comb' and not q.get('strategy') and
            q['role'] in ('monitor','alarm','contact','state','indicator') and
            not q.get('reset') and not q.get('required') and not q.get('admit')):
            # Partition by actual feed *and return*. Keep the rest of the
            # branch private. Distinct rails never share a contact.
            key=(rail,'SET',tuple(feed[rail]['pair']),'monitors')
        if ('guard_trunk' in m['settings'].get('synthesis',{}).get('technology',())
                and record['signal'] not in pressed and record['signal'] not in local_inputs
                and record['signal'] not in sealed):
            key=guard_trunk(m['settings'],q,record,feed.get(rail,{})) or key
        bundles[key].append(record)
    def make(items,origin,prev,rail,branch,*,permissive=False):
        left=list(items)
        # Split recursively by useful common series terms. Every load keeps a private suffix.
        while left:
            before=len(left)
            weights=Counter(d for r in left if len(r['parts'])>1 for d in set(r['parts'])
                            if not permissive or d[0] in ('no','nc'))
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
            if permissive:folded[-1].update(scope='permissive',shared_dependency=True,approval=False)
            make(picked,end,prev+group,rail,branch,permissive=permissive)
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
            row['points']+=[s['id'] for s in path if s['id'] not in row['points']]
            row.setdefault('branches',{})[branch]=[s['id']for s in path]
    for key,vs in bundles.items():
        ensure(len({q['origin']for q in vs})==1,'Расхождение начальных точек контуров')
        name=vs[0]['signal']
        if name in pressed and key[1] in ('SET','TRIGGER'):
            ensure(len(vs)==1,'Вход одной команды нельзя разделить с другим выходом')
            if key[1]=='TRIGGER':continue
            arm=vs[0];rail=key[0];contact=('no',pressed[name])
            edge=next(z for z in batch if z['signal']==name and z['branch']=='TRIGGER')
            make([edge],edge['origin'],[],rail,'TRIGGER')
            port=points[-1]
            ensure((port['output'],port['drive'],port['right'])==(name,pressed[name],edge['end']),
                   'Привязка контакта к приёму нажатия')
            port['tap_for']=['TRIGGER','SET']
            arm['parts'].remove(contact)
            make(vs,edge['end'],[port],rail,'SET')
            byname[name]['edge_tap']=dict(contact=port['id'],source=pressed[name],net=edge['end'],
                                          saved=1,separate_release=True)
        else:
            make(vs,vs[0]['origin'],[],key[0],key[1],permissive=key[3:4]==('permissive',))
    ensure(len({p['id']for p in points})==len(points),'Повтор контактов в общем контуре')
    ensure(not (injected & {p['drive'] for p in points}),'Остались контакты исключённого повторителя')
    for n,line in factors.items():
        incoming=[x for x in points if x['drive']==n]
        ensure(incoming and all(x['supply']==line for x in incoming),'Несовместимые домены общего условия '+n)
    if 'side_indication' in methods:ensure(extensions,'Нет подходящих комплектов индикации')
    if diverse:branches(m,diverse,points)
    for name in sorted(sealed):
        own=[p for p in points if p['output']==p['drive']==name]
        ensure(len(own)==1 and own[0]['kind']=='no','Нет единственного контакта самоподхвата '+name)
        own[0]['self_hold']=True
        byname[name]['holding_contact']=own[0]['id']
    return dict(**({'prepared_conditions':ready_proofs}if ready_proofs else {}),
                **({'bind_rail_limit':True} if 'rail_budget' in methods else {}),
                **({'reset_selectors':selectors} if selectors else {}),
                **({'diverse_release':diverse} if diverse else {}),
                **({'side_indication':extensions} if extensions else {}),
                **({'request_distribution':True} if 'distribution' in methods else {}),
                supply_map=feed,protocol_outputs=protocols,instruments=devices,predicate_sources=origins,rail_proofs=rail_proofs,wire_contacts=points,circuits=rows,wire_proof=valid,shared_lamps=groups,wire_choices=choices,prefixes=folded,
                embedded=[dict(signal=n,parents=sorted({v for u,v in m['arcs']if u==n}))for n in sorted(passive-devices.keys()-set(x['signal'] for x in rows))])
