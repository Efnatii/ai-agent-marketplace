"""Bounded read-only queries on one signed nominal branch.

The overview certifies only membership in a calculation. It neither
replays a scenario nor reclassifies archived work as accepted.
"""
from .common import ensure
from .panel_reader import page, header

AREAS=('overview','family_screen','cause','selection','checks','functions','dependencies','sources','outlets','messages','readings','alarms',
       'demand','currents','events','peaks','ratings','actuators','metering','indication','register','review','domain','transformers','ports','implications','overlaps','samples','release_windows','opposed','coil_supply','coil_mismatch','response')


def periods(d):
    return {q['id']:q for q in d.get('service_effects',{}).get('periods',())}


def out_of_scope(active):
    return {key:len(active.get('outside_'+key,())) for key in
            ('modes','sequences','contracts','properties')}


def inspect(b,args):
    s=b['summary']
    d=b['results']
    scope=d.get('operating_scope')
    log=b['editor']['intent'].get('regime_log') or ()
    ensure(scope and log and scope['profile']=='nominal',
           'Выберите сборку с закреплённым расчётом номинала')
    from .panel_regime import audit_results
    audit_results(d)
    newest=log[-1]
    actual=scope['actual']
    ensure(newest['selection']==scope['selection'] and newest['criterion']['id']==scope['criterion']
        and scope['approval'] is False and scope['injected_faults'] is False
        and scope['excluded_as_passed'] is False and actual['trials']==actual['cuts']==0 and
        set(actual['scenarios'])==set(scope['sequences']) and set(actual['modes'])==set(scope['modes']),
        'Состав расчёта отличается от заданной области')
    view=args.get('section','overview')
    ensure(view in AREAS,'Раздел номинала не найден')
    by_signal=args.get('signal')
    at=args.get('period')
    supply=args.get('supply')
    if at:
        ensure(view in ('functions','dependencies','ports','overlaps','samples','response') and at in periods(d),'Используйте ID из periods')
    ensure(not by_signal or view in ('functions','dependencies','sources','outlets','messages','readings','alarms','actuators','metering','indication','register','review','domain','ports','coil_supply','coil_mismatch','samples','overlaps','response'),
           'Укажите раздел с сигналами')
    ensure(not supply or view in ('currents','events','peaks','ratings'),'Укажите раздел с линиями питания')
    info=dict(section=view,criterion=scope['criterion'],selection=scope['selection'],
              verification='revision_chain_and_bound_stages',whole_file_integrity=False,
              scope='nominal',manufacturing=False,physical_approval=False,excluded_as_passed=False,
              final_scope=scope.get('final_scope'))
    if view=='cause':
        from .panel_service_cause import diagnostic
        return dict(header(b),**info,diagnostic=diagnostic(b))
    if view=='family_screen':
        from .panel_family_screen import screen
        return dict(**header(b),**info,forecast=screen(b['editor']['intent'],d))
    if view=='overview':
        blocks=('operating_scope','rated_power','contracts','service_trace',
                'service_motion','service_conditions','service_effects','service_currents','service_delivery','service_travel','service_drive','service_consequences',
                'service_sources','service_pairs','service_metering','service_startup','service_register','service_domain','service_ct','service_ports','service_implications','service_static','service_energy','service_response','service_arrivals','service_endpoints','basis_queue','service_load','service_messages','service_readings','data_coupling','dial_check')
        return dict(**header(b),**info,source=newest['criterion'],actual=actual,excluded=out_of_scope(scope),
              periods=[{k:q[k] for k in ('id','title','kind','start','duration','counts')}
                       for q in periods(d).values()],observations={k:s[k]for k in blocks if k in s},
              checks={k:sum(not x.get('retired') and x['use']=='condition' and x.get('passed') is v
                            for x in d.get('contract_results',()))for k,v in
                            [('matched',True),('open',None),('conflicts',False)]},
              full_scope_passed=None,authority=s.get('authority'))
    if view=='selection':
        items=[]
        for tag in ('modes','sequences','contracts'):
            for selected in (True,False):
                key=(('selected_contracts' if tag=='contracts' else tag) if selected else 'outside_'+tag)
                for k in scope.get(key,()):
                    row=dict(group=tag,id=k,selected=selected)
                    if tag=='sequences' and selected:
                        orig=next((o for o,v in scope['origin'].items() if v['id']==k),None)
                        row.update(source=orig,through=scope['origin'][orig]['through'] if orig else None)
                    items.append(row)
    if view=='checks':
        groups=d.get('service_register',{})
        lookup={x['id']:x for x in groups.get('checks',())}
        info['outcomes']=groups.get('summary',{}).get('outcomes',{})
        items=[dict({k:v for k,v in item.items()if k in
               ('id','ref','passed','kind','use','retired','experiment','title','reason','outputs')},
               **{k:v for k,v in lookup.get(item['id'],{}).items()
                  if k in ('disposition','reason','deferred','outside_label')})
               for item in d.get('contract_results',())]
    if view=='functions':
        items=[]
        for row in d.get('service_effects',{}).get('rows',[]):
            data=[q for q in row['states'] if not at or q['comparison']==at]
            if not by_signal or by_signal==row['signal']:items.append(dict(row,states=data))
        info['totals_scope']='powered_periods'
    if view=='dependencies':
        items=[q for q in d.get('service_effects',{}).get('details',[])
               if (not at or q['example']==at) and (not by_signal or q['signal']==by_signal)]
    if view=='sources':
        items=[q['source_groups'] for q in d.get('input_demand',()) if 'source_groups' in q
               and (not by_signal or q['signal']==by_signal)]
    if view in ('readings','alarms'):
        ensure('service_readings' in d,'В этой сборке нет показаний для штатной работы')
        study=d['service_readings']
        info.update(totals=study['summary'],run=study['run'],paired=study['paired'],
                    started_at=study['started_at'],duration=study['duration'])
        items=[q for q in study['outputs' if view=='alarms' else 'rows']
               if not by_signal or by_signal in (q['signal'],q.get('health'))]
    if view in ('outlets','messages'):
        source='service_pairs' if view=='outlets' else 'service_messages'
        items=[q for q in d.get(source,{}).get('rows',()) if not by_signal or q['signal']==by_signal]
    if view in ('register','review'):
        ensure('service_register' in d,'В этой сборке нет сводки по основаниям')
        if view=='register':
            items=[r for r in d['service_register']['rows'] if not by_signal or by_signal in r['signals']]
        else:
            items=[r for r in d['basis_queue'] if not by_signal or by_signal in r['touched']]
    if view in ('coil_supply','coil_mismatch'):
        ensure('service_energy' in d,'В этой сборке нет сверки питания катушек')
        paths=d['service_energy']
        info.update(observations=paths['summary'],cases=paths['rows'],boundary=paths['scope'])
        items=[q for q in paths['coils' if view=='coil_supply' else 'windows']
               if not by_signal or q['signal']==by_signal]
    if view=='opposed':
        source=d.get('service_implications',{})
        ensure('conflicts' in source,'В сборке нет сравнения противоположных уровней')
        info['scope_of_proof']='necessary_literals_on_active_implications'
        rules={q['id']:q for q in source['rows']}
        items=[dict(q,model=side,conditions=[{k:rules[key][k]for k in ('id','title','given','must','refs')}
                    for key in sorted(set(q['zero']+q['one']))])
               for side,conflicts in source['conflicts'].items() for q in conflicts]
    if view=='response':
        response=d.get('service_response')
        ensure(response,'Нет сверки временны́х цепочек. Нужен расчёт с питанием и движением.')
        info.update(totals=response['summary'],receipt=response['receipt'],scope_of_proof='catalogue_nominal')
        if 'service_consequences' in d:
            facts=d['service_consequences']
            info.update(consequences=dict(summary=facts['summary'],scope=facts['scope'],receipt=facts['receipt'],
                episodes=[dict(q,destinations=[p for p in q['destinations'] if not by_signal or p['signal']==by_signal])
                          for q in facts['rows'] if (not at or q['period']==at)
                          and (not by_signal or by_signal in q['requested'] or
                               any(p['signal']==by_signal for p in q['destinations']))]))
        if 'service_drive' in d:
            info.update(drive_receipt=d['service_drive']['receipt'],drive_windows=[
                dict(z,open=[p for p in z['open'] if not at or p['period']==at])
                for z in d['service_drive']['rows'] if not by_signal or
                    by_signal in (z['duty'],*z['commands'].values())])
        items=[]
        for section in ('orders','spans'):
            for q in response[section]:
                if at and q['period']!=at:continue
                names={q.get('permit'),q.get('trip'),q.get('source'),q.get('duty')}
                names.update(q.get('properties',()))
                for edge in q.get('edges',()):
                    names.add(edge['signal'])
                    names.update(x['signal'] for x in edge['stages'])
                if not by_signal or by_signal in names:items.append(dict(q,kind=section))
    if view=='release_windows':
        info['mechanical_approval']=False
        ensure('releases_compared' in d.get('service_motion',{}).get('summary',{}),
               'В этой сборке нет сопоставления двух напряжений')
        items=[dict(entry['release_comparison'],path=i,button=entry['source'],origin_ms=path['source']['at'])
               for i,path in enumerate(d['service_motion']['paths'])
               for entry in path.get('orders',()) if 'release_comparison' in entry]
    if view=='samples':
        from .panel_release import missed_samples
        ensure('service_motion' in d,'Нет отдельных отметок времени с задержками')
        items=[z for z in missed_samples(d) if (not by_signal or by_signal in z['state'])
               and (not at or at==z['period'])]
        info['observed_only']=True
        info['later_match_is_pass']=False
        info['totals']=d['service_motion']['summary']
    if view in ('implications','overlaps'):
        ensure('service_implications' in d,'Нет сравнения условий со временем коммутации')
        observations=d['service_implications']
        items=observations['rows' if view=='implications' else 'intervals']
        if view=='implications' and 'service_static' in d:
            per_property={e['id']:e for e in d['service_static']['rows']}
            items=[dict(z,instant=per_property.get(z['id'])) for z in items]
            info.update(static=d['service_static']['summary'],static_scope=d['service_static']['scope'])
        if view=='implications' and 'service_delivery' in d:
            by_rule={e['id']:e for e in d['service_delivery']['rows']}
            items=[dict(z,receiver=by_rule.get(z['id'])) for z in items]
            info['delivery']=d['service_delivery']['summary']
        if view=='overlaps':
            items=[z for z in items if (not by_signal or by_signal in z['levels'])
                   and (not at or at==z['period'])]
        info['totals']=observations['summary']
    if view=='ports':
        ensure('service_ports' in d,'В этой сборке нет штатных уровней на границе')
        projection=d['service_ports']
        items=[dict(q,seen=[x for x in q['seen'] if not at or x['period']==at])
               for q in projection['rows'] if not by_signal or by_signal==q['signal']]
        info.update(totals=projection['summary'],totals_scope='all_powered_periods',
                    external_only=projection['external_only'],unprofiled=projection['unprofiled'])
    if view=='transformers':
        items=d.get('ct_circuits',[])
        info['totals']=s.get('service_ct',{})
    if view=='domain':
        ensure('service_domain' in d,'В этой сборке нет условий передачи')
        study=d['service_domain']
        items=[q for q in study['rows'] if not by_signal or q['signal']==by_signal or by_signal in q['origins']
               or any(by_signal in (a['signal'],a['supply'])for a in q['sensors'])]
        wanted={(z['signal'],z['supply'])for q in items for z in q['sensors']}
        info['conditions']=[r for r in study['conditions'] if (r['signal'],r['supply']) in wanted]
        info['totals']=study['summary']
    if view=='indication':
        items=[x for x in d.get('service_startup',{}).get('rows',())
               if not by_signal or by_signal in x['outputs'] or by_signal in x['previous']]
    if view=='metering':
        items=[x for x in d.get('service_metering',{}).get('rows',())
               if not by_signal or by_signal in x['signals']]
    if view=='actuators':
        src=d.get('service_actuators',{})
        items=[dict(row,kind=k) for k in ('shunts','drives') for row in src.get(k,())
               if not by_signal or by_signal==row.get('signal') or
               any(member.get('command')==by_signal for member in row.get('members',()))]
    if view=='demand':
        src=d.get('service_load',{})
        info.update(**{k:src[k] for k in ('config','summary','levels','started_at','assumptions') if k in src})
        items=[{k:v for k,v in q.items()if k!='rows'}for q in src.get('groups',())]
    if view=='ratings':
        items=[z for z in d.get('service_currents',{}).get('ratings',()) if not supply or z['supply']==supply]
    if view in ('currents','events'):
        aux=[x['plate'] for x in d.get('power_components',())
             if x['kind']=='communication' and (not supply or x['supply']==supply)]
        info.update(interface_count=len(aux),interface_loads=aux[:16])
        items=[]
        for i,case in enumerate(d.get('service_currents',{}).get('sequences',())):
            label=dict(index=i,title=case['title'],source=case['key'],powered=case['field'])
            for v in case['feeds']:
                if supply and v['supply']!=supply:continue
                if view=='currents':
                    items.append(dict(label,**{k:x for k,x in v.items()if k not in ('records','observed','candidate_loads')}))
                else:items.extend(dict(label,supply=v['supply'],domain=v['domain'],**q)for q in v['records'])
    if view=='peaks':
        items=[v for v in d.get('electric_peaks',()) if not supply or v['branch']==supply]
    return page(b,items,args,**info)
