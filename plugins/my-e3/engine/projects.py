"""Project authoring API. There is no circuit or build patch operation."""
from __future__ import annotations
from copy import deepcopy
import uuid

from . import FORMAT,ledger,library,storage as st
from .common import (canonical,digest,ensure,fields,integer,now,pathof,pick,
                     rid,sequence,stem,string,symbol,unique)


def read(name,rev=None):
    with st.opened(name) as db:
        ensure(st.version(db)==FORMAT,'Проект 0.1. Откройте его историю или импортируйте нужную редакцию.')
        return st.meta(db),st.revision(db,rev)


def parents_of(row):
    return [{k:v for k,v in p.items()if k!='snapshot'}for p in row['intent']['parents']]


def parent_observations(pins):
    out=[]
    sources={}
    for p in pins:
        sources[p['uid']]={k:p[k] for k in ('name','uid','revision','fingerprint')}
        for q in p['lineage']:
            sources.setdefault(q['uid'],q)
    for obj in sources.values():
        found=dict(obj,status='pinned',requires_review=False)
        try:
            meta,live=read(obj['name'])
            current=live['fingerprint']
            if meta['uid']!=obj['uid']:
                found.update(status='different_project',requires_review=True)
            elif current!=obj['fingerprint']:
                found.update(status='new_revision',head=live['id'],head_fingerprint=current,requires_review=True)
        except (OSError,ValueError,st.sqlite3.Error):
            found.update(status='offline',requires_review=True)
        out.append(found)
    return out


def locks(entries,uid):
    result=[]
    lineage={uid:None}
    for pin in sequence(entries,16,True):
        fields(pin,('name','revision'),('fingerprint',))
        name=stem(pin['name'])
        meta,r=read(name,integer(pin['revision']))
        if 'fingerprint' in pin:
            ensure(pin['fingerprint']==r['fingerprint'],'Редакция родителя изменилась')
        ensure(meta['uid']!=uid,'Проект не может наследовать самого себя')
        ensure(not any(x['uid']==meta['uid'] for x in result),'Родитель уже подключён')
        intent=r['intent']
        model=ledger.prepare(intent)
        blocks=[z for z in model['issues']if z['reason'] not in ('empty','missing_supply','unused')]
        ensure(not blocks,'У родителя есть неразрешённые изменения '+str(blocks[:2]))
        own=dict(name=name,uid=meta['uid'],revision=r['id'],fingerprint=r['fingerprint'])
        prior={}
        for p in intent['parents']:
            for item in [*p['lineage'],{k:p[k]for k in own}]:
                prior[item['uid']]=item
        for item in [own,*prior.values()]:
            ensure(item['uid']!=uid,'Цикл наследования проектов')
            old=lineage.setdefault(item['uid'],item['fingerprint'])
            ensure(old==item['fingerprint'],'Не совпали редакции общего предка')
        # The derived table of requirements, cards and functions is snapshotted.
        # Search preferences and computed circuits are deliberately local.
        result.append(dict(**own,lineage=list(prior.values()),snapshot=deepcopy(model['source'])))
    return result


def current_issues(intent,model):
    problems=list(model['issues'])
    obs=parent_observations(intent['parents'])
    for item in obs:
        token=digest(item)
        reason=intent['pin_ack'].get(token)
        if item['requires_review'] and not reason:
            problems.append(dict(reason='parent_review',area=item['name'],
                                 text='Родитель изменился или недоступен. Выберите редакцию либо подтвердите сохранённую копию.'))
        if reason:
            item.update(retained=reason,requires_review=False)
    return problems,obs


def new(name,spec,parents=None,*,source=None):
    fields(spec,(),('requirements','cards','logic','settings'))
    local={'requirements':[],'changes':[],'logic':{},'settings':{},'cards':[]}
    local.update(deepcopy(spec))
    for key in ('requirements','cards'):
        items=sequence(local[key],2000 if key=='requirements' else 50,True)
        codes=[x['id']if key=='requirements'else x['code']for x in items]
        ensure(len(set(codes))==len(codes),'В локальном проекте повторяется идентификатор')
    fields(local['logic'],(),local['logic'])
    uid=uuid.uuid4().hex
    pinned=locks(parents if parents is not None else [],uid)
    ensure(local['requirements'] or local['cards'] or pinned,'Сначала внесите требования P0 или выберите родителя')
    ensure(not any(stem(name).casefold()==p['name'].casefold()for p in pinned),'Нужен отдельный файл')
    # Pin the data needed for later inspection, even when the installed catalog evolves.
    bundle=deepcopy(dict(cards=library.DEFAULTS,settings=ledger.DEFAULT_SETTINGS,recipes=library.RECIPES))
    intent=dict(local=local,parents=pinned,reviews={},pin_ack={},audit=[],bundle=bundle)
    if source is not None:
        intent['import']=source
    initial=ledger.prepare(intent)
    intent['reviews']={n:v for n,v in initial['review_keys'].items()if n in initial['logic']}
    if source is not None and source.get('needs_review'):
        intent['reviews']={}
    current=ledger.prepare(intent)
    issues,obs=current_issues(intent,current)
    result=st.create(name,intent,uid=uid)
    return dict(result,format=FORMAT,issues=issues,parents=obs)


