"""Bounded read-only projections over builds, including completed branches of live builds."""
from __future__ import annotations
import sqlite3

from . import build,ledger,projects,library,storage as st,timer,acceptance
from . import equipment,device_checks
from .common import ensure,digest,integer,pick,stem,string


def target(name,build_id=None,token=None,*,selective=True):
    ensure(not(token and build_id),'Выберите номер сборки или незавершённый запуск')
    if not token:
        return build.read_build(name,build_id,selective=selective)
    string(token,48)
    with st.opened(name) as db:
        state=st.status(db,token)
        if state['state']!='complete':
            p=state['progress']
            ensure('summary' in p,'Ещё нет расчётных данных')
            row=st.revision(db,state['revision'])
            results={k:st.cache_get(db,v[0],k)for k,v in p['deps'].items()}
            n=st.latest(db)
            return dict(partial=True,build=None,editor=row,revision=row['id'],phase=p['phase'],
                        token=token,summary=p['summary'],proof=p['proof'],results=results,deps=p['deps'],
                        current=False,latest=n,identity=digest([token,p]),at=state['started'],
                        issues=[dict(reason='unfinished',area='build',text='Предварительная выдача. Готовы отдельные ветви.')])
    return build.read_build(name,state['build'],selective=selective)


def branch(r,variant=None,*,required=True):
    s=r['summary']
    key=variant or s.get('leader')or s.get('example')
    if not key:
        key=next((c['id']for c in s['candidates'] if 'stages' in c),None)
    c=next((c for c in s['candidates'] if c['id']==key),None)
    ensure(c or not(required or variant),'Ветви с таким ID в сборке нет')
    return c


def header(r):
    return dict(build=r['build'],revision=r['revision'],current=r['current'],issues=r['issues'],
                state=r['summary']['status'],stamp=r['summary'].get('result_stamp'),manufacturing=False)


def segments(items,offset,limit):
    integer(offset,0)
    integer(limit,1,100)
    return dict(offset=offset,total=len(items),items=items[offset:offset+limit])


def status(name,token=None):
    from .job_watch import observed
    def read():
        with st.opened(name) as db:
            return st.status(db,token)
    try:
        state=observed(read)
    except sqlite3.OperationalError as error:
        if (getattr(error,'sqlite_errorcode',0)&255) not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
            raise
        return dict(token=token,state='busy',retryable=True,retry_after_ms=1500,
                    message='Файл занят. Состояние запуска неизвестно. Повторите status с тем же номером.')
    p=state.pop('progress')
    state.update({k:v for k,v in p.items() if k not in ('summary','deps','proof','worker_session')})
    state['choices']=[dict(id=q['id'],state=q['state'])for q in p.get('summary',{}).get('candidates',[])]
    if isinstance(p.get('outcome'),dict) and p['outcome'].get('headline'):
        state.update({k:p['outcome'][k] for k in ('headline','address','decision','manufacturing',
                      'model_passed','counters','change') if k in p['outcome']})
    elif state.get('state')=='error' and p.get('failure_type'):
        detail=p.get('first_conflict') or {}
        link=detail.get('signal') or p.get('failed_stage') or p['failure_type']
        state.update(headline='Сборка остановлена · '+link,manufacturing=False,address=link)
    return state


def tree(name,build_id=None,token=None,scope='all',offset=0,limit=16,output=None):
    r=target(name,build_id,token)
    s=r['summary']
    if output:
        records=r['results'].get('pool.'+output)
        ensure(records is not None,'Нет такой команды с выдержкой')
        branch_=r['results']['timer.'+output]
        opt=branch_['settings']
        rows=[dict({k:v for k,v in t.items()if k!='detail'},id=t['key'],
                   state='passed' if t['ok'] else 'rejected',
                   in_scope=(t['policy']in opt['policies'] and opt['ms'][0]<=t['d']<=opt['ms'][1] and t['stop_first'] in opt['priority']))
              for t in records]
        choice=branch_['selected']['key']if branch_['ok']else None
    else:
        rows=[{k:v for k,v in c.items() if k not in ('poles','stages','pack','proof','trigger')}
              for c in s['candidates']]
        choice=s.get('leader')
    pick(scope,('all','selected','pass','fail','skipped','open','in_scope'))
    accepted={'all':lambda x:True,'selected':lambda x:x['id']==choice,
              'pass':lambda x:x['state']=='passed','fail':lambda x:x['state']=='rejected',
              'skipped':lambda x:x['state']=='skipped','open':lambda x:x['state']in ('unknown','open'),
              'in_scope':lambda x:x.get('in_scope',True)}
    return dict(header(r),selected=choice,scope=scope,search=s.get('search'),untried=s.get('untried'),
                **segments([q for q in rows if accepted[scope](q)],offset,limit))


