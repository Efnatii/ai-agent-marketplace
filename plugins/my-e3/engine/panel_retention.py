"""Discover power-dependent reservation failures from actual temporal contrasts.

Study an alternate source of a *reservation*, never a second feed to a motor.
The preview has no write access to the project. Power is a choice only between
documented existing control rails. Installation and protection stay unproved.
"""
from collections import defaultdict

from .common import digest
from .panel_control import parse
from .panel_differential import changed
from .panel_events import prepare
from .panel_sequence import Runtime


def _terms(t):
    if isinstance(t,str):yield t
    elif t[0]=='|':
        for s in t[1:]:yield from _terms(s)


def conflicts(model,contracts,failed):
    result=defaultdict(set)
    for check in contracts:
        if check['id'] not in failed or check['kind']!='contrast':continue
        cuts=[(p['input'],p['t']) for p in check['changes'] if not p['level']
              and model['inputs'][p['input']].get('kind')=='supply']
        for point in check['observations']:
            k=point['signal']
            rule=model['logic'].get(k,{})
            if (not point['trial'] or not point['base'] or 'target'in rule
                or rule.get('role')!='state' or rule.get('behavior')!='hold'
                or 'release_ms'in rule or 'reset'not in rule):continue
            for supply,t in cuts:
                if supply!=rule.get('supply') or t>=point['t']:continue
                if any(p['signal']==k and p['trial'] and p['base'] and p['t']<t
                       for p in check['observations']):
                    result[supply].add(k)
    return {k:sorted(v)for k,v in sorted(result.items())}


def _alternatives(model,results,old):
    roles=defaultdict(set)
    for rule in model['logic'].values():
        if rule.get('supply'):roles[rule['supply']].add(rule['role'])
    for k,item in sorted(results.get('supply_map',{}).items()):
        # Restrict to actual protected control functions. A measurement,
        # alarm or dedicated emergency feed is not general spare power.
        if (k!=old and item.get('found') and not item.get('measurement')
            and item.get('domain')in ('AC240','AC220IT','DC24')
            and {'command','trip'}<=roles[k] and model['inputs'][k].get('kind')=='supply'):
            yield k


def candidate(model,keys,old,new):
    rules=model['logic'].copy()
    bypass=set()
    simple=set()
    for name in keys:
        q=rules[name]
        extra=set()
        for source in _terms(parse(q['reset'])):
            if model['inputs'].get(source,{}).get('kind')=='button':
                bypass.add(source)
            proxy=model['logic'].get(source,{})
            sensor=proxy.get('expr')
            if (proxy.get('supply')==old and proxy.get('behavior','comb')=='comb'
                and not any(k in proxy for k in ('required','reset','intent'))
                and model['inputs'].get(sensor,{}).get('kind')=='button'):
                extra.add(sensor)
        bypass.update(extra)
        # A powered replica on the same rail can cancel the reservation even
        # while its original rail is absent. Never use a differently supplied
        # relay for this shortcut, or one with an added permissive.
        cancel=[]
        for button in sorted(extra):
            candidates=sorted(key for key,r in rules.items() if r.get('supply')==new
                      and r.get('expr')==button and r.get('behavior','comb')=='comb'
                      and not any(k in r for k in ('required','reset','intent','admit')))
            if candidates:simple.add(candidates[0])
            cancel.append(candidates[0] if candidates else button)
        # Keep pickup conditional on the original presence of power. Only
        # cancellation can cross a lost rail, never the initiating command.
        rules[name]=dict(q,supply=new,domain=model['inputs'][new]['domain'],
            reset=' | '.join(['('+q['reset']+')',*cancel]),
            required='('+q.get('required',old)+') & '+old)
    # Each new proxy is combinational and reads two primary inputs only.
    # This local order is for the preview. The full compile rebuilds the DAG.
    order=sorted(simple)+[n for n in model['order'] if n not in simple]
    return dict(model,logic=rules,order=order),sorted(bypass)


