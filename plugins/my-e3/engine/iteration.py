"""A search policy with causal re-entry conditions and stable failure observations.

A cut is a policy decision. It never proves global infeasibility. A different
seed, new trial number or label is not evidence of a different mechanism.
"""
from __future__ import annotations
from collections import defaultdict
from . import library
from .common import digest


def _shape(node,poles):
    if isinstance(node,str):
        p=poles[node]
        return [p['kind'],p['drive']]
    return [node[0],*sorted((_shape(x,poles)for x in node[1:]),key=str)]


def scope(m,net,output):
    poles={p['id']:p for p in net['contacts']}
    # Trace actual energy and actuation dependencies, including a cascaded supply.
    roots=set()
    pending=[output] if output else list(m['order'])
    while pending:
        key=pending.pop()
        if key in roots:continue
        roots.add(key)
        source=net.get('feeds',{}).get(key)
        if source:pending.append(source)
        pending.extend(p['drive']for p in poles.values()
                       if p['owner']==key and p['drive'] in net['shapes'])
    topology={}
    for k in sorted(roots):
        topology[k]=[net.get('feeds',{}).get(k),_shape(net['shapes'][k],poles)]
    hardware=defaultdict(list)
    for p in poles.values():
        if p['owner'] in roots:
            hardware[p['relay']].append([p['owner'],p['kind'],p['id']])
    timing=[]
    groups=[]
    drivers={}
    for label,members in sorted(hardware.items()):
        dev=net['devices'][label]
        card=m['lib'][dev['code']]
        assignment=[dev['drive'],sorted(members)]
        groups.append(assignment)
        time_basis=card.get('time_basis','point')
        on,off=library.delay(card,True),library.delay(card,False)
        timing.append([assignment,off,on,time_basis])
        drivers[label]=dict(code=dev['code'],via=dev['drive'],uses=sorted(members),on_ms=on,off_ms=off,
            time_basis=time_basis,coil_ma=card['ma_typ'],ratings=[card.get(k) for k in
            ('umin','umax','lower_ma','upper_ma','min_signal_mv')])
    return dict(logic=digest(topology),groups=digest(sorted(groups,key=str)),time=digest(sorted(timing,key=str)),
                names=sorted(roots),terminals=sorted(hardware),drivers=drivers,
                feeds={k:topology[k][0] or '+24V' for k in sorted(roots)})


def _issue(kind,area,measure,ref=None,example=None):
    return dict(kind=kind,output=area,measure=list(measure),ref=ref,example=example,
                label='/'.join(v for v in (kind,area,ref)if v))


def observations(m,checked):
    """Compare events relative to the change, never the absolute simulation epoch."""
    items=[]
    grouped=defaultdict(list)
    for case in checked['waves']['issues']:
        if case['reason']=='transient':
            key=('startup'if case['phase']==0 else 'screen',case['output'])
            grouped[key].append(case)
    for (kind,area),cases in sorted(grouped.items()):
        lengths=[round((q['transitions'][-1][0]-q['transitions'][0][0])*1000) for q in cases]
        items.append(_issue(kind,area,[len(cases),max(lengths),sum(lengths)],example=cases[0]['case']))
    for area,count in sorted(checked['transfers'].get('failures_by',{}).items()):
        if area in m['functions']:
            trace=next((q['case']for q in checked['transfers']['issues']if q.get('output')==area),None)
            items.append(_issue('transfer',area,[count],example=trace))
    for rule in m['guards']:
        x=checked['continuity']['guards'][rule['ref']]
        if x['violations']:
            items.append(_issue('weld',rule['output'],[x['violations']],rule['ref']))
    high=checked.get('separation',{}).get('supply')
    if high and high['status'] in ('failed','open'):
        items.append(_bound_issue(m['supply'],high))
    for i in checked.get('separation',{}).get('issues',[]):
        if i['reason']=='separation':
            items.append(_issue('separation',i['output'],[i['minimum_us']-i['gap_us']],i['ref'],[i['start'],i['end']]))
    for rule in m['settle']:
        worst=checked['waves']['worst'][rule['output']]
        if worst and worst[0]>rule['max_ms']:
            items.append(_issue('deadline',rule['output'],[round((worst[0]-rule['max_ms'])*1000)],rule['ref'],worst[1]))
    load=checked['transfers'].get('switching',{})
    for why,count in sorted(load.get('counts',{}).items()):
        ref=load.get('peak',{})
        distance=max(0,-ref.get('reserve_ma',0)) if why=='overload' else 0
        items.append(_issue('switch_'+why,None,[count,distance],m['supply']['ref'],
                            [ref.get('start'),ref.get('end')]))
    for reason in sorted({a['reason'] for a in checked['dc']['issues']}):
        matches=[a for a in checked['dc']['issues']if a['reason']==reason]
        distances=[abs(a['actual']-a['limit'])for a in matches if isinstance(a['limit'],(int,float))]
        items.append(_issue('dc_'+reason,None,[checked['dc']['violations'],max(distances,default=0)],m['supply']['ref']))
    return items