def _net(r,variant,include=None):
    q=branch(r,variant)
    ensure('stages' in q,'Нет испытания этой ветви. '+str(q.get('issues',[]))[:300])
    return q,r['results'][q['pack']],{k:r['results'][v] for k,v in q['stages'].items()
                                     if include is None or k in include}


def network(name,build_id=None,variant=None,token=None):
    r=target(name,build_id,token)
    q,pack,data=_net(r,variant,())
    return dict(header(r),variant=q['id'],verdict=q['state'],assignment=pack['net'],resources=q['metrics'],
                equipment=equipment.inventory(ledger.prepare(r['editor']['intent']),pack['net']),
                selected_equipment=device_checks.assignments(r['results'].get(q.get('proof'),{})),
                material=q['audit'],issues_by_variant=q['issues'],warnings=q['warnings'],
                proof=q['summary'],nominal_assumption='Токи и задержки согласно карточкам. Шина 24 В DC.')


def evidence(name,req_id,build_id=None,variant=None,token=None):
    r=target(name,build_id,token)
    m=ledger.prepare(r['editor']['intent'])
    ensure(req_id in m['history'],'Неизвестное основание')
    q=branch(r,variant,required=False)
    bind=r['results'][q['proof']] if q and 'proof' in q else r['proof'] if not variant else {}
    reach=m['bindings'].get(req_id,[])
    linked=[k for k,v in m['history'].items()if v.get('target')==req_id]
    return dict(header(r),variant=q['id'] if q else None,source=m['history'][req_id],active=req_id in m['active'],
                changes=linked,affected=reach,logic={k:m['logic'][k]for k in reach if k in m['logic']},
                result=bind.get(req_id))


def timing(name,build_id=None,output=None,key=None,mode='normal',token=None):
    r=target(name,build_id,token)
    m=ledger.prepare(r['editor']['intent'])
    output=output or next(iter(m['pulses']),None)
    ensure(output in m['pulses'],'Нет такой команды с выдержкой')
    stored=r['results']['timer.'+output]
    trial=stored['selected']
    if key and key!=trial['key']:
        row=next((v for v in r['results']['pool.'+output] if v['key']==key),None)
        ensure(row,'Уставка не была рассмотрена в этой сборке')
        trial=timer.review(m['pulses'][output]['limits'],row['policy'],row['stop_first'],row['d'],True)
        ensure(all(row[k]==trial[k] for k in ('key','cause','mask','margin')),'Не совпали результаты повторной проверки')
    pick(mode,timer.MODES)
    case=trial['cases'][timer.MODES.index(mode)]
    return dict(header(r),key=trial['key'],output=output,ref=stored['ref'],accepted=trial['ok'],events=timer.NAMES,
                criteria=stored['settings'],detail={k:v for k,v in case.items() if k!='trials'})


def system(name,build_id=None,variant=None,token=None,mode='normal',index=None,offset=0,limit=8):
    r=target(name,build_id,token)
    q,pack,sections=_net(r,variant)
    pick(mode,('normal','gap','transfer','dc','starts','faults','truth','diagnosis','analog','separation','witness','probes','switching','limits'))
    reply=dict(header(r),variant=q['id'],mode=mode)
    def page(values):
        if index is not None:
            integer(index,0,len(values)-1)
            return dict(reply,index=index,record=values[index])
        return dict(reply,**segments(values,offset,limit))
    if mode in ('switching','limits'):
        tc=sections['transfers']
        data=tc.get('switching',{})
        reply.update(bound=sections.get('separation',{}).get('supply'))
        reply.update(complete=tc.get('state')=='complete',power={k:v for k,v in data.items() if k not in
                     ('curves','matrix')},columns=['time_us','feed_ma','bus_mv','failed'])
        return page(data.get('curves' if mode=='switching' else 'matrix',[]))
    if mode in ('separation','witness','probes'):
        entry=sections.get('separation',{})
        reply.update(complete=entry.get('complete',False),reason=entry.get('reason'),rules=entry.get('rules',{}))
        if mode=='witness':return page(entry.get('witnesses',[]))
        key,records=('profiles','edges') if mode=='separation' else ('probes','records')
        return page([dict(profile=p,**item) for p,t in entry.get(key,{}).items() for item in t[records]])
    if mode=='analog':
        return page(list(sections.get('analog',{}).get('channels',{}).values()))
    if mode=='truth':
        return page(r['results']['formal']['rows'])
    if mode=='starts':
        return page(sections['waves']['cases'])
    if mode=='faults':
        return page(sections['continuity']['faults'])
    if mode=='diagnosis':
        return dict(reply,issues_by_variant=q['issues'],metrics=q['metrics'],warnings=q['warnings'],
                    guard=sections['continuity']['guards'],pins=sections['pins'],
                    transfer_errors=sections['transfers']['issues'][:2],examples=sections['transfers'].get('warnings',[])[:3])
    if mode=='dc':
        return page(sections['dc']['matrix'] if index is None else sections['dc']['readings'])
    if mode=='transfer':
        phase=sections['transfers']
        ensure('matrix' in phase,'Отсев до полной проверки переходов')
    else:
        phase=next((p for p in sections['matrix']['modes']if p['mode']==mode),None)
        ensure(phase is not None,'Режим не связан с данным расчётом')
    reply['labels']=phase['labels']
    reply['scope']=phase['scope']
    return page(phase['matrix'])


