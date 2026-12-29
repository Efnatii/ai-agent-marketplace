"""Mixed-voltage functional projects. All writes arrive through the MY E3 tool schema."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
from copy import deepcopy
from . import storage as st, VERSION
from .common import digest,ensure,fields,integer,string,canonical,loads,ROOT,pathof,stem,home,now
PROFILE='mixed-panel/1'
def read(name,revision=None):
    with st.opened(name) as db:
        st.integrity(db)
        row=st.revision(db,revision)
        tag=st.meta(db)
    return row,{k:v for k,v in dict(name=tag['title'],revision=row['id'],fingerprint=row['fingerprint'],uid=tag['uid']).items()}
def handles(name):
    if not pathof(name).exists():return False
    with st.opened(name) as db:
        if st.version(db)!=st.FORMAT:return False
        return st.revision(db)['intent'].get('profile')==PROFILE
def pin(q,kind):
    fields(q,('name','revision','fingerprint'))
    row,t=read(q['name'],q['revision'])
    ensure(q['fingerprint']==t['fingerprint'],'Другая редакция источника '+q['name'])
    it=row['intent']
    ensure(it.get('profile')==PROFILE and it.get('kind')==kind,'Недопустимый вид родителя')
    ensure(read(q['name'])[1]['fingerprint']==t['fingerprint'],'Новая редакция родителя требует пересмотра')
    return t,it
def register(name,source,records,criteria):
    fields(source,('file','sha256','edition','sheet','date'),('references',))
    for k in ('file','edition','sheet','date'):string(source[k],280)
    def sig(v):return isinstance(v,str)and len(v)==64 and all(t in '0123456789abcdef'for t in v)
    ensure(sig(source['sha256']),'Требуется SHA-256 исходника')
    for f,h in source.get('references',{}).items():
        string(f,280);ensure(sig(h),'Неизвестный материал')
    ids=set();lines=set()
    for r in records:
        fields(r,('row','id','text','rest','area','lead','mode','source','locator','scope','groups','reason'),
            ('evidence','date','work','topic'))
        integer(r['row'])
        ensure(r['row'] not in lines and r['id'] not in ids,'Дубль основания')
        string(r['id'],180);string(r['text'],20000)
        for k,v in r.items():
            if k not in ('groups','row'):ensure(type(v)==str and len(v)<=20000,'Нужно текстовое поле '+k)
        ensure(type(r['groups'])==list and r['groups'],'Нет функции')
        for s in r['groups']:string(s,60)
        ids.add(r['id']);lines.add(r['row'])
    for c in criteria:
        fields(c,('id','text','source','sha256'))
        string(c['text'],12000);string(c['source'],280);string(c['id'],50)
        ensure(c['id'] not in ids and sig(c['sha256']),'Дубль критерия либо пропуск источника')
        ids.add(c['id'])
    check=sorted(r['lead'] for r in records if r['lead'] and r['lead'] not in ids)
    ensure(not check,'Отсутствуют ведущие записи '+str(check[:12]))
    intent=dict(profile=PROFILE,kind='registry',source=source,records=records,criteria=criteria)
    return dict(st.create(name,intent,note='P0 · закреплённый реестр и критерии автора'),count=len(records),criteria=len(criteria))
def module(name,register,module):
    import_marker=pin(register,'registry')
    t,r=import_marker
    from .panel_rules import validate
    validate(module,r)
    intent=dict(profile=PROFILE,kind='module',register=t,module=module)
    return dict(st.create(name,intent,note='P3 · функциональные условия от закреплённого P0'),module=module['id'])
def source_set(parents,settings):
    from .panel_rules import policy,validate,join
    reg=None;refs=[];mods=[]
    for parent in parents:
        own,it=pin(parent,'module')
        if reg is None:reg=it['register']
        ensure(reg==it['register'],'Модули используют разные основания')
        ensure(own['uid'] not in {a['uid']for a in refs},'Повторный родитель')
        refs.append(own);mods.append(it['module'])
    ensure(reg,'Нет модулей')
    issuer,r=pin({k:v for k,v in reg.items()if k!='uid'},'registry')
    ensure(issuer==reg,'Реестр с тем же именем заменён')
    for m in mods:validate(m,r)
    intent=dict(profile=PROFILE,kind='assembly',register=reg,parents=refs,registry=r,modules=mods,settings=policy(settings))
    join(intent)
    return intent
def assemble(name,parents,settings):
    it=source_set(parents,settings)
    return dict(st.create(name,it,note='Общая сборка · зафиксированы версии модулей и реестра'),
                modules=[m['id']for m in it['modules']],register=it['register']['fingerprint'])
def drift(it):
    obs=[]
    for t in (([it['register']] if 'register' in it else [])+it.get('parents',[])):
        try:
            _,v=read(t['name'])
            if v!=t:obs.append(dict(project=t['name'],status='changed',pinned=t['revision'],latest=v['revision']))
        except (OSError,ValueError,RuntimeError) as e:
            obs.append(dict(project=t['name'],status='unavailable',reason=str(e)[:150]))
    return obs
def state(name,rev=None):
    row,t=read(name,rev)
    it=row['intent']
    ensure(it.get('profile')==PROFILE,'Проект не относится к профилю panel')
    dif=drift(it)
    return row,t,it,dif,digest([t,dif])
def propose(name,parent,note,impact,logic=None,settings=None,parents=None):
    from .panel_rules import validate,policy
    _,_,it,dif,expected=state(name,parent)
    check=read(name)[1]
    ensure(parent==check['revision'] and impact==expected,'Перечитайте актуальное влияние')
    string(note,1400)
    if it['kind']=='assembly':
        ensure(logic is None,'Измените формулу в модуле и повторно закрепите родителей')
        new=source_set(parents or [{k:v for k,v in p.items()if k!='uid'}for p in it['parents']],settings or it['settings'])
        ensure(new['register']==it['register'],'Замена оснований требует отдельного решения автора')
    elif it['kind']=='module':
        ensure(not dif and type(logic)==dict and logic and settings is None and parents is None,'Правке подлежит только P3 действующего модуля')
        new=deepcopy(it)
        for out,body in logic.items():
            fields(body,('expr','refs'),('required','reset','delay_ms','release_ms'))
            ensure(out in new['module']['logic'],'Добавление выхода требует исходного условия')
            rule=new['module']['logic'][out]
            ensure(set(body['refs'])==set(rule['refs']),'Нельзя отменять основания')
            rule.update(body)
        validate(new['module'],read(it['register']['name'])[0]['intent'])
    else:raise ValueError('Изменение реестра требует отдельного решения владельца')
    with st.opened(name,True) as db:return st.append(db,parent,new,note)
def inspect(name,rev=None,section='overview',offset=0,limit=20):
    row,t,it,dif,impact=state(name,rev)
    d=dict(t,profile=PROFILE,kind=it['kind'],impact=impact,drift=dif,current=not dif,
           parents=it.get('parents',[]),register=it.get('register'),note=row['note'])
    if section in ('overview','impact','builds','history'):
        d['modules']=[x['id']for x in it.get('modules',[it['module']] if 'module'in it else [])]
        if it['kind']=='registry':d.update(count=len(it['records']),criteria=len(it['criteria']),sheet=it['source']['sheet'])
        if it['kind']=='assembly':
            try:
                with st.opened(name) as db:
                    b=st.build(db,rev=row['id'],metadata_only=True)
                d.update(build=b['build'],summary=b['summary'],identity=b['identity'])
            except ValueError as exc:
                if 'Нет завершённой'not in str(exc):raise
    elif section=='requirements':
        q=it if it['kind']=='registry'else it.get('registry')
        if not q:q=read(it['register']['name'],it['register']['revision'])[0]['intent']
        records=q['records']+q['criteria']
        d.update(total=len(records),items=records[offset:offset+min(200,limit)])
    elif section=='logic':
        a=it.get('modules',[it.get('module',{})]);d.update(total=len(a),items=a[offset:offset+limit])
    else:raise ValueError('Раздел доступен у компактного проекта')
    return d
def engine_hash():
    from .build import engine_info
    code=sorted((ROOT/'engine').glob('panel*.py'))
    return digest([engine_info(),[(p.name,sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest())for p in code]])
def compiled(name,revision=None,build_id=None):
    with st.opened(name) as db:
        st.integrity(db)
        return st.build(db,build_id=build_id,rev=revision,selective=True)
def compile_project(name,revision=None):
    from .panel_solve import solve
    r,t,it,dif,impact=state(name,revision)
    ensure(it['kind']=='assembly','Соберите проект из модулей. Один модуль допустим.')
    ensure(not dif,'Требуется перепроверить зависимости '+str(dif[:2]))
    ensure(t==read(name)[1],'Компиляция возможна для актуальной редакции')
    ver=engine_hash()
    summary,proof,res=solve(it)
    ensure(ver==engine_hash() and not drift(it),'Источники изменены во время компиляции')
    with st.opened(name,True) as db:
        ensure(st.latest(db)==r['id'] and st.revision(db,r['id'])['fingerprint']==t['fingerprint'],'Редакция изменилась')
        deps={}
        for stage,body in res.items():
            key=digest([ver,stage,body])
            prior=st.cache_get(db,key,stage)
            if prior is None:st.cache_put(db,key,stage,body)
            else:ensure(prior==body,'Ошибка повторного применения')
            deps[stage]=[key,prior is not None]
        num=st.store_build(db,t['revision'],ver,summary,proof,deps)
    b=compiled(name,build_id=num)
    ensure(b['results']==res and b['proof']==proof,'Результаты изменены после открытия')
    return dict(project=name,revision=t['revision'],build=num,summary=summary,identity=b['identity'],stages=sorted(res),engine=ver)
def verify(name,build_id=None):
    from .panel_solve import solve
    b=compiled(name,build_id=build_id)
    rev,t,it,dif,_=state(name,b['revision'])
    ver=engine_hash()
    summary,proof,res=solve(it)
    changes=sorted(k for k in sorted(set(res)|set(b['results'])) if k not in res or k not in b['results']or digest(res[k])!=digest(b['results'][k]))
    replay=not changes and digest(summary)==digest(b['summary']) and digest(proof)==digest(b['proof'])
    current=read(name)[1]==t and not dif and ver==b['engine']
    return dict(project=name,revision=t['revision'],build=b['build'],identity=b['identity'],engine=ver,engine_match=ver==b['engine'],
        fresh=True,current=current,drift=dif,replay=replay,stage_diff=changes,stages=len(res),
        passed=bool(current and replay and summary.get('passed')),summary=summary,manufacturing=False)
def panel_read(name,section,build_id=None,offset=0,limit=100,**kwargs):
    b=compiled(name,build_id=build_id)
    if section=='proof':x=[dict(record=k,**v)for k,v in b['proof'].items()]
    elif section=='summary':x=b['summary']
    else:
        ensure(section in b['results'],'Разделы '+', '.join(b['results']))
        x=b['results'][section]
    out=dict(build=b['build'],identity=b['identity'],revision=b['revision'],section=section)
    if type(x)==list:return dict(out,total=len(x),items=x[offset:offset+min(limit,1000)])
    return dict(out,data=x)
def route(key,args):
    if key=='panel_register':return register(**args)
    if key=='panel_module':return module(**args)
    if key=='panel_assemble':return assemble(**args)
    if key=='panel_propose':return propose(**args)
    if key=='panel_read':return panel_read(**args)
    if key=='panel_test':
        from .panel_solve import test
        b=compiled(args['name'],build_id=args.get('build_id'))
        ensure(b['engine']==engine_hash(),'Обновлён решатель. Требуется повторная компиляция.')
        return test(dict(b,project=args['name']),args['scenario'])
    if key=='inspect':return inspect(**args)
    if key=='compile':return compile_project(**args)
    if key=='verify':return verify(**args)
    if key=='report':
        from .panel_view import view
        b=compiled(args['name'],build_id=args.get('build_id'))
        return view(args['name'],b)
    if key in ('network','progress','tree','timing','evidence','system'):
        section={'network':'network','progress':'summary','tree':'tree','timing':'times','evidence':'proof','system':'states'}[key]
        return panel_read(args['name'],section,args.get('build_id'),args.get('offset',0),args.get('limit',100))
    raise ValueError('Прямое изменение схемы не поддерживается. Используйте panel_propose для формальной логики.')
