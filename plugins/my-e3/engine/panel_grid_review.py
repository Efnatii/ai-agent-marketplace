"""Trace each clipped demand to the actual settings and the resulting phase currents.

An instruction about one operating point never changes an electrical limit.
Physical acknowledgement belongs to the receiver and cannot be inferred from
a calculation, a simulated acknowledgement or the owner's scope decision.
"""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
from itertools import product

from .common import ensure,integer,number,string
from .formula import parse,names

SHAPES={
    'grid_assignment':(('decision','owner','family','mode','grid','profile','one_a','line','pole',
                        'current_a','limit_a'),()),
    'charge_exchange':(('case','feedback','sensors','test_ms','after_ms'),())
}


def validate(q,model):
    ensure(q.get('use','diagnostic')=='diagnostic','Разбор границы не отменяет проверку рабочего режима')
    if q['kind']=='grid_assignment':
        for k in ('decision','owner','family','mode','grid','profile','line'):string(q[k],180)
        ensure(q['pole']in ('L1','L2','L3','N'),'Укажите фазу либо нейтраль')
        number(q['one_a'],0,1e6)
        number(q['limit_a'],1e-6,1e6)
        number(q['current_a'],q['limit_a'],1e7)
        ensure(q['current_a']>q['limit_a'],'Нужна точная точка с превышением')
        return
    string(q['feedback'],80);string(q['case'],180)
    taps=q['sensors']
    ensure(type(taps)is list and 0<len(taps)<=24,'Укажите входы измерения')
    for s in taps:string(s,80)
    ensure(len(taps)==len(set(taps)) and q['feedback'] not in taps,'Нужны разные входы контроля и квитанции')
    t=integer(q['test_ms'],0)
    integer(q['after_ms'],t+1)
    if model is None:return
    ensure('BALANCER'in model['measures'],'Укажите правило выдачи двух заданий')
    p=model['measures']['BALANCER']['values']
    ensure(set(taps+[q['feedback']])<=set(model['inputs']),'Ожидаются входы измерения и квитанции')
    ensure(q['case'] in model['scenarios'],'Отсутствует опыт с потерей подтверждения')
    s=model['scenarios'][q['case']]
    ensure(not s.get('field'),'Для проверки квитанции нужен сценарий с явной подачей входов')
    finish=max([s.get('duration',0)]+[v['t'] for v in s['steps']]+[v.get('until',v['t']) for v in s['expect']])
    ensure(q['after_ms']<=finish,'Проверка квитанции вне интервала наблюдения')
    ensure(set(p[k] for k in ('PERMIT1','PERMIT2','CUT'))<=set(model['logic']),'Нет выходных функций ограничения')
    for k in ('PERMIT1','PERMIT2'):
        cone=upstream(model,p[k])
        ensure({q['feedback'],p['SENSOR'],*taps}<=cone,'Обратная связь или данные измерений не влияют на '+p[k])


def upstream(model,n):
    todo=[n]
    seen=set()
    while todo:
        key=todo.pop()
        if key in seen:continue
        seen.add(key)
        rule=model['logic'].get(key,{})
        if rule.get('supply'):todo.append(rule['supply'])
        for part in ('expr','required','admit','trigger','reset','enable'):
            if isinstance(rule.get(part),str):todo.extend(names(parse(rule[part])))
    return seen


def resolve_assignment(q,it,data):
    decision=next((x for x in it.get('decisions',()) if x['id']==q['decision'] and x['target']==q['ref']),None)
    prefix='sized_' if data.get('sized_electrical') else ''
    src=prefix+'electrical'
    rows=data.get(src,[])
    primary={s['family']for s in data.get(prefix+'summary' if prefix else 'loading',()) if s['base']}
    expected=(q['family'],q['mode'],q['grid'],q['profile'],q['one_a'])
    found=[(i,r)for i,r in enumerate(rows) if point(r)==expected and not r['spare'] and r['allowed']]
    ref=dict(decision=q['decision'],owner=q['owner'],source=src,point=list(expected),
        state=decision['state'] if decision else 'missing',expected_a=q['current_a'],limit_a=q['limit_a'],
        line=q['line'],pole=q['pole'],changes_limit=False,accepted=False,assigned=False,
        text=decision.get('text') if decision else None,scope=decision.get('scope') if decision else None)
    if len(found)!=1 or len(primary)!=1 or q['family'] not in primary:
        return None,dict(ref,reason='missing_or_ambiguous',matches=0,candidates=len(found))
    index,r=found[0]
    # The reference may give the measured peak only to the nearest 0.01 A.
    same=(r['line']==q['line'] and r['pole']==q['pole'] and r['limit_a']==q['limit_a'] and
          abs(Decimal(str(q['current_a']))-Decimal(str(r['current_a'])))<=Decimal('0.005') and not r['passed'])
    ref.update(index=index,observed_a=r['current_a'],margin_a=r['delta'],matches=int(same))
    if not same:return None,dict(ref,reason='point_changed')
    if not decision or decision['state']!='accepted':
        return None,dict(ref,reason='pending_owner' if decision and decision['state']=='pending' else 'no_assignment')
    return True,dict(ref,assigned=True,reason='scope_only')


