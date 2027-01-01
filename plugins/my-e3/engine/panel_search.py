"""Immutable search policy and read-only decisions. Never patches an emitted link."""
from __future__ import annotations
from collections import defaultdict,Counter
from copy import deepcopy

from .common import digest,ensure
from .panel_rules import policy

LOCAL={'seed','passes','objectives','budget'}
TRANSFORMS={'factor','absorb'}
LABELS={'direct':'Прямое выражение','factor':'Факторизация','absorb':'Поглощение'}


def expression(t):
    if t[0] in ('no','nc'):return ('~' if t[0]=='nc' else '')+t[1]
    return '('+(' '+t[0]+' ').join(expression(x)for x in t[1:])+')'


def configure(it,settings):
    """Local policies are stored as options only. There are no pins here."""
    base=policy(it['settings'])
    focus=sorted(set(settings.get('focus',[])))
    if not focus:
        if 'controls' in settings and type(settings['controls']) is dict:
            # A list copied from an older revision can silently strip a
            # required pickup relay. A different policy must be explicit.
            for name,prior in base.get('controls',{}).items():
                if prior.get('policy') not in (None,'direct'):
                    replacement=settings['controls'].get(name)
                    ensure(type(replacement) is dict and 'policy' in replacement,
                           'Задайте явно политику контактных групп '+name+' · действует '+prior['policy'])
        candidate=policy({**base,**settings,'focus':[]})
        from .panel_authority import pin_policy
        pin_policy(base,candidate)
        it['settings']=candidate
        if 'focus' in settings:
            it.pop('regions',None)
        return
    ensure(set(settings)<=LOCAL|{'focus'},'Локально изменяют seed, passes, objectives и budget. Общие ограничения задаются всему изделию.')
    ensure(len(focus)==len(settings['focus']),'Повтор функции в области поиска')
    known={s for m in it['modules'] for s in m.get('logic',{})}
    ensure(set(focus)<=known,'Неизвестные функции '+', '.join(sorted(set(focus)-known)))
    ensure(set(settings)&LOCAL,'Для выбранной зоны задайте способ поиска')
    zones=it.setdefault('regions',{})
    for n in focus:
        opt={**base,**zones.get(n,{}),**settings}
        if 'passes'in settings:
            before=set(base['passes'])-TRANSFORMS
            other=set(settings['passes'])-TRANSFORMS-{'direct'}
            ensure(not other or other==before-{'direct'},'Локальный список passes содержит общие проходы')
            opt['passes']=list(dict.fromkeys([x for x in base['passes']if x not in TRANSFORMS]+[x for x in settings['passes']if x in TRANSFORMS]))
        selected=policy(opt)
        diff={k:selected[k] for k in sorted(LOCAL) if selected[k]!=base[k]}
        if diff:zones[n]=diff
        else:zones.pop(n,None)
    if not zones:it.pop('regions',None)
    it['settings']=base


def for_functions(m,*signals):
    """Shared coils must use one order. Conflicting local orders revert to the global order and are reported."""
    default=m['settings']
    regs=m.get('regions',{})
    applicable=[regs[n] for n in sorted(set(signals)) if n in regs]
    if not applicable:return default,False
    found={k:{digest(q[k]):q[k]for q in applicable if k in q} for k in LOCAL}
    single={k:next(iter(v.values()))for k,v in found.items() if len(v)==1}
    return {**default,**single},any(len(v)>1 for v in found.values())


