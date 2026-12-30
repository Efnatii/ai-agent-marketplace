"""Read-only projections of immutable results for comparisons in the panel viewer.

No solver, input changes, acceptance decisions or cross-project lookup. Retain
both observations and verdicts, even for a pair of equal verdicts.
"""
from collections import defaultdict
from .common import digest, ensure


def pinned(name, ids):
    from .panel_reader import select
    peers = []
    for key in ids:
        data = select(dict(name=name, build_id=key))
        ensure(data['build'] == key and data['editor']['intent']['kind'] == 'assembly',
               'Нет расчётной сборки ' + str(key))
        peers.append(data)
    return peers


def observation(item):
    """A missing start and a missing observation must have different representations."""
    result = item.get('result') or {}
    if not isinstance(result, dict):
        return {}
    kind, orders = item.get('kind'), result.get('orders') or []
    timeline = []
    if kind in ('pulse_order','event_order'):
        for order in orders:
            if not isinstance(order,dict):
                continue
            step = select_fields(order,'first','passed','seen')
            if kind=='pulse_order':
                step['segments'] = [select_fields(part,'start','end','width_ms','cancelled','passed')
                                    for part in order.get('segments',[])]
            if isinstance(order.get('reading'), dict):
                step.update(select_fields(order['reading'],'t'))
            timeline.append(step)
    if kind == 'pulse_order' and orders:
        widths = [s['width_ms'] for x in orders for s in x.get('segments', []) if s.get('width_ms') is not None]
        if widths:
            return dict(reading=min(widths), unit='мс', mode='pulse',orders=timeline)
        if all(o.get('seen') is False for o in orders):
            return dict(reading='Нет пуска', mode='inhibited',orders=timeline)
        return dict(orders=timeline)
    if kind == 'future_conflict' and result.get('fit'):
        t = result.get('pulse_at_inhibit_ms')
        if t is not None:
            return dict(reading=t, unit='мс', mode='pulse')
        return dict(reading='Удержание', mode='hold')
    if kind == 'event_order' and orders:
        return dict(reading=str(sum(o.get('passed') is True for o in orders))+' / '+str(len(orders)), mode='orders',orders=timeline)
    if kind == 'loss' and result.get('experiments'):
        runs = result['experiments']
        if all(isinstance(e,dict) for e in runs):
            return dict(mode='loss', reading=str(sum(e.get('passed') is True for e in runs))+' / '+str(len(runs)),
                        failures=[select_fields(e,'owner','groups') for e in runs if e.get('passed') is False])
    if kind == 'function_trace' and result.get('active_findings') is not None:
        return dict(mode='evidence',reading=len(result['active_findings']),unit='замеч.',
                    failures=result.get('failed',[]))
    return {}


def select_fields(src, *keys):
    return {k: src[k] for k in keys if k in src and src[k] is not None}


def outcomes(b):
    from .panel_compare import operation
    from .panel_campaign import metrics
    ok, failed, pending = operation(b)
    source = b['editor']['intent']
    sections = b['results']
    # Compare the definition, not a row ordinal, run ID or translated caption.
    rules = {'contract_results.'+r['id']: digest(r) for r in source.get('contracts', [])}
    for module in source.get('modules', []):
        for k in ('scenarios','properties'):
            for r in module.get(k, []):
                rules[k+'.'+r['id']] = digest(r)
    support = {'diagnosis.delay.'+c['source']+'.'+c['sink']: sorted(c.get('cases',[]))
               for c in sections.get('timing_couplings', [])}
    periods = defaultdict(list)
    for i,t in enumerate(sections.get('sample_intervals',[])):
        if t.get('signal') and t.get('case'):
            periods[t['case'],t['signal']].append(i)
    raw = {kind+'.'+q['id']:q for kind in ('scenarios','properties','contract_results')
           for q in sections.get(kind, []) if not q.get('retired')}
    raw.update({'diagnosis.'+q['id']:q for q in sections.get('findings',[])})
    table = {}
    for key in sorted(set(failed) | ok | pending):
        r = raw.get(key, {})
        obj = dict(status='-' if key in failed else '+' if key in ok else '?',
                   label=r.get('title') or r.get('label') or r.get('id') or key,
                   **select_fields(r, 'ref','kind','experiment','use'))
        related = r.get('outputs') or r.get('signals') or []
        signal = related[0] if len(related)==1 else None
        if len(related)>1:
            obj['related'] = related
        if isinstance(signal, str):
            obj['signal'] = signal
        if key in rules:
            obj['definition'] = rules[key]
        if key in support:
            obj['support'] = support[key]
        if key in failed:
            obj['witness'] = digest(failed[key])
        if key.startswith('contract_results.'):
            obj.update(observation(r))
            result = r.get('result') or {}
            if isinstance(result, dict):
                obj.update(select_fields(result, 'min_exclusive_ms','max_ms','output','case'))
                matches=periods.get((obj.get('case'),obj.get('output') or obj.get('signal')),[])
                if len(matches)==1 and r.get('kind') not in ('event_order','pulse_order','future_conflict'):
                    obj['interval']=matches[0]
        if key.startswith('diagnosis.') and r:
            example=r.get('example')
            if isinstance(example,dict):
                obj['example']=select_fields(example,'case','kind','minimum','observed','article','owner','source','target','channel')
            elif isinstance(example,str):
                obj['example']=example
            if r.get('count') is not None:
                obj.update(reading=r['count'], unit='случ.')
        table[key] = obj
    # Expose retired entries as historical only. Never count them as successful.
    for r in sections.get('contract_results', []):
        if r.get('retired'):
            table['contract_results.'+r['id']] = dict(status='x', label=r.get('title') or r['id'],
                                                        **select_fields(r,'ref','kind','experiment'))
    return table, metrics(b)


