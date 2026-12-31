"""Separate continuity, energy and mission layers. No inferred external approvals."""
from math import isclose
from collections import defaultdict
from .common import ensure,number,integer,string

SHAPES={
 'startup_scope':(('keyed','locked','absent','operating','controlled','support','device'),
                  ('require_start_independence','permissions')),
 'store_cycle':(('bank','units','lost_units','initial','bus_intact','duration_s','recovery_s','source'),
                ('recovery_w','power_basis')),
 'external_hold':(('minimum_s','owner'),('extra_drop_v',)),
 'current_basis':(('signal','line','method','source'),('device','quantity','permanent_ma','peak_ma','peak_ms')),
}


def validate(q,m):
    kind=q['kind']
    if kind=='startup_scope':
        for k in ('keyed','locked','absent','device'):string(q[k],120)
        for k in ('operating','controlled','support'):
            ensure(type(q[k]) is list and 1<=len(q[k])<=64,'Укажите состав '+k)
            for x in q[k]:string(x,120)
            ensure(len(q[k])==len(set(q[k])),'Повтор в '+k)
        profiles=[q[k]for k in ('keyed','locked','absent')]+q['operating']
        ensure(len(set(profiles))==len(profiles),'Разделите режимы начала и работы')
        ensure(not set(q['controlled'])&set(q['support']),'Разделите цепи с ключом и цепи резерва')
        if 'permissions' in q:
            keys=q['permissions']
            ensure(isinstance(keys,list) and 1<=len(keys)<=64,'Нужен список сигналов разрешения')
            for k in keys:string(k,120)
            ensure(len(keys)==len(set(keys)),'Повтор разрешения')
        if 'require_start_independence'in q:
            ensure(type(q['require_start_independence'])is bool,'Явно укажите условие независимости')
        return
    ensure(q.get('use','diagnostic')=='diagnostic','Оценка чужого оборудования или параметров не заменяет приёмку')
    if kind=='store_cycle':
        string(q['bank'],140);string(q['source'],900)
        integer(q['units'],1,256);integer(q['lost_units'],0,q['units'])
        number(q['initial'],0,1);number(q['duration_s'],1e-4,864000)
        number(q['recovery_s'],0,864000)
        ensure(type(q['bus_intact'])is bool,'Укажите состояние общего пути')
        ensure(('recovery_w'in q)==('power_basis'in q),'Мощность пополнения требует собственного основания')
        if 'recovery_w'in q:
            number(q['recovery_w'],0,1e8);string(q['power_basis'],900)
    elif kind=='external_hold':
        number(q['minimum_s'],0.001,1e7);string(q['owner'],120)
        if 'extra_drop_v' in q:number(q['extra_drop_v'],0,1e5)
    elif kind=='current_basis':
        for k in ('signal','line','source'):string(q[k],900)
        ensure(q['method']in ('external_contact','shared_calculation','datasheet','measured','continuous'),
               'Задайте источник тока, предел без броска или причину отдельного расчёта')
        if m is not None:
            ensure(q['signal'] in m['logic'] or q['signal'] in m['inputs'],'Нет управляющего сигнала')
        if 'device'in q:string(q['device'],180)
        if 'quantity'in q:integer(q['quantity'],1,4096)
        am=q['method'] in ('datasheet','measured','continuous')
        ensure(am==('permanent_ma'in q),'Укажите постоянную нагрузку только для численного профиля')
        if am:number(q['permanent_ma'],0,1e9)
        else:ensure(q.get('device'),'Укажите границу или другой расчёт для этого канала')
        need=am and q['method']!='continuous'
        ensure(need==('peak_ma'in q)==('peak_ms'in q),'Укажите вместе ток и длительность броска')
        if need:
            number(q['peak_ma'],q['permanent_ma'],1e10);number(q['peak_ms'],1e-6,1e8)


def _cycles(available,initial,watts,seconds,recover,rate):
    """SimPy events include early exhaustion, charge clipping and a second interruption."""
    import simpy
    env=simpy.Environment()
    trace=[]
    def run():
        residual=initial
        for seq in (1,2):
            start=env.now
            value=residual
            actual=min(seconds,value/watts)
            yield env.timeout(actual)
            exhausted=env.now if actual+1e-9<seconds else None
            yield env.timeout(max(0.,seconds-actual))
            residual=max(0.,value-actual*watts)
            trace.append(dict(cycle=seq,t=start,begin_j=round(value,6),cut_s=exhausted,
                              served_s=round(actual,6),end_j=round(residual,6),met=exhausted is None))
            if seq==1:
                yield env.timeout(recover)
                residual=min(available,residual+rate*recover)
    env.process(run());env.run()
    return trace