def _better(new,previous):
    # A smaller count must not hide a worse measured excursion.
    return len(new)==len(previous) and all(a<=b for a,b in zip(new,previous)) and any(
        a<b for a,b in zip(new,previous))


def profiles(m,net):
    result={name:scope(m,net,name)for name in m['order']}
    power=scope(m,net,None)
    # Card aliases, article numbers and cabinet positions do not change DC behaviour.
    power['dc']=digest(sorted([[x['via'],x['uses'],x['coil_ma'],x['ratings']]
                              for x in power['drivers'].values()],key=str))
    result['*']=power
    return result


def _effective(info,kind):
    if kind=='weld':return [info['logic'],info['groups']]
    if kind.startswith('dc_'):return [info['logic'],info['groups'],info['dc']]
    if kind.startswith('switch_'):return [info['logic'],info['groups'],info['time'],info['dc']]
    return [info['logic'],info['time']]


def _changes(entry,current):
    """State what can affect the old failure before submitting the simulation."""
    old=entry.get('drivers',{})
    new=current.get('drivers',{})
    dc=entry['kind'].startswith(('dc_','switch_'))
    timing=not entry['kind'].startswith('dc_') and entry['kind']!='weld'
    fields=['via','uses']
    if timing:fields+=['on_ms','off_ms','time_basis']
    if dc:fields+=['coil_ma','ratings']
    changes=[]
    for name in sorted(set(old)|set(new)):
        before=old.get(name,{})
        after=new.get(name,{})
        diffs={k:[before.get(k),after.get(k)]for k in fields if before.get(k)!=after.get(k)}
        if diffs:
            changes.append(dict(relay=name,old=before.get('code'),new=after.get('code'),values=diffs))
    feeds=entry.get('feeds',{})
    result=dict(devices=changes,paths={k:[feeds.get(k),current.get('feeds',{}).get(k)]
                for k in sorted(set(feeds)|set(current.get('feeds',{})))
                if feeds.get(k)!=current.get('feeds',{}).get(k)})
    result['topology']=entry.get('topology')!=current['logic']
    return dict(previous=entry['case'],previous_key=entry.get('inputs'),label=entry['label'],area=current['names'],
                effect=result,previous_measure=entry['measure'])


def _bound_issue(supply,high):
    # A passing trial does not shrink an unresolved upper bound. Record both
    # measurements so a gap in the proof cannot look like zero excess.
    peak=(high.get('experiment')or {}).get('power',{}).get('peak',{})
    observed=max(0,round(peak.get('ma',0)-high['limit_ma'],6))
    gap=max(0,round(high['upper_ma']-high['limit_ma'],6))
    issue=_issue('switch_skew',None,[int(high['status']=='failed'),observed,gap],
                supply['ref'],[peak.get('start'),peak.get('end')])
    issue.update(bound_status=high['status'],observed_ma=peak.get('ma'),limit_ma=high['limit_ma'],
                 upper_ma=high['upper_ma'])
    return issue


