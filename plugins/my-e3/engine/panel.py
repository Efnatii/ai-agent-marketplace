"""Mixed-voltage functional projects. All writes arrive through the MY E3 tool schema."""
from __future__ import annotations
from hashlib import sha256
from pathlib import Path
from copy import deepcopy
from . import storage as st, VERSION
from .common import digest,ensure,fields,integer,string,canonical,loads,ROOT,pathof,stem,home,now
PROFILE='mixed-panel/1'
def read(name,revision=None,*,current_reason=None):
    with st.opened(name) as db:
        st.integrity(db)
        row=st.revision(db,revision)
        if current_reason:
            ensure(row['id']==st.latest(db),current_reason)
        tag=st.meta(db)
    return row,dict(name=tag['title'],revision=row['id'],fingerprint=row['fingerprint'],uid=tag['uid'])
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
def register(name,source,records,criteria,layout=None):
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
    from .panel_source import check as compare_source, source_status
    if layout is not None or source['file'].casefold().endswith('.xlsx'):
        ensure(layout,'Для книги нужны header, columns и titles в layout')
        intent['source_receipt']=compare_source(intent,layout)
    return dict(st.create(name,intent,note='P0 · закреплённый реестр и критерии автора'),
                count=len(records),criteria=len(criteria),source=source_status(intent))
def module(name,register,module):
    import_marker=pin(register,'registry')
    t,r=import_marker
    from .panel_rules import validate
    validate(module,r)
    from .panel_ratings import supplied
    supplied(module)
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
    for t in (([it['register']] if it.get('register') else [])+it.get('parents',[])):
        try:
            _,v=read(t['name'])
            if v!=t:obs.append(dict(project=t['name'],status='changed',pinned=t['revision'],latest=v['revision']))
        except (OSError,ValueError,RuntimeError) as e:
            obs.append(dict(project=t['name'],status='unavailable',reason=str(e)[:150]))
    return obs
def state(name,rev=None,*,current_reason=None):
    # Compare against the head inside this exact transaction. A second full
    # read does not protect a subsequent commit. Every writer still checks
    # the current revision again at the actual transaction boundary.
    row,t=read(name,rev,current_reason=current_reason)
    it=row['intent']
    ensure(it.get('profile')==PROFILE,'Проект не относится к профилю panel')
    dif=drift(it)
    return row,t,it,dif,digest([t,dif])
