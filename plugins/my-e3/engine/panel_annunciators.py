"""Synthesize a separate annunciation candidate without reusing control contacts.

A lamp bank is a terminal observation. Actuation, remote signalling and safety
paths are excluded. Channel numbers are local configuration indices, never
terminal numbers. A projection with unqualified inputs cannot replace copper.
"""
from collections import defaultdict, Counter
from itertools import product

from . import formula as F
from .common import digest,ensure
from .panel_channels import evaluate
from .panel_control import parse
from .panel_inputgroups import slots_from
from .panel_ir import index
from .panel_technology import devices


def sizes(cards, count, inputs, outputs):
    """Minimise boards, W, area, then imbalance under each single-failure cap.

    A whole supervised object stays on one board. No sharing between supplies.
    The DP is exact for equal-size supervised objects and the listed faces.
    """
    if not count or not cards or min(inputs,outputs)<1:return []
    ordered=sorted(cards,key=lambda d:d['signals'])
    capacity=max(row['signals'] for row in ordered)//max(inputs,outputs)
    choices={}
    for loss in range(1,min(capacity,count)+1):
        best=[((0,0,0,0,0),())]
        for n in range(1,count+1):
            trials=[]
            for take in range(1,min(n,loss)+1):
                previous,plan=best[n-take]
                for card in ordered:
                    if take*max(inputs,outputs)>card['signals']:continue
                    size=card['front_width_mm']*card['front_height_mm']
                    value=(previous[0]+1,previous[1]+card['watts_under'],previous[2]+size,
                           previous[3]+take*take,previous[4]+card['signals'])
                    trials.append((value,plan+((card['signals'],take),)))
            best.append(min(trials))
        score,plan=best[-1]
        plan=tuple(sorted(plan,reverse=True))
        worst=max(x[1] for x in plan)
        row=dict(devices=score[0],watts_under=score[1],front_mm2=score[2],
                 simultaneous_loss=worst,capacity=score[4],arrangement=[list(p) for p in plan])
        if worst not in choices or score<choices[worst][0]:choices[worst]=score,row
    return [v[1] for v in sorted(choices.values())]


def _channels(expr,number):
    if isinstance(expr,str):return 'DI'+str(number[expr])
    if expr[0]=='!':return '(NOT '+_channels(expr[1],number)+')'
    token={'&':' AND ','|':' OR '}[expr[0]]
    return '('+token.join(_channels(x,number) for x in expr[1:])+')'


def _bind(group,m,data,uses,authority,owners):
    signals=group['names']
    if not group.get('passed'):return 'unproven_source'
    for k in signals:
        record=authority[k]
        if (record['memory'] or record['guarded'] or record['ports'] or record['users']
                or record['role'] not in ('indicator','alarm')
                or record['behavior']!='comb' or record['rail']!=group['source']
                or any(x in m['logic'][k] for x in ('load_ma','pickup_ma','required','reset'))
                or k in uses):return 'protected_sink'
    feed=data['supply_map'].get(group['source'],{})
    if not feed.get('found') or len(feed.get('pair') or [])!=2:return 'source_open'
    inputs=[]
    keys=group['order']
    isolated=set(group['contacts'])
    for k in keys:
        q=m['inputs'][k]
        info=m['resources'].get(q.get('contact_resource'),{})
        if q.get('kind')!='feedback' or q.get('sensing')!=group['id'] or info.get('category')!='feedback':
            return 'feedback_missing'
        if k in uses or not owners[k] or not owners[k]<=isolated:return 'shared_feedback'
        if info.get('require',{}).get('duty')!=group['id']:return 'different_apparatus'
        pins=slots_from(info)
        if len(pins)!=1 or not pins[0]['pins'][2]:return 'active_contact_missing'
        inputs.append(dict(signal=k,article=info.get('article'),resource=info['id'],verified=info.get('verified') is True,
                           pins=[pins[0]['pins'][0],pins[0]['pins'][2]],mount=info['require'].get('mount')))
    if len(set(q['resource'] for q in inputs))!=len(inputs):return 'contact_reused'
    actions=[dict(signal=k,expr=m['logic'][k]['expr'],role=m['logic'][k]['role'],
                  program=F.normalize(parse(m['logic'][k]['expr']))) for k in signals]
    if set().union(*(F.names(parse(a['expr'])) for a in actions))!=set(keys):return 'outside_operand'
    expected={tuple(bool(item['inputs'][k]) for k in keys):item['output'] for item in group['table']}
    for levels in product((False,True),repeat=len(keys)):
        result=[a['signal'] for a in actions if evaluate(a['program'],dict(zip(keys,levels)))]
        if result!=[expected.get(levels)]:return 'truth_mismatch'
    released=[t for t in data['bodies'] if t.get('coil') and t['driver'] in keys]
    if any(t.get('category')!='interface' or t.get('supply')!=group['source'] or
           not t.get('pins') or not set(t['pins'])<=isolated for t in released):return 'shared_repeater'
    return dict(subject=group['id'],source=group['source'],supply=feed['pair'],domain=feed['domain'],
                inputs=inputs,outputs=actions,states=len(expected),released=[t['id'] for t in released],
                release_pitch_mm=round(sum(t.get('device_mm') or t.get('mm') or 0 for t in released),3)
                    if all(t.get('device_mm') or t.get('mm') for t in released) else None)


