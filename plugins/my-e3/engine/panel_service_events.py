"""Relate literal samples to nominal physical events and real recipients.

Keep every original observation. A condition that is late at a mandatory
time remains late. This observer evaluates a different question: did the
calculated response reach the intended recipient before its own event?
"""
from collections import defaultdict,Counter
from . import formula as F
from .common import digest


def spans(data):
    motion=data['service_motion']
    reference={r['id']:r.get('checks',()) for r in data.get('scenarios',())}
    grouped={}
    sources={}
    archive=[]
    for part in ('cases','paths'):
        for i,case in enumerate(motion.get(part,())):
            link=part=='paths'
            name='link.'+str(i) if link else case['id']
            if not link and not case.get('field'):
                archive.append(dict(period=name,kind='inputs',missed=len(case['missed']),
                    unavailable=[q for q in case.get('commands',()) if not q['available']],
                    physical_evidence=False))
                continue
            observations=case.get('input_reference',()) if link else reference.get(name,())
            sources[name]=case
            for j,miss in enumerate(case['missed']):
                expr=miss['expr']
                levels={k:miss['state'][k] for k in miss['unmet']}
                stop=miss['next_true']
                edge=(name,expr,tuple(sorted(levels.items())),stop,miss.get('next_input'))
                key=f'service_motion.{part}[{i}].missed[{j}]'
                if edge not in grouped:
                    start=miss['t']
                    original=[q for q in observations if q.get('expr')==expr and q['t']==start]
                    grouped[edge]=dict(period=name,expr=expr,start=start,until=stop,
                        duration=None if stop is None else round(stop-start,8),
                        end='met' if stop is not None else 'pending',levels=levels,
                        next_input=miss.get('next_input'),properties=[],samples=[],
                        ideal=bool(original) and all(q['passed'] for q in original))
                row=grouped[edge]
                row['properties'].append(key)
                row['samples'].append(dict(time=miss['t'],same_frame=miss.get('same_frame')))
    return list(grouped.values()),sources,archive


def value(history,signal,at):
    level=False
    for q in history:
        if q['t']>at:break
        level=bool(q['delta'].get(signal,level))
    return level


def stable(history,expression,first,boundary):
    node=F.parse(expression)
    names=F.names(node)
    levels={k:value(history,k,first) for k in names}
    if not F.ref(node,levels):return False
    for row in history:
        if first<row['t']<boundary:
            levels.update({k:bool(v) for k,v in row['delta'].items() if k in names})
            if not F.ref(node,levels):return False
    return True


def recipients(row,case,orders,consumers):
    observed={}
    if row['until'] is None:return observed
    for signal in row['levels']:
        for order in orders:
            if (order['period']==row['period'] and order['matched'] is True and
                signal in (order['trip'],order['permit'])):
                action=next((q for q in case['orders'] if q['duty']==order['duty']),None)
                if not action or action['issue_ms'] is None:continue
                response=next((q for q in case['results'] if q['duty']==order['duty']
                             and q['action']==order['trip']),None)
                if (not response or response['command']!=row['start']+order['arrival_ms'] or
                    not row['until']<=response['command']<row['next_input']):continue
                if signal==order['trip'] and row['duration']!=action['issue_ms']:continue
                if signal==order['permit'] and row['levels'][signal]!=1:continue
                observed[signal]=dict(kind='motor',duty=order['duty'],at=response['command'],
                    feedback=response.get('time'),result=order['status'])
        for check in case.get('commands',()):
            time=check['t']
            if (signal in observed or check['rule'] not in consumers.get(signal,()) or
                not check['available'] or time!=row['next_input'] or
                not row['until']<=check['from_ms']<=time):continue
            trace=case['trace']
            if (not value(trace,check['button'],time) or not value(trace,check['rule'],time)
                or any(q['t']<time and q['t']>=row['until'] and q['delta'].get(check['rule']) for q in trace)):
                continue
            observed[signal]=dict(kind='permission',rule=check['rule'],button=check['button'],
                available=check['from_ms'],at=time)
    return observed


def observe(data,idx,orders):
    from .panel_service_timing import explain
    from .panel_service_response import delay
    groups,sources,archive=spans(data)
    if groups:explain(data,groups)
    consumers={q['signal']:q['outputs'] for q in data.get('functions',()) if 'outputs' in q}
    evidence=[]
    for row in groups:
        case=sources[row['period']]
        history=case.get('signal_trace',case.get('trace',()))
        circuit=delay(idx,row)
        missing=[]
        errors=[]
        if not row['ideal']:missing.append('logical_sample')
        if not all(q['same_frame'] for q in row['samples']):errors.append('different_states')
        if row['until'] is None:errors.append('no_response')
        elif row['next_input'] is None:missing.append('next_stimulus')
        elif (row['until']>=row['next_input'] or
              not stable(history,row['expr'],row['until'],row['next_input'])):errors.append('unstable')
        elif not row['levels']:missing.append('no_literal')
        if circuit['matched'] is False:errors.append('timing')
        if circuit['matched'] is None:missing.append('untraced')
        destination=recipients(row,case,orders,consumers) if row['next_input'] is not None else {}
        if not errors and not missing:
            from .panel_permit_recipient import observe as confirm_contact
            for signal in row['levels']:
                if signal not in destination and (response:=confirm_contact(data,case,row,signal)):
                    destination[signal]=response
        if set(destination)!=set(row['levels']):missing.append('recipient')
        evidence.append(dict(**row,route=circuit,recipients=destination,missing=missing,errors=errors,
            matched=False if errors else None if missing else True))
    c=Counter(q['matched'] for q in evidence)
    summary=dict(events=len(groups),matched=c[True],unknown=c[None],failed=c[False],
        samples=sum(len(q['samples']) for q in evidence),
        input_only=sum(q['missed'] for q in archive),approval=False,literal_checks_retained=True)
    return dict(events=evidence,input_vectors=archive,summary=summary,receipt=digest([evidence,archive]))
