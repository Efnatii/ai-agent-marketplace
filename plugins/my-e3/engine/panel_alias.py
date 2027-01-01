"""Executable information loss at one external contact.

Two open or coupled replays use different intended commands. If all
observed input histories are identical before the deadline, no local
deterministic controller can distinguish the commands at that time.
The expected difference is a model observation, not field approval.
"""
from .common import digest
from .panel_common_source import levels
from .panel_reach import _change
from .panel_sequence import simulate
from .panel_wired import Compiled
from .panel_faults import Failure


def words(case,keys,at,hold=None):
    traces={k:[] for k in keys}
    for event in case['trace']:
        t=event['t']
        if t>at:break
        for k,v in event['delta'].items():
            if k not in traces or (hold and hold[0]==k and t>=hold[1]):continue
            if bool(v)!=bool(len(traces[k])%2):traces[k].append(t)
    return traces


def compare(model,d,item):
    q=item['result']
    source=q['source']
    name=q['case']
    start=q['at_ms']
    end=q['check_ms']
    baseline=next((x for x in d['scenarios'] if x['id']==name),None)
    if not baseline or not baseline['passed'] or end<start or start<=0:return
    request=model['scenarios'][name]
    initial=levels(baseline,[source],start-1)[source]
    if (not any(r['t']==start and r['set'].get(source)==(not initial)
               for r in request['steps']) or any(start<r['t']<=end and source in r['set']
               for r in request['steps'])):return
    entry=model['inputs'][source]
    if entry.get('kind')!='external' or entry.get('domain')!='DRY':return
    demand=next((r for r in d.get('input_demand',()) if r['signal']==source),None)
    if not demand or demand.get('groups')!=1:return
    paths=[r for r in q['experiments'] if r['kind']=='part' and r['shared'] and r['lost']
           and r['fault']=='hold' and r.get('groups')==1]
    points=[r for r in d.get('repeaters',()) if r['signal']==source]
    if len(paths)!=1 or len(points)!=1 or paths[0]['id']!=points[0]['id']:return
    args={k:d[k] for k in ('receivers','contacts','actions')}
    direct=simulate(model,dict(args,_compiled=Compiled(model,d),_probes=[end]),
                    _change(request,source,start,initial))
    if not direct['equivalents'] or direct['uncertain']:return
    hold=Failure(d,start,source,'input','hold')
    failed=simulate(model,dict(args,_compiled=Compiled(model,d),_experiment=hold,_probes=[end]),request)
    if hold.active is None or failed['uncertain']:return
    # The simulated raw command may change behind the welded mechanism.
    # The receiver observes only that mechanism, never the command itself.
    left=words(direct,model['inputs'],end)
    right=words(failed,model['inputs'],end,(source,start))
    a,b=[words(test,model['logic'],end) for test in (direct,failed)]
    diff=sorted(k for k in a if a[k]!=b[k])
    targets=q['targets']
    first=levels(direct,targets,end)
    needed=levels(baseline,targets,end)
    actual=levels(failed,targets,end)
    witness=left==right and not diff and actual==first and first!=needed
    sources=[v for v in model.get('external',{}).values() if v.get('expression')==source]
    plate=points[0]
    return dict(id=item['id'],case=name,ms=start,deadline=end,source=source,contact=plate['id'],
        mechanism=plate['mechanical'],rail=plate['origin'],receivers=plate['assigned'],
        input_refs=sorted(set(entry.get('refs',[])).union(*(e.get('refs',[])for e in sources))),
        boundary=[r['id'] for r in sources],before=initial,command=not initial,observed=initial,
        no_demand=first,demand=needed,failed=actual,different=diff,model_outputs=len(a),
        equal_inputs=left==right,observations=len(left),counterexample=witness,
        input_traces=[digest(left),digest(right)],response_traces=[digest(a),digest(b)],
        experiment=digest([left,right,targets,first,actual,needed,request['steps']]),
        opening=witness and plate['mechanical']=='nc' and initial,approved=False,
        scope='Проверены обе истории до контрольного события. Требуемая разница взята из модели. '
              'Исполнение канала и сигнал от источника подтверждаются отдельно.')


def resolve(model,d):
    rows=[]
    for item in d.get('contract_results',()):
        if (item.get('kind')!='common_source' or item.get('retired') or item.get('passed') is not False
           or not item.get('result',{}).get('lost')):continue
        result=compare(model,d,item)
        if result:rows.append(result)
    return rows