def _observe(model,case,observations,ctrl):
    if 'field' in case:return None
    steps,analog=prepare(model,case['steps'])
    if any(v.get('uncertain') for v in analog):return None
    clock=Runtime(model,ctrl,False)
    stop=max(row['t']for row in observations)
    points={0,*[p['t']for p in observations],*(t for t in steps if t<=stop)}
    result={}
    watch=defaultdict(list)
    for p in observations:watch[p['t']].append(p['signal'])
    while points:
        t=min(points)
        points.remove(t)
        clock.sample(t,steps.get(t,{}))
        points.update(x for x in clock.wakes if t<x<=stop)
        for n in watch[t]:result[t,n]=bool(clock.context[n])
    return result


def examine(model,tests,keys,bypass,old):
    ctrl={'contacts':[],'receivers':[]}
    rows=[]
    cache={}
    stops=[]
    for q in tests:
        case=model['scenarios'][q['case']]
        samples=q['observations']
        token=q['case'],tuple((p['t'],p['signal'])for p in samples)
        if token not in cache:cache[token]=_observe(model,case,samples,ctrl)
        ref=cache[token]
        probe=changed(case,q['changes'])
        alt=_observe(model,probe,samples,ctrl)
        if ref is None or alt is None:
            rows.append(dict(id=q['id'],matches=None))
            continue
        bad=[]
        for p in samples:
            at=(p['t'],p['signal'])
            pair=[ref[at],alt[at]]
            if pair!=[p['base'],p['trial']]:bad.append(dict(t=at[0],signal=at[1],levels=pair))
        rows.append(dict(id=q['id'],matches=not bad,conflicts=bad))
        events=sorted((p['t'],p['level']) for p in q['changes'] if p['input']==old)
        if len(events)!=2 or events[0][1] or not events[1][1]:continue
        loss,restore=events[0][0],events[1][0]
        if restore-loss<4:continue
        hit=loss+1
        release=restore-1
        targets=sorted({p['signal']for p in samples if p['trial'] and p['signal'] in keys and p['t']<loss})
        for stop in bypass:
            # Drop and release the cancel input while the original supply is
            # unavailable. Observe the first restored instant before a new edge.
            if not targets or any(stop in s['set'] and loss<=s['t']<=restore+1 for s in probe['steps']):
                continue
            trial=changed(probe,[dict(input=stop,t=hit,level=True),dict(input=stop,t=release,level=False)])
            times=[loss,hit,release,restore,restore+1]
            obs=[dict(t=t,signal=n) for n in targets for t in times]
            vals=_observe(model,trial,obs,ctrl)
            if vals is None:continue
            for n in targets:
                levels=[int(vals[t,n]) for t in times]
                stops.append(dict(id=q['id'],signal=n,cancel=stop,times=times,levels=levels,
                                  matches=levels==[1,0,0,0,0],physical=False))
    return rows,stops


def study(model,results,contracts):
    failures={q['id'] for q in results.get('contract_results',()) if q['passed'] is False}
    present={q['id'] for q in results.get('contract_results',()) if q['passed'] is True}
    out=[]
    for old,keys in conflicts(model,contracts,failures).items():
        tests=[q for q in contracts if q['kind']=='contrast'
              and any(v['signal'] in keys for v in q['observations'])]
        for new in [old,*_alternatives(model,results,old)]:
            if new==old:variant,stops=model,[]
            else:variant,stops=candidate(model,keys,old,new)
            points,interrupt=examine(variant,tests,keys,stops,old)
            passed=[q['id']for q in points if q['matches']]
            out.append(dict(original=old,supply=new,domain=model['inputs'][new]['domain'],signals=keys,
                required_on_pickup=old,independent_stops=stops,cases=points,interrupt=interrupt,
                observed=len(passed),recovered=sorted(failures.intersection(passed)),
                at_risk=sorted((present&{r['id'] for r in tests})-set(passed)),
                hypothesis=digest([(k,variant['logic'][k])for k in keys]),applied=False,approval=False,
                scope='Точки контрастных опытов на формальной модели. Питание команды сохраняется. '
                      'Размещение памяти на другой шине требует проверки питания, защиты и аппаратного исполнения.'))
    return out


