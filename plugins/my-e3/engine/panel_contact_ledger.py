"""Independent accounting of real groups, pickup loads and unresolved field interfaces."""
from collections import Counter,defaultdict
from .common import ensure
from .panel_contact_facts import form_for,MIRROR
from .panel_rules import VOLTAGES


def total(rows,field):
    vals=[r.get(field) for r in rows]
    return round(sum(vals),6) if vals and all(x is not None for x in vals) else None


def load_check(indices,domain,rating):
    """Check one actual set of simultaneously driven parallel coils in mA.

    In a contact network a possible downstream consumer does not establish
    simultaneous current. Those contacts are kept out of this calculation.
    """
    voltage=VOLTAGES.get(domain)
    errors=[]
    missing=[]
    steady=total(indices,'ma')
    pickup=total(indices,'pickup_ma')
    durations=[q.get('pickup_ms') for q in indices]
    if not voltage:missing.append('voltage')
    if not indices:missing.append('consumers')
    if steady is None:missing.append('steady')
    if pickup is None or any(t is None for t in durations):missing.append('inrush')
    if not rating:missing.append('rating')
    elif domain!=rating['domain']:errors.append('domain')
    else:
        if voltage and not rating['min_v']<=voltage<=rating['max_v']:errors.append('voltage')
        if steady is not None:
            if steady>rating['continuous_ma']:errors.append('continuous')
            if steady>rating['break_ma']:errors.append('break')
            if steady<rating.get('min_ma',0):errors.append('minimum')
            if rating.get('min_mw'):
                if not voltage or not domain.startswith('DC'):missing.append('watts')
                elif steady*voltage<rating['min_mw']:errors.append('minimum_w')
        if pickup is not None:
            if pickup>rating['make_ma']:errors.append('make')
            if steady is not None and pickup<steady:errors.append('peak_below_steady')
    return dict(volts=voltage,current_ma=steady,known_ma=round(sum(x.get('ma') or 0 for x in indices),6),
                peak_ma=pickup,peak_ms=max(durations) if durations and None not in durations else None,
                rating=rating,issues=errors,missing=missing,within=False if errors else None if missing else True)


def parts(m,d):
    coils={c['id']:c for c in d.get('coils',())}
    bodies={b['id']:b for b in d.get('bodies',())}
    plans={b['key']:b for b in d.get('switches',())}
    num=defaultdict(set)
    for r in d.get('group_usage',()):
        num[r['owner']].add(r['group'])
    # A timer output operated by an explicit sink stage also owns a real contact.
    # It is present in cell_plan, not in the combinational wire_contacts list.
    buffers={t['buffer']['id'] for t in d.get('cell_plan',()) if t.get('buffer')}
    domains=defaultdict(set)
    for coil in coils.values():domains[coil['driver']].add(coil.get('target'))
    rows=[]
    for cid,coil in sorted(coils.items()):
        body=bodies[cid]
        plan=plans.get(body.get('allocation_key'),{})
        available=body.get('capacity')
        used=len(num[cid])+int(cid in buffers and not num[cid])
        expected=body.get('assigned')
        spare=available-used if available is not None else None
        reasons=[]
        if spare:
            reasons.append('drive')
            if len(domains[coil['driver']])>1:
                reasons.append('supply')
            if plan.get('partition') or any(set(g)&set(plan.get('consumers',[])) for g in m['settings'].get('separate',[])):
                reasons.append('isolation')
            if len(plan.get('options',[]))==1:reasons.append('unique')
        rows.append(dict(id=cid,signal=coil['driver'],kind=coil['kind'],key=body.get('allocation_key'),
                         article=body.get('article'),code=body.get('candidate'),available=available,used=used,spare=spare,
                         basis_type='timer' if cid in buffers else 'wire',assignment_matches=used==expected,
                         source=coil.get('supply'),target=coil.get('target'),limit_reasons=reasons,pitch_mm=body.get('mm'),
                         socket=body.get('socket'),reference=body.get('catalogue_basis',body.get('basis')),
                         selected=bool(coil['matched']),confirmed=bool(coil.get('verified')),
                         within=None if not coil.get('matched') or body.get('minimum') is None or body.get('maximum') is None
                           or not VOLTAGES.get(coil['domain']) else body['minimum']<=VOLTAGES[coil['domain']]<=body['maximum']))
    return rows


