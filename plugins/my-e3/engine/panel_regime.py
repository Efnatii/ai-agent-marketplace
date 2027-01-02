"""Owner-controlled operating scope. A projection never mutates tests or the plant.

The selector identifies whole tests or distinct, bounded *prefix* experiments.
An excluded test is not a passed test. Input terms and limits remain authoritative.
"""
from copy import deepcopy

from .common import digest, ensure, fields, integer, now, string


def check_request(current, selected, action):
    """Archived views stay readable. New computations keep the owner's scope."""
    ref=current.get('regime_log',[])
    prior=selected.get('regime_log',[])
    if not ref and not prior:return
    record=(ref or prior)[-1]
    label=record['criterion']['id']
    ensure(ref and prior and prior[-1]['selection']==record['selection'],
           label+' · В этой редакции иная область расчёта. Для чтения откройте сохранённую сборку.')
    ensure(action not in ('panel_fault','panel_shift','panel_test'),
           label+' · Выбрана штатная работа. Условия опыта закреплены. Откройте panel_nominal.')


def check_scope(name, selected, action):
    from . import storage as st
    with st.opened(name) as db:
        current=st.revision(db)['intent']
    check_request(current,selected,action)


def extra(it):
    return [it['regime_log'][-1]['criterion']] if it.get('regime_log') else []


def source_record(item):
    from .panel_source import _criteria
    rec=extra(item)
    return _criteria(dict(criteria=rec)) if rec else {}


def _selections(m, spec):
    from .panel_rules import validate_sequence, sig
    fields(spec,('criterion','modes','sequences'))
    ids=spec['modes']
    ensure(type(ids) is list and all(type(k)is str for k in ids) and
           len(set(ids))==len(ids) and set(ids)<=set(m['modes']),'Проверьте список штатных режимов')
    chosen=set(ids)
    modes={k:v for k,v in m['modes'].items() if k in chosen}
    ensure(bool(modes) or not m['modes'],'Нужен штатный расчётный режим')
    for k,q in modes.items():
        v=q['values']
        ensure(v.get('FAULT') in (None,False,'none') and not v.get('SPARE'),
               'Режим с неисправностью или дополнительным резервом · '+k)
        if q['category']=='grid':
            ensure(v['A'] and v['B'] and not v['TRANSFER'],'Выберите питание от обоих вводов')
        if q['category']=='ac_case':
            ensure(v['grid']=='split','Нужна штатная работа вводов без передачи нагрузки')
        if q['category']=='panel':
            ensure(not v.get('REPAIR'),'Ремонтный режим вне штатного расчёта')
        if q['category']=='rig':
            ensure(v.get('TEST')=='cold' and v.get('MODE')=='line','Нужен обычный пуск от сети')
    cases={}
    origin={}
    full=set()
    seq=spec['sequences']
    ensure(type(seq)is list and (seq or not m['scenarios']),'Нужны штатные наблюдения')
    for ref in seq:
        fields(ref,('source',),('through','id','title'))
        k=ref['source']
        ensure(k in m['scenarios'] and k not in origin,'Укажите один фрагмент каждого опыта')
        raw=m['scenarios'][k]
        if 'through' in ref:
            fields(ref,('source','through','id','title'))
            t=ref['through']
            integer(t,1,10**7)
            name=ref['id']
            sig(name)
            string(ref['title'],160)
            ensure(name not in m['scenarios'] and name not in cases,'Нужен новый ID для фрагмента')
            stop=max([e.get('until',e['t']) for group in ('steps','expect','field')
                      for e in raw.get(group,[])]+[raw.get('duration',0)])
            ensure(t<stop,'Для полного опыта используйте его исходный ID')
            row=dict(id=name,title=ref['title'],refs=raw['refs'],duration=t)
            for group in ('steps','expect','field'):
                if group not in raw:continue
                ensure(not any(q['t']<=t<q.get('until',q['t']) for q in raw[group]),
                       'Граница разрезает интервал наблюдения')
                row[group]=[q for q in raw[group] if q['t']<=t]
            validate_sequence(row)
        else:
            fields(ref,('source',))
            row=raw
            name=k
            full.add(k)
        ensure(all(s.get('mode','line')=='line' and not s.get('forced') and not s.get('fault')
                   and not any(s.get(k) for k in ('stuck_on','stuck_off','weld','welded','jammed','trip','freeze','disable','disabled','failed'))
                   for s in row.get('field',[])), 'В штатном опыте нужны исправные аппараты и сеть')
        # Compare the actual set at *each* event in the selected prefix.
        # A normal downstream start is allowed. A missing incoming source
        # cannot be hidden behind an otherwise healthy field record.
        entries={n for n,duty in m.get('duties',{}).items() if duty['class']=='entry'}
        for event in row.get('field',()):
            ensure(set(event['live'])==entries and len(event['live'])==len(entries),
                   'Штатное питание должно сохраняться на всех вводах · '+name)
            ensure(not (entries.intersection(event.get('start_open',())) or
                        entries.intersection(event.get('open_manual',()))),
                   'Исходно отключённый ввод или ручное снятие ввода вне области расчёта · '+name)
        origin[k]=dict(id=name,through=ref.get('through'),source_hash=digest(raw),used_hash=digest(row))
        cases[name]=row
    return modes,cases,origin,full


