"""Whole-product alternatives in the same signed project.

Only P3 functions, measurement predicates and allowed search choices vary.
A trial never changes the active design, P0, observers or release limits. The
calculation reuses only matching input signatures. One family of shots is one
build with an indexed store of the stages that actually differ.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from itertools import product
from math import prod

from .common import digest, ensure, fields, integer, rid, sequence, string
from .panel_project import affected, base, record_impact, revise_logic, write
from .panel_search import configure
from .panel_compare import diff, operation, confirmations

BASE='BASE'
KNOBS={'seed','budget','synthesis','objectives','passes','focus','catalog','roles','separate','timers','controls','relay_series'}
BATCH=128


def original(it):
    return {k:v for k,v in it.items() if k!='study'}


def prepared_ports(spec):
    return bool(spec.get('isolated_outputs') or spec.get('settings',{}).get('synthesis',{}).get('isolated_outputs'))


def prepare(old,spec,source=None,proof=None):
    fields(spec,('id','title'),('settings','logic','sensors','recompute','retention','dedicated_release','isolated_outputs','permit_pairs','add_passes','hold_permits','open_priority','position_group','signal_devices','probe_series'))
    rid(spec['id'])
    ensure(spec['id']!=BASE,'BASE зарезервирован за исходным решением')
    string(spec['title'],140)
    if 'probe_series' in spec:
        ensure(not set(spec)&{'settings','logic','sensors','recompute','retention'},
               'При сравнении каталога сохраняйте условия, цепи и ограничения')
        from .panel_family_screen import compare_only
        rest={k:v for k,v in spec.items() if k!='probe_series'}
        return compare_only(prepare(old,rest,source,proof) if set(rest)-{'id','title'} else original(old),
                            spec['probe_series'])
    if 'signal_devices' in spec:
        ensure(not set(spec)&{'settings','logic','sensors','recompute','retention'},
               'При подборе устройств сигнализации сохраняйте исходные условия')
        rest={k:v for k,v in spec.items() if k!='signal_devices'}
        item=deepcopy(original(old))
        rules=deepcopy(item['settings'].get('synthesis',{}))
        prior=rules.get('signal_devices',{})
        from .panel_annunciation import validate as check_signals
        check_signals(spec['signal_devices'])
        ensure(not set(prior)&set(spec['signal_devices']),'У выхода уже есть нагрузка сигнализации')
        rules['signal_devices']={**prior,**spec['signal_devices']}
        configure(item,dict(synthesis=rules))
        if set(rest)-{'id','title'}:return prepare(item,rest,source,proof)
        from .panel_rules import join
        join(item)
        return item
    if 'position_group' in spec:
        ensure(set(spec)<={'id','title','dedicated_release','isolated_outputs','permit_pairs','add_passes','open_priority','position_group'},
               'Комплект положения проверяют отдельно от произвольных поправок')
        from .panel_position_group import proposal
        rest={k:v for k,v in spec.items()if k!='position_group'}
        base=prepare(old,rest,source,proof) if set(rest)-{'id','title'} else original(old)
        return proposal(base,spec['position_group'])
    if 'open_priority' in spec:
        ensure(set(spec)<={'id','title','dedicated_release','isolated_outputs','permit_pairs','add_passes','open_priority'},
               'Порядок отключения проверяют отдельно от иных изменений формул')
        rest={k:v for k,v in spec.items() if k!='open_priority'}
        # A compound trial must install the drive order before validating
        # its objective. Validate the original list first, including duplicates.
        reserve=False
        if 'add_passes' in rest:
            from .panel_technology import validate as check_passes
            before=old['settings'].get('synthesis',{}).get('technology',[])
            ensure(type(rest['add_passes']) is list and rest['add_passes'],'Нужен список проходов')
            check_passes([*before,*rest['add_passes']])
            if 'open_reserve' in rest['add_passes']:
                reserve=True
                rest['add_passes']=[v for v in rest['add_passes'] if v!='open_reserve']
                if not rest['add_passes']:del rest['add_passes']
        base=prepare(old,rest,source) if set(rest)-{'id','title'} else original(old)
        from .panel_open_order import proposal
        return proposal(base,spec['open_priority'],proof,reserve=reserve)
    if 'hold_permits' in spec:
        ensure(set(spec)<={'id','title','dedicated_release','isolated_outputs','permit_pairs','add_passes','hold_permits'},
               'Проверка приоритета использует исходные условия без правки логики и наблюдений')
        rest={k:v for k,v in spec.items() if k!='hold_permits'}
        base=prepare(old,rest,source) if set(rest)-{'id','title'} else original(old)
        from .panel_holdoff import proposal
        return proposal(base,spec['hold_permits'],proof)
    if 'add_passes' in spec:
        # Extend the search inside a standard hardware experiment. Keep
        # settings and the normal release/port experiment on their own gates.
        ensure(set(spec)<=set(('id','title','dedicated_release','isolated_outputs','permit_pairs','add_passes')),
               'Проход поиска нельзя совмещать с заменой логики, норм или параметров')
        passes=spec['add_passes']
        from .panel_technology import validate as check_passes
        item=deepcopy(original(old))
        rules=deepcopy(item['settings'].get('synthesis',{}))
        before=rules.get('technology',[])
        ensure(type(passes) is list and passes,'Задайте новые способы реализации')
        rules['technology']=before+passes
        check_passes(rules['technology'])
        configure(item,dict(synthesis=rules))
        rest={k:v for k,v in spec.items()if k!='add_passes'}
        if set(rest)-{'id','title'}:return prepare(item,rest,source)
        from .panel_rules import join
        join(item)
        return item
    if 'permit_pairs' in spec:
        ensure(spec['permit_pairs'] is True and spec.get('isolated_outputs') is True,
               'Два условия опыта · отделение выходов и проверка разрешений')
        trial=prepare(old,{k:v for k,v in spec.items() if k!='permit_pairs'},source)
        synth=trial['settings']['synthesis']
        ensure(trial.get('regime_log') and synth.get('service_load'),
               'Сначала укажите штатную нагрузку и её разрешения')
        synth['permit_pairs']=True
        from .panel_rules import join
        join(trial)
        return trial
    if 'isolated_outputs' in spec:
        ensure(not set(spec)-{'id','title','dedicated_release','isolated_outputs'} and spec['isolated_outputs'] is True,
               'Проверку сухих выходов нельзя смешивать с правкой функции')
        base=prepare(old,{k:v for k,v in spec.items() if k!='isolated_outputs'},source) if 'dedicated_release' in spec else deepcopy(original(old))
        base['settings'].setdefault('synthesis',{})['isolated_outputs']=True
        return base
    if 'dedicated_release' in spec:
        ensure(set(spec)=={'id','title','dedicated_release'} and spec['dedicated_release'] is True,
               'Разделение цепей контроля проверяется отдельным опытом')
        from .panel_release_feed import proposal
        return proposal(original(old))
    if 'retention' in spec:
        ensure(set(spec)=={'id','title','retention'},'Питание памяти проверяется отдельным опытом')
        from .panel_retention import proposal
        return proposal(original(old),source,spec['retention'])
    settings=spec.get('settings',{})
    fields(settings,(),KNOBS)
    logic=spec.get('logic',{})
    sensors=spec.get('sensors',{})
    ensure(isinstance(logic,dict) and isinstance(sensors,dict),'Передайте именованные поправки')
    if 'recompute' in spec:
        ensure(not settings and not logic and not sensors,'Меняйте только способ хранения состояния в этом опыте')
    ensure(settings or logic or sensors or 'recompute' in spec,'Не заданы отличия варианта '+spec['id'])
    item=deepcopy(original(old))
    if settings:configure(item,settings)
    # configure() enforces the common bounds, including on previews.
    if 'recompute' in spec:
        from .panel_memory_trial import substitute
        substitute(item,spec['recompute'])
    revise_logic(old,item,logic,sensors)
    return item


def expand(options,grid):
    specs=list(sequence(options or [],BATCH,True))
    if grid is not None:
        fields(grid,(),KNOBS-{'focus'})
        keys=sorted(grid)
        ensure(keys,'Пустая сетка поиска')
        dims=[sequence(grid[k],BATCH)for k in keys]
        ensure(prod(map(len,dims))+len(specs)<=BATCH,'Разделите серию на группы до 128 вариантов')
        for i,combo in enumerate(product(*dims),1):
            values=dict(zip(keys,combo))
            specs.append(dict(id=f'G{i:03}',title=' · '.join(k+'='+str(v)[:24] for k,v in values.items())[:140],
                              settings=values))
    ensure(specs,'Передайте варианты или сетку значений')
    return specs


def stamp(it):
    from .panel_rules import policy
    return digest([it['modules'],policy(it['settings']),it.get('regions',{})])


def module_edits(base,item):
    """Persist changes only within an existing module. Resources are ordered lists."""
    ensure(len(item['modules'])==len(base['modules']),'Изменился набор модулей ветви')
    patches={}
    for i,(old,part) in enumerate(zip(base['modules'],item['modules'])):
        edits={k:{name:v for name,v in part.get(k,{}).items() if v!=old.get(k,{}).get(name)}
               for k in ('logic','inputs')}
        if part.get('resources')!=old.get('resources'):
            before=old.get('resources',())
            after=part.get('resources',())
            ensure([x['id'] for x in before]==[x['id'] for x in after],
                   'Нельзя менять состав или порядок карточек в ветви')
            edits['resources']={x['id']:x for x,y in zip(after,before) if x!=y}
        if any(edits.values()):patches[str(i)]=edits
    return patches


def restore_modules(actual,edits):
    for idx,fields in edits.items():
        mod=actual['modules'][int(idx)]
        for group,patch in fields.items():
            ensure(group in ('logic','inputs','resources'),'Неизвестный раздел изменений')
            if not patch:continue
            if group=='resources':
                ensure(set(patch)<={r['id'] for r in mod['resources']} and
                       all(k==v['id'] for k,v in patch.items()),'Утрачена принадлежность карточки')
                mod[group]=[deepcopy(patch[x['id']]) if x['id'] in patch else x for x in mod[group]]
            else:mod[group].update(deepcopy(patch))


def checked_edits(base,item):
    """Reject a non-replayable change before scheduling any hardware solve."""
    changes=module_edits(base,item)
    opened={'modules':deepcopy(base['modules'])}
    restore_modules(opened,changes)
    ensure(opened['modules']==item['modules'],'Нельзя восстановить все изменения исходных модулей')
    return changes


def explore(name,parent,note,impact,options=None,grid=None,target=None,max_trials=None,preview=False):
    old,tag,_=base(name,parent,note,impact)
    from .panel_trial_guard import history,gate
    ensure(old.get('embedded') and old['kind']=='assembly','Требуется единая сборка в одном проекте')
    it=original(old)
    if target is not None:string(target,256)
    specs=expand(options,grid)
    limit=len(specs) if max_trials is None else integer(max_trials,1,BATCH)
    prior=history(name,it)
    skipped={}
    references={}
    ids=set()
    seen={stamp(it):BASE}
    listing=[]
    source=None
    if any(isinstance(s,dict) and 'retention'in s for s in specs):
        from .panel import compiled,engine_hash
        snapshot=compiled(name,revision=parent)
        ensure(snapshot['engine']==engine_hash() and snapshot['revision']==parent,
               'Для гипотезы питания нужна текущая сборка')
        source=snapshot['results']
    for spec in specs:
        trial=prepare(it,spec,source)
        checked_edits(it,trial)
        k=spec['id']
        ensure(k not in ids,'Повтор ID варианта '+k)
        ids.add(k)
        token=stamp(trial)
        a=affected(it,trial)
        if token not in seen:
            decision=gate(prior,trial,target,allow_reuse=True)
            if decision.get('reuse'):
                references[k]=dict(existing=decision['existing'],variant=decision['variant'])
            if decision.get('blocked'):
                if decision['reason'] in ('target_required','missing_target'):
                    return dict(decision,preview=preview,parent=parent,written=False)
                skipped[k]=decision
        listing.append(dict(id=k,duplicate=seen.get(token),policy=a['policy'],region=a['region'],
                            changed=a['changed'],dependents=len(a['dependent'])))
        seen.setdefault(token,k)
    report=dict(options=listing,distinct=len(seen)-1,max_trials=limit,target=target,baseline_unchanged=True)
    if references:report['cached']=references
    if skipped:
        report['skipped']=skipped
    if (skipped or references) and all(row['duplicate'] or row['id'] in skipped or row['id'] in references for row in listing):
        reason='two_failures' if any(q['reason']=='two_failures' for q in skipped.values()) else 'identical'
        return dict(report,blocked=True,reason=reason,preview=preview,parent=parent,written=False,
                    message='Нет нового варианта для расчёта. Сверьте сохранённые результаты.')
    if preview or len(seen)==1:return dict(report,preview=True,**tag)
    request=dict(options=specs,max_trials=limit,target=target)
    if skipped:request['skipped']=skipped
    ensure(old.get('study')!=request,'Такая серия уже записана. Откройте её сборку.')
    it['study']=request
    return write(name,parent,it,note,save_study=True,**report)


def adopt(name,parent,note,impact,build_id,variant,identity,diagnostic=False):
    from .panel import compiled,engine_hash
    old,_,_=base(name,parent,note,impact)
    b=compiled(name,build_id=build_id)
    ensure(b['revision']==parent and b['engine']==engine_hash(),'Устаревшая сборка. Сравните в текущей редакции')
    ensure(variant!=BASE,'Основная редакция уже активна')
    chosen=project(b,variant)
    ensure(identity==chosen['identity'],'Отпечаток варианта изменился')
    ensure(diagnostic or chosen['trial']['eligible'],
           'Ветка потеряла подтверждение либо не выполнила условия. Для отдельной доработки укажите diagnostic=true.')
    policy=next(r for r in old['study']['options'] if r['id']==variant)
    ensure('probe_series' not in policy,'Для перехода к новой серии нужен отдельный допуск владельца')
    ensure('position_group' not in policy,'Альтернативный комплект положения доступен для сравнения')
    ensure('open_priority' not in policy and 'open_priority' not in policy.get('settings',{}).get('synthesis',{}),
           'Порядок возврата допуска проверяется в опытном варианте')
    ensure('hold_permits' not in policy,'Дополнительную блокировку сравнивают в опытной ветви')
    ensure('recompute' not in policy,'Опыт без удержания доступен только для сравнения')
    ensure('dedicated_release' not in policy,'Опыт разделения защит не переписывает условия исходной модели')
    ensure(not prepared_ports(policy),'Отделение выходов сравнивают без автоматического переноса в проект')
    ensure('retention' not in policy,'Опыт с питанием памяти доступен для сравнения. Переход на другую шину требует решения владельца.')
    it=prepare(old,policy)
    ensure(stamp(it)==chosen['trial']['stamp'],'Изменился состав условий варианта')
    change=record_impact(old,it,parent,note)
    # Even a leaf-only proposal stays visibly pending until a separate review.
    if len(it.get('reviews',[]))==len(old.get('reviews',[])):
        key=digest([parent,note,change,identity])[:20]
        it.setdefault('reviews',[]).append(dict(id=key,state='pending',parent=parent,reason=note,**change))
    origin=dict(build=build_id,variant=variant,identity=identity,diagnostic=not chosen['trial']['eligible'])
    it['reviews'][-1]['selection']=origin
    return write(name,parent,it,note,selection=origin,affected=change,review=it['reviews'][-1]['id'],
                 requires_build=True,manufacturing=False)


def profile(item,result,identity):
    summary,proof,data=result
    return dict(editor=dict(intent=item),results=data,summary=summary,proof=proof,
                revision=None,build=None,identity=identity,at=None,engine='same-invocation')


def metrics(b):
    from .panel_compare import measured
    from .panel_rail_bound import assessments
    s=b['summary']
    a=s.get('allocation') or {}
    ok,fail,pending=operation(b)
    stats=confirmations(b)
    timing=[dict(source=x['source'],sink=x['sink'],low=x.get('minimum'),high=x.get('maximum'),
                 verified=x.get('verified'),cases=len(x.get('cases',[])),
                 violations=sum(t.get('violations',0)for t in x['trials'])if x.get('observed')else None)
            for x in b['results'].get('timing_couplings',[])]
    return dict(bodies=a.get('repeaters',a.get('bodies')),records=a.get('bodies'),known_mm=a.get('known_mm'),timing=timing,
                physical=b['results'].get('physical_measures'),
                mountings=list(assessments(b['results'].get('mountings',()))),
                local=len(stats['local']),qualified=len(stats['qualified']),links=len(stats['links']),
                chain=len(stats['chain']),experiments=measured(b),
                confirmations=len(ok),failed=len(fail),pending=len(pending),
                measured=len(stats['requirements']),limits=len(s.get('limits',{}).get('failed',[])),
                release=s['release']['decision'],passed=s['passed'])


def unsuitable(hint,spec,change):
    if not hint:return None
    if hint.get('assigned_outside'):return hint['action']
    if (hint.get('fixed_banks') and not (spec.get('logic') or spec.get('sensors') or spec.get('recompute'))
        and not set(spec.get('settings',{}))-{'seed','budget','roles','catalog','timers','focus','workers'}):
        return hint['action']
    if (hint.get('fixed_profiles') or hint.get('timer_screen',{}).get('locked')) and (
            not spec.get('logic') and not spec.get('sensors') and not spec.get('recompute')):
        return hint['action']
    if ((hint.get('time_fit') or {}).get('including_spread')=='unsat' and
        not change['changed'] and not (set(spec.get('settings',{}))-{'budget','seed','focus','workers'})):
        return hint['action']
    if hint.get('bounds'):
        # Changing a timer or a downstream expression cannot make the fixed
        # command window nonempty. A changed exemption can change applicability.
        guards=set(hint['bounds']['guards'])
        if not any(path.partition('.')[2] in guards for path in change['changed']+change['dependent']):
            return hint['action']
    if (hint.get('time_fit') or {}).get('sampled_fit')=='unsat' and not change['changed'] and not (
            set(spec.get('settings',{}))-{'budget','seed','focus'}):return hint['action']
    if change['changed']:
        if hint['category'] in ('supply','load','protection','basis','boundary'):
            return hint['action']
        cone=set(hint['nodes']) | {'logic.'+k for k in hint['direct']+hint['shared']}
        cone |= {'inputs.'+k for k in hint['sources']}
        if cone and not set(change['changed'])&cone and not change['policy'] and not change['region']:
            return 'Изменение не затрагивает причины заданного отказа'
        return None
    if hint['policy_can_affect'] is False:return hint['action']
    area=set(change['region'])
    cone=set(hint['direct']+hint['shared'])
    if area and cone and not area&cone and not change['policy']:
        return 'Локальный поиск не затрагивает заданную причину'
    return None


def method(item,spec):
    from .panel_trial_guard import model
    return model(item)


def merits(delta,summary,request):
    change=delta['confirmations']
    issues=delta['issues']
    lost={k:r['lost'] for k,r in change.items() if r['lost']}
    gained={k:r['gained'] for k,r in change.items() if r['gained']}
    blocked=[]
    if not summary['passed'] or summary['release']['decision']=='failed':blocked.append('criteria')
    if lost:blocked.append('lost')
    if issues['new']:blocked.append('new_failure')
    if issues['no_longer_observed']:blocked.append('unobserved')
    if issues['changed_test']:blocked.append('coverage')
    target=request.get('target')
    from .panel_trial_guard import goal
    if target and not goal(target) and target not in issues['recovered']:blocked.append('target')
    return dict(eligible=not blocked,blocked_by=blocked,lost=lost,gained=gained,
                link_observations=delta.get('link_observations',{}),
                recovered=issues['recovered'],new=issues['new'],repeated=len(issues['persistent']),
                changed_observation=issues['different_observation'],changed_test=issues['changed_test'],unobserved=issues['no_longer_observed'])


def observation_grid(data,index):
    """A shared test identity must keep the same definition across branches."""
    criteria=data.get('contract_results',[])
    if not criteria:return {}
    order=[x['id'] for x in criteria]
    def cells(values):
        by_id={x['id']:x for x in values}
        ensure(set(by_id)==set(order) and len(values)==len(order),'Изменилась постановка испытаний в одной из ветвей')
        labels={}
        signs=[]
        for item in criteria:
            key=item['id']
            value=by_id[key]
            ensure(all(value.get(k)==item.get(k) for k in ('ref','kind','use','quote','experiment','basis','retired')),
                   'Подмена критерия в варианте '+key)
            signs.append('x' if value['retired'] else '?' if value['passed'] is None else '+' if value['passed'] else '-')
            result=value.get('result') or {}
            if value['kind']=='pulse_order':
                widths=[v['width_ms'] for row in result.get('orders',[]) for v in row['segments'] if v.get('width_ms')is not None]
                if widths:labels[key]=str(min(widths))+' мс'
                elif result.get('orders') and not any(i['seen'] for i in result['orders']):labels[key]='нет пуска'
            elif value['kind']=='future_conflict' and result.get('fit'):
                delay=result.get('pulse_at_inhibit_ms')
                labels[key]=str(delay)+' мс' if delay is not None else 'удержание'
            elif value['kind']=='event_order' and result.get('orders'):
                labels[key]=str(sum(r.get('passed')is True for r in result['orders']))+' / '+str(len(result['orders']))
        return dict(result=''.join(signs),labels=labels)
    series=[dict(id=BASE,n=0,**cells(criteria))]
    for row in index['choices']:
        if row['state']!='computed':continue
        k=row['n']
        source=data['trial.'+str(k)]['stages']['contract_results']
        series.append(dict(id=row['id'],n=k,**cells(data[source])))
    return dict(ids=order,series=series)


def compile_study(it,run,previous):
    from .panel_solve import solve_single
    request=it['study']
    base_item=original(it)
    result=solve_single(base_item,run,previous)
    summary,proof,raw=result
    reference=profile(base_item,result,stamp(base_item))
    from .panel_jobs import stage as reusable_stage
    from .panel_principle import inventory,change as scope_change,collect
    prior_inventory=inventory(raw)
    formal_basis=digest([reference['identity'],base_item['registry'],raw.get('scenarios',[])])
    target=request['target']
    hint=next((p for p in raw.get('retry_options',()) if p['target']==target),None)
    from .panel_trial_guard import goal
    from .panel_candidates import metrics as hardware_metrics
    indicator=goal(target)
    start_score=hardware_metrics(raw).get(indicator) if indicator else None
    best={}
    index=dict(target=target,base=metrics(reference),choices=[],guidance=hint)
    full=dict(raw)
    # Store each stage only once across all profiles, including the baseline.
    pool={(key,digest(v)):key for key,v in raw.items()}
    seen={stamp(base_item):BASE}
    reusable={}
    if previous is not None and run is not None:
        # The caller matched the engine, registry and complete baseline.
        # Use the signed formal snapshot of each trial, never its name or seed.
        reusable={r['stamp']:r['id'] for r in previous['results'].get('study',{}).get('choices',())
                  if r['state']=='computed'}
    outcomes=Counter()
    if hint:outcomes[(method(base_item,{}),hint['witness'])]+=1
    count=0
    for number,spec in enumerate(request['options'],1):
        if run:run.branch=spec['id']
        strengthened=[]
        item=prepare(base_item,spec,raw,strengthened)
        key=stamp(item)
        change=affected(base_item,item)
        row=dict(id=spec['id'],title=spec['title'],stamp=key,n=number,controls={k:v for k,v in spec.items() if k not in ('id','title')},
                 dependencies=len(change['dependent']),fields=change['changed'],eligible=False)
        if strengthened:row['hold_permits']=strengthened
        index['choices'].append(row)
        if key in seen:
            row.update(state='duplicate',same_as=seen[key]);continue
        seen[key]=spec['id']
        if refusal:=request.get('skipped',{}).get(spec['id']):
            row.update(state='stalled',reason=refusal['message'],attempts=refusal.get('attempts',[]));continue
        if target and not hint and start_score is None:
            row.update(state='unknown_target',reason='Отказ не воспроизведён в исходной модели');continue
        reason=unsuitable(hint,spec,change)
        if reason:
            row.update(state='unrelated',reason=reason);continue
        family=method(item,spec)
        if indicator and outcomes[family,target]>=2:
            row.update(state='stalled',reason='Повтор без улучшения выбранной величины.');continue
        if hint and outcomes[family,hint['witness']]>=2:
            row.update(state='stalled',reason='Повтор той же причины. Измените способ решения.');continue
        if count>=request['max_trials']:
            row.update(state='budget',reason='За пределами бюджета серии');continue
        patches=checked_edits(base_item,item)
        if 'recompute' in spec:
            from .panel_memory_trial import assess
            screen=reusable_stage(run,'memory_screen',[formal_basis,key,spec['recompute']],
                lambda:assess(base_item,item,raw,spec['recompute']),label=spec['id'])
            row['screen']=screen
            if screen['lost'] or screen['memory']['divergent']['receiver']:
                witness=screen['examples'][0] if screen['lost'] else next(
                    w for w in screen['memory']['witnesses'] if w['role']=='receiver')
                detail='Нарушена проверка' if screen['lost'] else 'Изменилось поведение получателя'
                row.update(state='formal_conflict',reason=f"{detail} в {witness['case']} при {witness['t']} мс. "
                           "Аппараты не подбирались.")
                continue
        if any(rule.get('stages') or rule.get('admit') for rule in spec.get('logic',{}).values()):
            from .panel_stages import assess
            screen=reusable_stage(run,'functional_screen',[formal_basis,key,spec['logic']],
                lambda:assess(item,raw,spec,change),label=spec['id'])
            row['screen']=screen
            if screen['lost']:
                witness=screen['examples'][0]
                row.update(state='formal_conflict',reason='Уже в логике утрачено условие '+witness['case']+
                           ' при '+str(witness['t'])+' мс. Аппараты не подбирались.')
                continue
        count+=1
        # Workers capture a compiled contact network at initialization. Never
        # let another profile inherit those globals, including after a failure.
        if run:run.close()
        try:
            cached=None
            if key in reusable:
                from .panel_jobs import core_key
                candidate=project(previous,reusable[key])
                if core_key(candidate['editor']['intent'],run.ver)==core_key(item,run.ver):
                    cached=candidate
            computed=solve_single(item,run,cached)
        except ValueError as exc:
            row.update(state='infeasible',reason=str(exc)[:1000]);continue
        other=profile(item,computed,key)
        delta=diff(reference,other)
        row.update(state='computed',metrics=metrics(other),**merits(delta,computed[0],request))
        if 'probe_series' in spec:
            row['eligible']=False
            row['blocked_by'].append('catalogue_admission')
            row['catalogue_estimate']=dict(spec['probe_series'],approved=False,selectable=False)
        if indicator:
            value=hardware_metrics(computed[2])[indicator]
            row['objective']=dict(metric=indicator,before=start_score,after=value)
            if value is None or value>=start_score:
                row['eligible']=False
                row['blocked_by'].append('objective')
            if value is not None and value<best.get(family,start_score):
                best[family]=value
                outcomes[family,target]=0
            else:outcomes[family,target]+=1
        if strengthened:
            row['eligible']=False
            row['blocked_by'].append('command_review')
        if prepared_ports(spec):
            row['service_pairs']=computed[0].get('service_pairs')
            row['eligible']=False
            row['blocked_by'].append('interface_review')
        if 'dedicated_release'in spec:
            row['dedicated_release']=computed[0].get('release_feeds',computed[0].get('service_release'))
            row['eligible']=False
            row['blocked_by'].append('supply_review')
        if 'retention'in spec:
            from .panel_retention import physical_check
            from .panel_rules import join
            plan=next(c for c in raw['retention_study'] if c['hypothesis']==spec['retention'])
            row['retention_test']=physical_check(join(item),computed[2],plan,item['contracts'])
            row['eligible']=False
            row['blocked_by'].append('supply_review')
            if not row['retention_test']['valid']:row['blocked_by'].append('retention')
        row['mechanism']=scope_change(prior_inventory,inventory(computed[2]),hint,change['changed'])
        if target:
            fail=operation(other)[1].get(target)
            if fail is not None:outcomes[family,fail['witness']]+=1
        lookup={}
        for stage,value in computed[2].items():
            address=stage,digest(value)
            if address not in pool:
                pool[address]=f'trial.{number}.{stage}'
                full[pool[address]]=value
            lookup[stage]=pool[address]
        # Restore exact validated predicates and localized policy without
        # interpreting a historical trial through a newer compiler.
        full[f'trial.{number}']=dict(stages=lookup,settings=item['settings'],regions=item.get('regions',{}),
            edits=patches,summary=computed[0],proof={k:v for k,v in computed[1].items() if k not in proof or v!=proof[k]},
            remove=sorted(set(proof)-set(computed[1])))
        row['shared']=sum(v==k for k,v in lookup.items())
        row['stages']=len(lookup)
        measures=row['metrics'].get('physical') or {}
        initial=index['base'].get('physical') or {}
        row['physical_delta']={k:measures[k]-initial[k]for k in ('installed_contacts','cases','spare','common_owners','observed_faults')
                              if k in measures and k in initial}
        row['wiring_changed']=bool(measures.get('wiring') and initial.get('wiring') and measures['wiring']!=initial['wiring'])
        if 'recompute' in spec:
            from .panel_memory_trial import finish
            finish(row)
    if run:run.branch=None
    totals=dict(Counter(q['state']for q in index['choices']))
    info=dict(total=len(index['choices']),outcomes=totals,target=target,eligible=[x['id'] for x in index['choices'] if x['eligible']],
              active=BASE,manufacturing=False)
    info['principles']=collect(index)
    compared=[r['id']for r in index['choices'] if r.get('wiring_changed')]
    info.update(compared_wiring=compared,reason=None if compared else 'Для указанного отказа альтернативная физическая схема не проверена.')
    full['study']=dict(index,**info,observations=observation_grid(full,index))
    return dict(summary,study=info),proof,full


class Sections(Mapping):
    """Lazy projection of the signed stage index. Never unpack another trial."""
    def __init__(self,raw,lookup):
        self.raw=raw
        self.lookup=lookup
    def __len__(self):return len(self.lookup)
    def __iter__(self):return iter(self.lookup)
    def __getitem__(self,k):return self.raw[self.lookup[k]]


def project(b,variant=None):
    if b.get('origin'):b=b['origin']
    raw=b['results']
    if 'study' not in raw:
        ensure(variant in (None,BASE),'В этой сборке нет серии вариантов')
        return b
    if variant is None or variant==BASE:
        return dict(b,variant=BASE,origin=b,results=Sections(raw,{k:k for k in raw if not k.startswith('trial.')}))
    row=next((x for x in raw['study']['choices'] if x['id']==variant),None)
    ensure(row is not None and row['state']=='computed','Нет рассчитанной ветви '+str(variant))
    header=raw['trial.'+str(row['n'])]
    actual=deepcopy(original(b['editor']['intent']))
    actual['settings']=header['settings']
    actual.pop('regions',None)
    if header['regions']:actual['regions']=header['regions']
    restore_modules(actual,header['edits'])
    ensure(stamp(actual)==row['stamp'],'Не совпадает формальная модель ветви')
    proof={k:v for k,v in b['proof'].items() if k not in header['remove']}
    proof.update(header['proof'])
    return dict(b,editor=dict(b['editor'],intent=actual),variant=variant,origin=b,trial=row,
                identity=digest([b['identity'],variant,row['stamp']]),proof=proof,
                summary=dict(header['summary'],study=b['summary']['study']),
                results=Sections(raw,dict(header['stages'],study='study')))