def impact(before,after):
    old=ledger.prepare(before)
    new=ledger.prepare(after)
    def different(a,b):
        return sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    rules=different(old['active'],new['active'])
    local=different(old['logic'],new['logic'])
    touched=set(local)
    for k in rules:
        for m in (old,new):
            touched.update(m['bindings'].get(k,[]))
    changes=different(old['options'],new['options'])
    confirmed=different(before['reviews'],after['reviews'])
    for option in changes:
        if option in ('bands','timer','families','products','separate','focus'):
            v1,v2=old['options'][option],new['options'][option]
            touched.update(different(v1,v2) if type(v1)is dict else set(v1)^set(v2))
        elif option not in ('workers','seed'):
            touched.update(new['functions'])
    cards=different(old['lib'],new['lib'])
    if set(cards)&(set(new['options']['catalog'])|set(old['options']['catalog'])):
        touched.update(new['functions'])
    related=set(touched)
    for q in touched:
        for model in (new,old):
            related.update(model['successors'].get(q,[]))
    changed=sorted(related & (set(old['functions'])|set(new['functions'])))
    return dict(requirements=rules,logic=local,cards=cards,settings=changes,reviewed=confirmed,
                affected=changed,unchanged=sorted(set(new['functions'])-related),
                shared_recheck=bool(changed or changes),
                note='Связанные зоны проверяются по входам, общим катушкам и питанию. Изменение затронутого вывода не редактирует сеть.')


def preview(name,rev=None,section='overview',offset=0,limit=50):
    integer(offset,0)
    integer(limit,1,200)
    with st.opened(name) as db:
        if st.version(db)==1:
            from .legacy import inspect_old
            return inspect_old(db,rev)
        row=st.revision(db,rev)
        versions=[dict(r)for r in db.execute('SELECT id,parent,note,at,fingerprint FROM revision ORDER BY id DESC LIMIT 80')]
        builds=[dict(r)for r in db.execute('SELECT id,rev,identity,at,engine FROM build ORDER BY id DESC LIMIT 80')]
        header=st.meta(db)
        prior=st.revision(db,row['parent'])['intent']if row['parent']else None
    s=row['intent']
    model=ledger.prepare(s)
    issues,obs=current_issues(s,model)
    overview=dict(project=stem(name),format=FORMAT,uid=header['uid'],revision=row['id'],parent=row['parent'],
        fingerprint=row['fingerprint'],requirements=len(model['active']),functions=model['order'],
        catalogue=dict(frozen=model['frozen_catalog'],count=len(model['lib']),fingerprint=digest(model['lib'])),
        parents=obs,issues=issues,builds=builds[:12],mandatory_review=bool(issues),pending=model['pending'],
        latest_build=next((z['id'] for z in builds if z['rev']==row['id']),None),manufacturing=False)
    if section=='overview':
        return overview
    if section=='impact':
        return dict(overview,review_keys=model['review_keys'],observations_checksum=digest(obs),
                    delta=impact(prior,s)if prior else {})
    if section=='logic':
        return dict(overview,logic=model['logic'],edges=model['edges'],settings=model['options'])
    data={'history':versions,'builds':builds,'audit':s['audit'],'requirements':[
        dict(r,active=k in model['active'],bound=model['bindings'].get(k,[]))
        for k,r in model['history'].items()],'library':list(model['lib'].values())}
    pick(section,data)
    rows=data[section]
    return dict(revision=row['id'],total=len(rows),offset=offset,items=rows[offset:offset+limit])


