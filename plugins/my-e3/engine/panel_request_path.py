"""Trace a claim from its primary request through the authored SET conditions."""
from collections import defaultdict
import networkx as nx
from . import formula as F


def routes(model,conditions):
    # A reset or interlock is never the forward route to a coil.
    graph=nx.DiGraph()
    logic=model.get('logic',{})
    for k,item in logic.items():
        if not item.get('expr'):continue
        for n in sorted(F.names(F.parse(item['expr']))):
            graph.add_edge(n,k)
    def path(src,dst):
        if src in graph and dst in graph and nx.has_path(graph,src,dst):
            return nx.shortest_path(graph,src,dst)
        return []
    out={}
    for lane in conditions:
        start,cmd,claim=lane['request'],lane['command'],lane.get('claim')
        prefix=path(start,claim) if claim else []
        suffix=path(claim,cmd) if claim else []
        main=prefix+suffix[1:] if prefix and suffix else path(start,cmd)
        feedback=sorted(F.names(F.parse(lane['done'])))
        out[cmd]=dict(command=cmd,request=start,claim=claim,forward=main,feedback=feedback,
                     response=lane['done'],conditions=lane['eligible'],separate_claim=bool(claim and claim not in main),
                     supply=logic.get(cmd,{}).get('supply'),target=logic.get(cmd,{}).get('target'))
    return out


def attach(it,model,data):
    tests={x['id']:x for x in it.get('contracts',()) if x['kind']=='ownership'}
    by_id={s['id']:s for s in data.get('scenarios',())}
    edges={}
    for link in data.get('actuation_links',()):
        if not link['command']:continue
        for v in link['observations']:
            edges.setdefault((v['case'],link['source'],v['start']),[]).append(
                dict(signal=link['sink'],at=v['receipt'],basis=v['basis'],status=v['status']))
    known={}
    for row in data['arbitration_cases']:
        case=by_id.get(row['case'])
        test=tests.get(row['test'])
        if not case or not test:continue
        if test['id'] not in known:known[test['id']]=routes(model,test['channels'])
        mapping=known[test['id']]
        row['channels']=list(mapping.values())
        windows=[]
        for i,job in enumerate(row['requests']):
            k=job['command']
            link=mapping[k]
            start=job['t']
            finish=next((x for x in row['events'] if x['t']>start and x.get('command')==k and
                         x['event'] in ('feedback','cancel','stop')),None)
            terminal=finish['t'] if finish else case['duration']
            lead=link['forward'] or [link['request'],k]
            check=set(lead+link['feedback']+([link['claim']]if link['claim'] else []))
            sequence=[]
            init={n:0 for n in check}
            for p in case['trace']:
                if p['t']>terminal:break
                delta={n:v for n,v in p['delta'].items() if n in check}
                if p['t']<start:
                    init.update(delta)
                elif delta:sequence.append(dict(t=p['t'],delta=delta))
            issued=start+job['latency_ms'] if job['issued'] else None
            receipts=edges.get((case['id'],k,issued),[]) if issued is not None else []
            windows.append(dict(command=k,start=start,issued=issued,observed_until=terminal,
                         released_by=finish['event'] if finish else 'waiting',
                         completed_at=terminal if finish and finish['event']=='feedback' else None,
                         at_entry=init,changes=sequence,receipts=receipts,
                         response_confirmed=False))
        row['segments']=windows
        row['computed_response']='plant_events' in case
        row['feedback_cases']=sum(x['completed_at'] is not None for x in windows)