def snapshot(trace,t,ids):
    state={s:False for s in ids}
    for r in trace:
        if r['t']>t:break
        state.update((s,bool(v)) for s,v in r['delta'].items()if s in state)
    return state


def exchange(q,m,d):
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    cfg=m['measures']['BALANCER']['values']
    keys=[cfg[k] for k in ('PERMIT1','PERMIT2','CUT')]
    rx=q['feedback']
    watched=[*q['sensors'],cfg['SENSOR'],rx,*keys]
    base=m['scenarios'][q['case']]
    prefix='sized_'if d.get('sized_dispatch') else ''
    def addresses(k,side):
        return [dict(id=e['id'],owner=e.get('owner'),name=e.get('title'),confirmed=e.get('confirmed',False),
                     medium=e.get('medium'))for e in m.get('external',{}).values()
                if e.get('expression')==k and e['direction']==side]
    path=[dict(signal=s,source=m['inputs'][s].get('source'),state=m['inputs'][s].get('state'),
               interfaces=addresses(s,'in'))for s in watched[:-3]]
    send=[dict(signal=s,expression=m['logic'][s]['expr'],interfaces=addresses(s,'out'))for s in keys]
    report=dict(case=q['case'],feedback=rx,inputs=path,outputs=send,headroom=cfg['SENSOR'],samples=[],
                test_ms=q['test_ms'],after_ms=q['after_ms'],step=cfg.get('STEP'),physical_ack=None,
                proof_of_receipt=False,measured_current_a=None,external_receiver_approval=False)
    if not d.get('wire_contacts') or not d.get(prefix+'dispatch'):
        return None,dict(report,reason='missing_plant')
    setup=[e['t']for e in base['steps']if e['set'].get(rx)is True]
    sensor=[e['t']for e in base['steps']if e['set'].get(cfg['SENSOR'])is True]
    report.update(first_assertion_ms=min(setup,default=None),first_budget_ms=min(sensor,default=None),
        independent_handshake=None,concurrent_start=bool(setup and sensor and min(setup)==min(sensor)))
    def replay(case):
        ctrl={k:d[k] for k in ('receivers','contacts','actions')}
        ctrl.update(_compiled=Compiled(m,d),_probes=[q['test_ms'],q['after_ms']])
        return simulate(m,ctrl,case)
    # First replay with the actual retained scenario, then suppress only
    # primary stimuli. Never overwrite the calculated enable or measured result.
    violations=set()
    valid=True
    for suppressed in [None,rx,*q['sensors']]:
        trial=deepcopy(base)
        if suppressed:
            for e in trial['steps']:
                if suppressed in e['set'] or e['t']==0:e['set'][suppressed]=False
        actual=replay(trial)
        for t in (q['test_ms'],q['after_ms']):
            state=snapshot(actual['trace'],t,watched)
            active=t==q['test_ms'] and not suppressed
            expect=[bool(active),bool(active),not active]
            if not suppressed and state[rx]!=active:valid=False
            wrong=[k for k,v in zip(keys,expect) if state[k]!=v]
            violations.update(wrong)
            report['samples'].append(dict(suppressed=suppressed,t=t,state=state,
                expected=dict(zip(keys,expect)),violations=wrong,ack_input=state[rx],model_ok=not wrong))
    report.update(violations=sorted(violations),valid_excitation=valid,
        reason='invalid_excitation' if not valid else 'response' if violations else 'receiver_pending',
        computed=not violations if valid else None)
    return (False if violations and valid else None),report


def point(row):
    return row['family'],row['mode'],row['area'],row['profile'],row['unit']


def power_sample(row,index):
    return dict(index=index,**{k:row[k] for k in ('unit','line','pole','current_a','limit_a','delta','exceeded','passed','ratio') if k in row})


