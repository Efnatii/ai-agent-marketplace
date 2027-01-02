"""Issue decisions and comparable deltas. A repeatable failure is still a failure."""
from collections import Counter
from .common import digest


def counts(b):
    summary=b['summary']
    data=b['results']
    failures=[t['id']for t in data.get('scenarios',[]) if t.get('passed') is not True]
    scenarios=summary.get('scenarios',len(data.get('scenarios',[])))
    recorded=summary.get('invalid_scenarios',len(failures))
    agree=recorded==len(failures) and scenarios==len(data.get('scenarios',[]))
    f=data.get('functions',[])
    def tally(key):
        if not f or any(key not in q.get('chain',{}) for q in f):return None
        return sum(q['chain'][key]is True for q in f)
    c=summary.get('conduction',{})
    scoped={}
    if summary.get('operating_scope') and summary.get('service_effects'):
        scoped['nominal_observations']=summary['service_effects']
    return dict(**scoped,functions=len(f),complete=tally('complete'),calculated=tally('calculated'),
        approved=tally('approved'),reviewable=tally('ready_for_review'),
        unassigned=summary.get('contact_limits',{}).get('pins_unassigned'),
        scenarios=scenarios,invalid_scenarios=recorded,passed_scenarios=scenarios-recorded if agree else None,
        first_invalid=failures[:12],counters_match=agree,
        conduction=dict(checked=c.get('checked'),agree=c.get('agree'),violations=c.get('violations')),
        active_failures=sum(t.get('passed')is False and not t.get('retired')for t in data.get('contract_results',[])))


def missed_samples(data):
    """References into the actual branch, never reinterpret an older trace."""
    motion=data.get('service_motion',{})
    for key in ('cases','paths'):
        for i,q in enumerate(motion.get(key,())):
            for j,x in enumerate(q.get('missed',())):
                yield dict(x,address=f'service_motion.{key}[{i}].missed[{j}]',
                    period=q['id'] if key=='cases' else 'link.'+str(i),
                    role=('powered' if q.get('field') else 'input') if key=='cases' else 'chain')


def issue(b,metrics=None):
    """First address is reproducible and links to the original, not a free-form judgement."""
    data=b['results']
    s=b['summary']
    release=s.get('release',{})
    c=metrics if metrics is not None else counts(b)
    def first():
        if not c['counters_match']:return 'summary.invalid_scenarios'
        if c['first_invalid']:return 'scenarios.'+c['first_invalid'][0]
        for group in ('properties','bench','contract_results','sections','wire_proof','findings'):
            for q in data.get(group,[]):
                if q.get('retired') or (group=='contract_results' and q.get('use')!='condition'):continue
                if q.get('passed')is False or q.get('level')=='counterexample':
                    key=q.get('id') or q.get('signal') or q.get('output') or q.get('duty') or q.get('pole')
                    return group+('.'+str(key)if key is not None else '')
        if s.get('screening',{}).get('blocked'):return 'screening.'+s['screening']['blocked'][0]
        if s.get('passed') is False and data.get('operating_scope'):
            # Check the primary record, not just a count in the summary.
            service=data.get('service_response',{})
            for i,r in enumerate(service.get('orders',())):
                if r.get('required') and r['matched'] is not True:return f'service_response.orders[{i}]'
            if service.get('summary',{}).get('unobserved'):return 'service_response.summary.unobserved'
            for i,r in enumerate(service.get('spans',())):
                if r['matched'] is False:return f'service_response.spans[{i}]'
            sample=next(missed_samples(data),None)
            if sample:return sample['address']
            for i,q in enumerate(data.get('service_implications',{}).get('rows',())):
                for side in ('reference','actual'):
                    if q.get(side,{}).get('status') in ('mismatch','unresolved'):
                        return f'service_implications.rows[{i}].{side}'
            if data.get('service_energy',{}).get('windows'):return 'service_energy.windows[0]'
        if s.get('passed') is False:return 'summary.release'
        for v in data.get('functions',[]):
            if not v.get('chain',{}).get('ready_for_review'):
                return 'functions.'+v['signal']
        return 'external_approval'
    addr=first()
    verdict=release.get('decision','failed' if not s.get('passed') else 'model_only')
    if not c['counters_match']:verdict='invalid_counts'
    elif c['invalid_scenarios'] or s.get('passed') is False:verdict='failed'
    sample=next(missed_samples(data),None) if addr.startswith('service_motion.') else None
    info={'missed_sample':sample} if sample else {}
    caption=addr
    if sample and sample.get('expr') and sample.get('t') is not None:
        when=str(sample['t'])
        later=sample.get('next_true')
        observed='совпало в '+str(later)+' мс' if later is not None else 'совпадения в этом интервале нет'
        caption=f"{sample['period']} · в {when} мс не выполнено {sample['expr']} · {observed} · {addr}"
    return dict(**info,headline='Выпуск запрещён · '+caption,decision=verdict,address=addr,
                model_passed=bool(s.get('passed')and c['counters_match']and not c['invalid_scenarios']),
                manufacturing=False,physical_approval=False)


