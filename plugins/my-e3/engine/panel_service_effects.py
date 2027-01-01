"""Separate powered observations from standalone input vectors.

The routes are directed dependencies in the compiled function model. Neither
graph reachability nor a coincident edge establishes a causal relationship.
"""
from collections import defaultdict, deque, Counter
from .common import ensure,digest
from .panel_service_delta import sequence
from .panel_service_order import spans


def routes(deps,start,targets):
    # One shortest witness per reachable destination, including a direct output.
    seen={start}
    queue=deque([(start,[start])])
    while queue:
        current,path=queue.popleft()
        if current in targets:yield current,path
        for after in sorted(deps[current]):
            if after in deps and after not in seen:
                seen.add(after)
                queue.append((after,path+[after]))


def examples(m,d,functions):
    motion=d['service_motion']
    cases={q['id']:q for q in motion['cases']}
    for part in d['service_delta']['series']:
        if part['linked']:
            row=motion['paths'][int(part['id'].split('.')[1])]
            yield part,'path',row['winding_trace'],row.get('armatures')
        else:
            engine=cases[part['id']]
            yield part,'plant' if engine['field'] else 'inputs',engine['winding_trace'],engine.get('armatures')
    q=d.get('service_load',{})
    if q.get('trace') and q.get('delayed_trace'):
        t=q['started_at']
        run=m['scenarios'][q['config']['run']]
        sample=dict(run,at=t,steps=run['steps']+[dict(t=t)])
        row=sequence(q['trace'],q['delayed_trace'],sample,q['duration'],functions,
                    'supply.0','Работа с расчётной нагрузкой',True)
        yield row,'load',q['windings'],q.get('armatures')


def movements(log,contacts,end):
    """Summarize committed armature positions independently of coil energization."""
    if not log:return {}
    ties={(x['t'],x['owner']) for x in log['ties']}
    records={k:dict(coil=k,changes=[],targets=sorted(contacts.get(k,())),pending=False,
                spans=[],coincident=[]) for k in log['tracked']}
    for step in log['events']:
        name,t=step['owner'],step['t']
        item=records[name]
        changes=item['changes']
        ensure(0<=t<=end and (not changes or changes[-1]<t) and
               bool(step['excited'])==(len(changes)%2==0),'Нарушен порядок перемещений якоря '+name)
        changes.append(t)
        if (t,name) in ties:item['coincident'].append(t)
    for info in records.values():
        marks=info['changes']
        info['pending']=bool(len(marks)%2)
        info['spans']=[dict(start=t,end=marks[i+1] if i+1<len(marks) else end,
                  width=(marks[i+1] if i+1<len(marks) else end)-t,pending=i+1==len(marks))
                       for i,t in enumerate(marks) if not i%2]
    return records


def transfer(coils,travel,loads,destinations):
    bodies=[travel[k] for k in coils if k in travel]
    tracked=bool(coils) and len(coils)==len(bodies)
    state=('untracked' if coils and not tracked else
           'boundary' if any(p['coincident'] for p in bodies) else
           'commuted' if any(p['changes'] for p in bodies) else
           'rest' if tracked else 'load' if loads else 'interface' if destinations else 'unassigned')
    return dict(state=state,bodies=bodies,tracked=tracked,
                observation_only=True,measured_hardware=False)


def row(role,item,coils,windings,end,replay):
    actual=[]
    if item['status'] in ('end','different'):
        for channel in coils:
            for pulse in spans(windings,channel,0,end):
                actual.append(dict(coil=channel,**pulse))
    before,after=(item[k] for k in ('ideal','delayed'))
    return dict(signal=item['signal'],status=item['status'],role=role,
                reference=len(before)%2,final=len(after)%2,
                raw_extra=item['extra'],raw_lost=item['lost'],energy=actual,
                comparison=replay,edges=any(t>0 for t in after),low=item['low'],high=item['high'],
                duration=item['unequal_ms'],first=item['first'],last=item['last'])


