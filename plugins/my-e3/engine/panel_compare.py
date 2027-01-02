"""Model progress across immutable releases, not counters of executions."""
from collections import defaultdict
from .common import digest,ensure
from . import storage as st
from .panel_project import affected
from .panel_jobs import core_key


def history(name,latest,engine,limit=2):
    with st.opened(name) as db:
        return [st.build(db,build_id=x['id'],selective=True)
                for x in db.execute('SELECT id FROM build WHERE engine=? AND id<=? ORDER BY id DESC LIMIT ?',
                                    (engine,latest,limit))]


def operation(b):
    from .panel_retries import witness
    data=b['results']
    oks=set()
    failed={}
    pending=set()
    for section in ('properties','scenarios','contract_results'):
        for t in data.get(section,[]):
            if t.get('retired'):continue
            n=section+'.'+t['id']
            if t.get('passed') is None or t.get('observed')is False or t.get('feasible')in ('unknown','unsat'):pending.add(n)
            elif t['passed']:oks.add(n)
            else:
                first,key=witness(t,section)
                failed[n]=dict(first=first,witness=key,
                               refs=t.get('refs',[t.get('ref')]),signals=[])
    for t in data.get('findings',[]):
        if t['id'].startswith(('properties.','scenarios.','criterion.')):continue
        k='diagnosis.'+t['id']
        if t['level']in ('constraint','counterexample','conditional','diagnostic'):
            first,key=witness(t,'findings')
            failed[k]=dict(first=first,witness=key,refs=t['refs'],signals=t['signals'])
        else:pending.add(k)
    for t in data.get('timing_couplings',[]):
        k='diagnosis.delay.'+t['source']+'.'+t['sink']
        if t.get('verified') and k not in failed and k not in pending:oks.add(k)
    # Only the isolated local circuit can recover here. Receiver approval is independent.
    for row in data.get('service_pairs',{}).get('rows',()):
        k='diagnosis.service_pairs.'+row['id']
        if k in failed or k in pending:continue
        if (row.get('isolated') is True and row.get('contacts') and not row.get('issues')
            and row.get('supply')=='DRY' and row.get('source') and row.get('end') and
            row['source']!=row['end']):
            oks.add(k)
        else:pending.add(k)
    if 'service_implications' in data or 'service_motion' in data:
        from .panel_service_outcomes import attach
        attach(data,oks,failed,pending)
    return oks,failed,pending


def measured(b):
    """A merged observation can support many independently retractable claims."""
    rows=b['results'].get('contract_results',[])
    selected={}
    derived=retired=active=0
    for r in rows:
        if r.get('retired'):
            retired+=1
            continue
        if r['kind']=='function_trace' and r['result'].get('aspect')=='complete':
            derived+=1
            continue
        key=r.get('experiment') or r['id']
        active+=1
        selected.setdefault(key,set()).add(r.get('passed'))
    return dict(records=len(rows),retired=retired,derived=derived,shared=active-len(selected),
                distinct=len(selected),matched=sum(s=={True} for s in selected.values()),
                failed=sum(False in s for s in selected.values()),
                open=sum(False not in s and None in s for s in selected.values()))


def link_sets(data):
    logical={s['source']+' → '+s['sink'] for s in data.get('joins',[]) if s.get('demonstrated')}
    observed={s['source']+' → '+s['sink'] for s in data.get('service_links',{}).get('rows',())}
    return logical,observed


def confirmations(b):
    data=b['results']
    functions=data.get('functions',[])
    return dict(local={s['signal'] for s in functions if s['local']},qualified={s['signal']for s in functions if s['model_observed']},
             chain={s['signal']for s in functions if s.get('chain',{}).get('complete')},
             both={s['signal']for s in functions if len(s['checks'])==2},
             links=set.union(*link_sets(data)),
             requirements={s for s,t in b['proof'].items()if t.get('level')=='contract' and t.get('test_ok')})