def propose(name,parent,note,impact,logic=None,settings=None,parents=None,sensors=None,design=None,preview=False,target=None):
    from .panel_rules import validate,policy
    _,_,it,dif,expected=state(name,parent,current_reason='Перечитайте актуальное влияние')
    ensure(impact==expected,'Перечитайте актуальное влияние')
    string(note,1400)
    if it.get('embedded'):
        from .panel_project import record_impact,revise_logic,write
        ensure(parents is None and (logic or settings or sensors or design),'Выберите условия функции, входа или политику поиска')
        new=deepcopy(it)
        if design is not None:
            from .panel_design import revise
            revise(new,design)
        if settings is not None:
            from .panel_search import configure
            configure(new,settings)
        revise_logic(it,new,logic or {},sensors)
        diff=record_impact(it,new,parent,note)
        ensure(it['settings']!=new['settings'] or it['modules']!=new['modules'] or it.get('regions')!=new.get('regions'),'Исходные условия не изменились')
        from .panel_intent_gate import check as retry_check
        gate=retry_check(name,parent,it,new,diff,target)
        if gate['blocked']:return dict(gate,preview=preview,parent=parent,written=False,
                                        removed_settings=diff['removed_settings'])
        if new.get('reviews') and new['reviews'][-1].get('parent')==parent:
            new['reviews'][-1]['intervention']=dict(target=target,base=gate.get('base'),
                change=diff['field_changes'],policy_fields=diff['policy_fields'],kind=gate.get('reason'),
                hypothesis=note)
        if preview:
            from .panel_delta import risk
            return dict(name=name,preview=True,parent=parent,impact=expected,affected=diff,
                        at_risk=risk(name,parent,diff),retry_decision=gate,
                        review=[p['id'] for p in new.get('reviews',[])])
        return write(name,parent,new,note,affected=diff,retry_decision=gate,review=[p['id'] for p in new.get('reviews',[])])
    ensure(target is None,'Для выбора цели нужна единая сборка')
    ensure(not preview and design is None,'Условия исполнения и проверка влияния доступны в автономном проекте')
    ensure(sensors is None,'Входную функцию уточняют в автономном файле')
    if it['kind']=='assembly':
        ensure(logic is None,'Измените формулу в модуле и повторно закрепите родителей')
        new=source_set(parents or [{k:v for k,v in p.items()if k!='uid'}for p in it['parents']],settings or it['settings'])
        ensure(new['register']==it['register'],'Замена оснований требует отдельного решения автора')
    elif it['kind']=='module':
        ensure(not dif and type(logic)==dict and logic and settings is None and parents is None,'Правке подлежит только P3 действующего модуля')
        new=deepcopy(it)
        for out,body in logic.items():
            fields(body,('expr','refs'),('reset','delay_ms','release_ms'))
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
    from .panel_source import source_status
    if it.get('study'):
        d['study']=dict(options=[x['id']for x in it['study']['options']],target=it['study']['target'],
                        max_trials=it['study']['max_trials'],active='BASE')
    d.update(single_file=bool(it.get('embedded') or it['kind']=='registry'),source_check=source_status(it),
             pending_decisions=sum(x['state']=='pending' for x in it.get('decisions',[])),
             pending_review=len(it.get('reviews',[])))
    def part(items):
        d.update(total=len(items),items=items[offset:offset+min(200,limit)])
    if section in ('decisions','reviews','modules','contracts'):
        a=it.get(section,[])
        if section=='modules':
            a=[dict(id=m['id'],title=m['title'],applies=m['applies'],
                    logic=len(m.get('logic',{})),duties=len(m.get('duties',[]))) for m in a]
        if section=='reviews':a=a+it.get('review_log',[])
        part(a)
    elif section in ('builds','history'):
        with st.opened(name) as db:
            table,cols=('build','id,rev,engine,at,identity') if section=='builds' else ('revision','id,parent,note,at,fingerprint')
            part([dict(r) for r in db.execute('SELECT '+cols+' FROM '+table+' ORDER BY id DESC')])
    elif section in ('overview','impact'):
        d['modules']=[x['id']for x in it.get('modules',[it['module']] if 'module'in it else [])]
        if it['kind']=='registry':d.update(count=len(it['records']),criteria=len(it['criteria']),sheet=it['source']['sheet'])
        if it['kind']=='draft':
            from .panel_rules import join
            d['unresolved']=join(it,draft=True)['unresolved']
        if section=='impact':
            d.update(settings=it.get('settings'),regions=it.get('regions',{}))
            d.update(frozen=it.get('frozen'),review=[a['id'] for a in it.get('reviews',[])],
                     decisions=[a['id'] for a in it.get('decisions',[]) if a['state']=='pending'])
        if it['kind']=='assembly':
            d.update(sources_current=not dif,head_revision=read(name)[1]['revision'],
                     engine_match=None,build_current=False)
            try:
                with st.opened(name) as db:
                    b=st.build(db,rev=row['id'],metadata_only=True)
                same=b['engine']==engine_hash()
                active=not dif and same and d['head_revision']==row['id']
                d.update(build=b['build'],summary=b['summary'],identity=b['identity'],
                         engine_match=same,build_current=active,current=active)
            except ValueError as exc:
                if 'Нет завершённой'not in str(exc):raise
    elif section=='requirements':
        q=it if it['kind']=='registry'else it.get('registry')
        if not q:q=read(it['register']['name'],it['register']['revision'])[0]['intent']
        from .panel_regime import extra
        records=q['records']+q['criteria']+extra(it)
        d.update(total=len(records),items=records[offset:offset+min(200,limit)])
    elif section=='logic':
        a=it.get('modules',[it.get('module',{})]);d.update(total=len(a),items=a[offset:offset+limit])
    else:raise ValueError('Раздел доступен у компактного проекта')
    return d
# Only these files implement post-synthesis placement and channel studies.
# Unknown additions always invalidate the electrical calculation.
LAYOUT_SOURCES=frozenset(('panel_space.py','panel_grid.py','panel_rows.py','panel_trunks.py',
    'panel_swing.py','panel_route.py','panel_locality.py','panel_wireway.py',
    'panel_spines.py','panel_segregation.py','panel_passage.py','panel_joint_routes.py',
    'panel_access.py','panel_seats.py','panel_harness.py','panel_space_review.py',
    'envelopes.json','wireways.json'))


