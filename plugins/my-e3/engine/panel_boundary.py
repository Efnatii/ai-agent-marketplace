"""Trace the boundary of the product without synthesizing adjacent systems.

An input is a stimulus, a transit is opaque and an outgoing command is only a
command. Local consumption of a transit needs a declared, evidenced read path.
The compiler never silently materializes an extra contact at the boundary.
"""
from collections import Counter,defaultdict
import networkx as nx
from . import formula as F
from .panel_control import parse


def inspect(model,data):
    graph=nx.DiGraph()
    graph.add_nodes_from(model['inputs'])
    graph.add_nodes_from(model['logic'])
    graph.add_edges_from(model['arcs'])
    calls=defaultdict(set)
    observations=defaultdict(set)
    for item in data.get('actions',()):
        calls[item['receiver']].add(item['sender'])
    for case in data.get('scenarios',()):
        for event in case['events']:
            observations[event['receiver'] if 'receiver' in event else event['target']].add(case['id'])
    indications=defaultdict(list)
    for ref,x in model['external'].items():
        for s in x.get('receives',[]):
            indications[s].append(ref)
        if x.get('expression'):
            for s in F.names(parse(x['expression'])):
                indications[s].append(ref)
    uses={q['signal']:q for q in data.get('input_demand',())}
    rows=[]
    for name,q in sorted(model['external'].items()):
        direction=q['direction']
        names=set(F.names(parse(q['expression']))) if q.get('expression') else set()
        names.update(q.get('receives',[]))
        incoming=sorted(names & model['inputs'].keys())
        local=sorted(names & model['logic'].keys())
        drivers=sorted(calls[name])
        direct=sorted(set().union(*(set(graph.successors(k))for k in incoming)))
        targets=set().union(*(nx.descendants(graph,k)for k in incoming))
        effects=sorted(t for t in targets if model['logic'][t].get('target'))
        messages={k:uses.get(k,{}).get('groups')for k in incoming if model['inputs'][k].get('kind')=='telemetry'}
        needed={k:uses.get(k,{}).get('groups')for k in incoming if k not in messages}
        local_terms=sorted(set(local)|{z for x in incoming for z in graph.successors(x)})
        # An input that shadows a forwarded signal may affect a command even
        # if its branch has been folded away during combinational synthesis.
        tap=direction=='through' and bool(direct)
        read=q.get('read_basis')
        flags=[]
        if any(not uses.get(k,{}).get('verified') and graph.out_degree(k) for k in messages):
            flags.append('protocol_mapping')
        if tap and not read:flags.append('undeclared_read')
        if tap and not all(uses.get(k,{}).get('verified') for k in incoming):
            flags.append('read_channel_open')
        if direction=='out' and drivers and names and set(drivers)!=set(local):
            flags.append('different_command')
        if direction=='in' and names and not direct:
            flags.append('input_without_receiver')
        if direction not in ('outside','through') and not (names or drivers):
            flags.append('role_only')
        if not q['confirmed'] and direction!='outside':
            flags.append('unconfirmed')
        if direction=='outside':role='outside'
        elif direction=='through':role='tap' if tap else 'passive'
        elif direction=='in':role='read'
        elif direction=='out':role='send'
        else:role='duplex'
        rows.append(dict(id=name,direction=direction,owner=q['owner'],title=q['title'],role=role,
                         inputs=incoming,local=local,senders=drivers,targets=direct,
                         affected=effects,downstream=len(targets),contact_demand=needed,
                         protocol_inputs=messages,local_terms=local_terms,medium=q.get('medium'),purpose=q.get('purpose'),
                         observed_indicators=sorted(v for v in targets if model['logic'][v]['role']in ('indicator','alarm')),
                         physical_approval=False,
                         command_cases=sorted(observations[name]),flags=flags,confirmed=q['confirmed'],
                         read_basis=read,refs=q['refs'],source=q.get('line') or q.get('remote')))
    missing=[n for n,v in model['inputs'].items() if v['kind']=='external' and not indications[n]]
    stats=dict(total=len(rows),roles=dict(Counter(x['role']for x in rows)),
               flags=dict(Counter(flag for x in rows for flag in x['flags'])),
               unconfirmed_inbound=sorted(x['id']for x in rows if x['direction']=='in' and not x['confirmed']),
               unbound_inputs=sorted(missing),open=sum(bool(x['flags'])for x in rows))
    return dict(interface_roles=rows,boundary_status=stats)


def criterion(q,data):
    row=next((x for x in data.get('interface_roles',()) if x['id']==q['interface']),None)
    if row is None:return None,dict(missing=q['interface'])
    if q['expected']!=row['role'] or 'different_command' in row['flags']:
        status=False
    elif 'role_only' in row['flags'] or 'undeclared_read' in row['flags'] or 'input_without_receiver' in row['flags']:
        status=None
    else:status=True
    return status,dict(id=row['id'],expected=q['expected'],role=row['role'],flags=row['flags'],
                       senders=row['senders'],targets=row['targets'],affected=row['affected'],
                       scope='Роль в вычисленной модели. Наличие физического канала проверяют отдельно.')