def proposed_intent(item,model,results,row):
    """Expand a compiler-generated preview into isolated source for a trial.

    No input slot accepts a wire, an implementation or a pass result.
    The caller must recalculate the entire model before comparing alternatives.
    """
    from copy import deepcopy
    from .common import ensure
    old,new=row['original'],row['supply']
    failed={q['id']for q in results['contract_results'] if q['passed'] is False}
    keys=conflicts(model,item['contracts'],failed).get(old)
    ensure(keys and new in _alternatives(model,results,old),'Нет основания для альтернативного питания')
    variant,buttons=candidate(model,keys,old,new)
    ensure(row['signals']==keys and row['hypothesis']==digest([(k,variant['logic'][k])for k in keys]),
           'Состав гипотезы изменился')
    draft=deepcopy(item)
    touched=set()
    for module in draft['modules']:
        for k,r in module.get('logic',{}).items():
            if k not in keys:continue
            ensure(r['supply']==old and k not in touched,'Пересечение владельцев состояния')
            q=variant['logic'][k]
            r.update(supply=new,domain=q['domain'],reset=q['reset'],
                     admit='('+r['admit']+') & '+old if r.get('admit') else old)
            touched.add(k)
    ensure(touched==set(keys),'Изменилось назначение функций')
    return draft


def proposal(item,results,hypothesis):
    from .common import ensure
    from .panel_rules import join
    ensure(isinstance(hypothesis,str) and len(hypothesis)==64 and results is not None,
           'Выберите отпечаток опыта питания из retention_study')
    rows=[q for q in results.get('retention_study',()) if q['hypothesis']==hypothesis]
    ensure(len(rows)==1 and rows[0]['supply']!=rows[0]['original'],'Нет такого опыта питания')
    row=rows[0]
    ensure(row['recovered'] and not row['at_risk'] and row['interrupt']
           and all(v['matches'] for v in row['interrupt']),
           'Не подтверждены сохранение занятости и сброс либо утрачены прежние результаты')
    draft=proposed_intent(item,join(item),results,row)
    join(draft)
    return draft


def physical_check(model,results,row,contracts):
    """Repeat the additional STOP checks using the selected equipment assignment."""
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    table={r['id']:r for r in contracts}
    events=[]
    if not results.get('wire_contacts'):return dict(valid=False,tests=events)
    ctrl={k:results[k]for k in ('contacts','receivers','actions')}
    ctrl['_compiled']=Compiled(model,results)
    for probe in row['interrupt']:
        loss,hit,release,restore,last=probe['times']
        case=table[probe['id']]
        n=probe['signal']
        alt=changed(model['scenarios'][case['case']],case['changes']+[
                     dict(t=hit,input=probe['cancel'],level=True),
                     dict(t=release,input=probe['cancel'],level=False)])
        trial=simulate(model,dict(ctrl,_probes=probe['times']),alt)
        state={}
        values=[]
        queue=iter(trial['trace'])
        event=next(queue,None)
        for t in probe['times']:
            while event and event['t']<=t:
                state.update(event['delta'])
                event=next(queue,None)
            values.append(int(state.get(n,0)))
        equal=trial['equivalents'] and not trial.get('uncertain')
        events.append(dict(id=probe['id'],signal=n,cancel=probe['cancel'],times=probe['times'],
            observed=values,aligned=equal,passed=bool(equal and values==[1,0,0,0,0]),
            trajectory=digest(trial['trace']),interval_ms=release-hit,acceptance=False))
    solved={q['id']for q in results.get('contract_results',()) if q['passed'] is True}
    return dict(valid=bool(events and all(x['passed']for x in events) and set(row['recovered'])<=solved),
                tests=events,retained=sorted(set(row['recovered'])&solved),
                approval=False,scope='Дискретная реакция с назначенными группами. Проверить реальные времена приёма и отпускания.')
