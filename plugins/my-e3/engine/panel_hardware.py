"""Pack physical contacts, account for voltage domains, common coils and incomplete catalogue evidence."""
from __future__ import annotations
from collections import Counter,defaultdict
from .common import digest,ensure
from . import library
from .panel_rules import VOLTAGES
from .panel_control import alloc_stock

def inventory(opts,m):
    stock={item['code']:item for item in alloc_stock()}
    for p in library.DEFAULTS:
        if p['family']!='auxiliary'and p['code']not in ('G6','P1','P2','P4'):continue
        stock[p['code']]=dict(code=p['code'],article=p['article'],voltage=24,groups=p['groups'],coil=p['coil'],
            mm=p['mm'],ma=p['ma_typ'],make=p['operate_typ_ms'],release=p['release_typ_ms'],basis=p['link'],
            minimum=p['umin'],maximum=p['umax'],family=p['family'],price=p.get('price'),verified=False)
    for r in m['resources'].values():
        if r['category']!='ac_contact':continue
        val=r.get('limits',{})
        base=next((x for x in stock.values()if x['article'].startswith(val['model']+'.8.') and len(x['groups'])==val['groups']),None)
        if base:
            stock={k:x for k,x in stock.items()if x['article']!=r['article']}
            stock[r['id']]=dict(base,code=r['id'],article=r['article'],minimum=val['low_v'],maximum=val['high_v'],
                make=val.get('make_ms',base.get('make')),release=val.get('release_ms',base.get('release')),coil=base.get('coil')or ['A1','A2'],
                voltage=val['rated'],ma=1000*val['current'],basis=r['source'],verified=bool(r.get('verified')))
    from .panel_contact_facts import enrich
    enrich(stock,opts)
    if probe:=m.get('catalogue_estimate'):
        ensure(probe.get('selectable') is False and probe.get('approved') is False and
               opts.get('synthesis',{}).get('probe_series')==dict(family=probe['family'],source=probe['source']),
               'Нельзя перенести результат прогнозного расчёта в рабочую сборку')
        enrich(stock,dict(relay_series=[probe['family']]))
    ensure(set(opts.get('catalog',[]))<=set(stock),'В ограничении каталога есть неизвестные коды')
    ensure(set(opts.get('costs',{}))<=set(stock),'В прайс-листе есть неизвестные коды')
    return stock

from .panel_choices import planner, partitions

