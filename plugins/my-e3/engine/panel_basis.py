"""One source record for many uses. Reviewing applicability grants no test credit."""
from collections import defaultdict, Counter
from copy import deepcopy

from .common import digest,ensure,string
from .panel_project import effective,formal_index,rows


def _scope(it):
    index,edges,refs=formal_index(it)
    reverse=defaultdict(set)
    for u,children in edges.items():
        for v in children:
            if u in index:reverse[v].add(u)
    decisions=effective(it)
    origin=rows(it)
    screen={x['id']:digest(x) for x in it.get('screening',{}).get('rows',()) if 'id'in x}
    reg=it.get('registry',it)
    identity=digest([reg.get('source_receipt'),reg.get('source')])
    def fingerprint(ref):
        seen=set(refs.get(ref,()))
        todo=list(seen)
        while todo:
            k=todo.pop()
            more=reverse[k]-seen
            todo.extend(more)
            seen.update(more)
        # Provenance and linked input data only. A changed seed cannot
        # rescind an assessment of what a sentence applies to.
        inputs=[(s,index.get(s))for s in sorted(seen)]
        return digest([identity,origin[ref],screen.get(ref),decisions.get(ref),inputs])
    return fingerprint


def live_reviews(it):
    """Do not edit requests. One local receipt can cover the same ID in many requests."""
    log=it.get('applicability_log',[])
    if not log:
        yield from it.get('reviews',())
        return
    fingerprint=_scope(it)
    valid=defaultdict(set)
    by_target={r['ref']:r for r in log}
    for ref,rec in by_target.items():
        if fingerprint(ref)==rec['footprint']:
            valid[ref].update(rec['requests'])
    for row in it.get('reviews',()):
        yield dict(row,requirements=[r for r in row.get('requirements',()) if row['id'] not in valid[r]])


def summarize(it, data, proof):
    from .panel_trace import assessment_index
    tests=data.get('contract_results',())
    evidence=assessment_index(proof,tests)
    affected=defaultdict(list)
    lookup={x['signal']:x for x in data.get('functions',())}
    downstream=defaultdict(set)
    for signal,f in lookup.items():
        for r in set(f.get('stale_refs',())):
            affected[r].append(signal)
        for src in f.get('chain',{}).get('basis',()):
            downstream[src].add(signal)
    requests={r['id']:r for r in it.get('reviews',())}
    original=rows(it)
    fingerprint=_scope(it) if affected else None
    queue=[]
    for ref,names in affected.items():
        src=original[ref]
        link=proof[ref]
        tests_for=evidence[ref]
        edit=link.get('amendment',{})
        ids=link['review']
        ticket=[requests[k] for k in ids]
        signals=sorted(set(names))
        usage=sorted(set().union(*(downstream.get(s,set())for s in signals)))
        failed=sorted(set(tests_for['failed'])|set(tests_for['failed_links']))
        unproven=sorted(set(tests_for['open'])|set(tests_for['open_links']))
        measured=[s for s in signals if lookup[s].get('chain',{}).get('calculated')]
        reason=('retired' if not link['active'] else 'amendment' if edit.get('proposals') or link.get('outdated')
                else 'conflict' if failed else 'source' if not link['source_checked']
                else 'observations' if unproven or not tests_for['observed']
                else 'calculation' if len(measured)<len(signals) else 'owner')
        source_key=fingerprint(ref)
        queue.append(dict(ref=ref,source=src.get('source',''),row=src.get('row'),family=link['family'],
            text=src.get('text',''),quote_digest=digest(src),edition=src.get('date'),locator=src.get('locator'),
            footprint=source_key,receipt=digest([ref,source_key,sorted(ids)]),
            reason=reason,applies=link['active'],proposal=edit.get('proposals',[]),
            currents=edit.get('amendments',[]),direct=signals,downstream=usage,
            touched=sorted(set(usage)|set(signals)),critical=sum(lookup[s]['critical'] for s in signals),
            calculated=measured,source_checked=link['source_checked'],
            evidence=tests_for['observed'],requirements=tests_for['required'],diagnostics=tests_for['diagnostic'],
            missing=unproven,failed=failed,requests=sorted(ids),revisions=sorted(set(q['parent'] for q in ticket)),
            can_review=bool(ids and link['active'] and not edit.get('proposals') and not link.get('outdated')
                            and link['source_checked']),accepted=False))
    queue.sort(key=lambda q:(not q['failed'], -q['critical'], -len(q['touched']),q['ref']))
    stats=dict(records=len(queue),assignments=sum(len(q['direct'])for q in queue),
               functions=len(set().union(*(set(x)for x in affected.values()))),
               causes=dict(sorted(Counter(q['reason']for q in queue).items())),
               reviewed=len(it.get('applicability_log',())),pending_changes=len(requests),
               scope='Одна запись на основание. Подтверждение применимости не закрывает испытания, аппаратное исполнение и выпуск.')
    return queue,stats


