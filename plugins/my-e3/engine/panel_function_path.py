"""Trace selected signals without using module names as equipment identifiers.

A logical dependency, a field connection, and a response in a timed replay have
different evidence. This projection reads solver outputs and never creates nets.
"""
from collections import defaultdict, Counter
import networkx as nx
from . import formula as F
from .panel_ports import members


def _fields(rule):
    by=defaultdict(list)
    for role in ('expr','required','reset'):
        if not isinstance(rule.get(role),str):continue
        for k in sorted(F.names(F.parse(rule[role]))):by[k].append(role)
    if rule.get('supply'):by[rule['supply']].append('supply')
    return by


def _origins(data,model):
    ports=defaultdict(list)
    for k,item in sorted(model.get('external',{}).items()):
        entry={a:item.get(a)for a in ('direction','owner','medium','confirmed','purpose')}
        for s in sorted(members(item)):
            ports[s].append(dict(id=k,**entry))
    auxiliaries=defaultdict(list)
    devices=defaultdict(list)
    for unit in data.get('network',{}).get('devices',()):
        if unit.get('service'):
            devices[unit['service']].append(unit['id'])
        for aux in unit.get('auxiliaries') or ():
            for n in aux.get('signals',()):
                # These are candidate mounting details. They do not prove which pin was wired.
                auxiliaries[n].append(dict(device=unit['id'],service=unit.get('service'),
                    mount=aux.get('mount'),article=aux.get('article'),roles=sorted(aux.get('roles',()))))
    buttons={e['signal']:e for e in data.get('operator_assemblies',())}
    cards={e['id']:e for e in data.get('source_ledger',())}
    results={}
    for s,src in sorted(model['inputs'].items()):
        operator=buttons.get(s,{})
        hardware=cards.get(src.get('contact_resource'),{})
        key=operator.get('owner')
        feed=(data.get('supply_map') or {}).get(s,{})
        contact=src.get('contact_form') or {}
        card=hardware.get('article') or contact.get('article')
        ext=[x['id']for x in ports[s] if x['direction']!='out']
        sense=src.get('sensing')
        roles=[x for x in auxiliaries[s]if x['service']==sense and src.get('observe') in x['roles']]
        kind=('feed' if feed.get('found') else 'auxiliary' if roles else 'sensor' if sense else
              'station' if key else 'external' if ext else 'card' if hardware or card else
              'text' if src.get('source') else 'unmapped')
        results[s]=dict(kind=kind,station=key,station_family=operator.get('family'),
          station_candidate=operator.get('matched'),source=src.get('source'),sensing=sense,
          resource=src.get('contact_resource'),article=card,card_checked=hardware.get('verified'),
          feed=feed.get('source'),supply_nodes=feed.get('pair',[]),level=contact.get('sense'),
          mounts=roles,conflicts=[x for x in auxiliaries[s] if x not in roles],interfaces=sorted(ext),
          connected=bool(ext or key or sense or hardware or card or feed.get('found')),state=src.get('state'),physical_approval=False)
    return results,ports,devices


def _commands(data):
    routes={}
    for row in data.get('arbitration_cases',()):
        for c in row.get('channels',()):
            key=tuple(c['forward']),c['command'],c['request'],c['claim'],c['response'],c['conditions']
            rec=routes.setdefault(key,dict(c,observed=[],shadow=[],checks=set()))
            rec['checks'].add(row['test'])
            if any(r['command']==c['command']for r in row.get('requests',())):rec['observed'].append(row['case'])
            if any(r['signal'] in c['forward']for r in row.get('shadow_claims',())):rec['shadow'].append(row['case'])
    out=defaultdict(list)
    for item in routes.values():
        for k in ('observed','checks','shadow'):item[k]=sorted(set(item[k]))
        for s in sorted(set(item['forward']+item['feedback']+[item['request'],item['command']]+
                        ([item['claim']]if item['claim'] else []))):
            out[s].append(item)
    return out


