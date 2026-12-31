"""Read-only change window, shared by MCP, the owner CLI and the two viewers."""
from collections import Counter,defaultdict
from .common import canonical,digest,ensure
from .panel_delta import compare,entries,trail
from .panel_project import effective


def short(value):
    """Preserve false, zero, null and absence as four distinct cases."""
    if value is None or type(value) in (bool,int,float):return value
    text=value if isinstance(value,str) else canonical(value)
    return text if len(text)<=216 else text[:192]+' … '+digest(value)[:12]


def changed_fields(key,was,now):
    if key not in was:return [dict(field='*',op='added',new=short(now[key]))]
    if key not in now:return [dict(field='*',op='removed',old=short(was[key]))]
    def walk(a,b,prefix=''):
        if type(a)==type(b) and a==b and canonical(a)==canonical(b):return
        if not (isinstance(a,dict) and isinstance(b,dict)):
            yield dict(field=prefix or '*',op='changed',old=short(a),new=short(b))
            return
        for k in sorted(a.keys()|b.keys()):
            path=prefix+'.'+k if prefix else k
            if k not in b:yield dict(field=path,op='removed',old=short(a[k]))
            elif k not in a:yield dict(field=path,op='added',new=short(b[k]))
            else:yield from walk(a[k],b[k],path)
    return list(walk(was[key],now[key]))


def packet(initial,item,reviews,baseline,head):
    """One net comparison, plus counts from the untouched historical requests.

    A row repeated in N reviews is still one affected subject. A historical
    association cannot turn a shared replay into a new change of a requirement.
    """
    left,right=effective(initial),effective(item)
    amendments=[k for k in sorted(left.keys()|right.keys())
                if left.get(k,{}).get('amendments',[])!=right.get(k,{}).get('amendments',[])]
    diff=compare(initial,item,amendments,paths=True)
    old={n:v for n,v,_ in entries(initial)}
    new={n:v for n,v,_ in entries(item)}
    modules={n:m for it in (initial,item) for n,_,m in entries(it)}
    by_ref=defaultdict(set)
    by_node=defaultdict(set)
    for it in (initial,item):
        for n,v,_ in entries(it):
            if not isinstance(v,dict):continue
            for r in v.get('refs',[]):
                by_ref[r].add(n)
                by_node[n].add(r)
            if n.startswith('contracts.'):
                r=v['ref']
                by_ref[r].add(n)
                by_node[n].add(r)
    direct,affected,parents,shared=set(diff['changed']),set(diff['dependent']),diff['parents'],diff['replay']
    seen_refs=Counter(r for q in reviews for r in q.get('requirements',[]))
    seen_changes=Counter(n for q in reviews for n in q.get('changed',[]))
    seen_links=Counter(n for q in reviews for n in q.get('dependent',[]))
    citations=defaultdict(list)
    history=defaultdict(list)
    requests=[]
    for q in reviews:
        touched=set(q.get('changed',()))
        for r in q.get('requirements',[]):citations[r].append(q['id'])
        for n in touched:history[n].append(q['id'])
        actions=q.get('policy',[])
        diag=bool(actions and not touched and not q.get('region') and
                  set(actions)<={'workers','fault_budget','interventions'})
        requests.append(dict(id=q['id'],parent=q['parent'],reason=q.get('reason',''),touched=len(touched),
                             retained=len(touched&direct),dependencies=len(q.get('dependent',[])),
                             references=len(q.get('requirements',[])),policy=actions,diagnostic=diag,
                             replay=len(q.get('replay',{})),recorded_power=q.get('recheck_power')))
    catalog=[]
    net=direct|affected
    for r in sorted(set(seen_refs)|set(diff['requirements'])|set(diff['context'])|set(left)|set(right)):
        assigned=by_ref.get(r,set())
        edges=set(diff['source_edges'].get(r,()))
        child=sorted(assigned & set(shared))
        edited=sorted(edges&direct)
        dep=sorted(edges&affected)
        audit='amendment' if r in amendments else 'edited' if edited else 'downstream' if dep else (
              'replay' if child else 'history')
        entry=right.get(r,{})
        catalog.append(dict(ref=r,times=seen_refs[r],role=audit,changed=edited,dependent=dep,shared=child,
                            unchanged=len(assigned-net-set(child)),requests=citations[r],
                            pending=entry.get('proposals',[]),amendments=entry.get('amendments',[])))
    paths=[]
    records=[]
    operation=Counter()
    outside=Counter()
    for n in sorted(net|set(shared)|set(seen_changes)):
        role='edited' if n in direct else 'downstream' if n in affected else 'replay' if n in shared else 'history'
        op=None
        if n in direct:
            op='added' if n not in old else 'removed' if n not in new else 'changed'
            operation[op]+=1
            if not seen_changes[n]:outside[op]+=1
        paths.append(dict(node=n,module=modules.get(n),role=role,op=op,edits=seen_changes[n],rechecks=seen_links[n],
                          path=trail(parents,n) if n in parents else [],shared=shared.get(n,[]),
                          refs=sorted(by_node[n]),requests=history[n]))
        if n in direct:
            for field in changed_fields(n,old,new):
                records.append(dict(node=n,refs=sorted(by_node[n]),module=modules.get(n),**field))
    # Global search and local optimisation are distinct from equipment edits.
    effective_settings=set(diff['policy'])
    for prop in ('settings','regions'):
        a,b=({prop:it.get(prop,{})} for it in (initial,item))
        for field in changed_fields(prop,a,b):
            if prop=='settings' and field['field'].split('.')[0] in ('timers','controls'):continue
            if prop=='settings' and field['field'].split('.')[0] not in effective_settings:
                field['unchanged_policy']=True
            records.append(dict(node=prop,module=prop,refs=[],**field))
    counts=dict(requests=len(requests),base=baseline,revision=head,
                reference_mentions=sum(seen_refs.values()),distinct_references=len(seen_refs),
                dependency_mentions=sum(seen_links.values()),distinct_dependencies=len(seen_links),
                operations=dict(operation),outside_open_edits=dict(outside),
                edited=len(direct),dependent=len(affected),replay=len(shared),changed_fields=len(records),
                edited_in_history=sum(seen_changes.values()),unchanged_after_edits=len(set(seen_changes)-direct),
                explicit_requirements=amendments,confirmation_by_agent=False,
                open_decisions=sum(q['state']=='pending' for q in item.get('decisions',[])),
                power_reasons=diff['power_reasons'],removed_settings=diff['removed_settings'],
                modules=diff['modules'])
    return dict(counts=counts,sources=catalog,paths=paths,fields=records,requests=requests)