def cycle(q,data):
    sizes=data.get('battery_selection',{})
    options=[t for t in data.get('reserve_options',()) if t['id']==q['bank'] and t.get('units',1)==q['units']]
    power=sizes.get('max_w')
    if len(options)!=1 or not power or power<=0:
        return None,dict(reason='Нет соответствующего банка или мощности расчётной границы')
    bank=options[0]
    usable=bank['available']*(q['units']-q['lost_units'])/q['units']
    physical=usable if q['bus_intact'] else 0
    energy=physical*q['initial']
    sec=q['duration_s'];need=power*sec
    eta=q.get('recovery_w')
    gap=q['recovery_s']
    low=_cycles(physical,energy,power,sec,gap,eta or 0)
    # With no proven recovery power, full recharge is only a best case.
    hi=_cycles(physical,energy,power,sec,gap,(physical/gap if gap else 0)if eta is None else eta)
    lhs=max(0.,energy-need)
    deficit=max(0.,need-lhs)
    reached=energy+1e-6>=need
    required=deficit/gap if gap and physical>=need else 0 if not deficit else None
    math_ok=(isclose(low[0]['served_s'],min(sec,energy/power),abs_tol=1e-6) and
             isclose(low[1]['served_s'],min(sec,physical/power,(lhs+gap*(eta or 0))/power),abs_tol=1e-6))
    ensure(math_ok,'Разошлись баланс энергии и события повторного отключения')
    candidates=[a[1]['met']for a in (low,hi)]
    outcome=False if not reached or not any(candidates) else True if all(candidates) else None
    return outcome,dict(bank=q['bank'],units=q['units'],lost=q['lost_units'],intact=q['bus_intact'],
        available_j=round(usable,6),initial_j=round(energy,6),load_w=power,seconds=sec,need_j=round(need,6),
        recovery_s=gap,recovery_w=eta,required_recovery_w=round(required,6)if required is not None else None,
        first=low[0]['met'],second=low[1]['met']if candidates[0]==candidates[1] else None,
        lower=low,upper=hi,independent_balance=math_ok,operable=bank.get('eligible'),
        selected=bool(bank.get('chosen')),qualified=False,source=q['source'],power_basis=q.get('power_basis'),
        scope='Баланс при постоянной мощности. Обрыв модуля и потеря общего пути разделены. Ток и температура требуют проверки.')


