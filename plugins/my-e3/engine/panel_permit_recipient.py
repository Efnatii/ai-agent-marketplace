"""Trace a released-to-pressed operator through a physical permissive.

The delayed logic level is only the *start* of a coil feed. The apparatus
must actually have moved before the press. Every operated winding must then
respond through that pole, the pressed contact and its own return. Times
from a catalogue model are never interpreted as guaranteed tolerances.
"""
from collections import defaultdict
from .panel_service_events import value


def observe(data,case,row,signal):
    until=row.get('until')
    at=row.get('next_input')
    if (until is None or at is None or until>=at or row.get('levels',{}).get(signal) is not False
            or not case.get('field')):return
    history=case.get('trace',())
    if not value(history,signal,until):return
    candidates=[r for r in data.get('edge_seals',()) if r.get('before',{}).get('required')==signal
                and r.get('proof',{}).get('inductive') and r.get('after',{}).get('required')==signal]
    if not candidates:return
    energy={r['id']:r for r in data.get('service_energy',{}).get('coils',())}
    spans={k:[p for p in r['periods'] if p['case']==row['period']] for k,r in energy.items()}
    actuated=defaultdict(list)
    for move in case['armatures']['events']:actuated[move['owner']].append(move)
    bodies={r['id']:r for r in data['bodies']}
    circuits={r['signal']:r for r in data['circuits']}
    def movement(owner,start,end):
        body=bodies.get(owner,{})
        actual=next((e for e in actuated[owner] if e['t']>=start),None)
        if (not actual or not actual['excited'] or not body.get('make') or
                abs(actual['t']-start-body['make'])>1e-6 or actual['t']>=end or
                any(not e['excited'] and actual['t']<=e['t']<end for e in actuated[owner])):return
        return actual['t']
    for r in candidates:
        rule=r['signal']
        button=r['before']['expr']
        if not any(e['t']==at and e['delta'].get(button) and e['delta'].get(rule) for e in history):continue
        c=circuits.get(rule,{})
        if not c.get('proof') or not c.get('self_hold') or not c.get('closed_supply'):continue
        outputs=[k['id'] for k in data['coils'] if k['driver']==rule]
        responses=[]
        for name in outputs:
            unit=energy.get(name,{})
            if (unit.get('disagree')!=0 or len(unit.get('pair',[]))!=2 or
                    unit['pair']!=[c['source'],c['back']] or unit['start']!=c['request']
                    or unit['back']!=c['back']):break
            delivery=next((v for v in spans[name] if v['start']==at),None)
            if not delivery:break
            feed=delivery['feed']
            if any(x.get('conditional') or not x.get('pins') for x in feed):break
            if not any(x['signal']==button and x['kind']=='no' for x in feed):break
            via=[x for x in feed if x['signal']==signal and x['kind']=='no']
            if len(via)!=1:break
            owner=via[0]['owner']
            if (energy.get(owner,{}).get('disagree')!=0 or energy[owner]['signal']!=signal or
                    not any(p['start']==until and p['end']>at for p in spans[owner])):break
            made=movement(owner,until,at)
            travel=movement(name,at,delivery['end'])
            if made is None or travel is None:break
            hold=next((q for q in data['wire_contacts'] if q.get('self_hold') and q['output']==rule),None)
            if not hold or hold['owner'] not in outputs:break
            responses.append(dict(body=name,moved=travel,contact=via[0]['contact'],pins=via[0]['pins'],
                                  permit_coil=owner,available=made,hold=hold['id']))
        if responses and len(responses)==len(outputs):
            return dict(kind='permissive_contact',rule=rule,button=button,at=at,
                        available=max(y['available'] for y in responses),
                        last_motion=max(y['moved'] for y in responses),responses=responses,
                        basis='catalogue_nominal',approval=False)