def prepare(it,spec):
    from .panel_rules import join,sig
    reg=it['registry']
    q=spec['criterion']
    fields(q,('id','source','sha256','text'))
    sig(q['id'])
    for key in ('text','source','sha256'):string(q[key],4000)
    ensure(q['id'] not in {r['id'] for r in reg['criteria']+reg['records']},'ID уже закреплён в исходном реестре')
    m=join(it)
    modes,cases,origin,full=_selections(m,spec)
    return dict(profile='nominal',criterion=q,modes=list(modes),sequences=spec['sequences'],
                mode_hash=digest(modes),origin=origin,whole=sorted(full),selection=digest(dict(spec,modes=list(modes))))


def preserve(before,after,owner):
    old=before.get('regime_log',[])
    cur=after.get('regime_log',[])
    if old==cur:return
    ensure(owner and cur[:-1]==old and len(cur)==len(old)+1,'Область расчёта изменяет владелец')
    entry=cur[-1]
    ensure(after==dict(before,regime_log=cur) and entry['parent_digest']==digest(before)
           and entry.get('approval') is False,'Вместе с областью расчёта изменился проект')
    spec={k:entry[k] for k in ('criterion','modes','sequences')}
    ensure(all(entry[k]==v for k,v in prepare(before,spec).items()),'Изменился отбор наблюдений')
    ensure(entry['receipt']==source_record(after),'Проверьте подлинный текст решения')


def select(name,parent,impact,fingerprint,spec,owner,evidence,note,*,authority=None):
    from .panel_authority import OWNER
    from .panel_project import base,write
    ensure(authority is OWNER,'Нужно отдельное решение владельца')
    for text in (owner,evidence,note):string(text,1000)
    old,tag,_=base(name,parent,note,impact)
    ensure(old['kind']=='assembly' and old.get('embedded') and 'study' not in old,
           'Выберите цельную сборку вне перебора вариантов')
    ensure(tag['fingerprint']==fingerprint,'Сверьте редакцию и отпечаток проекта')
    rec=prepare(old,spec)
    ensure(not old.get('regime_log') or old['regime_log'][-1]['selection']!=rec['selection'],
           'Эта область уже действует')
    rec.update(approval=False,parent_digest=digest(old),time=now(),owner=owner,evidence=evidence,
               note=note,parent=parent,fingerprint=fingerprint)
    item=deepcopy(old)
    item.setdefault('regime_log',[]).append(rec)
    rec['receipt']=source_record(item)
    return write(name,parent,item,note,authority=OWNER,operating_scope=rec,requires_build=True,
                 approval=False,manufacturing=False)


