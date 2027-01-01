"""Derive an omitted request from a valid, momentary external button press.

Keep original expectations, command priority and installed configuration
unchanged. A changed observation in this negative control is diagnostic.
"""
from collections import defaultdict

from .common import digest
from .panel_association import exclusions
from .panel_control import body,parse
from .panel_histories import _first_fault
from .panel_reach import _change
from .panel_sequence import simulate


def plans(m,g):
    from .panel_witness import _affects
    out=defaultdict(set)
    rules=m['logic']
    work=[]
    for index,edge in enumerate(g['joins']):
        u,v=edge['source'],edge['sink']
        if edge['demonstrated'] or edge.get('induction_barrier') or edge['status'] not in ('candidate','history'):continue
        if edge.get('coherent',{}).get('result')=='unsat':continue
        q=rules.get(u,{})
        if q.get('behavior') not in ('hold','edge','latch'):continue
        cmd=q['expr']
        if m['inputs'].get(cmd,{}).get('kind')!='button' or q.get('intent',cmd)!=cmd:continue
        dst=rules[v]
        terms=[body(v,dst)]+[parse(dst[k]) for k in ('expr','reset')if k in dst]
        work.append((index,u,cmd,terms))
    if not work:return out
    limits=list(exclusions(m))
    for rec in g['scenarios']:
        if rec.get('faults') or rec.get('uncertain') or not rec['passed'] or rec.get('equivalents') is not True:continue
        q=m['scenarios'].get(rec['id'])
        if not q or 'field'in q or rec.get('plant_events'):continue
        times={h['t']:h['set']for h in q['steps']}
        state={k:False for k in [*rules,*m['inputs']]}
        start={};stop=_first_fault(rec,limits)
        for step in rec['trace']:
            t=step['t'];delta=step['delta']
            if stop is not None and t>=stop:break
            state.update(delta)
            for i,u,cmd,terms in work:
                if u in delta:
                    start.pop(i,None)
                    if t>0 and state[u] and delta.get(cmd) and times.get(t,{}).get(cmd) is True:
                        start[i]=t
                if i in start and t>start[i] and times.get(t,{}).get(cmd) is True:
                    start.pop(i,None)
                if i in start and t>start[i] and not state[cmd] and _affects(u,state,terms):
                    out[rec['id'],start[i],cmd].add(i)
    return out


def evaluate(m,g,ctrl,cap):
    from .panel_witness import _compare
    edges=g['joins']
    queue=plans(m,g) if cap else {}
    by={q['id']:q for q in g['scenarios']}
    limits=list(exclusions(m))
    done=set();records=[];seen=set()
    for key in sorted(queue,key=lambda k:(-len(queue[k]),len(by[k[0]]['trace']),k)):
        if len(records)>=cap:break
        indices=sorted(queue[key]-seen)
        if not indices:continue
        seen.update(indices)
        origin,at,button=key
        stored=by[origin]
        test=_change(m['scenarios'][origin],button,at,False)
        alt=simulate(m,ctrl,test)
        safe=alt['equivalents'] and not alt.get('uncertain')
        stops=[t for trace in (stored,alt) if (t:=_first_fault(trace,limits))is not None]
        changes=_compare(stored,alt,[(i,edges[i])for i in indices],button,at)if safe else {}
        valid={k:r for k,r in changes.items()if (not stops or r['observed_at']<min(stops))}
        for i,hit in valid.items():
            hit.pop('shifted_ms',None)
            hit.update(record=len(records),signal=button,at=at,case=origin,approval=False,
                       scope='В контрольном опыте пропустили нажатие. Остальные входы функции '
                             'совпадают до первого различия выхода включительно.')
            edge=edges[i]
            edge.update(omitted_request=hit,demonstrated=True,status='omitted_request',prior_status=edge['status'])
            done.add(i)
        records.append(dict(origin=origin,input=button,at_ms=at,requested=False,targets=indices,
            reached=sorted(valid),comparable=safe,unchanged_expectation=alt['passed'],
            request_digest=digest(test['steps']),trace_digest=digest(alt['trace']),
            first_failed=next((row for row in alt['checks'] if not row['passed']),None),
            first_conflict=min(stops)if stops else None,approval=False))
    return dict(trials=records,budget=cap,targets=len(seen),confirmed=len(done),
        mismatches=sum(not r['comparable'] for r in records),
        scope='Пропуск целого нажатия во втором опыте. Проверено влияние запроса в модели, исходная приёмка сохранена.')