def _direct_evidence(data,links):
    index=defaultdict(list)
    for row in data.get('contract_results',()):
        if row.get('retired') or row.get('passed') is not False:continue
        for signal in row.get('outputs',()):index[signal].append(row['id'])
    observed=defaultdict(list)
    for entry in data.get('port_inputs',()):
        for observation in entry.get('reactions',()):
            for step in observation.get('points',()):
                k=step.get('signal')
                if k not in links:continue
                observed[entry['signal']].append(dict(target=k,case=observation.get('case'),test=observation['id'],
                     t=step['t'],values=step['observed'],difference=step['observed'][0]!=step['observed'][1],
                     passed=step['passed'],whole=observation.get('passed')))
    return index,observed


def decorate(model,data,graph,signals,summary):
    source,ports,devices=_origins(data,model)
    claims=_commands(data)
    links={r['signal']:r for r in signals}
    issues,samples=_direct_evidence(data,links)
    for row in data.get('input_demand',()):
        name=row['signal']
        origin=source.get(name,{})
        row['origin']=origin
        row['modules']=links.get(name,{}).get('owners',[])
        tasks=[]
        if not origin.get('connected'):tasks.append('identify')
        if row.get('transport')=='protocol':tasks.append('decoder')
        else:
            if row.get('fits') is None:tasks.append('capacity')
            if row.get('fits') is False:tasks.append('add_groups')
            if any(not q.get('assigned') for q in row.get('uses',())):tasks.append('pins')
        if row.get('ports'):tasks.append('external')
        if not row.get('verified'):tasks.append('source')
        row['needs_review']=tasks
    for bank in data.get('contact_ledger',()):
        if not bank.get('primary'):continue
        sig=bank['signal']
        bank['origin']=source.get(sig,{})
        bank['modules']=links.get(sig,{}).get('owners',[])
    for r in signals:
        signal=r['signal']
        r.update(origin=source.get(signal),command_paths=claims[signal],outlets=ports[signal],
                 device_targets=sorted(devices[r['target']]) if r['target'] else [],
                 discrepancies=sorted(set(issues[signal])),responses=samples[signal])
        r['contracts']=sorted(set(r['contracts'])|set(r['discrepancies'])|
                              {x['test'] for x in r['responses']}|
                              {k for a in claims[signal] for k in a['checks']})
    fields={s:_fields(v)for s,v in model['logic'].items()}
    transitions={}
    for idx,edge in enumerate(data.get('joins',())):
        a,b=edge['source'],edge['sink']
        roles=list(fields.get(b,{}).get(a,())) or ['derived']
        edge['roles']=roles
        transitions[a,b]=(idx,roles)
    paths=[]
    # One deterministic path per reachable effect. Indices let the viewer
    # jump to the exact evidence and see branches instead of a flattened wire.
    for signal,item in sorted(links.items()):
        related=nx.single_source_shortest_path(graph,signal)
        terminal={s for s in related if s in model['logic'] and
            (s in item['destinations'] or any(p['direction']!='in' for p in ports[s]))}
        for effect in sorted(terminal-{signal}):
            nodes=related[effect]
            arcs=[transitions.get((a,b),(None,['unresolved'])) for a,b in zip(nodes,nodes[1:])]
            rows=[data['joins'][i] for i,_ in arcs if i is not None]
            missing=sum(i is None for i,_ in arcs)
            tasks=Counter(x['task']for x in rows)
            ends=[x['id']for x in ports[effect] if x['direction']!='in']
            paths.append(dict(source=signal,sink=effect,nodes=nodes,legs=[i for i,_ in arcs],
                roles=[p for _,p in arcs],target=links[effect]['target'],interfaces=ends,
                tasks=dict(tasks),missing=missing,owners=sorted({m for s in nodes for m in links[s]['owners']}),
                isolated=not missing and all(x['demonstrated']for x in rows),physical_approval=False))
    data['effect_paths']=paths
    summary.update(effects=len(paths),origin_kinds=dict(Counter(r['kind']for r in source.values())),
        primary_no_assignment=sorted(k for k,r in source.items() if not r['connected']),
        signals_with_failed_conditions=sum(bool(q['discrepancies']) for q in signals))
