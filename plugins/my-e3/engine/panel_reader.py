"""Read-only, bounded views of one immutable assembly, shared by MCP and the viewer."""
from .common import ensure
from . import storage as st


def select(args,*,single_build=False):
    from .panel import compiled
    bid=args.get('build_id')
    from .panel_campaign import project
    if args.get('token'):
        ensure(not bid,'Укажите token либо build_id')
        with st.opened(args['name'])as db:r=st.status(db,args['token'])
        ensure(r['state']=='complete' and r['build'],'Результат ещё не зафиксирован. Запросите status')
        bid=r['build']
    if single_build:
        # As for panel_checkpoint, check the project, revision chain,
        # proof binding and every stage in this exact build. A scan of all
        # unrelated historical SQLite pages belongs to full verification.
        with st.opened(args['name']) as db:
            b=st.build(db,build_id=bid,selective=True)
        st.release_read(args['name'])
        return project(b,args.get('variant'))
    return project(compiled(args['name'],build_id=bid),args.get('variant'))


def header(b):
    return dict(build=b['build'],identity=b['identity'],revision=b['revision'],variant=b.get('variant'))


def page(b,items,args,**extras):
    offset=args.get('offset',0)
    limit=min(args.get('limit',20),1000)
    if 'index'in args:
        offset=args['index']
        limit=1
        ensure(offset<len(items),'Нет строки с указанным индексом')
    return dict(**header(b),items=items[offset:offset+limit],offset=offset,total=len(items),
                next_offset=offset+limit if len(items)>offset+limit else None,**extras)


def function(b,output):
    d=b['results']
    rule=d.get('logic',{}).get(output)
    ensure(rule,'Нет функции '+output)
    fixed=next((q for q in d.get('functions',[])if q['signal']==output),None)
    circuit=next((q for q in d.get('circuits',[])if q['signal']==output),None)
    ids=set(circuit['points']) if circuit else set()
    paths=[p for p in d.get('wire_contacts',[]) if p['id']in ids]
    owners={q['owner']for q in paths}
    probes=(fixed or {}).get('chain',{}).get('probes',[])
    prereq={u for u,v in d.get('dependencies',[]) if v==output}
    following={v for u,v in d.get('dependencies',[]) if u==output}
    return dict(**header(b),output=output,formula=rule,inputs=sorted(prereq),consumers=sorted(following),
        status=fixed,responses=[dict(index=i,**d['interventions'][i])for i in probes],
        embedded=[z for z in d.get('inline_terms',[]) if output in (z['signal'],z['output'])],
        criteria=[dict(id=k,level=b['proof'].get(k,{}).get('level'),accepted=False)for k in rule['refs']],
        interfaces=[j for j in d.get('joins',[])if output in (j.get('source'),j.get('sink'))],
        cells=[q for q in d.get('cell_plan',[])if q['signal']==output],
        memory_history=[q for q in d.get('memory_paths',[])if q['signal']==output],
        timing=[q for q in d.get('command_limits',[])if q['signal']==output],
        timer_fit=[q for q in d.get('time_fit',[])if output in (q['source'],q['sink'])],
        allowed_timers=b['editor']['intent'].get('settings',{}).get('timers',{}).get(output),
        reference=[k for k in d.get('local',[]) if k['name']==output],
        circuit=circuit,groups=paths,bodies=[q for q in d.get('bodies',[])if q['id'] in owners],
        claims=[x for x in d.get('findings',[])if output in x['signals']],
        decisions=[x['id']for x in d.get('search_tree',[])if output in x['targets']])