def consumers(m,d):
    # A physical quantity is counted by ID. An inline predicate is not a free, zero-current device.
    sources=defaultdict(list)
    timers={r['id']:r['signal'] for r in d.get('cell_plan',())}
    items=d.get('power_components',())
    ensure(len({c['id'] for c in items})==len(items),'Повтор расчётного потребителя')
    for r in items:
        key=timers.get(r['id'],r['signal']) if r['kind']=='timer' else r['signal']
        sources[key].append(r)
    views=[]
    refs={r['signal']:r for r in d.get('receivers',())}
    ports={x['command']:x for x in d.get('actuator_ports',())}
    for key in sorted(set(refs)|set(sources)|set(ports)):
        receiver=refs.get(key,{})
        q=m.get('logic',{}).get(key,{})
        rows=sources[key]
        wiring=[c for c in rows if c['kind']!='load']
        out=[c for c in rows if c['kind']=='load']
        standalone=bool(q.get('target') or q.get('role')=='indicator' or q.get('load_ma') is not None)
        value='contact' if q.get('domain')=='DRY' or key in ports else 'unmapped' if standalone and not out else (
          'unknown' if any(r['ma'] is None for r in out) else 'load' if out else 'coil' if wiring else 'predicate')
        if any(item['kind']=='drive' for item in wiring):value='drive'
        views.append(dict(signal=key,receiver=bool(receiver),target=q.get('target'),role=q.get('role') or 'interface',
                    **({'terminal':ports[key]} if key in ports else {}),
                    supply=receiver.get('supply'),status=value,load_ma=total(out,'ma'),coil_ma=total(wiring,'ma'),
                    ids=[r['id'] for r in rows],missing=[r['id'] for r in rows if r.get('ma') is None],
                    rails=sorted({r['supply'] for r in rows}),references=receiver.get('refs',[])))
    return views


def load_rows(m,d):
    stock=m.get('resources',{})
    taps={c['id']:c for c in d.get('power_components',())}
    devices={c['id']:c for c in d.get('bodies',())}
    specs={c['signal']:c for c in d.get('input_demand',())}
    source_groups={(s['signal'],q['owner'],q['group']) for s in specs.values() for q in s.get('uses',())}
    mechanical_pickups={c['id']:c for c in d.get('repeaters',()) if c.get('observer')}
    catalogues={c['owner']:c['catalogue'] for c in d.get('input_mechanisms',()) if c.get('catalogue')}
    coils=defaultdict(list)
    for c in d.get('coils',()):coils[c['start']].append(c)
    channels={c['signal']:c for c in d.get('circuits',())}
    legs={c['id']:c for c in d.get('wire_contacts',())}
    result=[]
    for bank in d.get('group_usage',()):
        name,owner=bank['drive'],bank['owner']
        inp=m.get('inputs',{}).get(name,{})
        device=devices.get(owner,{})
        spec=specs.get(name,{})
        primary=(name,owner,bank['group']) in source_groups if spec.get('uses') else bool(inp and not device.get('candidate'))
        code=device.get('candidate') or device.get('mechanism') or spec.get('mechanism')
        card=stock.get(code,{})
        form=form_for(m,name) if inp and not device.get('candidate') else {}
        mechanical=MIRROR[bank['kind']] if form.get('sense')=='released' else bank['kind']
        if owner in mechanical_pickups:
            pick=mechanical_pickups[owner]
            mechanical=pick['mechanical']
            form=dict(sense='released' if pick['released_input'] else 'actuated',source=device.get('basis'))
        feeds=bank.get('feeds',[])
        join='pickup' if 'feeds' in bank else 'direct'
        if bank.get('shared_pickup'):join='shared'
        # Also recognize a single contact feeding an explicitly synthesized fan-out stage.
        if join=='direct' and len(bank['contacts'])==len(bank['targets'])==1:
            edge=legs.get(bank['contacts'][0],{})
            circuit=channels.get(bank['targets'][0],{})
            if (edge and circuit and edge['left']==circuit['source'] and edge['right']==circuit['request']
                and circuit.get('behavior','comb')=='comb'):
                feeds=[c['id'] for c in coils[edge['right']] if c['supply']==bank['source']]
                if feeds:join='stage'
        rail=d.get('supply_map',{}).get(bank['source'],{})
        domain=rail.get('domain')
        rating=next((x for x in card.get('contact_ratings',[]) if x['domain']==domain and
                     x['article']==device.get('article')),None)
        loads=[taps.get(x,{'id':x}) for x in feeds]
        check=load_check(loads,domain,rating) if join!='direct' else None
        if check:
            if not rail.get('found'):check['missing'].append('supply')
            if any(not r.get('supply') for r in loads):check['missing'].append('consumer_supply')
            if any(r.get('supply') and r['supply']!=bank['source'] for r in loads):
                check['issues'].append('supply')
            if check['issues']:check['within']=False
            elif check['missing']:check['within']=None
        result.append(dict(signal=name,owner=owner,group=bank['group'],mode=join,logic=bank['kind'],
            **({'catalogue':catalogues[owner]} if owner in catalogues else {}),
            mechanical=mechanical,sense=form.get('sense'),card=code,article=device.get('article') or form.get('article'),
            contacts=bank['contacts'],pins=bank['pins'],numbered=bank['assigned'],ports=spec.get('ports',[]),
            targets=bank['targets'],source=bank['source'],domain=domain,feeds=feeds,load=check,rating=rating,
            printed=form.get('source') or device.get('basis') or inp.get('source'),refs=device.get('refs') or inp.get('refs',[]),
            primary=primary,capacity_ok=spec.get('fits') if primary else None))
    return result


