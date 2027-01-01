"""Instrument power and sensing are distinct circuits. Never bridge the two.

A converter is a candidate only where an alarm already uses its actual
secondary and the approved duty shares a source clause. Pin and voltage
data come from the catalogue. A candidate grants no connection authority.
"""
from collections import defaultdict
from .panel_rules import VOLTAGES
from .panel_technology import devices


def auxiliary(m,network,ref,n,mon,peers,card):
    if not network or not card.get('aux_dc_v') or not card.get('instrument_supply'):return
    uses={e['supply']for e in peers}
    if len(uses)!=1:return
    name=next(iter(uses))
    q=m['inputs'].get(name,{})
    if q.get('kind')!='supply':return
    rail=ref['supply_map'][name]
    volts=VOLTAGES.get(rail.get('domain'))
    if not rail.get('found') or not volts or not rail['domain'].startswith('DC'):return
    if q.get('domain')!=rail['domain'] or rail.get('source')!=q.get('source'):return
    if not card['aux_dc_v'][0]<=volts<=card['aux_dc_v'][1]:return
    pair=rail.get('pair',[])
    if len(set(pair))!=2 or len(pair)!=2 or set(pair)&set(ref['supply_map'][mon]['pair']):return
    candidates=[]
    for k,d in m['duties'].items():
        if d['class']!='converter' or d.get('output')!=rail['source']:continue
        links=set(d['refs'])&set(m['inputs'][n]['refs'])
        if not any(not (r.startswith('P') and r[1:].isdigit()) for r in links):continue
        ports=[p for p in network.get('ports',()) if p['service']==k and p['kind']=='secondary'
               and p['domain']==rail['domain'] and p['conductors']==pair]
        actions=[a for a in network.get('actions',()) if a.get('service')==k and
                 a['kind']=='conversion' and a.get('output')==pair]
        if len(ports)==len(actions)==1:
            candidates.append(dict(kind='dc',signal=name,service=k,nominal_v=volts,rails=pair,
                upstream=actions[0]['input'],watts=card['w_typ'],basis=sorted(links),
                points=[dict(pin=p,net=t)for p,t in zip(card['instrument_supply'],pair,strict=True)],
                confirmed=False))
    if len(candidates)==1:return candidates[0]


def report(m,d):
    """Re-evaluate the fitted monitor path for loss of monitor power.

    A contact operated by the meter cannot indicate health after removal
    of power. Do not conflate this observation with a rewrite of the input.
    """
    from .panel_wired import Compiled
    if not d.get('shared_monitors'):return []
    net=Compiled(m,d)
    catalog={q['article']:q for q in devices()['insulation']}
    meters=[]
    for unit in d['shared_monitors']:
        card=catalog[unit['article']]
        rail=unit['monitored'];tap=d['supply_map'][rail];domain=tap['domain']
        volts=VOLTAGES[domain]
        probes=[dict(pin=pin,net=side) for pin,side in zip(card['single_phase'],tap['pair'],strict=True)]
        terminals=unit['contacts']
        loads=[]
        for t in terminals:
            peers=[c for c in d['coils'] if c.get('supply')==rail and
                   (c.get('driver')==unit['local'] or
                    t['signal']==unit['health'] and c.get('driver')==unit['health'])]
            currents=[c.get('ma')for c in peers]
            nominal=sum(currents) if peers and None not in currents else None
            low=card['minimum_contact']
            loads.append(dict(pins=t['terminals'],receivers=[c['id']for c in peers],nominal_ma=nominal,
                         minimum=low,at_nominal=bool(nominal and nominal>=low['ma'] and volts>=low['volts']),
                         voltage_headroom=volts-low['volts']))
        aux=unit.get('auxiliary')
        watch=unit['supply_candidate']
        if not aux:
            ps=[p for p in d['network']['ports'] if p['service']==watch and
                p['domain']==domain and p['kind']=='load' and len(p['conductors'])==2]
            aux=dict(kind='ac',service=watch,nominal_v=volts,va=card['va50_typ'],confirmed=False,points=[])
            if len(ps)==1:
                aux.update(points=[dict(pin=p,net=t)for p,t in zip(card['instrument_supply'],
                                                                  ps[0]['conductors'],strict=True)])
        local=unit['local']
        targets=unit['consumers']
        states=[]
        lines={}
        for monitored in (0,1):
            for powered in (0,1):
                for armed in (0,1):
                    c=defaultdict(int,{rail:monitored,unit['health']:powered,unit['signal']:powered*armed})
                    # For a dedicated AC branch, the DC annunciator supply is
                    # still available. A shared DC feed drops both loads.
                    for dest in targets:
                        key=m['logic'][dest]['supply']
                        c[key]=powered if aux.get('signal')==key else 1
                    c[local]=int(net.conduct(local,'SET',c))
                    alarm={k:net.conduct(k,'SET',c) for k in targets}
                    blind=bool((not powered or not monitored or armed) and not any(alarm.values()))
                    states.append(dict(line=monitored,aux=powered,low=armed,local=bool(c[local]),
                                       alarm=alarm,blind=blind))
        if 'signal' in aux:
            for scenario in d.get('scenarios',()):
                c=defaultdict(int)
                for frame in scenario['trace']:
                    c.update(frame['delta'])
                    if not c[aux['signal']] and c[unit['health']]:
                        lines.setdefault(scenario['id'],frame['t'])
        windings=[c['id'] for c in d['coils'] if c.get('supply')==rail]
        known=[c['ma']for c in d['coils']if c.get('supply')==rail and c.get('ma')is not None]
        duty=m['duties'].get(tap['source'],{})
        VA=round(sum(known)*volts/1000,6)
        allowance=duty.get('va')
        meters.append(dict(id=unit['id'],article=unit['article'],monitored=rail,sensing=probes,
                    earth=[dict(pin=label,net='PE',dedicated=True)for label in card['earth']],
                    auxiliary=aux,loads=loads,cases=states,blind=sum(r['blind']for r in states),
                    inconsistent_health=[dict(case=k,t=v)for k,v in sorted(lines.items())],
                    winding=dict(ids=windings,known_va=VA,unknown=len(windings)-len(known),
                        scope='Номинальная сумма катушек при одновременном включении. Без пускового тока.',
                        nameplate_va=allowance,remainder_va=round(allowance-VA,6)if allowance else None),
                    trial=True,certified=False,source=card['manual'],pages=card['pages'],
                    open=unit['open']+['protective_connection','minimum_load_at_sag']))
    return meters