def recovered_controls(first,last,absence):
    """Disappearance of a negative finding does not imply a repair.

    Check the actual source of every earlier shortage. Demand rows alone
    do not prove an installed contact. The same signal needs a real kit
    and unique assigned pairs at each point of use, including repeaters.
    This compares model allocations only, never approves a device.
    """
    from collections import Counter
    findings={'diagnosis.'+q['id']:q for q in first.get('findings',())
              if q.get('id') in ('overdrawn','controls')}
    keys=findings.keys()&set(absence)
    if not keys:return {}
    demand={r['signal']:r for r in last.get('input_demand',())}
    ops={r['signal']:r for r in last.get('operator_assemblies',())}
    ledger={}
    for r in last.get('group_usage',()):
        pair=(r['owner'],r['group'])
        if pair in ledger:return {}
        ledger[pair]=r
    def valid(n):
        r=demand.get(n,{})
        o=ops.get(n,{})
        if (r.get('fits') is not True or not r.get('uses') or not o.get('matched')
            or not o.get('terminals') or not o.get('kit') or o.get('actual')!=r['uses']
            or r.get('groups')!=len(r['uses']) or not o.get('owner')):return False
        slots={q['number']:q for q in o.get('slots',())}
        if len(slots)!=len(o.get('slots',())):return False
        seen=set()
        for u in r['uses']:
            serial=u['group']
            if serial in seen:return False
            seen.add(serial)
            contact=slots.get(serial,{})
            actual=ledger.get((o['owner'],serial),{})
            if (u.get('owner')!=o['owner'] or u.get('drive')!=n or not u.get('contacts')
                    or not actual.get('assigned') or not contact.get('article')
                    or any(u.get(k)!=actual.get(k) for k in
                    ('drive','contacts','pins','targets','mechanical','source','feeds'))):
                return False
            pins=contact.get('pins') or []
            if (not u.get('pins') or len(pins)<2 or not pins[0] or
                any(len(p)!=2 or p[0]!=pins[0] or not p[1] or p[1] not in pins[1:] for p in u['pins'])):
                return False
        return (sorted(seen)==o.get('assigned') and
                Counter(q['mechanical'] for q in r['uses'])==r.get('physical_demand'))
    results={}
    for key in sorted(keys):
        row=findings[key]
        names=sorted(set(row.get('signals',())))
        if not names or row.get('count')!=len(names):continue
        if not all(valid(n) for n in names):continue
        if any(r.get('fits') is False for r in demand.values()):continue
        if key=='diagnosis.controls' and any(not q.get('matched') for q in ops.values()):continue
        results[key]=[dict(signal=n,owner=ops[n]['owner'],groups=ops[n]['assigned'],
                           evidence=digest(demand[n]['uses']),physical_approval=False) for n in names]
    return results


