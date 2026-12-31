"""Field-level review plans. A scheduled replay never re-approves its inputs."""
from collections import defaultdict,deque,Counter
from .common import digest,ensure


def entries(it):
    for m in it.get('modules',[]):
        for kind in ('inputs','logic','properties','duties','modes','measures','resources',
                     'external','obligations','scenarios'):
            items=m.get(kind,{})
            for k,q in items.items() if isinstance(items,dict) else ((u['id'],u) for u in items):
                yield kind+'.'+k,q,m['id']
    for group in ('controls','timers'):
        for k,q in it.get('settings',{}).get(group,{}).items():
            yield 'settings.'+group+'.'+k,q,'settings'
    for q in it.get('contracts',[]):yield 'contracts.'+q['id'],q,'contracts'


def graph_pair(before,after):
    from .panel_project import formal_index
    shared=defaultdict(set)
    (old,a,left),(new,b,right)=(formal_index(it,shared) for it in (before,after))
    edges={key:a[key]|b[key] for key in a.keys()|b.keys()}
    sources={key:left[key]|right[key] for key in left.keys()|right.keys()}
    return old,new,edges,sources,shared


def crawl(edges,start):
    # A stable shortest cause, plus every direct relation at the destination.
    seen={n:None for n in sorted(start)}
    queue=deque(seen)
    while queue:
        node=queue.popleft()
        for other in sorted(edges.get(node,())):
            if other not in seen:
                seen[other]=node
                queue.append(other)
    return seen


def trail(previous,key):
    path=[]
    while key is not None:
        path.append(key)
        key=previous.get(key)
    return path[::-1]


def fields_changed(a,b,prefix=''):
    if not isinstance(a,dict) or not isinstance(b,dict):return [prefix or '*']
    out=[]
    for k in sorted(a.keys()|b.keys()):
        part=(prefix+'.' if prefix else '')+k
        if k not in a or k not in b:out.append(part)
        elif a[k]!=b[k] or type(a[k]) is not type(b[k]):out.extend(fields_changed(a[k],b[k],part))
    return out


def lost_fields(old,new,path='settings'):
    """Identify dropped named options, including nested control policies and local overrides."""
    lost=[]
    if isinstance(old,dict):
        remaining=new if isinstance(new,dict) else {}
        for k in sorted(old):
            key=path+'.'+k
            if k not in remaining:lost.append(key)
            elif old[k]!=remaining[k]:lost.extend(lost_fields(old[k],remaining[k],key))
    elif isinstance(old,list) and isinstance(new,list) and all(isinstance(x,str) for x in old):
        lost.extend(path+'['+v+']' for v in old if v not in new)
    return lost