def transition(name,start,end,build_id=None,variant=None,corner=0,token=None):
    from . import waves,transfers
    r=target(name,build_id,token)
    q,pack,d=_net(r,variant)
    rows=r['results']['formal']['rows']
    n=len(rows)
    integer(start,0,n-1)
    integer(end,0,n-1)
    integer(corner,0)
    ensure(start!=end,'Для перехода нужны два разных состояния')
    rec=d['transfers']
    guard=corner*n*(n-1)+start*(n-1)+end-int(end>start)
    ensure(guard<rec['count'],'Такая пара не проверялась')
    m=ledger.prepare(r['editor']['intent'])
    net=pack['net']
    stop=round(d['waves']['switch_ms']*waves.TICKS)
    delays=list(waves.corners(m,net))[corner][0]
    scenes=[(0,rows[start]['inputs'],True),(stop,rows[end]['inputs'],True),(stop*2,rows[end]['inputs'],False)]
    predicted=waves.analytical(m,net,scenes,delays)
    observed=waves.simulate(m,net,scenes,delays)
    seq={key:transfers._edges(v,stop)for key,v in observed.items()}
    out={k:transfers._display(seq['Y.'+k])for k in m['order'] if seq['Y.'+k]}
    idx,state=rec['index'][guard]
    return dict(header(r),variant=q['id'],case=guard,start=rows[start],end=rows[end],corner=corner,
                events=waves.event_list(seq),verdict=['clean','advisory','failed'][state],
                matches=out==rec['patterns'][idx] and predicted==observed,clock='мс от переключения')


def progress(name,build_id=None,variant=None,token=None,section='overview',offset=0,limit=16,output=None):
    """Read progress for one revision or one completed branch, including early exits."""
    r=target(name,build_id,token)
    s=r['summary']
    q=branch(r,variant,required=False)
    facts=r['results'].get(q.get('progress')) if q else s.get('progress')
    policy=s.get('policy',{})
    pick(section,('overview','feasibility','functions','links','retries','stops','delta','unit'))
    ensure(output is None or section=='unit','Указывайте output только с разделом unit')
    summary=dict(header(r),variant=q['id'] if q else None,section=section,
                 status=q['state'] if q else s['status'],precheck=s.get('stopped_before_search',False),
                 reference=s.get('baseline'),carry=s.get('carry'),measured=bool(facts and facts.get('id')))
    if section=='feasibility':
        return dict(summary,gate=s.get('feasibility'))
    if section in ('retries','stops'):
        items=policy.get('observations' if section=='retries' else 'stopped',[])
        if variant:
            items=[v for v in items if v['case']==variant]
        return dict(summary,**segments(items,offset,limit))
    if section=='delta':
        delta=q.get('delta') if variant and q else s.get('delta')
        return dict(summary,change=delta)
    f=facts or {}
    links=f.get('connections',[])
    if section=='unit':
        info=f.get('functions',{}).get(output,{}).get('bench')
        ensure(info,'Нет испытания этого выхода. Укажите рассчитанный вариант и output.')
        record=r['results'][info['stage']]
        return dict(summary,bench=info,unit_issues=record['issues'],**segments(record['traces'],offset,limit))
    if section=='functions':
        rows=[dict(output=k,**v)for k,v in f.get('functions',{}).items()]
        return dict(summary,**segments(rows,offset,limit))
    if section=='links':
        return dict(summary,**segments(links,offset,limit))
    return dict(summary,passed=f.get('complete',[]),functions=f.get('total',len(r['editor']['intent']['reviews'])),
                links=len(links),connected=f.get('connected',0),transitions=f.get('verified_transitions',0),
                decision=q.get('decision') if q else None,stopped=len(policy.get('stopped',[])),
                changes_required=policy.get('changes_required',0),issues=f.get('problems',[]),
                pending=f.get('open',[]),compare=s.get('delta') if not variant else q.get('delta'))