def diff(first,last):
    def outline(t):
        return {k:t[k]for k in ('build','identity','at','revision','engine')}
    f=first['editor']['intent'];g=last['editor']['intent']
    a,b=confirmations(first),confirmations(last)
    ideal_a,events_a=link_sets(first['results'])
    ideal_b,events_b=link_sets(last['results'])
    old,fail,missing=operation(first)
    new,bad,waiting=operation(last)
    repairs=recovered_controls(first['results'],last['results'],fail.keys()-bad.keys()-waiting-new)
    new.update(repairs)
    a['checks']=old;b['checks']=new
    def delta(g,h):
        return dict(earlier=len(g),current=len(h),lost=sorted(g-h),gained=sorted(h-g),kept=len(g&h))
    comparable=first['engine']==last['engine']
    changed=changed_criteria(f,g)
    for k in fail.keys() & bad.keys():
        if fail[k].get('definition')!=bad[k].get('definition'):changed.add(k)
    def support(r):
        return {'diagnosis.delay.'+x['source']+'.'+x['sink']:set(x.get('cases',[]))
                for x in r['results'].get('timing_couplings',[])}
    p,q=support(first),support(last)
    changed.update(k for k in p.keys()&q.keys() if not p[k]<=q[k])
    common=fail.keys() & bad.keys()
    same={key for key in common if key not in changed and comparable and fail[key]==bad[key]}
    trace=affected(f,g)
    return dict(before=outline(first),after=outline(last),same_solver=comparable,
          same_register=digest(f['registry'])==digest(g['registry']),changed=trace,
          link_observations=dict(logical=delta(ideal_a,ideal_b),timed=delta(events_a,events_b),
                                 now_timed_only=sorted((ideal_a-ideal_b)&events_b)),
          confirmations={k:delta(a[k],b[k]) for k in a},issues=dict(repeated=sorted(common),
          assigned_controls=repairs,
          persistent=sorted(same),different_observation=sorted(common-same-changed) if comparable else [],
          changed_test=sorted(changed),changed_engine=not comparable,
          recovered=sorted((fail.keys() & new)-changed) if comparable else [],
          needs_comparison=sorted((fail.keys() & new) if not comparable else (fail.keys() & new & changed)),
          new=sorted(bad.keys()-fail.keys()),pending=sorted(waiting),
          no_longer_observed=sorted(fail.keys()-bad.keys()-new)),
          scope='Исправление требует того же критерия и проверяющего кода. Изменившееся наблюдение выделено отдельно.')


def changed_criteria(left,right):
    def identifiers(it):
        items={'contract_results.'+c['id']:digest(c)for c in it.get('contracts',[])}
        for m in it['modules']:
            for port in m.get('external',()):
                items['diagnosis.service_pairs.'+port['id']]=digest(port)
            for group in ('properties','scenarios'):
                for q in m.get(group,[]):
                    items[group+'.'+q['id']]=digest(q)
                    if group=='properties':
                        for side in ('reference','actual'):
                            items['nominal.'+side+'.'+q['id']]=digest(q)
                    else:
                        items['nominal.cases.'+q['id']]=digest(q)
        return items
    a,b=identifiers(left),identifiers(right)
    return {key for key in a.keys() & b.keys() if a[key]!=b[key]}


def stalled(name,b):
    # Evidence-only revisions are not retries of the physical design.
    series=[b]
    key=core_key(b['editor']['intent'],b['engine'])
    with st.opened(name) as db:
        for row in db.execute('SELECT id,rev FROM build WHERE engine=? AND id<? ORDER BY id DESC',(b['engine'],b['build'])):
            before=st.revision(db,row['rev'])['intent']
            if core_key(before,b['engine'])!=key:
                series.append(st.build(db,build_id=row['id'],selective=True))
                break
    if len(series)<2:return dict(previous=None,stops=[],attempts=len(series))
    last,older=series
    before,after=older['editor']['intent'],last['editor']['intent']
    earlier=operation(older)[1];now=operation(last)[1]
    result=diff(older,last)
    improvements=result['confirmations']['qualified']['gained']
    stops=[]
    for k in result['issues']['persistent']:
        prior=earlier[k]
        if set(prior['signals'])&set(improvements):continue
        stops.append(dict(id=k,cause=now[k],builds=[older['build'],last['build']],
                     recommendation='Измените причину отказа в условиях, источнике, формуле или классе оборудования.'))
    return dict(previous=older['build'],stops=stops,attempts=len(series),delta=result,
                same_inputs=core_key(before,b['engine'])==core_key(after,b['engine']))


