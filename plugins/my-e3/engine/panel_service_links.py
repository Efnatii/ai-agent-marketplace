"""Measure an isolated change of one functional input on generated conductors.

A simultaneous change in the ideal trace may precede actual motion of the
other poles. A timed witness must have both truth states of the source and
sink, unchanged context and power, and a traceable path cut only by that
source's terminals. Synthetic samples are never added to the trace.
"""
from collections import defaultdict
from .common import digest
from .panel_service_energy import powered,frames


def state(p,logic,positions):
    if p['owner'] in positions:
        lever=positions[p['owner']]
    else:
        lever=bool(logic.get(p['drive']))!=bool(p.get('released_input'))
    return lever==(p.get('mechanical',p['kind'])=='no')


def snapshot(contacts,logic,positions):
    return {p['id']:state(p,logic,positions) for p in contacts}


def observe_poles(circuit,contacts,signal,old,new):
    from .panel_control import traverses
    changed=[p for p in contacts if old[p['id']]!=new[p['id']]]
    if not changed or any(p['drive']!=signal or not p.get('owner') or
        len(p.get('pins') or ())!=2 or not all(p['pins']) for p in changed):return
    a=circuit['source']
    z=circuit['request']
    def conducts(levels):
        return traverses([(p['left'],p['right']) for p in contacts if levels[p['id']]],a,z)
    first,last=conducts(old),conducts(new)
    if first==last:return
    return dict(before=first,after=last,source_net=a,receiver_net=z,
        poles=[dict(contact=q['id'],owner=q['owner'],pins=q['pins'],kind=q.get('mechanical',q['kind']),
            before=old[q['id']],after=new[q['id']]) for q in changed])


def measure(data):
    conductors={c['id']:c for c in data.get('wire_contacts',())}
    by_sink=defaultdict(list)
    signals={c['signal']:c for c in data.get('circuits',()) if
        c.get('behavior')=='comb' and c.get('proof') and c.get('closed_supply') and
        c.get('back') and c.get('supply') and c.get('supply')!='DRY'}
    for q in data.get('joins',()):
        if (q['sink'] in signals and not q.get('requires_history') and q.get('local_influence')
            and q.get('coherent',{}).get('result')=='sat'):
            by_sink[q['sink']].append(q)
    if not by_sink:return
    rows={}
    for name,trace,windings,travel,end in powered(data):
        prev=None
        for t,until,logic,positions,_,_ in frames(trace,windings,travel,end):
            if prev and until>t:
                t0,before,arms=prev
                for sink in sorted(k for k in by_sink if bool(before.get(k))!=bool(logic.get(k))):
                    c=signals[sink]
                    rail=c['supply']
                    if not (before.get(rail) and logic.get(rail)):continue
                    ids=c.get('branches',{}).get('SET',())
                    if not ids or not set(ids)<=conductors.keys():continue
                    legs=[conductors[i] for i in ids]
                    for q in by_sink[sink]:
                        src=q['source']
                        if (src,sink) in rows or bool(before.get(src))==bool(logic.get(src)):continue
                        if any(bool(before.get(k))!=bool(logic.get(k)) for k in q.get('context',())):continue
                        proof=observe_poles(c,legs,src,snapshot(legs,before,arms),snapshot(legs,logic,positions))
                        if not proof or (proof['before'],proof['after'])!=(bool(before.get(sink)),bool(logic.get(sink))):continue
                        rows[src,sink]=dict(source=src,sink=sink,period=name,at=t,previous=t0,until=until,
                            power=rail,return_net=c['back'],context={k:bool(logic.get(k)) for k in q['context']},
                            source_states=[bool(before.get(src)),bool(logic.get(src))],circuit=proof,
                            same_in_logic=bool(q.get('demonstrated')),hardware_approved=False)
            prev=(t,logic.copy(),positions.copy())
    values=[rows[k] for k in sorted(rows)]
    return dict(rows=values,summary=dict(observed=len(values),timed_only=sum(not q['same_in_logic'] for q in values),
        physical_approval=False),receipt=digest(values))