def select(data,view,ref,node,offset,limit):
    ensure(view in ('owner','sources','paths','fields','requests'),'Неизвестный вид сверки')
    refs={r['ref']:r for r in data['sources']}
    path={r['node']:r for r in data['paths']}
    if ref:ensure(ref in refs,'Нет основания в окне изменения')
    if node:ensure(node in path or node in ('settings','regions'),'Нет узла в окне изменения')
    if view=='owner':
        ensure(not ref and not node,'Для отбора по узлу или основанию укажите вид paths, fields или sources')
        rows=[{k:v for k,v in x.items() if k not in ('path','refs')} for x in data['requests']]
    else:
        def include(row):
            if view=='requests':
                return (not ref or row['id'] in refs[ref]['requests']) and (
                    not node or row['id'] in path.get(node,{}).get('requests',[]))
            if view=='sources':
                return (not ref or ref==row['ref']) and (
                    not node or row['ref'] in path.get(node,{}).get('refs',[]))
            return (not node or row['node']==node) and (not ref or ref in row['refs'])
        rows=[row for row in data[view] if include(row)]
    page=rows[offset:offset+min(200,limit)]
    return dict(view=view,counts=data['counts'],total=len(rows),offset=offset,items=page,
                next_offset=offset+len(page) if offset+len(page)<len(rows) else None)


