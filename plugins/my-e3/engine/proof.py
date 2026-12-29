"""Evidence tied to atomic accepted requirements, separate from preferences."""
from __future__ import annotations
from . import device_checks


def checks(m,facts,bands,timers,circuit=None,checked=None,precheck=None):
    report={}
    hardware=circuit and circuit.get('net')
    selected=bool(hardware and checked)
    formal={q['ref']:q for q in facts['checks']}
    for key,r in m['active'].items():
        rule=r['check']
        kind=rule['kind']
        witness={}
        good=None
        area=m['bindings'][key]
        if kind in ('inputs','selector'):
            states={n:sorted({t['inputs'][n] for t in facts['rows']})for n in rule['signals']}
            witness=dict(states=states,rows=facts['count'])
            good=all(len(bits)==2 for bits in states.values())
            if kind=='selector':
                good=good and all(sum(row['inputs'][s]for s in states)==1 for row in facts['rows'])
        elif kind=='analog' and rule['signal'] in bands:
            x=bands[rule['signal']]
            good=None if x['ok'] else False
            witness=dict(count=len(x['variants']),valid=x['valid'],picked=x.get('pick'),tests=len(x.get('paths',[])))
            if selected:
                observed=checked['analog']['channels'][rule['signal']]
                good=x['ok'] and observed['ok']
                witness.update(routes=observed['tests'],checks=observed.get('checks',0),
                               consumers=observed.get('consumers',[]),errors=observed['issues'])
        elif kind in ('pulse','analog') and precheck:
            found=[v for v in precheck.get('conflicts',[]) if v.get('ref')==key]
            if found:
                good=False
                group='timer_windows' if kind=='pulse' else 'sensor_windows'
                witness=dict(source='necessary_conditions',condition=precheck[group][rule.get('output') or rule['signal']])
        elif kind=='review':
            witness=dict(text='Критерий требует внешнего подтверждения или явной замены проверяемым условием')
        elif kind=='citation':
            continue
        elif kind=='pulse' and rule['output'] in timers:
            result=timers[rule['output']]
            win=result['selected']
            witness=dict(selected=win['key'],margin=win['margin'],modes=win['mask'],failures=win['cause'])
            if not result['ok']:
                good=False
            elif selected:
                starts=[phase['starts'].get(rule['output'],0) for phase in checked['matrix']['modes']]
                witness.update(starts=starts)
                good=all(starts) and checked['matrix']['ok'] and checked['waves']['ok']
        elif kind in ('function','guard','mutex'):
            verdict=formal[key]
            witness.update(formal=verdict)
            if not verdict['ok']:
                good=False
            elif selected:
                cont=checked['continuity']
                if kind=='guard':
                    group=cont['guards'][key]
                    witness.update(group)
                    good=group['violations']==0 and group['cases']>0
                elif kind=='mutex':
                    states=[row['outputs'] for row in cont['normal']]
                    example=next((i for i,q in enumerate(states) if sum(q[v] for v in rule['outputs'])>1),None)
                    witness.update(steady=len(states),example=example)
                    good=example is None
                else:
                    out=rule['output']
                    evidence=checked['pins']['outputs'][out]
                    marks=[q['outputs'][out]==z['expected'][out] for q,z in zip(cont['normal'],facts['rows'],strict=True)]
                    witness.update(pins=evidence,rows=len(marks),contacts=[q['id']for q in hardware['contacts']if q['owner']==out])
                    local=checked['units']['by_name'][out]
                    witness.update(bench=local)
                    good=local['ok'] and evidence['ok'] and all(marks)
                    dynamic=checked['transfers']
                    witness['transitions']=dynamic['count']
                    witness['transition_errors']=dynamic.get('failures_by',{}).get(out,0)
                    faults=[t for t in checked['waves']['issues']if t.get('output')==out and t['reason']=='transient']
                    if witness['transition_errors'] or faults:
                        good=False
                    elif good and dynamic['state']!='complete':
                        good=None
        elif kind=='separation' and selected:
            stage=checked['separation']
            if stage['complete']:
                witness=stage['rules'][key]
                if witness['losses'] or witness['drift'] or witness['pulses']:
                    good=False
                elif not witness['untested'] and not witness['invalid'] and witness['probes']:
                    good=True
        elif kind=='supply' and precheck:
            found=[v for v in precheck['conflicts'] if v.get('ref')==key]
            good=False if found else None
            witness=dict(issues=len(found),bounds=found,minimum_width=precheck['minimum_width'],
                         minimum_peak=precheck['minimum_peak'],source='necessary_conditions')
        elif kind=='supply' and selected:
            x=checked['dc']
            witness=dict(points=x['points'],issues=x['violations'],peak_error=x['peak_error'],
                         width=circuit['metrics']['width'],width_limit=rule['width_mm'])
            good=bool(x['ok'] and witness['width']<=rule['width_mm']+1.e-7)
            transfer=checked['transfers']
            dynamic=transfer.get('switching')
            if dynamic:
                witness['switching']={a:dynamic[a] for a in ('ok','frames','points','peak','peak_error','violating')}
                good=good and dynamic['ok']
            guard=checked['separation'].get('supply')
            if guard:
                witness['bound']={k:v for k,v in guard.items()if k not in ('experiment','probe_issues')}
                if guard['status']=='failed':good=False
                if good and guard['status']=='open':good=None
            if good and (not dynamic or transfer['state']!='complete' or not checked['waves']['full_corners']):
                good=None
        elif kind=='equipment':
            good,witness=device_checks.check(rule,m,checked if selected else None,timers)
            if good is True and not selected:
                good=None
        elif kind=='hardware' and selected:
            dev={a:m['lib'][s['code']]['family'] for a,s in hardware['devices'].items() if s['drive']==rule['signal']}
            good=bool(dev) and all(x in rule['families'] for x in dev.values())
            if rule['separate']:
                good=good and all(len(hardware['devices'][d]['uses'])==1 for d in dev)
            witness=dict(assigned=dev,separate=rule['separate'])
        elif kind=='settle' and selected:
            worst=checked['waves']['worst'][rule['output']]
            witness=dict(measured=worst,limit=rule['max_ms'])
            good=worst is not None and worst[0]<=rule['max_ms']
        report[key]=dict(kind=kind,state='open' if good is None else 'passed' if good else 'failed',area=area,evidence=witness)
    for key,r in m['active'].items():
        c=r['check']
        if c['kind']=='citation':
            refs={k:report[k]['state']for k in c['rules']}
            state='failed' if 'failed' in refs.values()else 'open' if 'open' in refs.values()else 'passed'
            report[key]=dict(kind=c['kind'],state=state,area=m['bindings'][key],evidence=refs)
    return report


def ranking(m,candidates):
    order=m['options']['objectives']
    eligible=[q for q in candidates if q['state']=='passed' and not q.get('same_as')]
    def objective(q):
        return tuple(q['metrics'][k] for k in order)
    best=min(eligible,key=lambda q:(objective(q),q['warnings'],q['id']),default=None)
    for item in eligible:
        x=objective(item)
        item['dominated_by']=[q['id']for q in eligible if all(a<=b for a,b in zip(objective(q),x))
                              and any(a<b for a,b in zip(objective(q),x))]
    return best
