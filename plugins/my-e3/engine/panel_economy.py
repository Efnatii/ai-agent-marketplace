"""Comparable quantities for physical decisions, not a quotation or an approval."""
from collections import Counter, defaultdict

from .common import digest


def count_value(items,key):
    numbers=[r.get(key) for r in items]
    present=[n for n in numbers if type(n) in (float,int)]
    return dict(known=round(sum(present),6),missing=len(numbers)-len(present),total=len(numbers))


def economics(d, settings):
    records=d.get('bodies',[])
    active={q.get('id') for q in d.get('coils',()) if q.get('id')}
    # A primary switch or a sensor describes the origin. It is not a
    # purchased coil. Never count multiple contact arms as extra devices.
    scoped='coils' in d and (not d['coils'] or all(q.get('id') for q in d['coils']))
    parts=list({r['id']:r for r in records if not scoped or r['id'] in active}.values())
    unresolved=sorted(active-{r['id'] for r in parts})
    primary={r['id'] for r in records if scoped and r['id'] not in active}
    wired={r['owner'] for r in d.get('group_usage',())}
    buffers={t['buffer']['id'] for t in d.get('cell_plan',()) if t.get('buffer')}
    added=len((buffers & active)-wired)
    points=d.get('wire_contacts',[])
    actual=defaultdict(set)
    for row in points:
        if row.get('owner'):
            actual[row['owner']].add(row.get('output'))
    loads=defaultdict(list)
    for coil in d.get('coils',[]):
        loads[(coil.get('supply'),coil.get('domain'))].append(coil)
    currents=[dict(supply=s,domain=k,**count_value(rows,'ma')) for (s,k),rows in sorted(loads.items(), key=lambda p:str(p[0]))]
    used=Counter()
    for part in parts:
        if type(part.get('capacity')) is int and type(part.get('assigned')) is int:
            used['free']+=max(part['capacity']-part['assigned'],0)
            used['overdrawn']+=max(part['assigned']-part['capacity'],0)
        else:
            used['unknown']+=1
    trace=defaultdict(dict)
    for x in d.get('choices',[]):
        label=x['function']
        if x.get('step')=='direct':trace[label]['initial']=x['contacts']
        if x.get('chosen'):trace[label]['selected']=x['contacts']
    paired={k:q for k,q in trace.items() if 'initial'in q and 'selected'in q}
    saved={k:q['initial']-q['selected'] for k,q in paired.items() if q['initial']!=q['selected']}
    rates=settings.get('costs',{})
    known_money=[rates[p['candidate']] for p in parts if p.get('candidate') in rates]
    money_defined=bool(parts and not unresolved and len(known_money)==len(parts) and settings.get('price_basis') and settings.get('currency'))
    incident=[p for p in d.get('failure_cases',[])if p.get('status')=='failed_condition']
    identities=sorted({p['part']for p in incident if p.get('part')})
    wire=digest([sorted((n['id'],n.get('driver'),n.get('candidate'),n.get('capacity'))for n in records),
                 sorted((p['id'],p.get('left'),p.get('right'),p.get('owner'),p.get('group_no'),p.get('kind'),
                         p.get('drive'),p.get('output'),p.get('pins')) for p in points),
                 d.get('network',{}).get('arcs',[])])
    return dict(wiring=wire,expressions=len(trace),comparable=len(paired),reduction=sum(saved.values()),
                changed=saved,installed_contacts=len(points),cases=len(parts),spare=used['free'],
                case_basis='coil_id' if scoped else 'records',source_records=len(records),primary_records=len(primary),
                unlocated=unresolved,contact_groups=len(d['group_usage']) if 'group_usage' in d else None,
                buffer_groups=added,
                installed_groups=added+sum(q.get('owner') in active for q in d.get('group_usage',())) if scoped else None,
                overdrawn=used['overdrawn'],unrated=used['unknown'],nominal_coils_ma=currents,
                common_owners=sum(len(q)>1 for q in actual.values()),observed_faults=len(incident),
                failed_owners=identities,case_cost=round(sum(known_money),4) if money_defined else None,
                known_prices=len(known_money),currency=settings.get('currency'),price_basis=settings.get('price_basis'),
                objectives=settings.get('objectives',[]),width_mm=count_value(parts,'mm'),
                scope='Корпуса управления. Токи катушек по цепям без учёта одновременности. В цену входят только выбранные аппараты управления.')