def realize(m,b,pack,ctrl,*,joint=None,plan_cache=None):
    """Cost the same physical set in screening, selection and replay.

    Timer outputs may require a separate buffer. That stage changes both
    the winding ledger and the physical identity of the installation.
    """
    from .panel_technology import assignment_context
    m=assignment_context(m,pack)
    from .panel_choices import separation
    from .panel_cells import catalog
    from .panel_faults import accounting
    from .panel_operators import report
    available=m['settings'].get('synthesis',{}).get('technology',())
    if 'motor_contacts' in available:
        from .panel_motor_io import demand
        demand(m,pack)
    timer_poles='timer_poles' in available
    # Memo lifetime is bounded by a single screening round. Only stock plans
    # may cross alternatives. Never share assignments, burdens or terminals.
    if plan_cache is None:plan_cache={}
    def complete(data,chosen=None,profiles=None):
        data.update(assign(m,b,data,ctrl,_chosen=chosen,_plan_cache=plan_cache,_profiles=profiles))
        if data.get('reset_selectors'):
            from .panel_reset_selector import verify_assignment
            verify_assignment(data)
        if data.get('motor_demands'):
            from .panel_motor_io import bind as verify_motor
            verify_motor(data,nominal=m.get('operating_scope',{}).get('profile')=='nominal')
        data['separation']=separation(m,data)
        data.update(catalog(m,data))
        # Each alternative owns its demand. Build it from the pins just
        # assigned before resolving the operator kit or any timer input.
        data.update(accounting(m,data))
        data.update(report(m,data))
        from .panel_timer_isolation import assign_inputs
        assign_inputs(data,m.get('interval_arms',()))
        if data.get('diverse_release'):
            from .panel_dual_reset import certify
            certify(data)
        from .panel_contact_window import evaluate as evaluate_limits
        data.update(evaluate_limits(m,data))
        if timer_poles:
            from .panel_integrated_timer import evaluate as check_timers
            observations,fixed=check_timers(data)
            data['timer_switching']=observations
            data['current_bounds'].extend(fixed)
            data['contact_window']['rules']+=len(fixed)
            data['contact_window']['rejected']+=sum(z['mode']=='repeaters' and
                z['meets_nominal'] is False for z in observations)
    accessories=pack.pop('request_distribution',False)
    slots={}
    if any('device_function' in q for q in m['inputs'].values()):
        from .panel_device_io import bind_roles
        slots=bind_roles(m,m['settings'])
    if any('selector' in q for q in m['inputs'].values()):
        from .panel_selectors import bind as selectors
        kit,pack['selector_units']=selectors(m,m['settings'])
        ensure(not set(slots).intersection(kit),'Две категории оборудования на одном входе')
        slots.update(kit)
    analogue=any('instrument' in q for q in m['inputs'].values()) and (
            'instrument' in m['settings'].get('synthesis',{}).get('technology',()))
    if accessories or slots or analogue or timer_poles:
        from copy import deepcopy
        from .panel_broadcast import Bound,prepare
        ref=deepcopy(pack)
        complete(ref)
        if timer_poles:
            from .panel_integrated_timer import propose as timed_ports
            pack['integrated_timers']=timed_ports(m,ref)
        plan={}
        if accessories:
            plan,cases=prepare(m,ref)
            pack['accessory_options']=cases
            ensure(plan,'Нет подходящего распределения сигнала на независимые цепи')
        if slots:
            from .panel_device_io import allocate
            plan,pack['factory_outputs']=allocate(Bound(m,ref),slots,plan)
        if analogue:
            from .panel_contact_tap import propose
            plan,selected_monitors=propose(m,ref,Bound(m,ref),plan,b)
            if selected_monitors:pack['shared_monitors']=selected_monitors
        pack['distribution']=plan
    if joint is None:
        complete(pack)
        return pack
    from copy import deepcopy
    from .panel_portfolio import optimize,verify
    std=deepcopy(pack)
    complete(std)
    if 'timer_input_load' in available:
        ensure(std.get('timer_wiring'),'Нет входов с подтверждённой схемой подключения')
        joint=dict(joint,timer_input_load=True)
    profiles=None
    if 'timer_assignment' in available:
        from .panel_slot_assignment import loads
        profiles=loads(std)
        joint=dict(joint,timer_assignment=True)
    orders=m['settings'].get('synthesis',{}).get('open_priority')
    if orders:
        from .panel_open_order import links
        joint=dict(joint,open_priority=list(links(m,orders)),open_reserve='open_reserve' in available)
    if pack.pop('bind_rail_limit',False):
        from .panel_portfolio import rail_limit
        joint=rail_limit(joint,std)
    selected,solution=optimize(joint,inventory(m['settings'],m),std)
    pack['joint_plan']=solution
    if not solution['optimal']:
        ensure(False,'Совместный подбор · '+solution['status'])
    complete(pack,selected,profiles)
    if profiles:
        ensure(loads(pack)==profiles,'После подбора изменился состав входов таймеров')
        uses={point for g in pack['switches'] for r in g['requests'] for point in r['points']}
        statuses=Counter(mark for row in pack['timer_wiring']['rows']
                         for key,mark in row['thresholds'].items() if key in uses)
        ensure(set(statuses)<={'nominal','reference'} and sum(statuses.values())==len(uses.intersection(profiles)),
               'Назначен недопустимый контакт входа таймера')
        solution['pole_limits'].update(assigned=dict(statuses))
    verify(pack,solution,joint['plan'])
    if orders:
        from .panel_open_order import evaluate
        solution['opening_order']=evaluate(pack,joint['open_priority'])
        if 'open_reserve' in available:
            ensure(min(min(v['lead_ms'],v['return_ms']) for v in solution['opening_order'])>=solution['reserve_ms'],
                   'При назначении физических выводов уменьшился запас времени')
    return pack