def timeline(name,base,tag,ref,node,offset,limit):
    """History along the verified ancestry, not an interval of sibling revisions.

    Read only formal nodes, screen and settings. A new experiment does not
    constitute a change in the owner's wording or a confirmed installation.
    """
    from . import storage as st
    from .common import loads
    from .panel_rules import policy
    start,head=base['revision'],tag['revision']
    def scope(it):
        data={n:v for n,v,_ in entries(it)}
        for k,v in policy(it.get('settings',{})).items():
            if k not in ('controls','timers'):data['settings.'+k]=v
        for n,v in it.get('regions',{}).items():data['regions.'+n]=v
        for q in it.get('screening',{}).get('policies',[]):data['screening.'+q['id']]=q
        for q in it.get('screening',{}).get('comparisons',[]):data['comparisons.'+q['id']]=q
        for q in it.get('decisions',()):data['decisions.'+q['id']]=q
        return data
    def references(key,obj):
        if not isinstance(obj,dict):return set()
        keys=set(obj.get('refs',[]))
        for field in ('ref','target') if key.startswith(('contracts.','decisions.')) else ():
            if field in obj:keys.add(obj[field])
        if key.startswith('screening.'):keys.add(obj['ref'])
        if key.startswith('comparisons.'):keys.update(x['ref']for x in obj['basis'])
        return keys
    with st.opened(name) as conn:
        # state() and read() have verified the transitive fingerprints.
        cur=head
        path=[]
        while cur is not None and cur>=start:
            row=conn.execute('SELECT parent,note,fingerprint FROM revision WHERE id=?',(cur,)).fetchone()
            ensure(row is not None,'Утрачена редакция')
            if cur==head:ensure(row[2]==tag['fingerprint'],'Изменилась редакция')
            if cur==start:ensure(row[2]==base['fingerprint'],'Изменилось основание')
            ensure(row[0] is None or row[0]<cur,'Цикл истории проекта')
            path.append((cur,row[0],row[1]))
            cur=row[0]
        ensure(path[-1][0]==start,'Основание находится в другой ветви')
        counts=Counter()
        groups=Counter()
        rows=[]
        total=0
        all_nodes=set()
        found_ref=found_node=False
        for rev,parent,note in reversed(path):
            it=loads(conn.execute('SELECT intent FROM revision WHERE id=?',(rev,)).fetchone()[0])
            data=scope(it)
            if ref and not found_ref:
                found_ref=any(ref in references(key,obj) for key,obj in data.items()) or ref in effective(it)
            if node:found_node=found_node or node in data
            if rev!=start:
                recorded={key:r['id'] for r in it.get('reviews',()) if r['parent']==parent for key in r['changed']}
                for key in sorted(prior.keys()|data.keys()):
                    if node and key!=node:continue
                    a,b=prior.get(key),data.get(key)
                    if key in data and key in prior and a==b and canonical(a)==canonical(b):continue
                    refs=references(key,a)|references(key,b)
                    if ref and ref not in refs:continue
                    op='removed' if key not in data else 'added' if key not in prior else 'changed'
                    q=recorded.get(key)
                    counts[op]+=1
                    groups[key.split('.')[0]]+=1
                    counts['with_edit_request' if q else 'outside_edit_request']+=1
                    all_nodes.add(key)
                    if offset<=total<offset+min(200,limit):
                        rows.append(dict(node=key,op=op,parent=parent,revision=rev,note=note,
                                         refs=sorted(refs),request=q,fields=changed_fields(key,prior,data)))
                    total+=1
            prior=data
        if ref:ensure(found_ref,'Нет основания в истории')
        if node:ensure(found_node,'Нет узла в истории')
    return dict(view='timeline',total=total,offset=offset,items=rows,
                counts=dict(counts,transitions=len(path)-1,nodes=len(all_nodes),groups=dict(groups)),
                next_offset=offset+len(rows) if offset+len(rows)<total else None)


def display(name,build):
    it=build['editor']['intent']
    if not it.get('embedded') or build.get('variant') not in (None,'BASE'):return None
    requests=it.get('reviews',[])
    if not requests:return None
    start=min(x['parent'] for x in requests)
    from . import storage as st
    with st.opened(name) as conn:
        old=st.revision(conn,start)
    return packet(old['intent'],it,requests,start,build['revision'])