def selection(d):
    potential=defaultdict(list)
    allocated=defaultdict(list)
    for x in d.get('assignments',()):potential[x['signal']].append(x)
    for x in d.get('switches',()):allocated[x['signal']].append(x)
    for k in sorted(set(potential)|set(allocated)):
        plans=allocated[k]
        yield dict(signal=k,estimated=[dict(area=x.get('area'),voltage=x.get('supply'),needed=x.get('needed'),
                   options=[t.get('code') for t in x.get('choices',[])]) for x in potential[k]],
                   assigned=[dict(key=x['key'],source=x['supply'],target=x['target'],groups=x.get('required'),
                       bodies=x['assortment'],accepted=[t['code']for t in x['considered'] if t['eligible']],
                       rejected={t['code']:t['denied'] or ['shape'] for t in x['considered'] if not t['eligible']}) for x in plans],
                   estimate_options=sum(len(x.get('choices',[])) for x in potential[k]),
                   breakdown=len(plans),options=sum(len(x['options']) for x in plans),missing=sum(not x['eligible'] for x in plans))


def inspect(m,d):
    if not d.get('bodies') and not m.get('resources'):return {}
    loads=load_rows(m,d)
    from .panel_contact_paths import inspect as map_paths
    paths=map_paths(d,loads)
    receipts=consumers(m,d)
    allocated=parts(m,d)
    from .panel_contact_options import expand
    substitution=expand(d,allocated)
    pickup=[r for r in loads if r['mode']=='pickup']
    gaps=[r for r in loads if not r['numbered']]
    stock=m.get('resources',{})
    evidence=[dict(id=k,article=r.get('article'),signal=k,kind=r['category'],fields=r.get('limits',{}),
        requires=r.get('require',{}),references=r['refs'],origin=r['source'],url=r.get('url'),
        verified=r.get('verified') is True,contacts=r.get('contact_sets',[]),
        contact_ratings=r.get('contact_ratings',[]))for k,r in sorted(stock.items())]
    metrics=dict(estimated=d.get('allocation',{}).get('legacy_estimate'),substitution=substitution,paths=paths,
        distinct=len({r['id'] for r in allocated}),primary=len(d.get('bodies',()))-len(allocated),
        slots=sum(r['available']or 0 for r in allocated),used=sum(r['used'] for r in allocated),
        spare=sum(r['spare']or 0 for r in allocated),catalogue=sum(r['selected']for r in allocated),
        voltage_ok=sum(r['within'] is True for r in allocated),confirmed=sum(r['confirmed']for r in allocated),
        assignment_errors=[r['id'] for r in allocated if not r['assignment_matches']],
        pickup=len(pickup),fed=sum(len(r['feeds']) for r in pickup),unknown_capacity=sum(q['fits'] is None for q in d.get('input_demand',())),
        unnumbered=len(gaps),unassigned_arms=sum(not p.get('pins') for p in d.get('wire_contacts',())),
        unnumbered_pickups=sum(r['mode']=='pickup'for r in gaps),without_card=sum(not r['card'] for r in gaps),
        receiver_rows=sum(r['receiver']for r in receipts),loads=sum(len(r['ids'])for r in receipts),
        inspected=sum(bool(r.get('load')) for r in loads),
        missing_ratings=sum(r.get('load') is None or r['load']['within'] is None for r in loads),
        ratings=dict(Counter('open' if r['load']['within']is None else 'within' if r['load']['within'] else 'over'
                             for r in pickup)),resources=len(evidence),verified=sum(r['verified'] for r in evidence),
        meaning='Отдельные катушки по ID. Вспомогательные группы и оценка до назначения в число корпусов не входят.')
    return dict(contact_ledger=loads,device_ledger=allocated,component_ledger=receipts,
                selection_ledger=list(selection(d)),source_ledger=evidence,apparatus_counts=metrics)


def measure(q,d):
    grp=[r for r in d.get('contact_ledger',()) if r['signal']==q['signal'] and r['primary']]
    if q['kind']=='feed_load':
        grp=[r for r in grp if r['load']]
        values=[r['load']['within'] for r in grp]
    else:
        # A proposed ordinal on duplicate factory labels is not a verified installation address.
        values=[None if r['numbered'] and r.get('catalogue',{}).get('site_checked') is False
                else r['numbered'] for r in grp]
    ok=False if False in values else None if not values or None in values else True
    return ok,dict(groups=len(grp),missing=[r['owner'] for r,k in zip(grp,values)if k is not True],
        assignments=[dict(owner=r['owner'],group=r['group'],pins=r['pins'],role=r['mechanical'],load=r['load'],
            **({'catalogue':r['catalogue']} if r.get('catalogue') else {}))for r in grp],
        physical_approval=False)