def components(data):
    """Physical assignments keyed by instance, with the signal and both nets kept intact."""
    network = data.get('network') or {}
    assignments = defaultdict(list)
    for row in data.get('circuits', []):
        for key in row.get('points') or []:
            assignments[key].append(row['signal'])
    groups = {}
    sockets = defaultdict(list)
    for c in data.get('wire_contacts', []):
        # The two throws share a pole. A moved throw remains a measurable change.
        value = select_fields(c, 'owner','group_no','drive','kind','mechanical','pins','left','right','supply','branch','pair')
        value['targets'] = sorted(set(assignments[c['id']])) or [c.get('output')]
        groups[c['id']] = value
        if c.get('owner'):
            sockets[c['owner']].append((c['id'], c.get('group_no'), c.get('pins')))
    def take(rows, *attributes):
        return {r['id']:select_fields(r,*attributes) for r in rows}
    parts = take(network.get('devices',[]),'label','service','kind','role','domain','candidate','amps','poles','trip','neutral','delay','curve','protection')
    coils = take(data.get('coils',[]),'driver','kind','supply','start','back','invert','domain','ma','target','timed')
    bodies = take(data.get('bodies',[]),'driver','article','capacity','assigned','category','domain','supply','mm','make','release')
    # Keep actual designations. Only treat a relabel as such when the complete
    # occupancy of the device, electrical driver and model still match.
    for name, body in bodies.items():
        body['occupancy'] = digest(sorted(sockets.get(name, [])))
    arcs = take(network.get('arcs',[]),'service','device','pole','kind','left','right','gate','when')
    outputs = {}
    for c in data.get('circuits', []):
        outputs[c['signal']] = select_fields(c,'kind','role','source','supply','back','supply_unassigned','request','reset','trigger')
    pickup = {}
    for r in data.get('group_usage',[]):
        for point in r.get('contacts',[]):
            if point in groups:
                groups[point].update(targets=r.get('targets',[]),assigned=r.get('assigned'))
            elif r.get('feeds') is not None:
                pickup[point] = select_fields(r,'owner','drive','group','source','targets','feeds','pins','kind','assigned')
    return dict(apparatus=parts, coils=coils, bodies=bodies, contacts=groups, paths=arcs, feeds=outputs, pickups=pickup)


def analysis(data):
    timing = {}
    for t in data.get('timing_couplings', []):
        name = t['source']+' → '+t['sink']
        timing[name] = dict(**select_fields(t, 'source','sink','minimum','maximum','verified','observed'),
                            count=len(t.get('cases',[])),
                            violations=sum(row.get('violations',0) for row in t.get('trials',[])) if t.get('observed') else None)
    for t in data.get('timer_choices', []):
        if t.get('chosen'):
            timing[t['signal']] = select_fields(t,'signal','nominal','lower','upper','mode','article','confirmed','supply')
    operating = {}
    for q in data.get('operating_limits', []):
        k = ' · '.join(str(q.get(a) or '—') for a in ('family','regime'))
        operating[k] = select_fields(q,'used','failed','missing_modes','passed','worst','base')
    limits = {r['id']:select_fields(r,'rule','source','actual','goal','unit','passed') for r in data.get('limit_checks',[])}
    decisions = {k:select_fields(t,'expr','required','reset','behavior','ms','target','supply','strategy','role','domain','title')
                 for k,t in data.get('logic',{}).items()}
    links = {x['source']+' → '+x['sink']:select_fields(x,'source','sink','status','demonstrated','requires_history')
             for x in data.get('joins', [])}
    return dict(timing=timing, operating=operating, limits=limits, functions=decisions, links=links)


def snapshot(b, title, n, live):
    source = b['editor']['intent']
    details, summary = outcomes(b)
    data = b['results']
    stage = data.get('study') or {}
    variant = b.get('variant') or 'BASE'
    scopes = {k:k in data for k in ('wire_contacts','circuits','bodies','coils','network','logic',
                                     'joins','contract_results','timer_choices','timing_couplings','limit_checks','operating_limits','group_usage')}
    result = dict(build=b['build'],revision=b['revision'],engine=b['engine'],identity=b['identity'],
                  register=digest(source['registry']),live=live,variant=variant,n=n,title=title,
                  goal=stage.get('target'),scopes=scopes,results=details,summary=summary,
                  **components(data),**analysis(data))
    result['summary']['physical_groups'] = len({
        (c.get('owner'), c.get('group_no',key)) for key,c in result['contacts'].items()
    }) if scopes['wire_contacts'] else None
    if scopes['group_usage']:
        usage=data['group_usage']
        result['summary'].update(group_total=len(usage), group_open=sum(t.get('assigned') is not True for t in usage))
    first = next(iter(data.get('frames',[])), None)
    if first:
        result['frame'] = first.get('seq')
    return result


def comparison(name,b):
    """Make one column per computed alternative. Costs grow linearly with selected alternatives."""
    from .panel_campaign import project
    columns, skipped = [], []
    for i, root in enumerate([b,*b.get('_peers',())]):
        base = project(root,'BASE')
        study = base['results'].get('study') or {}
        columns.append(snapshot(base,'Основа',0,i==0))
        for t in study.get('choices', []):
            if t['state'] != 'computed':
                skipped.append(dict(build=base['build'],live=i==0,**select_fields(t,'id','title','state','reason','same_as')))
                continue
            branch = project(root,t['id'])
            view = snapshot(branch,t.get('title') or t['id'],t['n'],i==0)
            view.update(select_fields(t,'eligible','blocked_by','fields'))
            columns.append(view)
    return dict(columns=columns, skipped=skipped)