def _delay(m,data,bank,delay):
    """Compare actual requested observation times, preserving original criteria.

    The circuit truth table and time samples are different measurements.
    Use an optimistic inertial delay for a continuously powered instrument.
    Startup, supply hold-up and display persistence need separate evidence.
    """
    source=bank['source']
    keys=[x['signal'] for x in bank['inputs']]
    outputs=bank['outputs']
    names={q['signal'] for q in outputs}
    counts=Counter()
    example={}
    for case in data.get('scenarios',[]):
        tests=defaultdict(list)
        for check in case['checks']:
            if not check.get('expr') or 'state' not in check or not names.intersection(check['state']):continue
            tests[check['t']].append(check)
        if not tests:continue
        raw={k:bool(m['inputs'][k].get('default',False)) for k in [source,*keys]}
        after=raw.copy()
        startup=None
        pending={}
        for sample in case['trace']:
            t=sample['t']
            for k,at in tuple(pending.items()):
                if at<=t:
                    after[k]=raw[k]
                    del pending[k]
            before=raw[source]
            raw.update((k,bool(v)) for k,v in sample['delta'].items() if k in raw)
            if not raw[source]:
                pending.clear()
                startup=None
            elif not before:startup=t
            for k in keys:
                if raw[k]==after[k]:pending.pop(k,None)
                elif raw[source]:pending.setdefault(k,t+delay)
            for check in tests.get(t,[]):
                seen=check['state']
                computed={row['signal']:evaluate(row['program'],after) for row in outputs}
                state={k:computed.get(k,v) for k,v in seen.items()}
                if not raw[source]:status='supply_loss'
                elif startup is not None and t<startup+delay:status='startup_unknown'
                elif any(k not in names and k in m['logic'] and m['logic'][k].get('role') in ('indicator','alarm')
                         for k in seen):status='multi_group'
                elif not check['passed']:status='reference_open'
                elif not F.ref(parse(check['expr']),state):status='too_early'
                elif pending:status='same_during_change'
                else:status='matches'
                counts[status]+=1
                if status not in example:
                    example[status]=dict(scenario=case['id'],ms=t,expression=check['expr'],
                        during={k:v for k,v in state.items() if k in names} if status in ('too_early','matches') else None,
                        settling=max(pending.values()) if pending and raw[source] else None)
    return dict(delay_ms=delay,by_state=dict(counts),first=example)


def _mount(card,items,plan):
    mapping=[]
    catalogue={x['signals']:x for x in card['faces']}
    start=0
    for b,(capacity,count) in enumerate(plan['arrangement'],1):
        ins=outs=0
        for g in items[start:start+count]:
            g['device']=b
            for item in g['inputs']:
                ins+=1
                item.update(channel=ins,reference=(ins-1)//card['reference_per']+1)
            ports={item['signal']:item['channel'] for item in g['inputs']}
            for led in g['outputs']:
                outs+=1
                led.update(channel=outs,equation=_channels(parse(led['expr']),ports))
        ensure(max(ins,outs)<=capacity,'Выход за ёмкость табло')
        mapping.append(dict(device=b,face=catalogue[capacity],inputs=ins,outputs=outs,
                       single_failure=[g['subject'] for g in items[start:start+count]]))
        start+=count
    ensure(start==len(items),'Неполное распределение индикаторов')
    return mapping


def compile_options(m,data,catalogue=None):
    if catalogue is None:catalogue=devices().get('annunciators',[])
    rows=data.get('shared_lamps',[])
    uses=set()
    for c in m.get('external',{}).values():
        if c.get('expression'):uses.update(F.names(parse(c['expression'])))
    for c in m.get('duties',{}).values():
        uses.update(x for x in c.values() if isinstance(x,str))
    authority={r['id']:r for r in index(m)}
    owners=defaultdict(set)
    for pin in data.get('wire_contacts',[]):owners[pin['drive']].add(pin['id'])
    possible=defaultdict(list)
    errors=[]
    for group in rows:
        binding=_bind(group,m,data,uses,authority,owners)
        if isinstance(binding,str):
            errors.append(dict(subject=group['id'],reason=binding))
            continue
        possible[(binding['domain'],group['source'],len(binding['inputs']),len(binding['outputs']))].append(binding)
    candidates=[]
    for (domain,source,nx,ny),bundle in sorted(possible.items()):
        for card in catalogue:
            if domain not in card['signal'] or domain not in card['supply']:continue
            from copy import deepcopy
            items=deepcopy(bundle)
            frontier=sizes(card['faces'],len(items),nx,ny)
            if not frontier:continue
            mount=_mount(card,items,frontier[0])
            reasons=list(card['pending'])
            if not all(q['verified'] for g in items for q in g['inputs']):reasons.append('feedback_evidence')
            counts=Counter()
            for group in items:
                timing=group['timing']=_delay(m,data,group,card['delay_min_ms'])
                counts.update(timing['by_state'])
            if counts['too_early']:reasons.append('observation_window')
            if counts['matches']==0:reasons.append('no_settled_witness')
            released=[a for g in items for a in g['released']]
            ensure(len(released)==len(set(released)),'Снятие одного аппарата в разных каналах')
            measure=dict(groups=len(items),inputs=nx*len(items),indications=ny*len(items),
                         truths=sum(g['states'] for g in items),conditional_saving=len(released),
                         pitch_mm=round(sum(g['release_pitch_mm'] for g in items),3)
                           if all(g['release_pitch_mm'] is not None for g in items) else None,
                         counts=dict(counts),**{k:v for k,v in frontier[0].items() if k!='arrangement'})
            candidates.append(dict(family=card['series'],catalogue=card,feed=source,domain=domain,
                metrics=measure,boards=mount,frontier=frontier,modules=items,blockers=reasons,
                verification='sample_conflict' if counts['too_early'] else 'study',
                signature=digest([card,source,items]),active=False,approval=False))
    return dict(eligible=sum(len(g) for g in possible.values()),examined=len(rows),
                excluded=errors,options=candidates,applied=0)