def compare(before,after,targets=(),*,paths=False):
    from .panel_rules import policy
    old,new,edges,sources,shared=graph_pair(before,after)
    modified={k for k in old.keys()|new.keys() if old.get(k)!=new.get(k)}
    a={k:q for k,q,_ in entries(before)}
    b={k:q for k,q,_ in entries(after)}
    fields={k:fields_changed(a.get(k),b.get(k)) for k in sorted(modified)}
    regs=before.get('regions',{}).keys()|after.get('regions',{}).keys()
    zone=sorted(k for k in regs if before.get('regions',{}).get(k)!=after.get('regions',{}).get(k))
    target_set=set(targets)
    roots=modified|{'logic.'+k for k in zone}
    for ref in target_set:roots.update(sources.get(ref,()))
    pa,pb=(policy(x.get('settings',{})) for x in (before,after))
    settings=[k for k in sorted(pa.keys()|pb.keys()) if pa.get(k)!=pb.get(k)]
    effects=fields_changed(pa,pb)
    removed=lost_fields(pa,pb,'settings')+lost_fields(before.get('regions',{}),after.get('regions',{}),'regions')
    computation=[k for k in settings if k not in ('workers','fault_budget','interventions')]
    if set(computation)-{'timers','controls','focus'}:
        # A global search may change every implementation, not every P0 quotation.
        shared['settings.policy'].add('implementation')
    previous=crawl(edges,roots)
    all_keys=old.keys()|new.keys()
    exact=previous.keys()&all_keys
    ref_links={r:keys&exact for r,keys in sources.items() if keys&exact}
    duty_classes={q['class'] for k in exact if k.startswith('duties.') for q in (a.get(k),b.get(k)) if q}
    if any(k.startswith(('logic.','duties.','inputs.')) for k in exact):duty_classes.add('plant')
    if set(computation)-{'timers','controls','focus'}:duty_classes.add('implementation')
    replay={k:sorted(classes&duty_classes) for k,classes in shared.items() if classes&duty_classes and k not in exact}
    indirect={r for r,keys in sources.items() if keys&replay.keys() and r not in ref_links}
    power=defaultdict(list)
    for k in sorted(roots):
        family=k.partition('.')[0]
        if family in ('duties','modes','measures','resources'):power['service_or_load'].append(k)
        if family in ('logic','inputs','settings'):power['control_load'].append(k)
    if computation:power['selection']=computation
    related_modules=defaultdict(set)
    for node,_,mod in entries(after):
        if node in exact:related_modules[mod].add(node)
    bindings=sorted(k[6:] for k in exact if k.startswith('logic.'))
    result=dict(changed=sorted(modified),dependent=sorted(exact-modified),requirements=sorted(ref_links.keys()|target_set),
                affected_logic=bindings,field_changes=fields,policy=settings,policy_fields=effects,removed_settings=removed,
                region=zone,modules={m:len(s) for m,s in sorted(related_modules.items())},
                explicit_requirements=sorted(target_set),replay=replay,context=sorted(indirect),
                recheck_power=bool(power),power_reasons=dict(power),
                reuse_condition='same_inputs_code_and_criteria')
    if paths:
        result.update(parents=previous,source_edges={r:sorted(keys)for r,keys in ref_links.items()})
    else:
        result['causes']={n:trail(previous,'logic.'+n) for n in bindings}
    return result


def exposed(diff,items):
    """Estimate possible evidence loss. Never claim loss as a measured result."""
    affected=set(diff['affected_logic'])
    # Worker count and the number of diagnostic interventions do not rewire a tested path.
    policy=bool(set(diff['policy'])-{'controls','timers','focus','workers','fault_budget','interventions'})
    current={x['signal'] for x in items if x.get('chain',{}).get('complete')}
    old={x['signal'] for x in items if x.get('model_observed')}
    reason={n:'changed' if 'logic.'+n in diff['changed'] else 'dependency' if n in affected else 'policy'
            for n in sorted(old|current) if n in affected or policy}
    records=set(diff['requirements'])
    by_refs={q['signal'] for q in items if records.intersection(q.get('refs',()))}
    known={q['signal'] for q in items if q.get('calculated',q.get('model_observed'))}
    explanations={n:diff.get('causes',{}).get(n) or
        (trail(diff['parents'],'logic.'+n) if 'logic.'+n in diff.get('parents',{}) else
         ['settings.'+k for k in diff['policy'] if k not in ('workers','fault_budget','interventions')])
        for n in sorted(current&reason.keys())}
    return dict(preview=True,completed_before=len(current),chains=sorted(current&reason.keys()),paths=explanations,
                diagnostic_settings=sorted(set(diff['policy'])&{'workers','fault_budget','interventions'}),
                observed=sorted(old&reason.keys()),why=reason,
                calculations_to_revisit=sorted(n for n in known if n in affected or policy),
                shared_reference_only=sorted((current&by_refs)-reason.keys()),
                shared_checks=sorted(diff['replay']),approval_granted=False)


def risk(name,parent,diff):
    from . import storage as st
    with st.opened(name) as db:
        if not db.execute('SELECT 1 FROM build WHERE rev=?',(parent,)).fetchone():
            return dict(preview=True,comparison='no_parent_build',approval_granted=False)
        b=st.build(db,rev=parent,selective=True)
        return dict(build=b['build'],identity=b['identity'],**exposed(diff,b['results'].get('functions',[])))