def collect(m,d):
    model={q['signal']:q for q in d.get('functions',())}
    trace={q['signal']:q for q in d['service_trace']['functions']}
    ensure(len(trace)==len(d['service_trace']['functions'])==len(d['functions']) and
           set(trace)==set(model),'Неполный состав функций в матрице номинала')
    successors={k:set(v['outputs']) for k,v in model.items()}
    labels=defaultdict(set)
    for name,item in model.items():
        if item.get('target'):labels[name].add(item['target'])
    for port in d.get('external',[]):
        if port.get('direction') in ('both','out') and port.get('expression') in model:
            labels[port['expression']].add(port['id'])
    # A lookup during one period must never create a destination for a later
    # period. In particular, intermediate alarms can have no external label.
    labels={k:frozenset(v) for k,v in labels.items() if v}
    groups=defaultdict(list)
    loads=defaultdict(list)
    for tap in d.get('power_components',()):
        sink=groups if tap['kind']=='coil' else loads
        sink[tap['signal']].append(tap['id'])
    traces=defaultdict(list)
    periods=[]
    details=[]
    controls=defaultdict(set)
    for q in d.get('wire_contacts',()):
        if q.get('output'):controls[q.get('owner')].add(q['output'])
    for case,kind,windings,log in examples(m,d,trace):
        travel=movements(log,controls,case['end'])
        rows={r['signal']:r for r in case['rows']}
        ensure(len(rows)==len(case['rows']) and rows.keys()==trace.keys(),
               'Не все функции присутствуют в выбранной последовательности')
        scope=case['id']
        ensure(all(p['id']!=scope for p in periods),'У последовательностей совпадает ключ')
        ids=[]
        for k,q in rows.items():
            part=row(kind,q,groups[k],windings,case['end'],scope)
            traces[k].append(part)
            if q['generated'] or q['status'] not in ('end','different'):continue
            paths=[]
            for dest,path in routes(successors,k,labels):
                terminal=rows[dest]
                paths.append(dict(signal=dest,targets=sorted(labels[dest]),path=path,
                  status=terminal['status'],final_equal=terminal['final_equal'],
                  high=terminal['high'],reference=terminal['ideal'],delayed=terminal['delayed']))
            ids.append(k)
            details.append(dict(example=scope,signal=k,outputs=sorted(successors[k]),
                   loads=loads[k],coils=groups[k],energy=part['energy'],targets=paths,
                   response=transfer(groups[k],travel,loads[k],labels.get(k)),
                   conflicting=sum(r['status'] in ('different','end') for r in paths),
                   lagging=sum(r['status']=='lag' for r in paths),causality=False))
        periods.append(dict(id=scope,kind=kind,title=case['title'],start=case.get('at'),
             duration=case['end'],counts=case['counts'],unpaired=sorted(ids)))
    rows=[]
    live=[e['id'] for e in periods if e['kind']!='inputs']
    for key,by_period in sorted(traces.items()):
        info=model[key]
        witness=trace[key]
        subset=[q for q in by_period if q['comparison'] in live]
        def all_true(test):
            return all(test(q) for q in subset) if subset else None
        ident=bool(witness['transfer'] and (witness['direct'] or witness['via_checked']))
        rows.append(dict(signal=key,generated=witness['generated'],route=ident,
              module=info['module'],role=info['role'],refs=info['refs'],targets=sorted(labels.get(key,())),
              pending=info['stale_refs'],basis_current=info['basis_current'],states=by_period,
              coils=groups[key],loads=loads[key],downstream=sorted(successors[key]),
              settled=all_true(lambda q:q['reference']==q['final']),
              paired=all_true(lambda q:q['status'] not in ('different','end')),
              same=all_true(lambda q:q['status'] in ('equal','quiet')),
              changed=any(q['edges'] for q in subset),approval=False))
    given=[x for x in rows if not x['generated']]
    counts=Counter()
    for q in given:
        for k in ('settled','paired','same','route','changed','basis_current'):counts[k]+=q[k] is True
    targets=[x for x in given if x['targets']]
    totals=dict(counts,authored=len(given),generated=len(rows)-len(given),powered=len(live),
                input_vectors=len(periods)-len(live),with_destination=len(targets),
                paired_outputs=sum(q['paired'] is True for q in targets),
                settled_outputs=sum(q['settled'] is True for q in targets),
                output_edges=sum(q['changed'] for q in targets),
                edges_paired=sum(q['changed'] and q['paired'] is True for q in targets),
                direct_mismatches=sum(q['paired'] is False for q in targets),
                varying_ends=sum(q['settled'] is False for q in given),
                approval=False,manufacturing=False)
    return dict(summary=totals,rows=rows,periods=periods,details=details,receipt=digest([rows,periods,details]))
