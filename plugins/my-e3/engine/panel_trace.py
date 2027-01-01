"""Trace from a single source row to a scoped observation, in both directions.

A successful procedure, an observation of a term, and acceptance by the owner
are three distinct facts. Keeping them separate is important for old archives.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from .common import digest, ensure
from .panel_project import effective, rows
from . import formula as F

KINDS=('inputs','logic','duties','properties','scenarios','modes','measures','external','resources','obligations')


def anchors(it):
    by_ref=defaultdict(lambda:defaultdict(set))
    objects=defaultdict(dict)
    modules=defaultdict(set)
    for m in it['modules']:
        for k in KINDS:
            data=m.get(k,{})
            for n,q in (data.items() if isinstance(data,dict) else ((t['id'],t) for t in data)):
                objects[k][n]=q
                for ref in q['refs']:
                    by_ref[ref][k].add(n)
                    modules[ref].add(m['id'])
    return {r:{k:sorted(v)for k,v in a.items()}for r,a in by_ref.items()},objects,modules


def source_kind(row):
    return 'register' if 'row' in row else 'criterion'


def assignment(links):
    """No credit for another requirement in the same group or for a lead ID."""
    roles=set(links)
    if roles.intersection(('logic','inputs','duties','measures','resources','external','modes')):
        return 'model'
    if roles.intersection(('properties','scenarios')):
        return 'test_only'
    return 'context' if roles else 'none'


def scope_index(it):
    refs,_,_=anchors(it)
    current=effective(it)
    groups=defaultdict(Counter)
    missing=[]
    for ident,src in rows(it).items():
        if retired(src,current.get(ident,{})):
            continue
        entry=assignment(refs.get(ident,{}))
        groups[source_kind(src)][entry]+=1
        if entry!='model':
            missing.append(ident)
    total=sum(sum(group.values()) for group in groups.values())
    return dict(active=total,assigned=total-len(missing),missing=len(missing),first=sorted(missing)[:15],
                by_family={k:dict(v) for k,v in sorted(groups.items())},
                scope='Прямое назначение в модели, включая режимы. Ссылка только в опыте, группе или ведущей строке не задаёт работу схемы.')


def retired(row,overlay):
    if 'basis' in overlay:
        return not overlay.get('active',True)
    return row.get('mode','').strip().casefold() in ('withdrawn','retired','cancelled','снято','отменено')


def observations(it, data, old, *, archived=False):
    """Build the same conservative index for new and existing immutable snapshots."""
    refs, obj, modules = anchors(it)
    decisions = effective(it)
    reviews=defaultdict(list)
    review_targets=defaultdict(set)
    full=set()
    from .panel_basis import live_reviews
    for change in live_reviews(it):
        previous=change.get('changed',[])+change.get('dependent',[])
        names=set(change.get('affected_logic',[k[6:]for k in previous if k.startswith('logic.')]))
        for r in change.get('requirements',[]):
            reviews[r].append(change['id'])
            if r in change.get('explicit_requirements',[]) or not names and not previous:
                full.add(r)
            else:
                review_targets[r].update(names.intersection(refs.get(r,{}).get('logic',())))
    executed={k:{q['id']:q for q in data.get(k,[])} for k in ('properties','scenarios')}
    procedures={q['id']:q for q in data.get('audit_steps',[])}
    contracts=defaultdict(list)
    for q in data.get('contract_results',[]):
        if not q['retired']:
            contracts[q['ref']].append(q)
    parts=defaultdict(set)
    for device in data.get('network',{}).get('devices',[]):
        for ref in device.get('refs',[]):
            parts[ref].add(device['id'])
    import_receipt=it.get('registry',it).get('source_receipt',{})
    report={}
    for key,source in rows(it).items():
        prior=old.get(key,{})
        links=refs.get(key,{})
        change=decisions.get(key,{})
        direct=[]
        for kind,batch in executed.items():
            for n in links.get(kind,[]):
                outcome=batch.get(n)
                # Unsupported operators or a missing antecedent cannot count as a pass.
                seen=outcome is not None and outcome.get('observed',True)
                if kind=='properties' and outcome and outcome.get('feasible') in ('unknown','unsat'):
                    seen=False
                row=dict(section=kind,id=n,observed=bool(seen),
                         passed=outcome.get('passed') if seen else None)
                direct.append(row)
        related=[obj['obligations'][i] for i in links.get('obligations',[])]
        groups=sorted(set(prior.get('check',[]))|{i for x in related for i in x['check']})
        limitations=list(prior.get('remaining',[]))
        limitations.extend(x['needs'] for x in related if x['needs'])
        missing_interfaces=[n for n in links.get('external',[]) if not obj['external'][n]['confirmed']]
        unverified=[n for n in links.get('resources',[]) if not obj['resources'][n].get('verified')]
        open_conditions=[obj['logic'][n].get('evidence') for n in links.get('logic',[])
                         if obj['logic'][n].get('evidence')]
        for ob in direct:
            if ob['section']=='properties' and obj['properties'][ob['id']].get('open'):
                limitations.append(obj['properties'][ob['id']]['open'])
        observed=[x['passed'] for x in direct if x['observed']]
        bound=[q for q in contracts[key] if q['use']=='condition']
        diagnostic=[q for q in contracts[key] if q['use']=='diagnostic']
        active=not retired(source,change)
        current=not reviews[key] and not change.get('proposals')
        # An amendment never inherits the previous evidence as proof of the new wording.
        stale=bool(change.get('amendments')) and not any(
            x.get('basis')==change['amendments'][-1] for x in bound)
        if not active:level='retired'
        elif not current or stale:level='review'
        elif any(x.get('passed') is False for x in bound) or False in observed:level='counterexample'
        elif bound and all(x.get('passed') is True for x in bound) and all(t['observed'] for t in direct):level='contract'
        elif bound or len(observed)<len(direct):level='pending'
        elif direct:level='linked'
        elif set(links)-{'obligations'}:level='assigned'
        elif groups or related:level='group'
        else:level='unlinked'
        has=bool(active and not stale and current and (observed or any(t.get('passed') is not None for t in bound)))
        passed=all(t.get('passed') is True for t in direct+bound) if has else None
        if has and not passed and level!='counterexample':
            passed=None
        group_ok=[procedures[t]['passed'] if procedures[t].get('assessment') in ('met','failed') else None
                  for t in groups if t in procedures]
        labels=dict(retired='снято',review='пересмотр',counterexample='расхождение',contract='именной критерий',
                    pending='неполное наблюдение',linked='связанная проверка',assigned='назначено',
                    group='по группе',unlinked='без связи')
        origin_checked=('text' in import_receipt.get('book',{}).get('fields',[]) if 'row' in source
                        else bool(import_receipt.get('criteria',{}).get('matched')))
        row=dict(section=prior.get('section','реестр' if 'row'in source else 'задача'),
                 assignment=assignment(links),source_checked=origin_checked,
                 lead=source['lead'] if source.get('lead') and source['lead']!=key else None,
                 origin=source.get('row'),family=source_kind(source),level=level,stage=labels[level],
                 links=links,modules=sorted(modules[key]),parts=sorted(parts[key]),
                 scope='по группе' if level=='group' else 'предметно' if direct or bound else labels[level],
                 active=active,archive=archived,amendment=change,review=reviews[key],outdated=stale,
                 review_all=bool(key in full or stale or change.get('proposals')),
                 review_signals=sorted(review_targets[key]),observed_count=len(observed)+sum(q.get('passed')is not None for q in bound),
                 tested=has,test_ok=passed,observations=len(observed)+sum(x.get('passed') is not None for x in bound) if has else 0,
                 direct=direct,contracts=[q['id'] for q in bound],diagnostics=[q['id'] for q in diagnostic],
                 warnings=[q['id'] for q in diagnostic if q['passed'] is not True],check=groups,
                  group_test_ok=False if False in group_ok else True if group_ok and len(group_ok)==len(groups) and all(group_ok) else None,
                 group_procedures=len(group_ok),unconfirmed=missing_interfaces,resources_open=unverified,
                 conditions=sorted(set(open_conditions)),owner=sorted({x['owner'] for x in related}),
                 remaining=list(dict.fromkeys(limitations)), accepted=False)
        if archived:
            row['stored_result']={k:prior.get(k) for k in ('stage','tested','test_ok','observations')}
        report[key]=row
    return report


def coverage(report):
    result={}
    for family in ('register','criterion','all'):
        items=[t for t in report.values() if family=='all' or t['family']==family]
        active=[t for t in items if t['active']]
        result[family]=dict(total=len(items),active=len(active),
                            compared=sum(bool(t.get('source_checked')) for t in items),
                            assignment=dict(sorted(Counter(t.get('assignment','unknown')for t in active).items())),
                            levels=dict(sorted(Counter(t['level'] for t in items).items())),
                            linked_cases=sum(bool(t['direct']) for t in active),
                            named_criteria=sum(bool(t['contracts']) for t in active),
                            diagnostic=sum(bool(t['diagnostics']) for t in active),
                            measured=sum(t['tested'] for t in active),
                            accepted=sum(t['accepted'] for t in active))
    return result


def proof_for(build):
    proof=build['proof']
    if proof and all('level'in q for q in proof.values()):
        return proof
    return observations(build['editor']['intent'],build['results'],proof,archived=True)


def assessment_index(proof, observations):
    """Unified read model. A positive linked experiment can coexist with a failing diagnostic."""
    groups=defaultdict(list)
    for t in observations:
        if not t.get('retired'):groups[t['ref']].append(t)
    index={}
    for key,entry in proof.items():
        cases=groups[key]
        live=entry.get('active',True)
        review=entry.get('level')=='review' or entry.get('outdated') or entry.get('review')
        failed=[t['id'] for t in cases if t.get('passed') is False]
        pending=[t['id'] for t in cases if t.get('passed') is None]
        agreed=[t['id'] for t in cases if t.get('passed') is True]
        diagnostic=[t for t in cases if t.get('use')=='diagnostic']
        condition=[t for t in cases if t.get('use')=='condition']
        direct=[t['id'] for t in entry.get('direct',[]) if t.get('observed') and t.get('passed') is False]
        unknown=[t['id'] for t in entry.get('direct',[]) if not t.get('observed') or t.get('passed') is None]
        linked=entry.get('test_ok') if live and not review else None
        # Never turn linked experiments or a diagnostic-only check into acceptance.
        # A pending owner review cannot hide a measured failure.
        status=('past' if not live else 'wrong' if failed or direct or linked is False else 'review' if review else
                'open' if pending or unknown else 'right' if cases else 'absent')
        warning=any(t.get('passed') is not True for t in diagnostic)
        index[key]=dict(status=status,in_review=bool(review),review_ids=list(entry.get('review') or []),
            observed=bool(entry.get('observed_count') or any(t.get('passed')is not None for t in cases)),
            linked=linked,measured=entry.get('tested',False),
            named=len(cases),required=len(condition),diagnostic=len(diagnostic),
            audit_only=bool(cases and all(t['kind']=='audit'for t in cases)),
            alerts=[t['id']for t in diagnostic if t.get('passed')is not True],
            concurrent=bool(linked is True and warning),failed=failed,open=pending,matched=agreed,
            failed_links=direct,open_links=unknown,accepted=False)
    return index


def assessment(build,family,signal=None):
    """Counts have separate denominators for clauses, named checks and distinct observations."""
    proof=proof_for(build)
    observations=build['results'].get('contract_results',[])
    index=assessment_index(proof,observations)
    items=[dict(id=k,origin=q.get('origin'),stage=q['stage'],**index[k]) for k,q in proof.items()
           if q['family']==family and (not signal or signal in q.get('links',{}).get('logic',()))]
    active={q['id']for q in items if q['status']!='past'}
    named=[q for q in observations if q['ref']in active and not q.get('retired')]
    count=dict(rows=len(items),active=len(active),outcomes=dict(sorted(Counter(q['status']for q in items).items())),
        named=len(named),distinct=len({t['experiment']for t in named if t.get('experiment')}),
        unkeyed=sum(not t.get('experiment')for t in named),matched=sum(t.get('passed')is True for t in named),
        failed=sum(t.get('passed')is False for t in named),open=sum(t.get('passed')is None for t in named),
        named_rows=sum(bool(t['named'])and t['id']in active for t in items),
        audit_only=sum(t['audit_only'] and t['id']in active for t in items),
        required_rows=sum(bool(t['required'])and t['id']in active for t in items),
        simultaneous_alerts=sum(t['concurrent']for t in items),
        in_review=sum(t['in_review'] for t in items),conflicting_reviews=sum(t['in_review'] and t['status']=='wrong' for t in items),
        distinct_conditions=len({t['experiment'] for t in named if t.get('experiment') and t['use']=='condition'}),
        accepted=0)
    return items,count


def evidence(build, req_id, offset=0, limit=20):
    it=build['editor']['intent']
    registry=it['registry']
    sources=rows(it)
    ensure(req_id in sources, 'Основание не найдено в данной редакции: '+req_id)
    data=build['results']
    report=proof_for(build)[req_id]
    links=report['links']
    _,objects,_=anchors(it)
    decisions=[t for t in it.get('decisions',[]) if t['target']==req_id]
    procedures=[x for x in data.get('audit_steps',[]) if x['id'] in report['check']]
    group=[dict(id=q['id'],label=q['label'],section=q['stage'],match=q['passed'],risk=q['risk'],
                assessment=q.get('assessment')) for q in procedures]
    contracts=[x for x in data.get('contract_results',[]) if x['ref']==req_id]
    selected=[]
    for kind in ('properties','scenarios','logic','duties','external','resources','obligations','inputs','modes','measures'):
        selected.extend((kind,key)for key in links.get(kind,[]))
    details=[]
    for kind,key in selected[offset:offset+min(100,limit)]:
        obj=objects[kind][key]
        record=dict(section=kind,id=key,title=obj.get('title',''))
        if kind in ('scenarios','properties'):
            saved=next((x for x in data.get(kind,[]) if x['id']==key),{})
            record.update({k:obj[k] for k in ('given','must','mode','within_ms','open','objective') if k in obj})
            record.update({k:saved[k]for k in ('passed','feasible','broken','counterexample','observed')if k in saved})
            if kind=='scenarios':
                record['checks']=len(saved.get('checks',[]))
                record['first']=next((q for q in saved.get('checks',[])if not q['passed']),
                                     next(iter(saved.get('checks',[])),None))
        elif kind=='logic':
            record.update({k:obj[k] for k in ('expr','intent','reset','required','admit','delay_ms','release_ms','behavior','supply','domain') if k in obj})
            record['local']=[dict(branch=d['branch'],passed=d['passed'],rows=d['rows'],
                             method=d.get('method','table'),solver=d.get('solver'),space=d.get('nominal_space'))
                             for d in data.get('local',[]) if d['name']==key]
            record['actuator']=next((r for r in data.get('receivers',[]) if r['signal']==key),None)
        elif kind=='duties':
            record['devices']=[d['id']for d in data['network']['devices']if d['service']==key]
        elif kind in ('external','inputs','resources','obligations'):
            record.update({k:obj[k]for k in ('direction','confirmed','owner','needs','verified','state','kind','limits')if k in obj})
        details.append(record)
    return dict(req_id=req_id,revision=build['revision'],build=build['build'],identity=build['identity'],
                source=registry['source'] if 'row'in sources[req_id] else {k:sources[req_id][k]for k in ('source','sha256')},
                record=sources[req_id],decisions=decisions,proof=report,procedures=group,contracts=contracts,
                assessment=assessment_index({req_id:report},contracts)[req_id],
                total=len(selected),items=details,offset=offset,manufacturing=False)