def backlog(name,revision=None,base_revision=None,ref=None,node=None,offset=0,limit=40,view='history'):
    """One view of cumulative pending changes, including edits that were undone."""
    from .panel import state,read
    from .panel_project import effective
    _,tag,item,dif,_=state(name,revision)
    reviews=item.get('reviews',[])
    ensure(item.get('embedded'),'Сводная проверка доступна у автономной сборки')
    first=min((r['parent'] for r in reviews),default=tag['revision'])
    baseline=base_revision or first
    total_queue=len(reviews)
    if base_revision is not None:reviews=[r for r in reviews if r['parent']>=baseline]
    ensure(0<baseline<=tag['revision'],'Выберите более раннюю редакцию')
    old,base=read(name,baseline)
    initial=old['intent']
    ensure(initial.get('kind') in ('draft','assembly'),'Исходное сравнение требует сборку или черновик')
    if view=='timeline':
        from .panel_review import timeline
        return dict(**tag,baseline=base,drift=dif,pending_total=total_queue,
                    **timeline(name,base,tag,ref,node,offset,limit))
    if view!='history':
        from .panel_review import packet,select
        result=packet(initial,item,reviews,baseline,tag['revision'])
        return dict(**tag,baseline=base,drift=dif,pending_total=total_queue,
                    **select(result,view,ref,node,offset,limit))
    left,right=effective(initial),effective(item)
    accepted=[k for k in sorted(left.keys()|right.keys())
              if left.get(k,{}).get('amendments',[])!=right.get(k,{}).get('amendments',[])]
    diff=compare(initial,item,accepted,paths=True)
    links=diff.pop('source_edges')
    parents=diff.pop('parents')
    total=Counter(k for r in reviews for k in r.get('requirements',[]))
    old_seen=Counter(k for r in reviews for k in r.get('changed',[]))
    refs=set(links)|set(total)|set(diff['context'])
    if ref:ensure(ref in refs,'Основание не входит в эту область изменений')
    if node:ensure(node in parents or node in diff['replay'] or node in old_seen,'Узел не входит в изменения')
    origins={k:sorted(ks) for k,ks in links.items() if not ref or k==ref}
    bindings=graph_pair(initial,item)[3] if ref else {}
    edited=set(diff['changed'])
    if ref and node:
        ensure(node in bindings.get(ref,set()) or any(
            x in bindings.get(ref,set()) for x in trail(parents,node)),'Связь узла и основания не найдена')
    candidates=(bindings.get(ref,set())&(set(parents)|set(old_seen)|set(diff['replay']))) if ref else edited|set(old_seen)
    chosen=[node] if node else sorted(candidates,key=lambda k:(k not in edited,k not in parents,k))
    related=[r for r in reviews if not ref or ref in r.get('requirements',[])]
    info=[]
    for k in chosen[offset:offset+min(limit,200)]:
        kind='edited' if k in diff['changed'] else 'dependency' if k in parents else 'shared_replay' if k in diff['replay'] else 'not_in_net_change'
        info.append(dict(node=k,role=kind,fields=diff['field_changes'].get(k,[]),path=trail(parents,k) if k in parents else [],
                         shared=diff['replay'].get(k,[]),past_edits=old_seen[k],refs=sorted(r for r,keys in origins.items() if k in keys)))
    return dict(**tag,baseline=base,baseline_kind='chosen' if base_revision else 'before_pending',drift=dif,
                reviews=len(reviews),pending_total=total_queue,review_ids=[r['id'] for r in related],
                net_dependencies=len(diff['dependent']),shared_replay_count=len(diff['replay']),
                changes_in_window=len(related),first_parent=related[0]['parent'] if related else None,
                last_parent=related[-1]['parent'] if related else None,
                reference_mentions=sum(total.values()),distinct_references=len(total),net_changes=len(diff['changed']),
                field_counts=dict(Counter(v for x in diff['field_changes'].values() for v in x)),
                affected_logic=diff['affected_logic'],shared_only=sorted(set(total)-set(links)),
                power=diff['power_reasons'],removed_settings=diff['removed_settings'],modules=diff['modules'],
                repeated={k:v for k,v in sorted(total.items()) if v>1 and (not ref or k==ref)},
                owner_required=bool(total_queue),total=len(chosen),offset=offset,items=info,
                next_offset=offset+len(info) if offset+len(info)<len(chosen) else None)