def constraints(d):
    phases=d.get('sized_alternatives',[])
    allowed=[q for q in phases if q['permitted']]
    valid=[q for q in phases if q['violations']==0]
    def best(rows):
        if not rows:return None
        row=min(rows,key=lambda t:(t['max_excess'],t.get('count',0),t['index']))
        return {k:row.get(k) for k in ('index','permitted','max_excess','violations','changes','worst')}
    timing=[]
    for row in d.get('time_fit',[]):
        q=row.get('current') or {}
        timing.append(dict(source=row['source'],sink=row['sink'],article=q.get('article'),step=q.get('step'),
          guard=row.get('tight',[]),refs=row.get('refs',[]),bounds=row.get('sampled_bounds'),
          nominal=q.get('nominal_with_samples'),possible=q.get('sampled_fit'),robust=q.get('including_spread'),
          selected_robust=q.get('with_samples_and_spread'),configured=row.get('nominal'),
          configured_status=q.get('configured_robust'),confirmed=q.get('configured_robust')=='sat' and q.get('including_spread')=='sat'))
    hardware={r['service']:r for r in d.get('tree',[]) if r.get('category')!='topology'}
    supplies=[]
    for item in d.get('search_tree',[]):
        if item['stage']!='power':continue
        row=hardware.get(item['key'],{})
        selected=[p for p in item['branches'] if p.get('status')=='selected']
        confirmed=bool(len(selected)==1 and (row.get('confirmed') or selected[0].get('verified')) and not row.get('conflicting_profiles'))
        supplies.append(dict(id=item['key'],selected=[r['name']for r in selected],
            state='no_choice' if not selected else 'confirmed' if confirmed else 'candidate',
            missing=item.get('missing',0),next=row.get('open') or row.get('check'),
            conflict=row.get('conflicting_profiles'),domain=item.get('scope')))
    paths=[]
    for plan in d.get('network',{}).get('banks',[]):
        paths.append(dict(bus=plan['bus'],id=plan['id'],candidates=[dict(id=q['id'],inputs=q.get('feeds'),
              selected=q['selected'],denied=q.get('denied',[]),pending=q.get('pending',[]))
              for q in plan['variants']]))
    fixed=[dict(signal=k,source=p.get('source'),domain=p.get('domain'),found=p.get('found'),
                reason=p.get('limit') or 'Источник закреплён в исходной модели. Параметры поиска не меняют питание.')
           for k,p in sorted(d.get('supply_map',{}).items())]
    authority=[dict(p,test=v['id'],ref=v['ref'],quote=v.get('quote'),status=v.get('passed'),
                    use=v.get('use')) for v in d.get('contract_results',()) if
                 v.get('kind')=='startup_scope' and not v.get('retired') for p in (v.get('result') or {}).get('policies',())]
    mem=d.get('history_cost') or {}
    return dict(phases=dict(total=len(phases),allowed=len(allowed),current_ok=len(valid),
            both=sum(x['permitted']for x in valid),permitted_best=best(allowed),sensitivity_best=best(phases)),
            timing=timing,equipment=supplies,feed_options=paths,declared_feeds=fixed,source_policies=authority,
            memory=dict(observed_bits=mem.get('minimum'),cells=mem.get('discrete_cells'),
                 complete=mem.get('complete'),proven_savings=None,
                 scope='Различимость наблюдений. Экономию ячеек подтверждает только испытание другого исполнения.'))