def refresh_catalogues():
    """A long-lived preview must not supply last session's data to a fresh solve."""
    from . import (panel_grading,panel_ingress,panel_group_contacts,panel_supervised,
                   panel_mcb,panel_technology,panel_wireway)
    for func in (panel_grading.profiles,panel_ingress.choices,panel_group_contacts.choices,
                 panel_supervised.devices,panel_mcb.catalogue,panel_technology.devices,panel_wireway.catalogue):
        func.cache_clear()


def engine_hash(*,geometry=True):
    from .build import engine_info
    # Rendering a signed build is read-only. A palette or toolbar change
    # cannot alter the calculation and should not invalidate its witnesses.
    code=sorted(p for p in (ROOT/'engine').glob('panel*.py') if p.name!='panel_view.py')
    code.extend(sorted((ROOT/'engine'/'profiles').rglob('*.py')))
    code.append(ROOT/'engine'/'atlas.py')
    # The public atlas has a fixed three-file contract. The independent
    # solver catalogues affect computation, the example projects do not.
    catalogues=ROOT/'resources'/'catalogues'
    code.append(ROOT/'resources'/'index.json')
    code.extend(sorted(catalogues.rglob('*.json')))
    if not geometry:
        code=[p for p in code if p.parent not in (ROOT/'engine',catalogues) or p.name not in LAYOUT_SOURCES]
    return digest([engine_info(),[(p.relative_to(ROOT).as_posix(),sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest())for p in code]])
def compiled(name,revision=None,build_id=None):
    with st.opened(name) as db:
        st.integrity(db)
        return st.build(db,build_id=build_id,rev=revision,selective=True)
def confirm_cold_read(snapshot,summary,proof,stages):
    """Compare the logical JSON of each stage without serializing a lazy Mapping.

    A tuple is a JSON array on disk. Python equality is also too permissive for
    integers and booleans. Use the original content addresses on both sides.
    """
    ensure(digest(snapshot['proof'])==digest(proof) and digest(snapshot['summary'])==digest(summary),
           'Изменился итог или основание после открытия')
    stored=snapshot['results']
    ensure(stored.keys()==stages.keys()==snapshot['deps'].keys(),'Изменился состав этапов после открытия')
    for key,source in stages.items():
        expected=snapshot['deps'][key][0]
        ensure(digest([PROFILE,key,source])==expected and digest([PROFILE,key,stored[key]])==expected,
               'Изменён результат этапа после открытия '+key)