def experiment(name,start,end,hypothesis,build_id=None,variant=None,token=None,adjust=None,skews=None):
    """A sandboxed sensitivity test against the archived assignment. No write path."""
    from . import separation,waves
    r=target(name,build_id,token)
    q,pack,d=_net(r,variant)
    rows=r['results']['formal']['rows']
    ensure(not any(k.get('reason')=='engine_changed' for k in r.get('issues',[])),
           'Повтор требует совместимой версии расчётного ядра')
    integer(start,0,len(rows)-1)
    integer(end,0,len(rows)-1)
    string(hypothesis,500)
    ensure(start!=end,'Нужны разные исходное и конечное состояния')
    ensure(d['transfers']['state']=='complete','Требуется исходная полная проверка переходов')
    adjust={} if adjust is None else adjust
    skews={} if skews is None else skews
    ensure(type(adjust) is dict and type(skews) is dict,'Задайте поправки по именам сигналов и реле')
    for key,pair in adjust.items():
        ensure(key in pack['net']['devices'] and type(pair)is list and len(pair)==2,
               'Для существующего реле задайте две поправки в мкс по порядку отпускание, включение')
        for value in pair:integer(value,-1000000,1000000)
    for key,lag in skews.items():
        ensure(key in rows[start]['inputs'],'Нет такого входа')
        integer(lag,0,1000000)
    ensure(any(any(pair)for pair in adjust.values()) or any(skews.values()),'Для опыта требуется изменение условий')
    m=ledger.prepare(r['editor']['intent'])
    period=round(d['waves']['switch_ms']*waves.TICKS)
    args=(m,pack['net'],rows,period,start,end)
    reference=separation.observe(*args,{})
    run=separation.observe(*args,adjust,skews)
    return dict(header(r),variant=q['id'],hypothesis=hypothesis,reference=reference,trial=run,
                changed=reference['events']!=run['events'],schema=q['schema'],diagnostic=True,
                units='Поправки и ширина в мкс. События в мс от изменения входов. Сборка не меняется.')


def compare(name,left,right,first=None,second=None):
    a=target(name,left)
    b=a if left==right else target(name,right)
    def side(r,var):
        q=branch(r,var,required=False)
        fields=('id','metrics','state','warnings','issues','branches','parent','trigger','feeds')
        return dict(header(r),selection={k:q.get(k)for k in fields} if q else None)
    x,y=side(a,first),side(b,second)
    goals={}
    if x['selection'] and y['selection']:
        for k,v in (x['selection']['metrics'] or {}).items():
            w=(y['selection']['metrics'] or {}).get(k)
            if w is not None and v is not None:
                goals[k]=round(w-v,7)
    def evidence(r,var):
        chosen=branch(r,var,required=False)
        if not chosen:return r['summary'].get('progress'),r['proof']
        return r['results'].get(chosen.get('progress')),r['results'].get(chosen.get('proof'),{})
    old,proof_a=evidence(a,first)
    new,proof_b=evidence(b,second)
    return dict(left=x,right=y,difference=goals,delta=projects.impact(a['editor']['intent'],b['editor']['intent']),
                progress=acceptance.delta(old,new),
                reused=sorted(k for k,z in b['deps'].items() if z[1]),
                recomputed=sorted(k for k,z in b['deps'].items() if not z[1]),
                evidence_changed=sorted(k for k in set(proof_a)|set(proof_b)if proof_a.get(k)!=proof_b.get(k)))


def catalog(name=None,revision=None):
    if not name:
        return library.describe()
    meta,row=projects.read(name,revision)
    m=ledger.prepare(row['intent'])
    return dict(library.describe(),cards=list(m['lib'].values()),active=m['options']['catalog'],
                equipment=equipment.interfaces(m['history'],m['active']),
                frozen=m['frozen_catalog'],recipes=m['recipes'],fingerprint=digest(m['lib']),
                families=m['options']['families'],products=m['options']['products'],constraints=m['hardware'])