def spot_checks(power,energy,dispatch=None):
    """Use the scalar topology and a bounded search at the offending pole.

    The scalar and batch evaluations share load physics. The bounded search is
    an independent numerical cross-check, not an enclosure of the continuum.
    """
    import numpy as np
    from scipy.optimize import minimize_scalar
    fam={r['family'] for r in energy['loading'] if r['base']}
    rows=energy['electrical']
    cases={i for i,v in enumerate(rows) if v['family'] in fam and not v['spare']
           and v['allowed'] and not v['passed']}
    origins={point(rows[i])[:-1] for i in cases}
    for cmd in dispatch or ():
        if (cmd['point'] is not None and all(cmd['permit']) and
            (cmd['family'],cmd['mode'],cmd['grid'],cmd['profile'])in origins):
            cases.add(cmd['point'])
    if not cases:return []
    x=power
    grid={q.label:q for q in x.grids}
    modes={(f.label,c.CODE):(f,c) for f,c in x.hvac}
    loads={p.CODE:p for p in x.profiles}
    lo,hi=x.p.ULOW,x.p.UHIGH
    pivots=[1000*q['kw']/(x.p.SOCKET_A*x.p.V*q['factor']) for q in (x.load('SOCK1'),x.load('SOCK2'))]
    bounds=sorted({lo,hi,*[p for p in pivots if lo<p<hi]})
    probes=[]
    for i in sorted(cases):
        sample=rows[i]
        f,z=modes[sample['family'],sample['mode']]
        g=grid[sample['area']]
        r=loads[sample['profile']]
        target=x.refs.index(sample['line'])
        pole=x.cnames.index(sample['pole'])
        def read(u,share):
            a=x.single(u,f,z,g,r,2*sample['unit'],share)[target,pole]
            return float(np.hypot(np.hypot(a[0],a[1]),a[2]))
        points=[]
        success=True
        for share in (0.,1.):
            for u in bounds:points.append((read(u,share),u,share))
            for a,b in zip(bounds,bounds[1:]):
                result=minimize_scalar(lambda t:-read(t,share),bounds=(a,b),method='bounded',options={'xatol':1.e-10})
                success=success and result.success
                points.append((-result.fun,float(result.x),share))
        high,at,part=max(points)
        delta=high-sample['current_a']
        probes.append(dict(index=i,line=sample['line'],pole=sample['pole'],estimate_a=round(float(high),9),
             ratio=round(float(at),8),voltage_v=round(float(at*x.p.V),5),portion=part,delta_a=round(float(delta),9),
             recorded_a=sample['current_a'],tolerance_a=1.e-5,converged=bool(success),
             agrees=bool(success and abs(delta)<=1.e-5),field_measurement=False))
    return probes


def _effects(before,after,meta):
    if after is None:return []
    effects=[]
    for j,key in enumerate(meta.get('refs',())):
        previous=before['peak'][j]
        now=after['peak'][j]
        exceeded=key in before['exceeded']
        if not exceeded and key not in after['exceeded']:continue
        effects.append(dict(line=key,was_a=previous,now_a=now,change_a=round(now-previous,6),
                    before_over=exceeded,after_over=key in after['exceeded'],
                    phases_before=before['phases'][j],phases_after=after['phases'][j],
                    limit_a=meta['limits'][j],neutral_a=meta['neutral'][j]))
    return effects