def startup(q,data):
    states={r['id']:r for r in data.get('source_states',())}
    pairs={(r['profile'],frozenset((r['first'],r['second']))):r for r in data.get('source_pairs',())}
    failures=[];missing=[];probes=[]
    controlled=q['controlled'];support=q['support']
    for profile in [q['keyed'],q['locked'],q['absent']]+q['operating']:
        blocked=profile in (q['locked'],q['absent'])
        state=states.get(profile,{})
        for rail in controlled+support:
            expected=rail not in controlled or not blocked
            v=state.get('state',{}).get(rail)
            row=dict(profile=profile,rail=rail,expected=expected,observed=v,
                     matches=v==expected if type(v)is bool else None)
            probes.append(row)
            if v is None or rail in state.get('unresolved',()):missing.append(row)
            elif v!=expected:failures.append(row)
    channels=[]
    for profile in [q['keyed']]+q['operating']:
        for a in controlled:
            for b in support:
                r=pairs.get((profile,frozenset((a,b))))
                if not r:missing.append(dict(profile=profile,first=a,second=b));continue
                flag=q.get('require_start_independence')if profile==q['keyed'] else True
                common=r.get('common',[])
                required=flag is True
                tested=bool(r.get('tested') and r.get('survive')is not None)
                row=dict(profile=profile,first=a,second=b,required=flag,shared=common,
                         via_selected_device=q['device'] in common,survive=r.get('survive'),tested=r.get('tested'))
                channels.append(row)
                if not tested:missing.append(row)
                elif common or not r['survive']:
                    if required:failures.append(row)
                    elif flag is None:missing.append(row)
    # Profiles must actually represent the same network with and without authorisation.
    on,off=states.get(q['keyed'],{}),states.get(q['locked'],{})
    same=bool(on and off and all(on.get(k)==off.get(k)for k in ('grid','mode','stored')))
    on_commands=on.get('commands',{})
    off_commands=off.get('commands',{})
    # The compact legacy profile had one field named manual. Multi-key
    # profiles use explicit permissions or the exported *_AUTHORIZE fields.
    keys=set(q.get('permissions',()))
    if not keys:
        keys={k for k in on_commands if k.endswith('_AUTHORIZE')}
        if set(on_commands)==set(off_commands)=={'manual'}:keys={'manual'}
    changed=sorted(k for k in keys if on_commands.get(k) is True and off_commands.get(k) is False)
    other=sorted(k for k in set(on_commands)|set(off_commands) if k not in changed and (
                 k not in on_commands or k not in off_commands or on_commands[k]!=off_commands[k]))
    same=same and not other and (not q.get('permissions') or set(changed)==keys)
    if not same or not changed:missing.append(dict(reason='Нет пары с одинаковой сетью и изменённым разрешением',other=other))
    # Compare only the two actual states. A different power-source architecture
    # requires a separate formal declaration and another network calculation.
    policies=[]
    for rail in controlled:
        enabled=on.get('state',{}).get(rail);disabled=off.get('state',{}).get(rail)
        valid=bool(same and changed and type(enabled)is bool and type(disabled)is bool and
                   not any(rail in s.get('unresolved',()) for s in (on,off)))
        groups=[p for p in channels if p['first']==rail]
        start_loss=sorted({k for p in groups if p['profile']==q['keyed'] for k in p['shared']})
        run_loss=sorted({k for p in groups if p['profile'] in q['operating'] for k in p['shared']})
        modes={p:states.get(p,{}).get('state',{}).get(rail) for p in q['operating']}
        for method,requested,blocked in (('key',enabled,disabled),('never',disabled,disabled),('always',enabled,enabled)):
            violated=[]
            if valid:
                if not requested:violated.append(q['keyed'])
                if blocked:violated.append(q['locked'])
            policies.append(dict(rail=rail,method=method,commands=changed,network_matches=valid,
                requested=requested,without_permission=blocked,source_cases=[q['keyed'],q['locked']],
                conflict=violated,matches=not violated if valid else None,operating=modes,
                start_shared=start_loss,operating_shared=run_loss,device=q['device'],
                implemented=method=='key',physical_approval=False))
    return False if failures else None if missing else True,dict(observed=probes,channels=channels,
        initial_separation=q.get('require_start_independence'),changed=changed,network_matches=same,policies=policies,
        violations=failures,unknown=missing,control_only=all(r['matches']is True for r in probes),
        scope='Состояние при пуске проверяется отдельно от резервирования во время работы.')


def external(q,data):
    row=data.get('battery',{})
    if not all(row.get(k)is not None for k in ('U','minimum_bus','minutes')):
        return None,dict(reason='Внешняя батарея не задана')
    extra=q.get('extra_drop_v',0);margin=row['U']-row['minimum_bus']-extra
    ok=margin>=0 and 60*row['minutes']>=q['minimum_s'] and row.get('fits')is True
    return ok if 'fits'in row and row['fits'] is not None else None,dict(owner=q['owner'],lower_v=row['minimum_bus'],
        terminal_v=row['U'],extra_drop_v=extra,margin_v=round(margin,9),time_s=60*row['minutes'],
        required_s=q['minimum_s'],watts=row.get('watts'),source=row.get('source'),input_verified=False,
        duration_measured=False,scope='Проверена заданная рабочая точка внешнего изделия. Энергия местного резерва исключена.')


def current(q,data):
    rows=[r for r in data.get('power_components',()) if r['signal']==q['signal'] and q['line']==r['supply']
          and (q.get('device')==r['id'] or 'device'not in q or r['kind']=='load')]
    out=dict(signal=q['signal'],supply=q['line'],method=q['method'],source=q['source'],
             items=[r['id']for r in rows],device=q.get('device'),automatic_credit=False)
    if len(rows)!=1:return None,dict(out,reason='Укажите одно исполнение на данной линии')
    obj=rows[0]
    if q['method']in ('external_contact','shared_calculation'):
        return None,dict(out,reason='Проверить отдельный баланс и потребление местного привода')
    mult=q.get('quantity',1)
    target=mult*q['permanent_ma']
    surge=mult*q.get('peak_ma',q['permanent_ma'])
    values={'ma':target,'pickup_ma':surge,'pickup_ms':q.get('peak_ms',0)}
    gaps=[k for k in values if obj.get(k)is None]
    changed=[k for k,v in values.items() if k not in gaps and not isclose(obj[k],v,abs_tol=1e-7)]
    return False if changed else None if gaps else True,dict(out,expected=values,missing=gaps,different=changed)


def measure(q,model,data):
    return {'startup_scope':startup,'external_hold':external,'current_basis':current,'store_cycle':cycle}[q['kind']](q,data)