def tree(data):
    """Actual alternatives evaluated by the different solvers, grouped by decision."""
    groups=[]
    def add(kind,key,rows,tags=(),scope=None,detail=None):
        groups.append(dict(id=kind+'.'+key,stage=kind,key=key,scope=scope,targets=sorted(set(tags)),
            tried=len(rows),chosen=sum(q['status']=='selected'for q in rows),
            missing=sum(q['status']=='missing'for q in rows),branches=rows,detail=detail))
    def item(name,why,state=None,**numbers):
        return dict(name=name,reason=why,status=state or 'rejected',**numbers)
    by=defaultdict(list)
    for plan in data['network'].get('banks',[]):
        rows=[]
        for q in plan['variants']:
            status='selected'if q['selected']else'candidate'if q['eligible']else'rejected'
            msg=', '.join(q['denied'] or q['pending']) or ('Выбрано по приоритетам' if q['selected']else'Меньший приоритет')
            rows.append(item(q['id'],msg,status,count=q['count'],sources=q['feeds'],verified=q['verified'],
                             low_v=q.get('low_v'),steady_ma=q.get('continuous_ma'),peak_ma=q.get('peak_ma')))
        add('power',plan['id'],rows,[plan['id']],plan['bus'],plan['request'])
    for j in data.get('choices',[]):
        s='selected' if j['chosen'] else 'candidate' if j['eligible']else 'rejected'
        why={'selected':'Выбрано по приоритетам','candidate':'Уступает по целям или при прочих равных',
             'rejected':'Различающее состояние' if j['counterexample']else 'Эквивалентность не доказана'}[s]
        by[j['function']].append(item(LABELS.get(j['step'],j['step']),why,s,count=j['contacts'],depth=j['max_series'],
                            solver=j['solver'],example=j['counterexample'],formula=j.get('expression'),digest=j['digest']))
    for n,v in sorted(by.items()):add('formula',n,v,[n])
    by.clear()
    for p in data.get('wire_choices',[]):
        s='selected' if p['selected'] else 'candidate' if p['eligible'] else 'rejected'
        by[p['function'],p['branch']].append(item(p['method'],'Проводимость совпадает' if p['eligible'] else 'Эквивалентность не доказана',
                                   s,count=p['contacts'],depth=p['depth'],solver=p['reason'],digest=p.get('digest')))
    for (n,branch),v in sorted(by.items()):add('conductors',n+'.'+branch,v,[n])
    by.clear()
    observations={(q['signal'],q['device']):q for q in data.get('timer_screen',())}
    for p in data.get('timer_choices',[]):
        fail=[k for k,v in p['tests'].items()if not v]
        source='Уложился в индивидуальные границы'if p['eligible'] else ', '.join(fail)
        measured=observations.get((p['signal'],p['device']))
        actual={}
        if measured:
            tag=measured['status']
            actual=dict(input_check=tag,allowed=measured['permitted'],issues=measured['risks'],
                        observed=measured['limits'],checks=sorted(measured['checks']))
            if tag=='conflict':
                labels={'high':'короткий импульс','low':'малая пауза','maintained':'нет удержания'}
                source='На входе · '+', '.join(t for k,t in labels.items()if measured['risks'].get(k))
            elif tag=='unknown' and not fail:source='Вход или исполнение требуют проверки'
            elif tag=='consider' and not fail:source='Вход допустим для следующего расчёта'
        by[p['signal']].append(item(p['device'],source,'selected'if p['chosen']else 'candidate'if p['eligible']else'rejected',
                     article=p.get('article'),low=p['lower'],high=p['upper'],nominal=p['nominal'],**actual))
    for n,v in sorted(by.items()):add('time',n,v,[n])
    for p in data.get('switches',[]):
        target=p.get('consumers',[])
        v=[]
        for q in p.get('options',[]):
            reason=p.get('reason','') if q['chosen']else (q.get('distinguishes')or'Порядок предпочтений')
            v.append(item(q['code'],reason,'selected' if q['chosen'] else 'candidate',
                     count=q['count'],ma=q['ma'],mm=q['mm'],cost=q['cost'],assortment=q['assortment']))
        for q in p.get('considered',[]):
            if q['eligible']:continue
            v.append(item(q['code'],', '.join(q['denied'])or'Невозможно покрыть контактные группы одной моделью'))
        if not p['eligible']:v.append(item('Нет подходящей карточки',p['reason'],'missing'))
        add('hardware',p.get('key',p['signal']),v,[p['signal'],*target],p.get('supply'),p.get('required'))
    by.clear()
    for p in data.get('tree',[]):
        n=p.get('service')or p.get('id')or p.get('function')or 'Power'
        if p['category']=='topology':
            by[n].append(item(p['variant'],p['reason'],'selected'if p['eligible']else'rejected'))
        else:
            c=p.get('chosen')
            v=[item(c.get('article') or c['key'],p.get('check'),'selected')]if c else [item('Без выбора',p.get('check'),'missing')]
            for k in ('denied','unknown','matched'):
                for q in (p.get(k)or[]) if isinstance(p.get(k),list) else []:
                    if k=='unknown' and isinstance(q,str):
                        v.append(item(q,'Недостаточно параметров','missing'))
                        continue
                    if not isinstance(q,dict) or c and q.get('key')==c.get('key'):continue
                    v.append(item(q.get('article') or q.get('key','?'),q.get('reason',p.get('check')),
                                  {'denied':'rejected','matched':'candidate','unknown':'missing'}[k]))
            add('power',n,v,[n])
    for n,v in sorted(by.items()):add('topology',n,v,[n])
    if data.get('ac_plan'):
        from .panel_acload import decode
        plan=data['ac_plan']
        options=plan['free']
        rows=[]
        for p in data['ac_trials'][:96]:
            picks=decode(int(p['index']),[len(x['allowed']) for x in options])
            assignment={x['service']:x['allowed'][j] for x,j in zip(options,picks)}
            selected=p['index']==plan['best']['index']
            state='selected' if selected else 'rejected' if p['failed'] else 'candidate'
            reason='{} · {} · {} · {:g} А из {:g} А'.format(p['case'],p['service'],p['pole'],p['amps'],p['limit'])
            if p['failed']:reason+=' · превышений '+str(p['failed'])
            if plan['missing']:reason+=' · неполные данные'
            rows.append(item('№ '+p['index'],reason,state,changes=assignment,**p))
        add('phase','AC',rows,[x['service']for x in options],'ac_case',
            dict(shown=len(rows),tried=plan['tried'],total=plan['total'],missing=plan['missing'],
                 complete_table='ac_trials',scope=plan['scope']))
    for key in ('sized_alternatives','alternatives'):
        if key not in data:continue
        # A sensitivity experiment is never an instruction to change a locked phase.
        for p in data[key]:
            if 'permitted'not in p:continue
            s='rejected' if not p['permitted']else 'current' if not p['changes'] else 'candidate'
            rows=[item(str(p['index']),'Фазы закреплены' if not p['permitted'] else 'Чувствительность',s,
                       violations=p['violations'],max_excess=p['max_excess'],changes=p['changes'])]
            add('phase',str(p['index']),rows,p['changes'].keys(),key)
        break
    return groups