def analyse(m,d,checks):
    prefix='sized_' if d.get('sized_electrical') else ''
    src=prefix+'electrical'
    matrix=d.get(src,[])
    if not matrix:return {}
    meta=d.get(prefix+'meta' if prefix else 'electric_meta',{})
    links=d.get(prefix+'dispatch',[])
    family_rows=d.get(prefix+'summary' if prefix else 'loading',[])
    owners=defaultdict(list)
    exchanges=[]
    for t in checks:
        if t['retired']:continue
        r=t['result']
        if t['kind']=='grid_assignment' and r.get('matches')==1:
            owners[r['index']].append(dict(r,contract=t['id']))
        if t['kind']=='charge_exchange':exchanges.append(dict(r,contract=t['id'],ref=t['ref']))
    indices=defaultdict(list)
    for i,r in enumerate(matrix):indices[point(r)[:-1]+(Decimal(str(r['unit'])),)].append(i)
    commands=defaultdict(list)
    for j,q in enumerate(links):
        group=(q['family'],q['mode'],q['grid'],q['profile'])
        wanted=group+(sum(Decimal(str(x)) for x in q['request'])/2,)
        hits=indices.get(wanted,[])
        address=hits[0] if len(hits)==1 else None
        matched=address is not None and address==q.get('point')
        commands[group].append(dict(index=j,permit=q['permit'],requested=q['request'],cap=q['cap'],
            command_ok=q.get('command_ok'),power_ok=q.get('power_ok') if matched else None,
            combined_ok=q.get('combined_ok') if matched else None,point=address if matched else None,
            exact=matched,physical_ack=None))
    views=[]
    families=[]
    masks=set(product((False,True),repeat=2))
    for f in family_rows:
        label=f['family']
        family_points=[(i,s) for i,s in enumerate(matrix) if s['family']==label and not s['spare']]
        permitted=[(i,r)for i,r in family_points if r['allowed'] and not r['passed']]
        basis=[v for v in m.get('modes',{}).values() if v['category']=='duty'and v['title']==label]
        after_seen=set()
        incomplete=0
        points={point(r)[:-1] for _,r in family_points}
        for key in points:
            cmds=commands.get(key,[])
            if len(cmds)!=4 or {tuple(c['permit'])for c in cmds}!=masks or not all(c['exact'] for c in cmds):
                incomplete+=1
            after_seen.update(c['point'] for c in cmds if c['power_ok']is False and c['point']is not None)
        for index,row in permitted:
            key=point(row)[:-1]
            cmds=commands.get(key,[])
            all_on=[c for c in cmds if all(c['permit'])]
            ordered=(len(cmds)==4 and {tuple(c['permit']) for c in cmds}==masks and all(c['exact'] for c in cmds))
            q=all_on[0] if ordered and len(all_on)==1 else None
            after=matrix[q['point']] if q is not None else None
            changed=_effects(row,after,meta)
            assignments=owners.get(index,[])
            linked=[c for c in cmds if c['point']==index]
            views.append(dict(source=src,index=index,key=list(point(row)),family=label,base=f['base'],mode=row['mode'],
                grid=row['area'],profile=row['profile'],original=power_sample(row,index),
                ordered=ordered,issued=q,actual=power_sample(after,q['point']) if after else None,
                recovered=[e['line'] for e in changed if e['before_over'] and not e['after_over']],
                remaining=after['exceeded'] if after else None,changes=changed,
                attempts=cmds,commands_here=[t['index']for t in linked],
                applied_here=bool(linked),scope=assignments,decision_conflict=len(assignments)>1,
                external_approval=False,further_limiting_possible=None if not q else sum(q['requested'])>0))
        act=[x for x in d.get('operating_limits',[]) if x['family']==label]
        families.append(dict(family=label,base=f['base'],input_ids=[v['id']for v in basis],
            source_refs=sorted({r for v in basis for r in v.get('refs',[])}),
            parameters=basis[0]['values'] if len(basis)==1 else {},total=f['total'],without_spare=len(family_points),
            failures={x['regime']:x['failed']for x in act},operating=len(points),incomplete=incomplete,
            actual_failures=len(after_seen),indices=sorted(after_seen),separate=True))
    samples={x['index']:x for x in d.get(prefix+'scalar_checks',[])}
    for view in views:
        view['reference_before']=samples.get(view['index'])
        view['reference_after']=samples.get(view['actual']['index']) if view['actual'] else None
    by_index={r['index']:r for r in views}
    for obs in d.get('electrical_observations',[]):
        if obs['source']!=src or obs['index'] not in by_index:continue
        view=by_index[obs['index']]
        view['checks']=obs['checks']
        obs.update(key=view['key'],commands=view['commands_here'],owners=view['scope'])
    main=[f for f in families if f['base']]
    cases=[x for x in views if x['base']]
    core=[x for x in cases if x['applied_here']]
    return dict(dispatch_effects=views,operating_families=families,charge_interfaces=exchanges,
      grid_response=dict(source=src,primary=len(main),families=len(families),commands=len(links),
            invalid_commands=sum(q.get('command_ok') is False for q in links),permitted=len(cases),working=sum(bool(q.get('working'))for q in links),
            after=len(core),incomplete=sum(f['incomplete']for f in main),residuals=[v['index'] for v in core],
            scalar_checks=len(samples),scalar_errors=sum(not x['agrees']for x in samples.values()),
            open_assignments=sum(not any(z.get('assigned') for z in x['scope'])for x in core),
            unknown_owner=sum(not x['scope']for x in core),receiver_confirmed=False))
