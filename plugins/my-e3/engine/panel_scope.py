"""Route every source ID. A match routes a question, never proves compliance."""
from collections import defaultdict, Counter
from copy import deepcopy
from .common import digest,ensure,fields,string,sequence,rid
from .panel_project import registry
from .panel_source import _book,_criteria,_file,LIMIT

ACTIONS=('screen','transfer','check','omit')
POLICIES=('require','assess','idea','exclude_resource','reference')
DOCUMENT_TYPES=('.xlsx','.zip','.pdf','.csv','.tsv','.txt','.md','.json')


def references(reg,strict=False):
    """Confirm bytes independently of the engineering transfer of their content."""
    out=[]
    for name,key in sorted(reg['source'].get('references',{}).items()):
        result=dict(file=name,sha256=key,transfer=None)
        try:
            raw=_file(name,key,DOCUMENT_TYPES,LIMIT)
            result.update(verified=True,bytes=len(raw))
        except (ValueError,OSError) as exc:
            if strict:raise
            result.update(verified=False,problem=str(exc) if isinstance(exc,ValueError) else 'Ошибка чтения')
        out.append(result)
    return out


def _validate(plan):
    fields(plan,(),('extra','routing','policies','default_owner','comparisons','boundary_scopes'))
    if 'boundary_scopes'in plan:
        for label in sequence(plan['boundary_scopes'],32):string(label,120)
    if 'default_owner' in plan:string(plan['default_owner'],120)
    used=set()
    for r in sequence(plan.get('routing',[]),512,True):
        fields(r,('id','action','owner','reason','match'))
        rid(r['id'])
        ensure(r['id'] not in used,'Повтор ID правила')
        used.add(r['id'])
        ensure(r['action'] in ACTIONS,'Неизвестный маршрут')
        string(r['owner'],120);string(r['reason'],500)
        spec=r['match']
        fields(spec,(),('ids','leads','mentions','areas','work','groups','selected'))
        ensure(spec,'Укажите признаки отбора')
        for k,values in spec.items():
            if k=='selected':ensure(type(values) is bool,'selected требует логическое значение')
            else:
                for v in sequence(values,5000):string(v,300)
        if r['action']=='omit':
            ensure('ids' in spec and spec.get('selected') is False,
                   'Исключение допустимо лишь для перечисленных ID вне выборки')


def match(r,u):
    signals={'ids':'id','leads':'lead','work':'work','areas':'area'}
    spec=r['match']
    if any(u.get(col)not in spec[n] for n,col in signals.items() if n in spec):return False
    if 'selected'in spec and spec['selected']!=u['selected']:return False
    if 'groups'in spec and not set(u.get('groups',[])).intersection(spec['groups']):return False
    if 'mentions'in spec:
        text=' '.join(str(v) for v in u.values() if isinstance(v,str)).casefold()
        if not any(w.casefold()in text for w in spec['mentions']):return False
    return True


def route(q,selected,unresolved,plan):
    r=dict(q,selected=bool(selected))
    if selected:
        r.update(scope=selected.get('scope'),groups=selected.get('groups',[]))
    matches=[rule for rule in plan.get('routing',[]) if match(rule,r)]
    # Keep every matching discipline and expose disagreements.
    if len(matches)>1:
        specific=[m for m in matches if set(m['match'])!={'selected'}]
        if specific:matches=specific
    actions={m['action'] for m in matches}
    owners=sorted({m['owner'] for m in matches})
    flag=('omit'in actions and (len(actions)>1 or bool(unresolved)))
    a='screen' if flag else 'check' if 'check'in actions else 'transfer' if 'transfer'in actions else \
        'screen' if 'screen'in actions else 'omit' if 'omit'in actions else 'mapped' if selected else 'screen'
    return dict(row=q['row'],id=q['id'],area=q.get('area',''),work=q.get('work',''),
                lead=q.get('lead')or q['id'],selected=bool(selected),action=a,
                owners=owners or [plan.get('default_owner','Проверка применимости')],
                routes=[m['id']for m in matches],unread=unresolved,conflict=flag)