def save(name,old,intent,note,branch):
    note=string(note,1500)
    ensure(type(branch)is bool,'branch должен быть boolean')
    checked=ledger.prepare(intent)
    issues,_=current_issues(intent,checked)
    delta=impact(old['intent'],intent)
    with st.opened(name,True)as db:
        ensure(st.revision(db,old['id'])['fingerprint']==old['fingerprint'],'Основание изменилось во время работы')
        # The previous build is selected once, at revision creation. Later runs on the
        # old revision cannot rewrite the comparison baseline of the new one.
        prior=db.execute('SELECT id,identity FROM build WHERE rev=? ORDER BY id DESC LIMIT 1',(old['id'],)).fetchone()
        if prior:intent['baseline']=dict(build=prior[0],identity=prior[1])
        stored=st.append(db,old['id'],intent,note,branch=branch)
    return dict(stored,project=stem(name),issues=issues,delta=delta,build=None,manufacturing=False)


def propose(name,parent,note,logic=None,settings=None,changes=None,parents=None,
            drop_logic=None,branch=False):
    meta,r=read(name,integer(parent))
    s=deepcopy(r['intent'])
    local=s['local']
    if parents is not None:
        s['parents']=locks(parents,meta['uid'])
        s['pin_ack']={}
    if settings is not None:
        fields(settings,(),ledger.DEFAULT_SETTINGS)
        local['settings'].update(deepcopy(settings))
    if changes is not None:
        for raw in sequence(changes,128):
            ensure('state' not in raw and 'review' not in raw,'Решение нельзя принять через предложение')
            x=dict(raw,state='pending')
            ledger.record(x,True)
            local['changes'].append(x)
    if drop_logic is not None:
        for key in unique(drop_logic,16):
            ensure(key in local['logic'],'Нет своей формулы '+key)
            del local['logic'][key]
            s['reviews'].pop(key,None)
    changed=[]
    if logic is not None:
        ensure(type(logic) is dict,'Формулы задаются по выходам')
        prior=ledger.collect(s)['logic']
        for key,body in logic.items():
            ledger.logic_entry(key,body)
            if prior.get(key)!=body:
                if any(prior.get(key,{}).get(f)!=body[f] for f in ('expr','refs')):
                    changed.append(key)
                local['logic'][key]=deepcopy(body)
    model=ledger.prepare(s)
    for n in changed:
        if n in model['review_keys']:
            s['reviews'][n]=model['review_keys'][n]
    return save(name,r,s,note,branch)


def owner_review(name,parent,note,*,accept=None,reject=None,confirm=None,retain=None):
    """Explicit operator decision, invoked by a local command only. Never in the MCP table."""
    _,row=read(name,integer(parent))
    note=string(note,1200)
    intent=deepcopy(row['intent'])
    decisions={}
    for group,state in [(accept,'accepted'),(reject,'rejected')]:
        if group is not None:
            for q in unique(group):
                rid(q)
                ensure(q not in decisions,'Противоречивое решение по '+q)
                decisions[q]=state
    outstanding=set(decisions)
    for entry in intent['local']['changes']:
        key=entry['id']
        if key in decisions:
            ensure(entry['state']=='pending','Запись уже рассмотрена')
            entry['review']=note
            entry['state']=decisions[key]
            outstanding.remove(key)
    ensure(not outstanding,'Нет локальных предложений '+', '.join(sorted(outstanding)))
    if confirm is not None:
        ensure(not decisions,'Сначала рассмотрите решение, затем откройте влияние и подтвердите связанные функции')
        problems=ledger.prepare(intent)
        waiting={t['area'] for t in problems['issues'] if t['reason']=='confirm'}
        ensure(type(confirm)is dict and confirm,'Нужна таблица подтверждаемых отпечатков')
        for n,signature in confirm.items():
            ensure(n in waiting and signature==problems['review_keys'].get(n),'Нет такого ожидающего подтверждения для '+n)
            ensure(not any(p['area']==n and p['reason']!='confirm'for p in problems['issues']),
                   'Сначала исправьте ссылки или логику '+n)
            intent['reviews'][n]=signature
    if retain is not None:
        ensure(not decisions,'Просмотрите новые редакции отдельно')
        _,obs=current_issues(intent,ledger.prepare(intent))
        ensure(retain==digest(obs),'Состояние родительских проектов поменялось')
        needs=[record for record in obs if record['requires_review']]
        ensure(needs,'Нечего подтверждать')
        for item in needs:
            intent['pin_ack'][digest(item)]=note
    ensure(decisions or confirm or retain,'Нет предмета рассмотрения')
    intent['audit'].append(dict(previous=parent,at=now(),decisions=decisions,confirm=confirm,retain=retain,note=note))
    return save(name,row,intent,note,False)