def assign(m,b,model,formal,*,_settled=None,_plans=None,_chosen=None,_plan_cache=None,_profiles=None):
    stock=inventory(m['settings'],m)
    lag=m['measures'].get('SAFETY_PULSE',{}).get('values',{}).get('RELAY_LAG')
    def reusable(policy):
        if _plan_cache is None:return planner(stock,policy,lag)
        key=digest([stock,policy,lag])
        if key not in _plan_cache:_plan_cache[key]=planner(stock,policy,lag)
        return _plan_cache[key]
    plans=_plans or reusable(m['settings'])
    local={}
    circuit={t['signal']:t for t in model['circuits']};lines=model['supply_map']
    switch=defaultdict(list);physical=[];allocations=[];coils=[];drives=[];buses=defaultdict(list)
    terminals=model.get('motor_contacts',[])
    for t in model['wire_contacts']+terminals:switch[t.get('pair',t['id'])].append(t)
    inputsets=defaultdict(list)
    for pair,v in switch.items():
        name=v[0]['drive'];kinds={x['kind']for x in v}
        ensure(len({x['drive']for x in v})==len({x['left']for x in v})==1 and len(v)==len(kinds),'Дублирование подвижной части')
        use='co' if len(kinds)==2 else v[0]['kind']
        inputsets[name].append(dict(pack=pair,kind=use,supply=v[0]['supply'],load=v[0]['output'],
                                    branch=v[0].get('branch'),points=[x['id']for x in v],
                                    independent_of=v[0].get('independent_of')))
    def bind(native,unit,number,slot=None):
        planned=[]
        for path in switch[unit['pack']]:
            if slot:
                label=slot[1]if path['kind']=='nc'else slot[2]
                ensure(label and slot[0],'Несовместимые НО и НЗ')
                planned=[slot[0],label]
            path.update(owner=native,group_no=number,pins=planned)
    def branch(n,q):
        # A feedback/input signal is not an unlimited number of contacts.
        if n in circuit and circuit[n]['supply']!='DRY':return circuit[n]['supply'],'output'
        # A voltage/frequency/residual monitor is a typed sensing port, not a follower coil on the measured circuit.
        if n in lines and m['inputs'][n]['kind']=='supply':return n,'supervision'
        if q.get('feedback_supply'):
            origin=q['feedback_supply']
            ensure(m['inputs'].get(origin,{}).get('kind')=='supply' and
                   lines.get(origin,{}).get('found') and lines[origin]['domain'] in ('DC24','AC220IT','AC240'),
                   'Нет указанного питания повторителей '+n)
            return origin,'interface'
        sinks=Counter(t['supply']for t in inputsets[n]if t['supply'] in lines and lines[t['supply']]['found'])
        if not sinks:return None,'dry'
        # Interface must not mix two sources. Each domain is counted separately below.
        return sorted(sinks,key=lambda t:(-sinks[t],t))[0],'interface'
    lookups={**m['logic'],**m['inputs']}
    def make_row(n,items,q,group='native'):
        uid='S.'+n+'.'+str(len(physical)+1)
        for i,k in enumerate(items,1):bind(uid,k,i)
        physical.append(dict(id=uid,driver=n,source=q['title'],supply='DRY',domain='DRY',category=group,group=group,article=None,candidate=None,
                    coil=None,pins=sum([k['points']for k in items],[]),assigned=len(items),capacity=len(items),ma=0,mm=None,make=0,release=0,
                    basis='Проверить реальные группы и их исполнение на устройстве',refs=q['refs']))
        return uid
    def supplyclass(leg):
        kind=leg['supply']
        return lines[kind]['domain'] if kind in lines else 'DRY'
    from .panel_inputgroups import description,allocate
    from .panel_operators import choose
    mechanisms=[]
    phase=[]
    for n,uses in sorted(inputsets.items()):
        q=lookups[n];origin,kind=branch(n,q)
        if n in m['inputs'] and 'synchronism' in q:
            from .panel_synchronism import wiring
            unit=wiring(m,b,n,uses,switch,lines)
            uid=make_row(n,uses,q,'monitor')
            a,c=[p['pin']for p in unit['output']]
            bind(uid,uses[0],1,[a,None,c])
            physical[-1].update(article=unit['article'],basis=unit['source'],parent=unit['host'],
                                verified=False,refs=unit['refs'])
            phase.append(dict(unit,owner=uid))
            continue
        timer=model.get('integrated_timers',{}).get(n)
        if timer:
            from .panel_integrated_timer import bind as integrate_timer
            integrate_timer(timer,uses,switch,q,physical,bind)
            continue
        raw=n in m['inputs'];owned=None;pending=[];invert=False
        grouped=model.get('distribution',{}).get(n)
        spec=description(m,n,q,uses) if raw else None
        if raw:spec=choose(m,n,q,uses,origin,spec)
        contact=None;second={};main_origin=origin
        addon=model.get('side_indication',{}).get(n)
        if addon:
            from .panel_indication import attach
            uses=attach(addon,uses,spec,lambda rows:make_row(n,rows,q,'feedback'),bind)
            physical[-1].update(article=addon['article'],basis=addon['source'],parent=addon['parent'],
                                extension=addon['side'],mm=addon['width_mm'],verified=False)
        if spec:
            from .panel_position_group import channels
            dual=channels(m,lines,spec,origin,uses) if raw and q['kind']=='feedback' else None
            if dual:
                obs,uses,contact,second=dual
            else:
                obs,uses,contact=allocate(m,spec,uses,origin)
                from .panel_operator_rails import split
                obs,uses,second=split(m,lines,n,spec,origin,obs,uses,contact,
                                      circuits=circuit,contacts=model['wire_contacts'])
            # If the count cannot cover the requested number, keep the
            # unmet functions for diagnosis. Never invent extra terminals.
            occupied=[u for u,z in obs]
            owned=make_row(n,occupied,q,q['kind'])
            for u,z in obs:bind(owned,u,z['number'],z['pins'])
            invert=bool(contact and contact['gate']=='nc')
            mechanisms.append(dict(spec,owner=owned,assigned=[dict(group=z['number'],target=u['load'],
                      kind=u['kind'],points=u['points'])for u,z in obs],pickup=contact,
                      unassigned=[]if contact else [u['pack']for u in uses]))
            if second:mechanisms[-1]['independent_pickups']=second
            physical[-1].update(capacity=len(spec['slots']),basis=spec['source'],refs=spec['refs'],
                                 article=spec['article'],mechanism=spec['card'])
            if uses and not contact:
                make_row(n,uses,q,'unavailable')
                continue
        if not uses:continue
        if grouped:ensure(kind=='interface' and not owned,'Повторное назначение одного прибора')
        # A single use, e.g. a feedback changeover, is assigned directly. A transfer tree shares one common pole.
        if raw and kind not in ('supervision',) and len(uses)==1 and not owned and not grouped:
            make_row(n,uses,q,q['kind']);continue
        if not origin:
            make_row(n,uses,q,'boundary');continue
        shared=None
        # A single positive continuity request is already one physical path.
        # Preserve the shaft-normal NC/NO marking independently of the truth value.
        if grouped and grouped.get('role','').startswith('selector_') and len(uses)==1 and uses[0]['kind']=='no':
            demand=uses[0]
            rail=demand['supply']
            if grouped['routing'].get(rail)==rail and rail in grouped['groups']:
                pole=grouped['groups'][rail]
                point=switch[demand['pack']][0]
                make_row(n,uses,q,'selector')
                physical[-1].update(article=pole['article'],parent=grouped['parent'],basis=grouped['source'],
                                    mechanism=grouped['resource'],verified=False)
                point.update(operator=grouped['parent'],pins=pole['pins'],mechanical=pole['kind'],
                             released_input=pole['kind']=='nc')
                continue
        if grouped and grouped.get('inline'):
            from .panel_contact_tap import inline
            uses,shared=inline(grouped,uses,switch,lines[grouped['through']],n,make_row,physical,bind,q)
            if not uses:continue
            drives.append(shared)
        isolation=defaultdict(list)
        for leg in uses:
            group=leg['supply']
            # Distinct primary contacts cannot be joined by an optional pass.
            if 'isolate'not in m['settings']['passes'] and kind=='output':group=supplyclass(leg)
            terminal=switch[leg['pack']][0]
            if terminal.get('terminal'):group='MOTOR.'+terminal['host']
            isolation[group].append(leg)
        pickup=None
        broadcast={shared['origin']:shared} if shared else {}
        partitions_at=[(a,i,chunk)for a,batch in sorted(isolation.items())
                       for i,chunk in enumerate(partitions(batch,m['settings']['separate']))]
        for area,bucket,legs in partitions_at:
            # A contact outside the consuming domain has to be genuinely isolated. Keep dry terminals passive.
            if kind=='interface' and not owned and not grouped and (area=='DRY' or len(isolation[area])==1):
                make_row(n,legs,q,'passive');continue
            if grouped:
                origin=grouped['routing'][area]
            elif second:origin=area if area in second else main_origin
            elif kind=='interface'and not owned and area in lines:origin=area
            rail=lines[origin];v=VOLTAGES[rail['domain']]
            if grouped:
                if origin not in broadcast:
                    from .panel_broadcast import distributor
                    d=distributor(grouped,n,origin,rail)
                    broadcast[origin]=d
                    drives.append(d)
                    physical.append(dict(id=d['id'],driver=n,source=q['title'],supply='DRY',domain='DRY',
                        category='feedback',group='feedback',article=grouped['family'],candidate=None,
                        coil=None,pins=[d['id']+'.IN'],assigned=1,capacity=1,ma=0,mm=None,make=0,release=0,
                        basis=grouped['source'],refs=q['refs'],mechanism=grouped['resource'],parent=grouped['parent']))
                pickup=broadcast[origin]['after']
            elif kind=='interface':
                if second and origin in broadcast:
                    pickup=broadcast[origin]['after']
                elif pickup is None or (not owned and not bucket) or second:
                    identifier=owned or 'IN.'+n+'.'+area
                    pinspec=second.get(origin,contact)
                    tag=('.G'+str(pinspec['number'])) if origin in second else ''
                    pickup='PICK.'+identifier+tag
                    drives.append(dict(id=identifier,signal=n,origin=origin,supply=rail['pair'][0],return_path=rail['pair'][1],
                        gate='nc'if invert else 'no',active=not invert,after=pickup,mode='Контакт развязан по питанию потребителя. Число физических групп проверить.',
                        assigned=0,groups=1,confirmed=False))
                    if owned:
                        drives[-1].update(group_no=pinspec['number'],confirmed=spec['verified'],
                                         pins=[pinspec['pins'][0],pinspec['pins'][1 if invert else 2]]if pinspec['pins']else [])
                        if second:
                            broadcast[origin]=drives[-1]
                            drives[-1]['contact_id']=identifier+tag+'.IN'
                            drives[-1]['mode']='Раздельные группы аппарата. Проверить изоляцию и время отпускания.'
                        btn=next(d for d in physical if d['id']==owned);btn['assigned']+=1
                        btn['pins'].append(identifier+tag+'.IN')
            swap={'nc':'no','no':'nc','co':'co'}
            def polarity(u):return swap[u['kind']]if invert else u['kind']
            kinds=Counter(polarity(u)for u in legs)
            loads=sorted(set(x['load'] for x in legs))
            duties=[m['logic'][dest] for dest in loads if dest in m['logic']]
            roles=tuple(sorted({q['role'] for q in duties}))
            urgent=any(q.get('critical') or q.get('behavior','comb') not in ('comb','threshold') for q in duties)
            from .panel_search import for_functions
            preference,clash=for_functions(m,n,*loads)
            packer=plans
            if preference is not m['settings']:
                stamp=(tuple(preference['objectives']),preference['seed'])
                if stamp not in local:local[stamp]=reusable(preference)
                packer=local[stamp]
            opts,considered=packer(v,kinds['no'],kinds['nc'],kinds['co'],roles,urgent)
            key=n+'@'+area+'#'+str(bucket)
            choice=(_settled or {}).get(key,0)
            if _chosen is not None:
                from .panel_choices import measure,rank
                selected=_chosen.get(key)
                eligible={q['code']for q in considered if not q['denied']}
                ensure(selected and set(selected)<=eligible,'Недопустимый вариант из общей задачи '+key)
                choice=next((i for i,o in enumerate(opts)if o['assortment']==selected),len(opts))
                if choice==len(opts):
                    values=measure(selected,stock,preference)
                    order=list(dict.fromkeys([*preference['objectives'],'count','power','width']))
                    option=dict(code='+'.join(selected)if len(set(selected))>1 else selected[0],
                                assortment=list(selected),rank=rank(values,order),steps=[],**values)
                    opts=[*opts,option]
                opts=[dict(x,chosen=(i==choice),distinguishes=None if i==choice else 'joint')for i,x in enumerate(opts)]
            candidate=opts[choice] if opts else None
            nbody=candidate['count']if candidate else 1
            names=candidate['assortment'] if candidate else []
            method='mixed' if len(set(names))>1 else 'single' if names else 'missing'
            single=next((x for x in opts if len(set(x['assortment']))==1),None)
            cause=', '.join(preference['objectives'])
            if _chosen is not None:
                cause='Общие ограничения изделия'
            elif choice:
                opts=[dict(x,chosen=(i==choice),distinguishes=None if i==choice else 'rail_ma')for i,x in enumerate(opts)]
                cause='Совместный предел тока '+origin
            allocations.append(dict(signal=n,supply=origin,target=area,kind=kind,required=dict(kinds),number=len(legs),options=opts,
                key=key,consumers=loads,roles=list(roles),partition=bucket,eligible=bool(names),considered=considered,policy_conflict=clash,
                chosen=candidate['code'] if candidate else None,assortment=names,copies=nbody,method=method,
                saving_ma=round(single['ma']-candidate['ma'],3) if single and candidate else None,
                reason='Порядок подбора · '+cause if candidate else 'Нет подходящей карточки. Оставлена функция.'))
            available=[]
            for j in range(nbody):
                slots=stock[names[j]]['groups']if names else [None]*len(legs)
                for k,slot in enumerate(slots):
                    typ='co'if not slot or(slot[1]and slot[2])else 'no'if slot[2]else'nc'
                    available.append((j,k+1,typ,slot))
            bins=defaultdict(list)
            ordered=sorted(legs,key=lambda t:(polarity(t)!='co',t['pack']))
            forced=None
            if 'timer_assignment' in m['settings'].get('synthesis',{}).get('technology',()):
                requests=[dict(kind=polarity(r),points=r['points']) for r in ordered]
                allocations[-1]['requests']=requests
                if _profiles and any(p in _profiles for r in ordered for p in r['points']):
                    from .panel_slot_assignment import bind as bind_slots
                    forced=bind_slots(requests,_profiles,names,stock,available)
            for i,leg in enumerate(ordered):
                want=polarity(leg)
                choice=forced[i] if forced else min((x for x in available if x[2]in(want,'co')),key=lambda z:(z[2]!=want,z[0],z[1]))
                available.remove(choice);bins[choice[0]].append((leg,*choice[1:]))
            for j,chosen in sorted(bins.items()):
                cat=stock[names[j]]if names else None
                uid='K.'+n+'.'+str(len(physical)+1);pins=[]
                for leg,num,shape,slot in chosen:
                    if invert and slot:slot=[slot[0],slot[2],slot[1]]
                    bind(uid,leg,num,slot)
                    pins+=leg['points']
                    for path in switch[leg['pack']]:
                        path['mechanical']=swap[path['kind']]if invert else path['kind']
                coil_start=rail['pair'][0]if kind=='supervision'else pickup if kind=='interface'else circuit[n]['request'] if q.get('behavior','comb') in ('comb','threshold') or circuit[n].get('self_hold') else 'MEM.'+n
                k=cat or {}
                physical.append(dict(id=uid,driver=n,source=q['title'],supply=origin,domain=rail['domain'],category=kind,group=area,article=k.get('article'),candidate=k.get('code'),
                    coil=k.get('coil'),pins=pins,assigned=len(chosen),capacity=len(k['groups'])if cat else None,ma=k.get('ma'),mm=k.get('mm'),
                    make=k.get('make'),release=k.get('release'),basis=k.get('basis','Контактный повторитель требует выбора исполнения'),refs=q['refs']))
                physical[-1].update(allocation_key=key,groups=k.get('groups'),**{f:k[f] for f in ('device_mm','socket','catalogue_basis',
                    'minimum','maximum','winding_va','source_version','assumed_nominal','limits_scope',
                    'contact_min_mw','contact_min_ma','contact_min_v','rating_230vac_ac15_va','current_at_v','current_at_hz',
                    'rated_contact_v','source_digest','supply_link','relay','nominal_voltage_range','frequency_hz') if f in k})
                coils.append(dict(id=uid,driver=n,start=coil_start,back=rail['pair'][1],supply=origin,domain=rail['domain'],invert=invert,
                  target=area,ma=k.get('ma'),mm=k.get('mm'),kind=kind,matched=bool(cat),verified=bool(k.get('verified')),timed=q.get('behavior','comb') not in ('comb','threshold')))
                if kind=='interface':(broadcast[origin] if grouped or second else drives[-1])['assigned']+=1
                buses[origin].append(coils[-1])
    if _chosen is not None:
        ensure({x['key'] for x in allocations}==set(_chosen),'Подмена числа групп в совместном подборе')
        restrictions=[]
        for rail,cap in sorted(m['settings'].get('rail_ma',{}).items()):
            rows=[u for u in allocations if u['supply']==rail]
            total=round(sum(p['ma']or 0 for p in buses.get(rail,())),6)
            restrictions.append(dict(rail=rail,limit_ma=cap,groups=len(rows),unavailable=[],
                actual_ma=total,passed=bool(rows) and total<=cap+1e-6,
                changes=[u['key']for u in rows if not u['options'][0]['chosen']],scope='Сумма катушек общей задачи'))
    elif _settled is None:
        from .panel_choices import coordinate
        settled,restrictions=coordinate(allocations,m['settings'])
        if settled:
            output=assign(m,b,model,formal,_settled=settled,_plans=plans,_plan_cache=_plan_cache)
            output['rail_choices']=restrictions
            return output
    else:
        restrictions=[]
    owned={x['id'] for x in physical};rows=model['wire_contacts']+terminals
    from .panel_contact_facts import primary_faces
    primary_faces(m,mechanisms,rows,drives)
    ensure(len({u['after'] for u in drives})==len(drives),'Соединены независимые ветви управления')
    for mechanism in mechanisms:
        if not mechanism.get('independent_pickups'):continue
        feeding=[q for q in drives if q['id']==mechanism['owner']]
        poles=[p['group_no'] for p in feeding]
        ensure(len(feeding)==1+len(mechanism['independent_pickups'])==len(set(poles)) and
               len({p['origin'] for p in feeding})==len(poles) and all(q['assigned'] for q in feeding),
               'Для групп аппарата нужны раздельные источники и контактные пары')
    ensure(all(t['owner']in owned for t in rows),'Хозяин контакта не определён')
    unique=Counter((y[0]['owner'],y[0]['group_no'])for y in switch.values())
    ensure(all(v==1 for v in unique.values()),'Двойное использование группы')
    ensure(len({x['id']for x in rows})==len(rows),'Коллизия адресов')
    conditions=[]
    for n,q in sorted(m['logic'].items()):
        if q.get('behavior','comb') in ('comb','threshold'):continue
        row=circuit[n]
        holding=row.get('holding_contact')
        conditions.append(dict(signal=n,behavior=q['behavior'],supply=row['supply'],set_input=row['request'],reset_input=row['reset'],
             returned=row['back'],source=row['source'],trigger=row.get('trigger'),output=row['request'] if holding else 'MEM.'+n,delay=q.get('delay_ms'),width=q.get('release_ms'),
             condition=q.get('required'),priority='отмена',release=q.get('reset'),evidence=q.get('evidence','Импульс и сброс — заданная функция'),
             functional_only=True))
        if holding:conditions[-1]['holding_contact']=holding
    for br in drives:
        ensure(br['assigned']>0 and br['supply']!=br['return_path'],'Некорректная буферизация контакта')
    ledger=[]
    for key,items in sorted(buses.items()):
        current=round(sum(x['ma']or 0 for x in items),5);v=VOLTAGES[items[0]['domain']]
        ledger.append(dict(source=key,domain=items[0]['domain'],volt=v,bodies=len(items),known=sum(y['ma']is not None for y in items),
               ma=current,VA=round(current*v/1000.,5),unknown=sum(y['ma']is None for y in items),
               ready=lines[key]['found'],basis='Сумма для всех возбуждённых катушек. Не учитывает прочие нагрузки и пуск, группы могут быть взаимоисключающими.'))
    status=dict(assigned=len(rows),groups=len(unique),bodies=len(physical),catalogue=sum(q['matched']for q in coils),repeaters=len(coils),
        raw_contacts=len(physical)-len(coils),fanout=len(drives),memory=len(conditions),unmatched=sum(not e['matched'] for e in coils),
        unconfirmed=sum(not e['verified'] for e in coils),confirmed=sum(e['verified'] for e in coils),
        known_mm=round(sum(z.get('mm')or 0 for z in coils),2),legacy_estimate=len(formal['relays']))
    return dict(bodies=physical,switches=allocations,coils=coils,repeaters=drives,coil_power=ledger,
                rail_choices=restrictions,memories=conditions,allocation=status,input_mechanisms=mechanisms,
                **({'phase_monitors':phase} if phase else {}))