def check_policies(plan,source):
    out=[]
    seen=set()
    for q in sequence(plan.get('policies',[]),8192,True):
        fields(q,('id','ref','quote','role','reason'),('tests','categories','target','fields'))
        rid(q['id'])
        ensure(q['id'] not in seen,'Повтор правила применения')
        seen.add(q['id'])
        string(q['ref'],180);string(q['reason'],1000);string(q['quote'],4000)
        ensure(q['role'] in POLICIES,'Неизвестная роль требования')
        origin=source.get(q['ref'])
        ensure(origin is not None,'Основание отсутствует в источнике')
        ensure(len(q['quote'].strip())>=4 and any(q['quote'] in str(origin.get(k,'')) for k in ('text','rest','clarification')),
               'Цитата расходится с источником · '+q['ref'])
        if 'target'in q:string(q['target'],180)
        for k in ('tests','fields','categories'):
            if k in q:
                for v in sequence(q[k],300):string(v,180)
        if q['role']=='exclude_resource':
            ensure(q.get('categories'),'Укажите запрещённые классы аппаратов')
            ensure(set(q.get('fields',[]))<={'category','kind','class','type','role','article'},
                   'Для запрета используйте класс, роль или артикул')
        else:ensure(not {'fields','categories'}.intersection(q),'Фильтр применим к запрету оборудования')
        out.append(dict(q,anchor=digest([q['ref'],q['quote'],origin.get('row')])))
    return out


def screen(reg,plan):
    _validate(plan)
    saved=reg.get('source_receipt')
    ensure(saved and saved.get('layout'),'Сначала закрепите источник и номера столбцов')
    rows=[]
    source={c['id']:c for c in reg['criteria']}
    def collect(q,sel,unread):
        source[q['id']]=q
        r=route(q,sel,unread,plan)
        extra={k:q[k] for k in plan.get('extra',{}) if q.get(k)}
        if extra:r['extra']=extra
        if not sel:
            r['excerpt']=q.get('text','')[:320]
            r['row_hash']=digest(q)
        rows.append(r)
    receipt=_book(reg,saved['layout'],observe=collect,extra=plan.get('extra'))
    ensure(receipt==saved['book'],'Изменилась редакция исходных строк')
    if saved.get('criteria',{}).get('matched'):
        ensure(_criteria(reg)==saved['criteria'],'Изменились цитаты автора')
    policies=check_policies(plan,source)
    from .panel_scope_checks import conditions
    comparisons=conditions(plan,source)
    keys={r['id'] for r in rows}
    for r in plan.get('routing',[]):
        ensure(not set(r['match'].get('ids',[]))-keys,'В маршруте есть неизвестные исходные ID · '+r['id'])
    counts=Counter(r['action'] for r in rows)
    refs=references(reg)
    selected={r['id'] for r in rows if r['selected']}
    ensure(len(rows)==receipt['source_rows'] and len(selected)==receipt['matched'],'Потеряны строки при отборе')
    stats=dict(total=len(rows),selected=len(selected),outside=len(rows)-len(selected),
               actions=dict(sorted(counts.items())),unread=sum(bool(r['unread'])for r in rows),
               transferred=sum(not r['selected'] and r['action']=='transfer' for r in rows),
               unassigned=sum(not r['routes'] and not r['selected'] for r in rows),
               conflict=sum(r['conflict']for r in rows),roles=dict(sorted(Counter(q['role']for q in policies).items())),
               extra_cells={k:sum(bool(r.get('extra',{}).get(k)) for r in rows if r['selected'])for k in plan.get('extra',{})},
               checked_files=sum(r['verified'] for r in refs),unavailable=sum(not r['verified']for r in refs),
               confirmed_by_owner=False,engineering_accepted=False)
    result=dict(receipt=digest(saved),plan=plan,summary=stats,rows=rows,policies=policies,references=refs)
    if comparisons:
        result['comparisons']=comparisons
        stats['comparisons']=len(comparisons)
    return result


def table(name,revision=None,plan=None,scope='all',ref=None,owner=None,query=None,offset=0,limit=40,verify=False):
    from .panel import state
    _,tag,it,_,_=state(name,revision)
    reg=registry(it)
    pinned=it.get('screening')
    if plan is not None or not pinned or verify:
        active=screen(reg,plan if plan is not None else (pinned or {}).get('plan',{}))
    else:active=pinned
    ensure(digest(reg.get('source_receipt'))==active['receipt'],'Требуется заново проверить границы')
    def include(r):
        if ref and ref not in (r['id'],r['lead']):return False
        if owner and owner not in r['owners']:return False
        if query and query.casefold() not in ' '.join(map(str,r.values())).casefold():return False
        return (scope=='all' or (scope=='selected' and r['selected']) or (scope=='outside' and not r['selected'])
                or (scope=='unread' and r['unread']) or r['action']==scope)
    rows=[r for r in active['rows'] if include(r)]
    end=offset+min(300,limit)
    return dict(**tag,current_source_read=bool(verify or plan is not None or not pinned),
                pinned=bool(pinned),matches_saved=bool(pinned and digest(pinned)==digest(active)),
                summary=active['summary'],references=active['references'],total=len(rows),offset=offset,
                next_offset=end if len(rows)>end else None,items=rows[offset:end],
                reasons={q['id']:q['reason'] for q in active['plan'].get('routing',[])},
                comparisons=[v for v in active.get('comparisons',[]) if not ref or ref in {r['ref']for r in v['basis']}],
                policies=[p for p in active['policies'] if ref==p['ref']])