def inspect_search(name,base,next_item,objective=None):
    """Reject only an actually repeated campaign or a provably irrelevant retry."""
    from .panel import engine_hash
    current=engine_hash()
    key=core_key(next_item,current)
    with st.opened(name) as db:
        history=list(db.execute('SELECT id,rev FROM build WHERE engine=? ORDER BY id DESC',(current,)))
        b=None
        for row in history:
            item=st.revision(db,row['rev'])['intent']
            if b is None and row['rev']==base:
                b=st.build(db,build_id=row['id'],selective=True)
            if core_key(item,current)==key and item.get('contracts')==next_item.get('contracts'):
                return dict(blocked=True,reason='identical',existing=row['id'],
                            message='Такие условия уже проверены. Используйте сохранённую сборку.')
    if not b:
        return dict(blocked=bool(objective),reason='initial',message='Сначала рассчитайте исходное состояние для сравнения.')
    current_item=b['editor']['intent']
    delta=affected(current_item,next_item)
    from .panel_trial_guard import gate,history as prior_trials,goal
    records=prior_trials(name,current_item)
    verdict=gate(records,next_item,objective)
    if verdict.get('blocked'):return verdict
    if goal(objective) and records:
        return dict(verdict,reason='objective',previous=b['build'],changed=delta)
    drift=set(delta['policy'])
    focus=set(delta['region'])
    report=stalled(name,b)
    failures=operation(b)[1]
    if objective:
        ensure(objective in failures,'Дайте ID существующего отказа из progress.retries')
    candidates=[t for t in report['stops']if not objective or t['id']==objective]
    f=failures.get(objective,{})
    from .panel_retries import plans,different_options,PASSIVE
    changed=set(different_options(current_item,next_item,focus))
    suggestion=plans(current_item,b['results'],{objective:f})[0]if objective else None
    cone=set(suggestion['direct']+suggestion['shared']) if suggestion else set()
    if objective and not changed-set(PASSIVE):
        return dict(blocked=True,reason='unrelated_options',action=suggestion,
                    message='Изменены только параметры выполнения или описания. Причина отказа сохранится.')
    if objective and any((suggestion.get('time_fit')or{}).get(k)=='unsat'for k in ('sampled_fit','including_spread')) and not (changed-{'seed','budget','focus'}-set(PASSIVE)):
        return dict(blocked=True,reason='interval',action=suggestion,message=suggestion['action'])
    if objective and suggestion['policy_can_affect'] is False:
        return dict(blocked=True,reason='unchanged_logic' if suggestion['category']=='logic' else 'fixed_inputs',
                    action=suggestion,message=suggestion['action'])
    if objective and focus and cone and not (cone&focus) and not drift:
        return dict(blocked=True,reason='unrelated_zone',message='Выбранная область не затрагивает заданный отказ.',
                    relevant=sorted(cone),action=suggestion)
    if objective and candidates and not(changed-{'seed','budget','focus'}-set(PASSIVE)):
        return dict(blocked=True,reason='two_failures',stops=candidates,action=suggestion,
                    message='Два одинаковых отказа без улучшения. Новый seed или бюджет не меняет принцип решения.')
    return dict(blocked=False,reason='search',changed=delta,previous=b['build'],stops=[t['id']for t in candidates],
                hypothesis=suggestion,controls=sorted(changed))


def optimize(name,parent,note,impact,settings,target=None,preview=False):
    from copy import deepcopy
    from .panel import propose,compile_project,compiled
    from .panel_project import base
    from .panel_search import configure
    from .panel_rules import join
    from .panel_preflight import feasibility
    row,_,_=base(name,parent,note,impact)
    ensure(row.get('embedded') and row['kind']=='assembly','Сначала закрепите сборку в одном файле через panel_pack')
    ensure(settings,'Задайте политику поиска')
    new=deepcopy(row)
    configure(new,settings)
    m=join(new)
    check=inspect_search(name,parent,new,target)
    if check['blocked']:return check
    estimate=feasibility(m)
    if estimate['blocked'] or preview:return dict(policy_check=check,feasibility=estimate,blocked=estimate['blocked'],preview=True)
    update=propose(name,parent,note,impact,settings=settings,target=target)
    if update.get('blocked'):return update
    run=compile_project(name,revision=update['revision'])
    answer=dict(revision=update,run=run,policy_check=check,blocked=False)
    if 'previous'in check:answer['delta']=diff(compiled(name,build_id=check['previous']),compiled(name,build_id=run['build']))
    return answer
