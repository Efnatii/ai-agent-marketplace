"""Trace from a real origin to consumers, without equating a folder to a function."""
from collections import Counter,defaultdict
import networkx as nx
from . import formula as F
from .panel_association import instruction


def partition(model):
    display={}
    for name,q in sorted(model['modules'].items()):
        parts=defaultdict(list)
        for tag,owners in model['owners'].items():
            if name in owners:
                kind,identifier=tag.split('.',1)
                parts[kind].append(identifier)
        fields={k:sorted(v)for k,v in sorted(parts.items())}
        roles=[k for k in ('logic','duties','scenarios','resources','inputs','properties','modes',
                             'measures','external','obligations')if k in fields]
        display[name]=dict(module=name,title=q['title'],roles=roles,main=roles[0]if roles else 'basis',
                 count={k:len(v)for k,v in fields.items()},elements=fields)
    return display


def _model_graph(model):
    g=nx.DiGraph()
    g.add_nodes_from(sorted(set(model['logic'])|model['inputs'].keys()))
    g.add_edges_from(model['arcs'])
    return g


def _signals(model,g,data):
    activities=defaultdict(list)
    for act in data.get('actions',()):
        activities[act['receiver']].append(act['sender'])
    scenarios=defaultdict(set)
    stimuli=defaultdict(set)
    for name,x in model['scenarios'].items():
        for check in x.get('expect',()):
            for k in F.names(F.parse(check['expr'])):scenarios[k].add(name)
        for s in x.get('steps',()):
            for k in s['set']:stimuli[k].add(name)
    associations=defaultdict(list)
    for row in data.get('contract_results',()):
        if row.get('retired'):continue
        obs=row.get('result',{})
        candidates=(obs.get('signals') or ()) if isinstance(obs,dict) else ()
        keys={v for v in candidates if isinstance(v,str)}
        keys.update(v.get('signal')for v in candidates if isinstance(v,dict))
        if isinstance(obs,dict) and isinstance(obs.get('output'),str):keys.add(obs['output'])
        for k in keys&g.nodes:associations[k].append(row['id'])
    controls=defaultdict(set)
    for x in data.get('actuation_links',[]):
        if x.get('sink'):controls[x['source']].add(x['sink'])
    for k in sorted(g):
        primary=k in model['inputs']
        q=model['inputs'][k]if primary else model['logic'][k]
        origin=q.get('sensing',q.get('source'))
        target=q.get('target')
        owners=model['owners'][('inputs.' if primary else 'logic.')+k]
        roots=sorted(nx.ancestors(g,k)&model['inputs'].keys()) if not primary else [k]
        sinks=nx.descendants(g,k)|{k}
        results=sorted(s for s in sinks if s in model['logic'] and
                       (model['logic'][s].get('target') or g.out_degree(s)==0))
        yield dict(signal=k,title=q['title'],kind=q.get('kind',q.get('role')),owners=owners,
                  original=origin,primary=primary,source_state=q.get('state'),aspect=q.get('observe'),
                  resource=q.get('contact_resource'),feedback_supply=q.get('feedback_supply'),target=target,
                  drives=sorted(activities[origin]),feedback=sorted(controls[k]),
                  incoming=sorted(g.predecessors(k)),outgoing=sorted(g.successors(k)),boundary=roots,
                  destinations=results,checks=sorted(scenarios[k]),stimuli=sorted(stimuli[k]),
                  contracts=sorted(set(associations[k])),refs=q['refs'])