def difference(before,after):
    a=counts(before)
    b=counts(after)
    changes=[]
    for key in ('complete','calculated','reviewable','unassigned','invalid_scenarios','active_failures'):
        if a.get(key) is None or b.get(key)is None:continue
        advance=(b[key]-a[key])*(-1 if key in ('unassigned','invalid_scenarios','active_failures')else 1)
        if advance:
            changes.append(dict(metric=key,before=a[key],after=b[key],gain=advance,loss=advance<0))
    def groups(t):
        return {q['signal']:q['chain'] for q in t['results'].get('functions',[]) if 'chain'in q}
    left,right=groups(before),groups(after)
    impact=[]
    for k in sorted(left.keys()|right.keys()):
        old=left.get(k,{})
        now=right.get(k,{})
        lost=[f for f in ('complete','ready_for_review','calculated') if old.get(f) and not now.get(f)]
        gained=[f for f in ('complete','ready_for_review','calculated') if now.get(f)and not old.get(f)]
        if not (lost or gained):continue
        impact.append(dict(signal=k,lost=lost,gained=gained,removed=k not in right,added=k not in left,
            added_gaps=sorted(set(now.get('gaps',[]))-set(old.get('gaps',[]))),
            remaining=now.get('own',[]),execution=now.get('execution',[]),
            diagnostic=now.get('diagnostic',[]),previous=old.get('own',[])))
    impact.sort(key=lambda t:(not t['lost'],t['signal']))
    return dict(before=before['build'],after=after['build'],same_engine=before['engine']==after['engine'],
        differences=changes,regression=any(c['loss'] for c in changes) or any(t['lost']for t in impact),
        lost=[t['signal']for t in impact if 'complete'in t['lost']],
        gained=[t['signal']for t in impact if 'complete'in t['gained']],functions=impact)


def equipment(before,after):
    def group(b):
        demand=b['results'].get('input_demand',[])
        def short(t):
            row={k:t.get(k)for k in ('demand','fits','groups','physical_demand','mechanism','verified')}
            # Earlier snapshots stored signal order here. Use the individual
            # contact forms only when the complete original evidence is present.
            uses=t.get('uses',[])
            if t.get('transport')=='protocol':
                row['physical_demand']=None
            elif uses and len(uses)==t.get('groups') and all(u.get('mechanical') for u in uses):
                row['physical_demand']=dict(Counter(u['mechanical'] for u in uses))
            return row
        return {r['signal']:short(r)for r in demand}
    a,b=group(before),group(after)
    return [dict(signal=k,before=a.get(k),after=b.get(k),changed=a.get(k)!=b.get(k),
                 repeat_required=a.get(k)!=b.get(k))
            for k in sorted(a.keys()|b.keys())]


def contracts(before,after):
    """Separate an accepted comparison from raw drift and distinguish diagnostic gains."""
    a,b=(r['results'].get('contract_results',[]) for r in (before,after))
    old={x['id']:x for x in a}
    new={x['id']:x for x in b}
    def spec(b):
        it=b['editor']['intent']
        return {x['id']:digest(x) for x in it.get('contracts',[])}
    left,right=spec(before),spec(after)
    same_engine=before['engine']==after['engine']
    rows=[]
    for key in sorted(old.keys()|new.keys()):
        l,r=old.get(key,{}),new.get(key,{})
        x,y=l.get('passed'),r.get('passed')
        comparable=bool(l and r and left.get(key) and left.get(key)==right.get(key)
                        and not l.get('retired') and not r.get('retired')
                        and l.get('source_digest')==r.get('source_digest'))
        if not l:state='added'
        elif not r:state='removed'
        elif not comparable:state='changed_basis'
        elif y is True and x is False:state='recovered'
        elif x is True and y is not True:state='lost'
        elif x is False and y is False:state='still_failed'
        elif x is not True and y is True:state='new_evidence'
        elif y is False:state='new_failure'
        elif y is None:state='open'
        else:state='stable'
        rows.append(dict(id=key,state=state,before=x,after=y,same_criterion=comparable,
            verified_recovery=state=='recovered' and same_engine,ref=(r or l)['ref'],
            same_result=bool(l and r and l.get('result')==r.get('result')),
            old_key=left.get(key),key=right.get(key),use=(r or l).get('use'),
            purpose=after['editor']['intent'].get('test_objectives',{}).get(key)))
    return dict(counts=dict(Counter(x['state']for x in rows)),same_criterion=sum(x['same_criterion']for x in rows),
                same_engine=same_engine,verified_recovery=sum(x['verified_recovery']for x in rows),
                positive_gains=sum(x['state']in ('new_evidence','recovered')for x in rows),items=rows)


def prior(db,b,since=None):
    from . import storage as st
    from .common import ensure
    if since is None:
        row=db.execute('SELECT max(id) FROM build WHERE id<?',(b['build'],)).fetchone()
        since=row[0]
    if since is None:return None
    ensure(since<b['build'],'Выберите более раннюю сборку')
    return st.build(db,build_id=since,selective=True)


def alert(name,b):
    from . import storage as st
    with st.opened(name) as conn:
        old=prior(conn,b)
        if not old:return dict(before=None,after=b['build'],regression=None)
        delta=difference(old,b)
        rows=delta.pop('functions')
        delta['first']=next((q for q in rows if q['lost']),None)
        delta.update(old_engine=old['engine'],engine=b['engine'])
        return delta