def browse(key,args):
    name=args['name']
    from . import panel_compare as cmp
    if key=='compare':
        return cmp.diff(select(dict(name=name,build_id=args['left'],variant=args.get('first'))),
                        select(dict(name=name,build_id=args['right'],variant=args.get('second'))))
    b=select(args)
    data=b['results']
    o=args.get('output')
    if key=='panel_function':
        return function(b,o)
    if key=='tree':
        scope=args.get('scope','all')
        groups=data.get('search_tree')
        if groups is None:
            from .panel_search import tree
            groups=tree(data)
        if o:groups=[g for g in groups if o in g['targets'] or o==g['key']]
        if scope!='all':
            states=dict(selected={'selected'},open={'missing'},in_scope={'candidate','selected','current'},
                        skipped={'candidate'},fail={'rejected'},**{'pass':{'selected','candidate'}})[scope]
            def matches(s):
                # The compiler's selection and a later measured result are independent.
                verdict=s.get('input_check')
                if scope=='fail' and verdict=='conflict':return True
                if scope=='pass' and verdict in ('conflict','unknown','excluded'):return False
                if scope=='open' and verdict=='unknown' and s['status']!='rejected':return True
                return s['status']in states
            groups=[dict(g,branches=rows) for g in groups if (rows:=[s for s in g['branches']if matches(s)])]
        return page(b,groups,args,choices=sum(len(g['branches']) for g in groups),scope=scope)
    if key=='progress':
        view=args.get('section','overview')
        if args.get('receiver') is not None:
            ensure(view=='effects','Параметр receiver допустим для effects')
        if view=='overview':
            return dict(**header(b),summary=b['summary'])
        route_stages={'structure':'module_roles','routes':'signal_routes','feedback':'module_loops','effects':'effect_paths',
                      'followup':'link_followup','contrast':'contrast_runs','transfer':'transfer_paths'}
        if view in route_stages:
            k=route_stages[view]
            def selected(row):
                return (not o or o in (row.get('module'),row.get('id'),row.get('source'),row.get('sink'),
                                        row.get('signal'),row.get('target'),row.get('original'),row.get('service'),
                                        row.get('case'),row.get('task'),row.get('kind')) or
                        any(o in row.get(s,())for s in ('signals','modules','owners')) or
                        any(o in names for names in row.get('elements',{}).values()))
            if view=='effects':
                return page(b,[x for x in data.get(k,()) if (not o or o==x['source']) and
                            (not args.get('receiver') or args['receiver']==x['sink'])],args,section=k,available=k in data,
                            physical_approval=False,scope='Кратчайшая функциональная зависимость. '
                            'Уровень, вход, допуск, сброс и питание учитываются по роли. Полный токовый путь проверяют отдельно.')
            return page(b,[x for x in data.get(k,())if selected(x)],args,section=k,available=k in data,
                        structure=b['summary'].get('structure'),physical_approval=False)
        if view in ('criteria','register'):
            from .panel_trace import assessment
            table,count=assessment(b,'criterion'if view=='criteria'else 'register',o)
            return page(b,table,args,counts=count,section=view,
                scope='Счёт по строкам, именным проверкам и разным условиям опыта. Совпадение относится к модели.')
        equipment={'sources':'source_ledger','relays':'device_ledger','actuators':'component_ledger',
                   'contact_loads':'contact_ledger','allocation':'selection_ledger','pin_gaps':'contact_ledger','paired_failures':'common_failures'}
        if view in equipment:
            token=equipment[view]
            rows=(row for row in data.get(token,()) if (view!='pin_gaps' or not row['numbered']) and (
               not o or o in (row.get('id'),row.get('owner'),row.get('signal'),row.get('card'),row.get('source'),
                              row.get('role'),row.get('article'),row.get('target')) or
               any(o in row.get(k,())for k in ('contacts','targets','feeds','ids','ports'))))
            return page(b,list(rows),args,section=token,counts=data.get('apparatus_counts'),available=token in data,
                        physical_approval=False)
        if view=='economy':
            return dict(**header(b),physical=data.get('physical_measures'),limits=data.get('decision_limits'))
        if view=='variants':
            study=data.get('study',{})
            return page(b,study.get('choices',[]),args,base=study.get('base'),target=study.get('target'),
                        eligible=study.get('eligible',[]),active=study.get('active'),
                        compared_wiring=study.get('compared_wiring',[]),reason=study.get('reason'),
                        principles=study.get('principles'))
        if view=='retries':
            from .panel_retries import plans
            x=cmp.operation(b)[1]
            options=data.get('retry_options')
            if options is None:
                options=plans(b['editor']['intent'],data,x)
            if o:options=[t for t in options if o==t['target'] or o in t['direct']]
            return page(b,[dict(id=t['target'],signals=x[t['target']]['signals'],**t) for t in options],args)
        if view in ('stops','delta'):
            r=cmp.stalled(name,b)
            if view=='stops':return page(b,r['stops'],args)
            return dict(**header(b),delta=r.get('delta'),previous=r['previous'])
        if view=='feasibility':
            from .panel_preflight import overview
            return dict(**header(b),data=overview(data.get('preflight',{})),unmatched=[q['id']for q in data.get('properties',[]) if q.get('feasible') in ('unknown','unsat')])
        stage={'functions':'functions','links':'joins','unit':'local'}[view]
        source=data.get(stage,[])
        if o:
            source=[x for x in source if o in [x.get(k)for k in ('source','sink','signal','name')]]
        return page(b,source,args,section=stage)
    if key=='timing':
        mode=args.get('mode','normal')
        dynamic={'ownership':'arbitration_cases','replies':'actuation_links','deviations':'corner_disagreements',
                 'restore':'timer_recovery','motion':'coil_motion','lifecycle':'memory_lifecycle','decisions':'command_rulings','strokes':'drive_times','missed':'missed_snapshots'}
        if mode in dynamic:
            stage=dynamic[mode]
            wanted=args.get('key')
            chosen=[]
            for item in data.get(stage,()):
                if o and o not in [item.get(x) for x in ('signal','source','sink','target','ref')] and (
                      o not in item.get('signals',()) and
                      not any(y.get('command')==o or y.get('holder')==o for y in item.get('events',()))):continue
                if wanted and wanted not in (item.get('case'),item.get('id'),item.get('test')):
                    if mode=='replies':
                        found=[x for x in item.get('observations',()) if x['case']==wanted]
                        if not found:continue
                        item=dict(item,observations=found,counts_scope='all_cases')
                    elif mode!='decisions' or wanted not in item['scenarios']:continue
                chosen.append(item)
            return page(b,chosen,args,units='ms',mode=mode,available=stage in data,
                        physical_approval=False,section=stage)
        if mode in ('memory','episodes'):
            stage='memory_paths' if mode=='memory' else 'memory_episodes'
            wanted=args.get('key')
            rows=[q for q in data.get(stage,()) if (not o or q['signal']==o)
                  and (not wanted or q.get('case')==wanted or wanted in q.get('coils',()))]
            columns=['t_ms','frame','power','start','reset','trigger','reconstructed','recorded','active_coils','event']
            return page(b,rows,args,units='ms',mode=mode,available=stage in data,
                        change_columns=columns if mode=='episodes' else [],summary=data.get('memory_scope'))
        if mode=='bounds':
            rows=[q for q in data.get('sample_intervals',()) if (not o or q['signal']==o)
                  and (not args.get('key') or q['case']==args['key'])]
            return page(b,rows,args,units='ms',mode=mode,available='interval_scope'in data,
                        summary=data.get('interval_scope'))
        if mode=='candidates':
            from .panel_timer_screen import SCOPE
            key_filter=args.get('key')
            signals={c['output'] for c in b['editor']['intent'].get('contracts',())
                     if c['kind']=='timer_input' and c['id']==key_filter}
            rows=[q for q in data.get('timer_screen',[]) if (not o or q['signal']==o)
                  and (not key_filter or q['signal'] in signals)]
            return page(b,rows,args,units='ms',section='timer_screen',available='timer_screen' in data,scope=SCOPE)
        if mode in ('starts','ports','sets','triggers'):
            stage={'starts':'timer_limits','ports':'timer_port_events','sets':'timer_sets','triggers':'timer_inputs'}[mode]
            rows=[q for q in data.get(stage,[]) if (not o or o in [q.get('signal'),q.get('source'),*q.get('sinks',[])])
                  and (not args.get('key') or q.get('case')==args.get('key'))]
            return page(b,rows,args,units='ms',section=stage,available=stage in data)
        if mode in ('fit','guards','edges'):
            rows=data.get('preflight',{}).get('sampled_edges',[]) if mode=='edges' else data.get('time_fit' if mode=='fit' else 'pulse_guards',[])
            chosen=[r for r in rows if (not o or o in (r.get('signal'),r.get('source'),r.get('sink'))) and
                    (not args.get('key') or args['key']==r.get('case') or args['key'] in r.get('guards',[]))]
            return page(b,chosen,args,units='ms',sampled=mode!='fit',mode=mode)
        if mode=='tie':
            rows=[q for q in data.get('timing_couplings',[])if not o or o in (q['source'],q['sink'])]
        else:
            rows=[q for q in data.get('command_windows',[])if not o or q['signal']==o]
            if args.get('key'):rows=[q for q in rows if q['case']==args['key']]
            if mode=='gap':rows=[s for s in rows if s['status']in ('open','unbounded','outside','unobserved')]
            elif mode=='stop':rows=[s for s in rows if s['status']=='cancelled']
        return page(b,rows,args,units='ms',bounds=[q for q in data.get('command_limits',[])if not o or q['signal']==o],mode=mode)
    if key=='system':
        which=args.get('mode','normal')
        ensure('ref'not in args or which in ('comparisons','source_ports','mount'),'Фильтр ref применяется к comparisons, source_ports и mount')
        ensure('view'not in args or which=='requests','Фильтр view применяется только к requests')
        stage=dict(normal='states',gap='timing_couplings',transfer='bench',dc='coil_power',starts='sources',
                faults='failure_cases',truth='local',diagnosis='findings',analog='measurements',
                electrical_observations='electrical_observations',relief='dispatch_effects',
                families='operating_families',exchange='charge_interfaces',
                comparisons='scope_tests',source_ports='source_interfaces',
                requests='sized_dispatch' if 'sized_dispatch' in data else 'dispatch',
                separation='separation',witness='frames',probes='contract_results',switching='command_windows',limits='operating_limits',
                intervention='interventions',memory='memory_evidence',boundary='interface_roles',
                withdrawal='withdrawal_pairs',withdrawal_cases='withdrawal_cases',inline='inline_terms',feed_options='feed_options',
                supply='source_states',outage='source_losses',independence='source_pairs',feed_path='source_routes',
                inrush='load_envelope',burden='power_cases',components='power_components',
                sensors='measurement_quality',necessity='memory_rationale',history='memory_demand',
                contrasts='history_groups',state_columns='history_columns',required_states='history_outputs',
                ac='ac_poles',ac_paths='ac_paths',phase_search='ac_trials',
                isolate='feeder_cuts',bonding='pe_routes',separate='isolated_outputs',inlets='inlet_paths',
                motion='plant_events',feedback='instrument_channels',actuators='drive_models',
                operators='operator_assemblies',operator_parts='operator_parts',groups='group_usage',mount='mountings',
                contributions='contributors',peaks='simultaneous',reserves='energy_options',
                survival='reserve_sources',continuity='resilience_tests',
                ports='port_profiles',fields='port_points',terminals='port_inputs',channels='port_banks',
                replies='port_answers',collisions='port_conflicts',
                outages='trip_voltage',unassigned='open_contacts',held='failed_pairs',
                deferred='fault_gaps',losses='fault_conditions',
                coordination='protection_evidence',thermal='thermal_paths',meters='loop_evidence',
                bonds='bond_evidence',voltages='voltage_duties',field_data='field_records',
                adjacent='adjacent_protections',bands='time_bands',ct='ct_circuits',pair_limits='pair_limits')[which]
        rows=data.get(stage,[])
        if which=='mount':
            if args.get('ref'):rows=[r for r in rows if r.get('id')==args['ref']]
            return page(b,rows,args,section=stage,available=stage in data,construction_approval=False)
        if which in ('comparisons','source_ports'):
            if args.get('ref'):
                rows=[r for r in rows if args['ref']in ([r['id']] if which=='source_ports' else r['refs'])]
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('scope_counts'))
        if which in ('outages','unassigned','held','deferred','losses'):
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('safety_counts'))
        if which in ('ports','fields','terminals','channels','replies','collisions'):
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('port_counts'))
        if which in ('contributions','peaks','reserves','survival','continuity'):
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('power_envelope'))
        if which in ('coordination','thermal','meters','bonds','voltages','field_data'):
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('field_counts'))
        if which in ('relief','families','exchange'):
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('grid_response'))
        if which=='requests':
            basis='sized_electrical' if stage=='sized_dispatch' else 'electrical'
            view=args.get('view','all')
            if view!='all':
                ensure(not rows or 'working'in rows[0],'Фильтр выдачи команд требует новой сборки')
                rows=[dict(x,command_index=i)for i,x in enumerate(rows)if x['working']and
                    (view=='working' or (view=='failed' and x['combined_ok']is False)or
                     (view=='missing' and x['power_ok']is None))]
            return page(b,rows,args,section=stage,available=stage in data,basis=basis,view=view,
                        summary=b['summary'].get('command_power'))
        if which=='withdrawal':
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('withdrawal'))
        if which=='feed_options':
            return page(b,rows,args,section=stage,available=stage in data,summary=data.get('feed_review'))
        return page(b,rows,args,section=stage,available=stage in data)
    if key=='network':
        if o:return function(b,o)
        return dict(**header(b),network=data['network'],functions=len(data.get('logic',{})),coils=len(data.get('coils',[])),
                    note='Функции с приёмниками и контактными группами доступны по output.')
    raise ValueError('Для этого профиля нет представления '+key)