def _cycles(model,g,joins,data):
    # A cycle in an ownership projection can be created by two independent
    # paths. Keep the actual cut edges. Do not invent a physical feedback loop.
    owners=nx.DiGraph()
    for i,x in enumerate(joins):
        for sender in x['producers']:
            if sender!=x['second']:owners.add_edge(sender,x['second'])
    for group in sorted((sorted(c) for c in nx.strongly_connected_components(owners) if len(c)>1)):
        cuts=[i for i,x in enumerate(joins) if x['second'] in group and
              any(k!=x['second']and k in group for k in x['producers'])]
        local=sorted(v for v in model['order'] if model['owners']['logic.'+v][0]in group)
        ports=sorted({n for i in cuts for n in (joins[i]['source'],joins[i]['sink'])})
        history=[]
        for k in local:
            q=model['logic'][k]
            if q.get('behavior','comb')in ('comb','threshold'):continue
            entries=[]
            for case in data.get('scenarios',()):
                if not case.get('passed')or case.get('uncertain')or not case.get('equivalents',True):continue
                trace=case['trace']
                if not trace or trace[0]['t']!=0:continue
                rises=[p['t']for p in trace if p['delta'].get(k)==1]
                if not rises:continue
                start=min(rises)
                end=next((p['t']for p in trace if p['delta'].get(k)==0 and p['t']>start),None)
                entries.append(dict(case=case['id'],initial=int(trace[0]['delta'].get(k,False)),
                                    first=start,off=end))
            entries.sort(key=lambda t:(t['off']is None,t['case']))
            history.append(dict(signal=k,kind=q['behavior'],set=q['expr'],required=q.get('required'),
                           supply=q.get('supply'),reset=q.get('reset'),delay_ms=q.get('delay_ms'),
                           release_ms=q.get('release_ms'),example=entries[0]if entries else None,
                           resets=sum(e['off']is not None for e in entries)))
        yield dict(modules=group,signals=ports,crossings=cuts,history=history,
                 missing=[k['signal']for k in history if not k['resets']],
                 acyclic=nx.is_directed_acyclic_graph(g.subgraph(local)),physical_loop_proven=False)


def _numbers(links):
    joint=sum(bool(x.get('joint',{}).get('joint_observed'))for x in links if not x['demonstrated'])
    single=sum(x['demonstrated']for x in links)
    return dict(total=len(links),isolated=single,joint=joint,remaining=len(links)-single-joint,
            complete=bool(single==len(links))if links else None,
            classified=bool(single+joint==len(links)) if links else None)


def build(model,data,summary):
    if not model['logic']:return
    joins=data['joins']
    ins=defaultdict(list)
    outs=defaultdict(list)
    for i,x in enumerate(joins):
        ins[x['sink']].append(i)
        outs[x['source']].append(i)
        x['task']=instruction(x)
    for item in data['functions']:
        k=item['signal']
        item['connections']={key:_numbers([joins[i]for i in targets]) for key,targets in (
             ('in',ins[k]),('out',outs[k]),('all',ins[k]+outs[k]))}
    group=partition(model)
    g=_model_graph(model)
    signals=data['signal_routes']=list(_signals(model,g,data))
    count=Counter(x['main'] for x in group.values())
    data['module_roles']=list(group.values())
    data['module_loops']=list(_cycles(model,g,joins,data))
    data['contrast_runs']=[dict(id=q['id'],title=q['title'],ref=q['ref'],passed=q['passed'],
                                 **q['result']) for q in data.get('contract_results',())
                                  if q['kind']=='contrast'and not q['retired']]
    data['link_followup']=[dict(index=i,source=x['source'],sink=x['sink'],task=x['task'],
                    critical=x['critical'],internal=x['internal'],companions=x.get('isolation',{}).get('must_change',[]),
                    target=None if x.get('induction_barrier') else x.get('isolation',{}).get('target'),
                    invariant=x.get('induction_barrier'),coherent=x.get('coherent',{}).get('result'))
                     for i,x in enumerate(joins)if not x['demonstrated']]
    sizes={}
    for k in ('in','out','all'):
        rows=[f['connections'][k]for f in data['functions']if f['connections'][k]['total']]
        sizes[k]=dict(applicable=len(rows),isolated=sum(r['complete']for r in rows),
                     incl_joint=sum(r['classified']for r in rows))
    summary['structure']=dict(total=len(group),by_role=dict(count),signals=len(signals),
       arcs=g.number_of_edges(),loops=len(data['module_loops']),complete=sizes,results=_numbers(joins),
       instructions=dict(Counter(x['task']for x in joins)),physical_approval=False)
    from .panel_function_path import decorate
    decorate(model,data,g,signals,summary['structure'])
