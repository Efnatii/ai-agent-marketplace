"""Follow both physical branches back to the same input and disturb one part at a time."""
from collections import defaultdict,deque
from .common import string,integer,ensure
from .formula import parse,names


def dependencies(q):
    return {q['drive'],*q['outputs'],*names(parse(q['must'])),*q.get('watch',()),*q.get('responses',{}).values()}


def validate(q,model):
    string(q['drive'],16);string(q['case'],180)
    ensure(type(q['outputs'])is list and len(q['outputs'])==2 and q['outputs'][0]!=q['outputs'][1],
           'Нужны два разных приёмника одного сигнала')
    for k in q['outputs']:string(k,16)
    ensure(q['fault'] in ('active','inactive','hold'),'Положение механизма при отказе')
    integer(q['at_ms'],int(q['fault']=='hold'),10**8)
    integer(q['at_check_ms'],q['at_ms'],10**8)
    end=integer(q.get('until_ms',q['at_check_ms']),q['at_check_ms'],10**8)
    if 'watch' in q:
        from .common import unique
        unique(q['watch'],48)
    if 'responses'in q:
        returns=q['responses']
        ensure(type(returns)is dict and set(returns)==set(q['outputs']),'Укажите ответы каждого канала')
        for k in returns.values():string(k,16)
        ensure(len(set(returns.values()))==2,'Два независимых возврата не могут опираться на один вход')
    deps=dependencies(q)
    if not model:return
    ensure(q['drive'] in model['inputs'] and all(s in model['logic'] for s in q['outputs']),
           'Укажите исходный вход и две функции его потребителей')
    ensure(deps<=set(model['logic'])|set(model['inputs']),'Неизвестный сигнал в ожидаемом исходе')
    if 'responses'in q:
        ensure(set(q['responses'].values())<=model['inputs'].keys(),'Для ответа нужен отдельный первичный вход')
    case=model['scenarios'].get(q['case'])
    ensure(case,'Неизвестный сценарий')
    bound=max([case.get('duration',0)]+[s['t']for s in case['steps']]+[s.get('until',s['t']) for s in case['expect']])
    ensure(end<=bound,'Проверка за пределами исходного опыта')


def routes(data,src,targets):
    """Shortest emitted paths to each consumer, including all equal-length alternatives."""
    rows=data.get('group_usage',[])
    incoming={c:g for g in rows for c in g.get('feeds',())}
    edges=defaultdict(list)
    for row in rows:
        if 'feeds' in row:continue
        for dest in row['targets']:
            parts=[row]
            if row['owner'] in incoming:parts.insert(0,incoming[row['owner']])
            edges[row['drive']].append((dest,parts))
    out={};complete=True
    for target in targets:
        queue=deque([(src,[],())]);best={src:0}
        paths=[]
        while queue:
            s,tail,seen=queue.popleft()
            if s==target:
                paths.append(tail)
                if len(paths)>=16:
                    complete=False;break
                continue
            if len(seen)>=16 or len(queue)>4096:
                complete=False;break
            for dest,parts in edges[s]:
                n=len(seen)+1
                if dest==src or dest in seen or n>best.get(dest,n) or n>best.get(target,n):continue
                best[dest]=n
                hop=[dict(owner=p['owner'],group=p['group'],signal=p['drive'],contacts=p['contacts'],
                          target=dest,pins=p['pins'])for p in parts]
                queue.append((dest,tail+hop,seen+(dest,)))
        out[target]=paths
    return out,complete


def levels(obs,columns,at):
    state={s:False for s in columns}
    for event in obs['trace']:
        if event['t']>at:break
        for s,z in event['delta'].items():
            if s in state:state[s]=bool(z)
    return state


def observe(q,model,d):
    from .panel_contracts import reading
    from .panel_faults import Failure
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    start,point=q['at_ms'],q['at_check_ms']
    last=q.get('until_ms',point)
    src=q['drive']
    names_=q['outputs']
    case=model['scenarios'][q['case']]
    paths,complete=routes(d,src,names_)
    used={k:{hop['owner'] for p in paths[k] for hop in p} for k in names_}
    affected=set.union(*used.values())
    common=set.intersection(*used.values())
    seen=sorted(dependencies(q))
    baseline=next((x for x in d.get('scenarios',()) if x['id']==q['case']),None)
    group={'paths':paths,'source':src,'common':sorted(common),'targets':names_,
        'case':q['case'],'at_ms':start,'check_ms':point,'until_ms':last,'must':q['must'],
        'physical_approval':False,'shortest_only':True,'untruncated':complete}
    if not baseline or not all(paths.values()) or len(affected)>32:
        return None,dict(group,missing='Нет исходной трассы или нужен более узкий участок')
    regular,receipt=reading(baseline,q['must'],point,last)
    original=levels(baseline,seen,point)
    group.update(baseline=regular,original=original,reference=receipt)
    cells={e['signal']:e for e in d.get('cell_plan',())}
    results=[]
    planned=[('part',k) for k in sorted(affected)]
    planned.extend(('timer',k)for k in names_ if k in cells and cells[k].get('ms'))
    for mode,part in planned:
        ctrl={k:d[k] for k in ('receivers','contacts','actions')}
        ctrl.update(_compiled=Compiled(model,d),_probes=sorted({start,point,last}))
        if mode=='part':
            target=Failure(d,start,part,'device',q['fault'])
            ctrl['_experiment']=target
            impacted=[k for k in names_ if part in used[k]]
            fault=q['fault']
        else:
            ctrl['_lost_cell']=(part,start)
            impacted=[part]
            fault='lost_output'
        trial=simulate(model,ctrl,case)
        ok,proof=reading(trial,q['must'],point,last)
        current=levels(trial,seen,point)
        changes=[s for s in seen if current[s]!=original[s]]
        results.append(dict(kind=mode,id=part,shared=part in common,through=impacted,
            fault=fault,passed=ok,at_check=current,changed=changes,observation=proof,
            lost=regular is True and ok is False,
            replies=[dict(output=k,signal=v,command=current[k],reply=current[v],
                         state=('reply_without_request' if current[v] else 'no_request') if not current[k]
                         else 'high' if current[v] else 'waiting',physical_approval=False)
                      for k,v in sorted(q.get('responses',{}).items())],
            lost_commands=[k for k in q['outputs'] if original[k]and not current[k]],
            groups=len({p['group_no'] for p in target.pins}) if mode=='part' else None,
            failures=sum(not x['passed'] for x in trial['checks'])))
    healthy=regular is True
    broken=any(r['lost'] for r in results)
    intact=healthy and complete and bool(results) and all(t['passed'] is True for t in results)
    group.update(experiments=results,lost=sum(x['lost'] for x in results),
        scope='Кратчайшие ветви. Каждый отказ отдельно. Потеря выхода таймера с момента воздействия. Физические времена и отказ силовых полюсов вне опыта.')
    return False if broken else True if intact else None,group