def compile_project(name,revision=None,_token=None,*,_ticket_stamp=None):
    from .panel_solve import solve
    from .panel_jobs import Run
    refresh_catalogues()
    r,t,it,dif,impact=state(name,revision,current_reason='Компиляция возможна для актуальной редакции')
    if _token is not None:
        ensure(_ticket_stamp and t['fingerprint']==_ticket_stamp,'Редакция изменилась до передачи задания')
    ensure(it['kind']=='assembly','Соберите проект из модулей. Один модуль допустим.')
    ensure(not dif,'Требуется перепроверить зависимости '+str(dif[:2]))
    ver=engine_hash()
    run=Run(name,ver,r['id'],_token)
    prior_build=run.previous(it)
    def done(b,existing):
        from .panel_release import issue,counts,alert
        measured=counts(b)
        warning=alert(name,b)
        answer=dict(issue(b,measured),counters=measured,change=warning,
                    project=name,revision=t['revision'],build=b['build'],summary=b['summary'],
                    identity=b['identity'],stages=sorted(k for k in b['results'] if not k.startswith('trial.')),engine=ver,
                    reused_build=existing,reuse=run.stats())
        from . import VERSION,PLUGIN_VERSION
        answer.update(cold_read=True,plugin_version=PLUGIN_VERSION)
        if _token:
            with st.opened(name,True) as db:
                ensure(st.latest(db)==t['revision'] and
                       st.revision(db,r['id'])['fingerprint']==t['fingerprint'] and ver==engine_hash(),
                       'После записи изменилась редакция или версия движка')
                st.update(db,_token,dict(phase='finished',version=VERSION,plugin_version=PLUGIN_VERSION,
                          engine=ver,cold_read=True,outcome=answer),'complete',b['build'])
        return answer
    if prior_build and prior_build['revision']==t['revision']:
        # A previous process may have stopped between the durable write and
        # verification. Check *all* stored stages on a fresh connection.
        run.progress('reopen',candidate=prior_build['build'])
        reopened=compiled(name,build_id=prior_build['build'])
        ensure(reopened['identity']==prior_build['identity'],'Во время проверки изменился результат')
        confirm_cold_read(reopened,prior_build['summary'],prior_build['proof'],prior_build['results'])
        run.hits['complete']=1
        ensure(read(name)[1]==t and not drift(it) and engine_hash()==ver,'Изменились источники расчёта')
        return done(prior_build,True)
    try:
        summary,proof,res=solve(it,run,prior_build)
    finally:
        run.close()
    run.progress('pack')
    ready=list(run.prepared())
    stages=[st.prepared_memo(digest([PROFILE,s,v]),s,st._encode(v))for s,v in res.items()]
    ensure(ver==engine_hash() and not drift(it),'Источники изменены во время компиляции')
    run.progress('save')
    with st.opened(name,True) as db:
        ensure(st.latest(db)==r['id'] and st.revision(db,r['id'])['fingerprint']==t['fingerprint'],'Редакция изменилась')
        for item in ready:st.save_memo(db,item)
        deps={}
        for item in stages:
            key,stage=item[:2]
            reused=st.save_memo(db,item)
            deps[stage]=[key,bool(reused and (stage in run.restored or prior_build and stage not in ('contract_results',)))]
        num=st.store_build(db,t['revision'],ver,summary,proof,deps)
        # Expose an address for recovery in the same transaction. An attempt
        # never claims success before comparison with the reopened result.
        run.progress('reopen',publishing=db,candidate=num)
    del ready,stages
    b=compiled(name,build_id=num)
    confirm_cold_read(b,summary,proof,res)
    run.progress('checked',notify=False)
    return done(b,False)
def verify(name,build_id=None,*,expected=None):
    from .panel_solve import solve
    from .panel_jobs import mark
    refresh_catalogues()
    b=compiled(name,build_id=build_id)
    if expected is not None:ensure(b['identity']==expected,'Изменилась проверяемая сборка')
    rev,t,it,dif,_=state(name,b['revision'])
    from .panel_regime import check_scope
    check_scope(name,it,'verify')
    ver=engine_hash()
    summary,proof,res=solve(it)
    mark(None,'compare')
    changes=sorted(k for k in sorted(set(res)|set(b['results'])) if k not in res or k not in b['results']or digest(res[k])!=digest(b['results'][k]))
    summary_match=digest(summary)==digest(b['summary'])
    proof_match=digest(proof)==digest(b['proof'])
    replay=not changes and summary_match and proof_match
    dif=dif or drift(it)
    current=read(name)[1]==t and not dif and ver==b['engine']==engine_hash()
    from .panel_release import issue,counts
    from . import PLUGIN_VERSION
    measured=counts(b)
    result=issue(b,measured)
    result.pop('manufacturing')
    if not replay or not current:
        result.update(headline='Выпуск запрещён · '+('stage_diff' if not replay else 'current'),
                      decision='unverified',model_passed=False)
    return dict(result,counters=measured,plugin_version=PLUGIN_VERSION,
        project=name,revision=t['revision'],build=b['build'],identity=b['identity'],engine=ver,engine_match=ver==b['engine'],
        fresh=True,current=current,drift=dif,replay=replay,stage_diff=changes,stages=len(res),
        summary_match=summary_match,proof_match=proof_match,
        passed=bool(current and replay and summary.get('passed')),summary=summary,manufacturing=False)
