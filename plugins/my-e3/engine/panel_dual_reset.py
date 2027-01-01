"""Diversify a clear path after a specific internal failure in the reference run.

A failed external channel cannot be made redundant by using two of its copies.
"""
from collections import defaultdict

from .common import digest,ensure


def targets(model,baseline):
    coils={c['id']:c for c in baseline.get('coils',())}
    groups=defaultdict(set)
    for pin in baseline.get('wire_contacts',()):
        if pin['branch']=='RESET' and pin['kind']=='nc':
            groups[pin['owner'],pin['drive']].add(pin['output'])
    out={}
    for test in baseline.get('contract_results',()):
        if test.get('retired') or test.get('kind')!='common_source' or test.get('passed') is not False:continue
        row=test.get('result',{})
        if not (row.get('untruncated') and row.get('baseline')):continue
        source=row.get('source')
        if row.get('original',{}).get(source) is not False:continue
        for obs in row.get('experiments',()):
            if (not obs.get('lost') or obs.get('kind')!='part'
                    or obs.get('fault') not in ('hold','active')):continue
            arm=coils.get(obs['id'],{})
            if arm.get('driver')!=source or arm.get('invert') or arm.get('kind')!='interface':continue
            for sink in sorted(groups[obs['id'],source].intersection(obs['changed'])):
                q=model['logic'].get(sink,{})
                if (q.get('behavior') not in ('hold','latch') or not q.get('critical')
                        or not q.get('supply') or not q.get('reset')
                        or row['original'].get(sink) is not False
                        or obs.get('at_check',{}).get(sink) is not True):continue
                event=out.setdefault((source,sink),dict(signal=source,clear=sink,tests=[],rail=q['supply']))
                event['tests'].append(dict(test=test['id'],case=row['case'],device=obs['id'],mode=obs['fault'],
                                           t=row['at_ms'],check=row['check_ms']))
    return [out[k] for k in sorted(out)]


def synthesize(rule,tree,events):
    selected={r['signal'] for r in events if r['clear']==rule}
    if not selected:return tree
    seen=set()
    def twin(part):
        if part[0] in ('no','nc'):
            if part[0]!='nc' or part[1] not in selected:return part
            ensure(part[1] not in seen,'Для неоднозначной группы нужен другой способ сброса')
            seen.add(part[1])
            return ('|',part,part)
        return (part[0],*(twin(x)for x in part[1:]))
    result=twin(tree)
    ensure(seen==selected,'Не найден исходный отпускающий контакт')
    return result


def branches(model,events,points):
    for event in events:
        k,s=event['signal'],event['clear']
        selected=[p for p in points if p['drive']==k and p['output']==s and p['branch']=='RESET' and p['kind']=='nc']
        ensure(len(selected)==2 and len({(p['left'],p['right'],p['supply']) for p in selected})==1,
               'Различаются начала или концы резервных ветвей сброса')
        ensure(selected[0]['supply']==model['logic'][s]['supply']==event['rail'],'Чужое питание сброса')
        selected[1]['independent_of']=selected[0]['id']
        event['legs']=[p['id'] for p in selected]


def certify(data):
    from .panel_faults import _group
    coils={c['id']:c for c in data['coils']}
    points={p['id']:p for p in data['wire_contacts']}
    for rec in data.get('diverse_release',()):
        legs=[points[x]for x in rec['legs']]
        owners=[x['owner'] for x in legs]
        ensure(len(set(owners))==2 and all(o in coils for o in owners),
               'Для второго пути сброса нужен отдельный аппарат')
        ensure(all(x.get('mechanical')=='nc' and len(x.get('pins',()))==2 for x in legs)
                and all(coils[o]['driver']==rec['signal'] and not coils[o]['invert'] for o in owners),
               'Неподходящее исполнение сброса')
        for part in owners:
            jam={p['id']for p in _group(data,'device',part)}
            ensure(len(jam.intersection(rec['legs']))==1,'Общая подвижная часть у двух независимых групп')
        source=sorted({r['id'] for r in data['repeaters'] if r['after'] in {coils[o]['start'] for o in owners}})
        rec.update(owners=owners,pins=[x['pins'] for x in legs],sensing=source,
                   common_supply=sorted({coils[o]['supply'] for o in owners}),
                   separate=True,field_independent=False,approved=False)


def replay(model,base,data):
    """Include receivers outside the shortest command paths."""
    from .panel_sequence import simulate
    from .panel_contracts import reading
    from .panel_faults import Failure
    from .panel_wired import Compiled
    reports=[]
    targets={event['signal']for event in data['diverse_release']}
    for test in base['contract_results']:
        env=test.get('result',{})
        if (test.get('retired') or test.get('kind')!='common_source' or
                env.get('source') not in targets or env.get('baseline') is not True):continue
        source=env['source'];at=env['at_ms'];t=env['check_ms'];end=env.get('until_ms',t)
        faults=sorted({q['fault'] for q in env.get('experiments',()) if q.get('kind')=='part'})
        fields={q['id'] for q in data.get('repeaters',()) if q['signal']==source}
        devices={q['id'] for q in data['coils'] if q['driver']==source and q['kind']=='interface'}
        runs=[];case=model['scenarios'][env['case']]
        ctrl={k:data[k] for k in ('receivers','contacts','actions')}
        ctrl['_probes']=sorted({at,t,end})
        ref=simulate(model,dict(ctrl,_compiled=Compiled(model,data)),case)
        clean,_=reading(ref,env['must'],t,end)
        ensure(clean is True and ref['equivalents'] and not ref.get('uncertain'),
               'Нет подтверждённого штатного примера для проверки сброса')
        for owner in sorted(devices | fields):
            for fault in faults:
                request=Failure(data,at,owner,'device',fault)
                trial=simulate(model,dict(ctrl,_experiment=request,_compiled=Compiled(model,data)),case)
                passed,detail=reading(trial,env['must'],t,end)
                runs.append(dict(owner=owner,layer='source' if owner in fields else 'secondary',
                    fault=fault,passed=passed,observed=detail,trajectory=digest(trial['trace'])))
        reports.append(dict(test=test['id'],case=env['case'],signal=source,must=env['must'],t=t,results=runs,
                   secondary_pass=bool(devices and faults and all(q['passed'] is True for q in runs if q['layer']=='secondary')),
                   source_failures=[q['owner'] for q in runs if q['layer']=='source' and q['passed'] is False],
                   accepted=False))
    return reports