def pin(name,parent,note,impact,plan,preview=False):
    from .panel_project import base,write
    old,_,_=base(name,parent,note,impact)
    ensure(old.get('embedded') and old['kind'] in ('draft','assembly'),'Закрепите единый проект')
    data=screen(registry(old),plan)
    prior=old.get('screening',{})
    existing={x['id']:x for x in prior.get('policies',[]) if x['role'] in ('require','exclude_resource')}
    active={x['id']:x for x in data['policies']}
    ensure(all(active.get(k)==v for k,v in existing.items()),'Ослабление обязательного условия запрещено')
    tests={x['id']:x for x in data.get('comparisons',[])}
    for x in prior.get('comparisons',[]):
        if x['use']=='condition':
            ensure(tests.get(x['id'])==x,'Нельзя снять обязательное сопоставление через повторный отбор')
    result=dict(screening=data['summary'],references=data['references'],scope_digest=digest(data))
    if preview:return dict(parent=parent,preview=True,**result)
    ensure(not data['summary']['unavailable'],'Перед закреплением проверьте приложения')
    ensure(data!=prior,'Эти границы уже закреплены')
    item=deepcopy(old)
    item['screening']=data
    return write(name,parent,item,note,**result)


def evaluate(it,model,data,proof):
    """A missing mandatory proof remains open. Routing alone cannot turn it green."""
    view=it.get('screening',{})
    defs={r['id']:r for r in view.get('rows',())}
    groups=defaultdict(list)
    for k,item in defs.items():groups[item['lead']].append(k)
    checks={q['id']:q for q in data.get('contract_results',()) if not q.get('retired')}
    uses=defaultdict(list)
    unique=defaultdict(list)
    for key,q in checks.items():
        uses[q['ref']].append(key)
        if q.get('experiment'):unique[q['experiment']].append(key)
    families=[]
    for lead,keys in sorted(groups.items()):
        selected=[k for k in keys if defs[k]['selected']]
        ids=[t for k in selected for t in uses[k]]
        if selected:
            families.append(dict(id=lead,parts=selected,attached=[k for k in selected if uses[k]],
                  untested=[k for k in selected if not uses[k]],other=sorted(set(keys)-set(selected)),
                  checks=ids,experiments=len({checks[i]['experiment']for i in ids if checks[i].get('experiment')})))
    actions=[]
    for p in view.get('policies',[]):
        key=p['ref']
        trials=p.get('tests') or uses[key]
        applicable=[checks[n] for n in trials if n in checks and checks[n]['ref']==key]
        result=None
        missing=sorted(set(trials)-{v['id'] for v in applicable})
        conflict=[]
        basis=proof.get(key,{})
        changed=bool(basis.get('outdated') or basis.get('amendment',{}).get('amendments') or
                     key in proof and not basis.get('active'))
        if p['role']=='exclude_resource':
            from .panel_scope_checks import designation
            kinds=set(designation(t) for t in p['categories'])
            keys=p.get('fields') or ('category','class','kind','type','role','article')
            for family,items in (('resources',list(model.get('resources',{}).values())),
                                 ('devices',data.get('network',{}).get('devices',[])),
                                 ('bodies',data.get('bodies',[])),('operators',data.get('input_mechanisms',[]))):
                for v in items:
                    matches=[k for k in keys if designation(v.get(k,'')) in kinds]
                    if matches:conflict.append(dict(group=family,id=v.get('id',v.get('signal')),fields=matches))
            result=False if conflict else True if data.get('network',{}).get('devices') or data.get('bodies') else None
        elif p['role'] in ('require','assess'):
            required=[v for v in applicable if v['use']=='condition'] if p['role']=='require' else applicable
            if any(v['passed'] is False for v in required):result=False
            elif required and not missing and all(v['passed'] is True for v in required) and (
                    p['role']!='require' or not p.get('tests') or len(required)==len(applicable)):result=True
        if changed and result is True:result=None
        actions.append(dict(id=p['id'],ref=key,role=p['role'],tests=trials,unbound=missing,
             changed=changed,in_review=bool(basis.get('review')),passed=result,conflict=conflict,
             diagnostic_failures=[v['id'] for v in applicable if v['use']!='condition' and v['passed'] is False],
             diagnostic_only=bool(applicable and not any(v['use']=='condition' for v in applicable)),
             blocking=p['role'] in ('require','exclude_resource') and result is not True))
    return dict(policies=actions,families=families,experiments=[
        dict(key=k,tests=v,refs=sorted({checks[t]['ref']for t in v}),required=any(checks[t]['use']=='condition'for t in v))
        for k,v in sorted(unique.items())])