def audit_results(d, *, complete=False):
    """Check the final branch, including optional passes after circuit selection.

    Failed observations of a normal event remain in scope. Explicit injections,
    forced component behaviour and outage studies do not belong to this run.
    """
    restricted=('source_losses','cuts','failure_cases','failure_coverage','failure_scan',
        'feedback_faults','release_faults','rail_interruptions','contrast_runs',
        'sensing_options','residual_sensing','blackout_current','diverse_release',
        'common_observations','fault_comparison','reserve_tests')
    foreign=[key for key in restricted if d.get(key)]
    if any('stress_va' in q or 'stress_margin_va' in q for q in d.get('ct_circuits',())):
        foreign.append('secondary_stress')
    if any(t.get('faults') for t in d.get('trial_sources',())):foreign.append('trial_sources')
    if any(t.get('release_faults') for t in d.get('mappings',())):foreign.append('mappings')
    if any(r.get('faults') for r in d.get('motor_interfaces',())):foreign.append('motor_interfaces.faults')
    ensure(not foreign,'Дополнительные опыты вне штатной области · '+', '.join(foreign))
    if not complete:return
    op=d['operating_scope']
    actual=op['actual']
    ensure(actual['cuts']==actual['trials']==0 and not op['injected_faults'] and
           op['excluded_as_passed'] is False and
           set(op['sequences'])==set(actual['scenarios'])=={x['id'] for x in d.get('scenarios',())} and
           set(op['modes'])==set(actual['modes']), 'Состав опытов изменился после подбора')
    keys=set(op['selected_contracts'])
    ensure(not keys.intersection(op['outside_contracts']) and
           {q['id']for q in d.get('contract_results',())}==keys,
           'Состав проверок изменился после подбора')
    op['final_scope']=dict(approved=False,checked_after_selection=True,
        extra_stages=0,forced_events=0,mappings=len(d.get('mappings',())),
        contracts=len(keys),observations=len(d.get('scenarios',())),
        selection=op['selection'])


def project(it,m):
    if not it.get('regime_log'):return m
    rec=it['regime_log'][-1]
    modes,cases,origin,full=_selections(m,{k:rec[k] for k in ('criterion','modes','sequences')})
    ensure(rec['profile']=='nominal' and rec['origin']==origin and rec['mode_hash']==digest(modes),
           'Выбранные исходные наблюдения изменились. Нужно новое решение владельца')
    q=rec['criterion']
    meta=dict(profile='nominal',criterion=q['id'],selection=rec['selection'],origin=origin,
              modes=list(modes),sequences=list(cases),whole=sorted(full),
              outside_sequences=sorted(set(m['scenarios'])-set(origin)),
              outside_modes=sorted(set(m['modes'])-set(modes)),injected_faults=False,
              excluded_as_passed=False,approval=False)
    # Do not request optional fault replay in the technology search.
    settings=dict(m['settings'],fault_budget=0,passes=[p for p in m['settings'].get('passes',[]) if p!='faults'])
    if 'synthesis' in settings:
        s=settings['synthesis']
        settings['synthesis']=dict(s,technology=[t for t in s.get('technology',[])
            if t!='dual_reset'])
    projected=dict(m,settings=settings,modes=modes,scenarios=cases,operating_scope=meta,
                   sources={**m.get('sources',{}),q['id']:q})
    for ref in settings.get('synthesis',{}).get('service_links',()):
        from .panel_service_motion import follow
        follow(projected,ref)
    if request:=settings.get('synthesis',{}).get('service_load'):
        from .panel_service_load import prepare as load_command
        projected['service_load']=load_command(m,projected,request)
    if request:=settings.get('synthesis',{}).get('service_messages'):
        from .panel_service_messages import prepare as live
        projected['service_messages']=live(m,projected,request)
    if request:=settings.get('synthesis',{}).get('service_readings'):
        from .panel_service_readings import prepare as instrument_values
        projected['service_readings']=instrument_values(m,projected,request)
    return projected