def contributors(data):
    cases={r['id']:r for r in data.get('scenarios',())}
    by=defaultdict(list)
    for r in data.get('power_components',()):by[r['supply']].append(r)
    for row in data.get('load_envelope',()):
        peak=row['peak']
        if not peak or peak['case']not in cases:continue
        rail=row['supply'];t=peak['t']
        # Reconstruct the consumer list from individual input changes at the peak.
        flags={};active={}
        for frame in cases[peak['case']]['trace']:
            if frame['t']>t:break
            flags.update(frame['delta'])
            if not flags.get(rail):
                active.clear()
                continue
            for obj in by[rail]:
                k=obj['id']
                if bool(flags.get(obj['signal']))!=obj['invert']:active.setdefault(k,frame['t'])
                else:active.pop(k,None)
        for r in by[rail]:
            if r['id']not in active:continue
            age=t-active[r['id']]
            peak_known=r['pickup_ms']is not None and r['pickup_ma']is not None
            inrush=age<r['pickup_ms'] if peak_known else None
            yield dict(supply=rail,id=r['id'],signal=r['signal'],kind=r['kind'],case=peak['case'],t=t,
                       age_ms=age,steady_ma=r['ma'],pickup_ma=r['pickup_ma'] if peak_known else None,
                       on_peak=inrush,estimated_ma=r['pickup_ma']if inrush else r['ma'],
                       nameplate=r.get('basis'),verified=bool(r.get('verified')))


def review(m,data,checks):
    pieces=list(contributors(data))
    lines=[];assets=data.get('power_components',[])
    for item in data.get('load_envelope',()):
        rail=item['supply'];peak=item['peak']
        active=[r for r in pieces if r['supply']==rail]
        steady=sum(q['steady_ma'] for q in active if q['steady_ma']is not None)
        estimate=sum(q['estimated_ma'] for q in active if q['estimated_ma']is not None)
        matches=None if peak is None else len(active)==peak['active'] and \
            isclose(estimate,peak['envelope_ma'],abs_tol=2e-6) and isclose(steady,peak['steady_ma'],abs_tol=2e-6)
        lines.append(dict(rail=rail,components=item['items'],peak=peak,active=len(active),reproduced=matches,
               known_ma=round(estimate,6)if active else None,
               missing_steady=len(item['no_ma']),missing_peak=len(item['no_peak']),
               continuous_limit=item['maximum_ma'],surge_limit=item['maximum_pickup_ma'],
               unverified=item.get('unverified'),fully_confirmed=False))
    basis=[dict(id=q['id'],title=q['title'],ref=q['ref'],kind=q['kind'],passed=q['passed'],**q['result'])
           for q in checks if q['kind']in SHAPES and not q['retired']]
    sizes=data.get('battery_selection',{})
    choices=[]
    for k in data.get('reserve_options',()):
        choices.append(dict(id=k['id'],units=k.get('units',1),article=k.get('article'),label=k.get('label'),
            selected=k['chosen'],candidate=k['eligible'],source=k['source'],url=k.get('url'),refs=k['refs'],
            stored_j=k['nominal'],published_j=k['published'],different=abs(k['published']-k['nominal'])>1e-4,
            available_j=k['available'],needed_j=k['need'],margin_j=k['margin'],seconds=k['seconds'],
            single_loss_s=k.get('loss_one_s'),owner_confirmed=False))
    active=data.get('reserve_rails',[]);profiles=[]
    for s in data.get('source_states',()):
        paths=s['state']
        failures=[q for q in data.get('source_losses',()) if q['profile']==s['id'] and set(q['lost'])&set(active)]
        profiles.append(dict(profile=s['id'],tested=s['tested'],energized=[k for k,v in paths.items()if v],
               unavailable=[k for k,v in paths.items()if v is False],stored=s['stored'],
               backup=active,common=[x['device']for x in failures if active and set(active)<=set(x['lost'])],
               cause=[dict(device=r['device'],lost=r['lost'])for r in failures],
               ideal_limit_s=sizes.get('loss_one_s')if s['stored'] else None,guaranteed_s=None))
    totals=dict(components=len(assets),unknown_steady=sum(r['ma']is None for r in assets),
                unknown_surge=sum(r['pickup_ma']is None or r['pickup_ms']is None for r in assets),
                simultaneous=len(pieces),lines=len(lines),different=[r['rail']for r in lines if r['reproduced']is False],
                verified_records=sum(r.get('verified') is True for r in assets),
                profiles=len(profiles),cuts=sum(s['tested']for s in profiles),tested_cycles=sum(q['kind']=='store_cycle'for q in basis))
    return dict(contributors=pieces,simultaneous=lines,reserve_sources=profiles,energy_options=choices,
                resilience_tests=basis,power_envelope=totals)