def context(m,rows):
    # Classifications and criteria count. Branch order, seed and cost priorities do not.
    return digest([{k:q['check']for k,q in m['active'].items()},
                   [q['inputs'] for q in rows],m['expected_order'],m['options']['transition_limit']])


class Policy:
    def __init__(self,condition,prior=None):
        self.condition=condition
        self.records=[]
        self.stats={}
        self.cut=[]
        self.archive={}
        if prior and prior.get('context')==condition:
            # Keep successful implementations too. A failed sibling with the same
            # logical structure must never stop retrieval of a verified solution.
            self.archive.update(prior.get('tested',{}))
            for item in prior.get('observations',[]):
                self._learn(item)

    def _learn(self,entry):
        key=(entry['label'],entry['principle'])
        existing=self.stats.get(key)
        if existing and entry['fingerprint'] in existing['tested']:
            return
        if existing is None:
            entry=dict(entry,improved=False,streak=1)
            self.stats[key]=dict(streak=1,best=entry,latest=entry,tested={entry['fingerprint']:entry})
        else:
            improved=_better(entry['measure'],existing['best']['measure'])
            # An improved but still failing design starts a new observation sequence.
            streak=1 if improved else existing['streak']+1
            entry=dict(entry,improved=improved,streak=streak)
            if improved:existing['best']=entry
            existing.update(streak=streak,latest=entry)
            existing['tested'][entry['fingerprint']]=entry
        self.records.append(entry)
        return entry

    @staticmethod
    def principle(info,kind):
        # Different assignment of common armatures changes the failure model
        # for mechanical faults. DC grouping also changes the number of coils.
        return digest([info['logic'],info['groups'] if kind=='weld' or kind.startswith(('dc_','switch_')) else None])

    def screen(self,case,data,known=False):
        changes=[]
        switched=[]
        for (label,family),record in self.stats.items():
            old=record['latest']
            t=data[old['output'] or '*']
            kind=old['kind']
            signature=digest(_effective(t,kind))
            principal=self.principle(t,kind)
            if principal!=family:
                switched.append(dict(_changes(old,t),action='replace_principle'))
                continue
            earlier=record['tested'].get(signature)
            reason='same_cause' if earlier else 'two_failures' if record['streak']>=2 else None
            if reason:
                evidence=earlier or old
                stop=dict(reason=reason,previous=evidence['case'],label=label,
                          previous_key=evidence.get('inputs'),
                          streak=record['streak'],best=record['best']['measure'],
                          output=old['output'],area=t['names'],attempts=[e['case'] for e in list(record['tested'].values())[-2:]])
                if not known:
                    self.cut.append(dict(case=case['id'],**stop))
                    return dict(action='stop',**stop)
                changes.append(dict(action='reuse',label=label,previous=evidence['case']))
            else:
                desc=_changes(old,t)
                changed='hardware' if kind.startswith('dc_') or (kind.startswith('switch_') and
                    any('coil_ma' in x['values'] or 'ratings' in x['values'] for x in desc['effect']['devices'])) else 'timing'
                changes.append(dict(desc,action=changed))
        if known:return dict(action='reuse',previous=self.archive.get(case['inputs']),checks=changes[:8])
        if changes or switched:return dict(action='retry',checks=(changes+switched)[:16])
        return dict(action='first')

    def observe(self,case,data,issues):
        lessons=[]
        if 'inputs' in case:self.archive[case['inputs']]=case['id']
        for issue in issues:
            key=issue['output'] or '*'
            item=data[key]
            label=issue['kind']
            result=self._learn(dict(issue,case=case['id'],schema=case['schema'],inputs=case.get('inputs'),
                    fingerprint=digest(_effective(item,label)),principle=self.principle(item,label),
                    drivers=item.get('drivers',{}),feeds=item.get('feeds',{}),topology=item['logic']))
            if result:
                lessons.append({k:result[k] for k in ('label','measure','improved','streak','example')})
        return lessons

    def summary(self):
        return dict(context=self.condition,observations=self.records,stopped=self.cut,tested=self.archive,
                    changes_required=sum(v['streak']>=2 for v in self.stats.values()))