def panel_read(name,section,build_id=None,offset=0,limit=100,field=None,paged=False,variant=None):
    from .panel_reader import select
    b=select(dict(name=name,build_id=build_id,variant=variant))
    if section=='proof':x=[dict(record=k,**v)for k,v in b['proof'].items()]
    elif section=='summary':x=b['summary']
    else:
        ensure(section in b['results'],'Разделы '+', '.join(b['results']))
        x=b['results'][section]
    out=dict(build=b['build'],identity=b['identity'],revision=b['revision'],section=section,variant=b.get('variant'))
    if field is not None:
        ensure(isinstance(x,dict) and field in x,'Выберите существующий ключ раздела')
        x=x[field]
        out['field']=field
    if isinstance(x,dict) and (paged or offset):
        from .panel_reader import page
        return page(b,[dict(key=k,value=x[k])for k in sorted(x)],dict(offset=offset,limit=limit),section=section)
    if type(x)==list:return dict(out,total=len(x),items=x[offset:offset+min(limit,1000)])
    return dict(out,data=x)
def route(key,args):
    if key=='panel_space':
        from .panel_space import attach as space
        return space(**args)
    if key=='panel_nominal':
        from .panel_reader import select
        from .panel_nominal import inspect as observations
        return observations(select(args,single_build=True),args)
    if key=='panel_authority':
        from .panel_authority import describe
        return describe(**args)
    if key=='panel_checkpoint':
        from .panel_checkpoint import inspect as checkpoint
        return checkpoint(**args)
    if key=='panel_reconcile':
        from .panel_material import compare as compare_rows
        return compare_rows(**args)
    if key in ('panel_scope','panel_screen'):
        from .panel_scope import table,pin as pin_scope
        return (table if key=='panel_scope' else pin_scope)(**args)
    if key=='panel_qualification':
        from .panel_qualification import qualify
        from .panel_reader import select
        return qualify(select(args),**{k:v for k,v in args.items() if k not in ('name','build_id')})
    if key=='panel_changes':
        from .panel_delta import backlog
        return backlog(**args)
    if key in ('panel_explore','panel_adopt'):
        from .panel_campaign import explore,adopt
        return (explore if key=='panel_explore' else adopt)(**args)
    if key in ('panel_source','panel_attest'):
        from .panel_source import recheck,attest
        return (recheck if key=='panel_source' else attest)(**args)
    if key=='panel_preflight':
        from .panel_preflight import inspect as check_feasibility
        return check_feasibility(**args)
    if key=='optimize':
        from .panel_compare import optimize
        return optimize(**args)
    if key in ('network','progress','tree','timing','system','compare','panel_function'):
        from .panel_reader import browse
        return browse(key,args)
    if key=='panel_bind':
        from .panel_contracts import attach
        return attach(**args)
    if key in ('panel_compose','panel_pack','panel_decide'):
        from .panel_project import compose,pack,decide
        return {'panel_compose':compose,'panel_pack':pack,'panel_decide':decide}[key](**args)
    if key=='panel_register':return register(**args)
    if key=='panel_module':return module(**args)
    if key=='panel_assemble':return assemble(**args)
    if key=='panel_propose':return propose(**args)
    if key=='panel_read':return panel_read(**args)
    if key=='panel_fault':
        from .panel_faults import probe
        return probe(**args)
    if key=='panel_shift':
        from .panel_links import shifted
        from .panel_rules import join
        from .panel_reader import select
        b=select(args)
        from .panel_regime import check_scope
        check_scope(args['name'],b['editor']['intent'],key)
        ensure(b['engine']==engine_hash(),'Для эксперимента требуется актуальная версия решателя')
        result=shifted(join(b['editor']['intent']),b['results'],
            **{k:v for k,v in args.items() if k not in ('name','build_id','variant')})
        return dict(result,build=b['build'],identity=b['identity'])
    if key=='panel_test':
        from .panel_solve import test
        from .panel_reader import select
        b=select(args)
        from .panel_regime import check_scope
        check_scope(args['name'],b['editor']['intent'],key)
        ensure(b['engine']==engine_hash(),'Обновлён решатель. Требуется повторная компиляция.')
        return test(dict(b,project=args['name']),args['scenario'])
    if key=='inspect':return inspect(**args)
    if key=='compile':return compile_project(**args)
    if key=='verify':return verify(**args)
    if key=='report':
        from .panel_view import view,resolve
        b=resolve(**args)
        return view(args['name'],b,args.get('references','common'))
    if key=='evidence':
        from .panel_trace import evidence
        from .panel_reader import select
        b=select(args)
        return evidence(b,args['req_id'],args.get('offset',0),args.get('limit',20))
    raise ValueError('Прямое изменение схемы не поддерживается. Используйте panel_propose для формальной логики.')