def nominal(it, data, proof):
    """Pending applicability by source, separated from powered observations.

    Full-duration scenarios and truncated observations are distinct evidence.
    No operator verdict, mutation test or legacy run can be supplied here.
    """
    queue,stats=summarize(it,data,proof)
    active=data['operating_scope']
    indexes={c['id']:c for c in it.get('contracts',())}
    named=defaultdict(list)
    for check in data.get('contract_results',()):
        if not check['retired']:named[check['ref']].append(check)
    outside=Counter(indexes[k]['ref'] for k in active['outside_contracts'])
    scoped={s['signal']:s for s in data.get('service_effects',{}).get('rows',())}
    retained=set(active['whole'])
    pfx={src:r['id'] for src,r in active['origin'].items() if src not in retained}
    all_refs=rows(it)
    ensure(len(all_refs)==len(proof) and all_refs.keys()==proof.keys(),
           'Изменился состав оснований в штатном расчёте')
    coverage=[]
    for ref,p in proof.items():
        links=p.get('links',{})
        functions=sorted(links.get('logic',()))
        scenarios=sorted(links.get('scenarios',()))
        test=named[ref]
        valid=[k for k in functions if k in scoped and not scoped[k]['generated']]
        coverage.append(dict(ref=ref,source_row=all_refs[ref].get('row'),
            applies=p['active'],basis=p['level'],assignment=p['assignment'],
            source_checked=p['source_checked'],requests=len(p['review']),
            signals=valid,steady=sum(scoped[k]['settled'] is True for k in valid),
            changed=sum(scoped[k]['changed'] for k in valid),
            observed=[k for k in scenarios if k in retained],
            excerpts=[pfx[k] for k in scenarios if k in pfx],
            selected_modes=sorted(set(active['modes']).intersection(links.get('modes',()))),
            excluded_checks=outside[ref],passed=sorted(c['id']for c in test if c['passed'] is True),
            pending=sorted(c['id']for c in test if c['passed'] is None),
            failed=sorted(c['id']for c in test if c['passed'] is False),
            acceptance=False))
    by_ref={r['ref']:r for r in coverage}
    for q in queue:
        r=by_ref[q['ref']]
        q.update(operating=True,excluded_checks=r['excluded_checks'],selected=r['passed']+r['pending']+r['failed'],
                 powered=[k for k in q['direct'] if scoped.get(k,{}).get('settled') is True],
                 changing=[k for k in q['direct'] if scoped.get(k,{}).get('changed')],
                 outside_links=[x['id'] for x in proof[q['ref']].get('direct',()) if not x['observed']])
    summary=dict(records=len(coverage),active=sum(x['applies'] for x in coverage),
        direct=sum(bool(x['signals']) for x in coverage),selected=sum(bool(named[x['ref']])for x in coverage),
        pending=sum(bool(x['pending']) for x in coverage),failed=sum(bool(x['failed']) for x in coverage),
        review=sum(x['basis']=='review' for x in coverage),queue=stats['records'],
        linked=sum(len(x['signals']) for x in coverage),scope=active['criterion'],approval=False)
    from .panel_service_disposition import project
    checks=project(data)
    summary['outcomes']=checks['counts']
    return queue,stats,dict(summary=summary,rows=sorted(coverage,key=lambda r:r['ref']),checks=checks['rows'])


def confirm(name,parent,impact,ref,build,receipt,owner,evidence,note,*,authority=None):
    """Owner CLI only. Never invoke from an agent or during compilation."""
    from .panel_authority import OWNER
    from .panel import compiled
    from .panel_project import base,write,now
    ensure(authority is OWNER,'Применимость подтверждает владелец')
    for s in (owner,evidence,note,ref):string(s,1000)
    item,_,_=base(name,parent,note,impact)
    b=compiled(name,build_id=build)
    ensure(b['revision']==parent and b.get('variant')in (None,'BASE') and
           digest(b['editor']['intent'])==digest(item),'Нужна сборка текущей редакции')
    found=[r for r in b['results'].get('basis_queue',()) if r['ref']==ref]
    ensure(len(found)==1 and found[0]['can_review'],'Исходный пункт требует отдельного решения')
    row=found[0]
    old=sorted(q['id']for q in live_reviews(item)if ref in q['requirements'])
    footprint=_scope(item)(ref)
    ensure(row['requests']==old and old and receipt==row['receipt']==digest([ref,footprint,old]),
           'Изменились основание, связи или перечень запросов')
    approved={q['ref']:q for q in item.get('applicability_log',())}.get(ref)
    if approved and approved['footprint']==footprint:
        old=sorted(set(old)|set(approved['requests']))
    entry=dict(ref=ref,requests=old,parent_digest=digest(item),footprint=footprint,
               build=build,identity=b['identity'],note=note,owner=owner,evidence=evidence,time=now(),
               approval=False,scope='Только применимость исходного пункта')
    after=deepcopy(item)
    after.setdefault('applicability_log',[]).append(entry)
    return write(name,parent,after,note,save_study=True,authority=OWNER,reviewed=ref,requests=old,
                 new_build_required=True,manufacture=False)
