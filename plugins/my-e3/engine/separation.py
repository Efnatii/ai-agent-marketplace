"""Conservative break/make windows derived from the assigned contact network.

An input changes at most once within [0, skew]. A given drive can have
several contacts but one armature. For a stage with a guaranteed single edge
per child the series (AND) rise follows the last make and the fall follows
the first break. Parallel paths have the reverse rule. An unchanged AND that
must stay open needs a break before the last make. An unchanged OR that
must stay closed needs a make before the last break. Carry internal margins
through parent stages. The calculation is sufficient, not necessary.
"""
from __future__ import annotations
from . import waves,transfers

# row = before, after, earliest edge (us), latest edge, first ID, last ID.
_FIXED=((False,False,0,0,None,None),(True,True,0,0,None,None))


def _extreme(items,fn):
    low=fn(items,key=lambda e:e[2])
    high=fn(items,key=lambda e:e[3])
    return (low[2],high[3],low[4],high[5])


def _gate(node,states,risks):
    if isinstance(node,str):
        return states[node]
    kids=[_gate(x,states,risks) for x in node[1:]]
    series=node[0]=='&'
    static=not series
    if any(k[0]==k[1]==static for k in kids):
        return _FIXED[static]
    rising=[k for k in kids if not k[0] and k[1]]
    falling=[k for k in kids if k[0] and not k[1]]
    if not rising and not falling:
        return _FIXED[series]
    if not falling:
        return False,True,*_extreme(rising,max if series else min)
    if not rising:
        return True,False,*_extreme(falling,min if series else max)
    if series:
        # An interrupted chain must not acquire a conducting interval.
        first,last=_extreme(falling,min),_extreme(rising,max)
    else:
        # A live parallel path must not lose continuity.
        first,last=_extreme(rising,min),_extreme(falling,max)
    risks.append((last[0]-first[1],node[0],first[3],last[2],first[1],last[0]))
    return _FIXED[static]


def _window(m,net,extra):
    actual=waves.delays(m,net)
    upper={name for name,dev in net['devices'].items()if m['lib'][dev['code']].get('time_basis')=='upper'}
    return {name:[(1 if name in upper else max(1,min(limits)-extra),max(limits)+extra)
                  for limits in pair] for name,pair in actual.items()}


def _transition(net,m,before,after,windows,skew,contacts):
    states={}
    signals={}
    combined={}
    for name,a in before.items():
        b=after[name]
        signals[name]=(a,b,0,skew,name,name) if a!=b else _FIXED[a]
    for name in m['order']:
        parent=net.get('feeds',{}).get(name)
        risks=list(combined[parent]) if parent else []
        inherited=set()
        for pole in contacts[name]:
            src=pole['drive']
            if src in combined and src not in inherited:
                risks.extend(combined[src])
                inherited.add(src)
            a,b,low,high,_,_=signals[src]
            contact=pole['id']
            invert=pole['kind']=='nc'
            if a==b:
                states[contact]=_FIXED[a^invert]
            else:
                first,last=windows[pole['relay']][int(b)]
                states[contact]=(a^invert,b^invert,low+first,high+last,contact,contact)
        circuit=net['shapes'][name]
        if parent:
            circuit=('&','Y.'+parent,circuit)
        out=_gate(circuit,states,risks)
        signals[name]=out
        states['Y.'+name]=out
        combined[name]=tuple(dict.fromkeys(risks))
    return signals,combined


def evaluate(m,net,rows,skew_us=0,tolerance_us=0,limit=None):
    """Bounded sweep over different admissible steady input words only."""
    contacts={key:[] for key in m['order']}
    for pole in net['contacts']:
        contacts[pole['owner']].append(pole)
    windows=_window(m,net,tolerance_us)
    n=len(rows)
    target=n*(n-1)
    budget=target if limit is None else min(target,limit)
    stats={key:dict(tests=0,comparisons=0,worst=None,nonpositive=0,strictly_negative=0,
                    latest_us=None) for key in m['order']}
    examples={}
    checked=0
    for i,left in enumerate(rows):
        if checked>=budget:break
        for j,right in enumerate(rows):
            if checked>=budget:break
            if i==j:continue
            signals,groups=_transition(net,m,left['inputs'],right['inputs'],windows,skew_us,contacts)
            checked+=1
            for name in m['order']:
                a,b,lo,hi,_,_=signals[name]
                if a!=left['expected'][name] or b!=right['expected'][name]:
                    raise ValueError('Границы пути не совпадают с состоянием '+name)
                item=stats[name]
                item['tests']+=1
                if a!=b:
                    item['latest_us']=max(item['latest_us'] or 0,hi)
                for gap,op,first,last,fmax,lmin in groups[name]:
                    item['comparisons']+=1
                    if gap<=0:item['nonpositive']+=1
                    if gap<0:item['strictly_negative']+=1
                    example=dict(gap_us=gap,gate=op,first=first,last=last,
                                 latest_first_us=fmax,earliest_last_us=lmin,start=i,end=j,output=name)
                    worst=item['worst']
                    if worst is None or worst['gap_us']>gap:
                        item['worst']=example
                    key=(name,first,last)
                    if key not in examples or examples[key]['gap_us']>gap:
                        examples[key]=example
    return dict(skew_us=skew_us,tolerance_us=tolerance_us,total=target,checked=checked,complete=checked==target,
                outputs=stats,comparisons=len(examples),
                edges=sorted(examples.values(),key=lambda x:(x['gap_us'],x['output'],x['first'],x['last'])))


def observe(m,net,rows,period,start,end,adjust,skews=None):
    """Replay one hypothesis from a clean initial state in both engines.

    adjust is a map of relay ID to (change in release, change in operate) in ticks.
    skews only change the external input events. All changes are local to one run.
    """
    if start==end or min(start,end)<0 or max(start,end)>=len(rows):
        raise ValueError('Нужны две разные разрешённые строки')
    left=rows[start]
    right=rows[end]
    a,b=left['inputs'],right['inputs']
    clock={}
    for dev,card in net['devices'].items():
        item=m['lib'][card['code']]
        baseline=[round(item[tag]*waves.TICKS) for tag in ('release_typ_ms','operate_typ_ms')]
        tuned=[t+delta for t,delta in zip(baseline,adjust.get(dev,[0,0]),strict=True)]
        if min(tuned)<1:
            raise ValueError('Нужна положительная результирующая задержка')
        clock[dev]=tuned
    if set(adjust)-clock.keys():
        raise ValueError('Нет такой катушки в варианте')
    extras=skews or {}
    if set(extras)-a.keys():
        raise ValueError('Нет такого внешнего входа')
    changes={}
    for name,value in b.items():
        lag=extras.get(name,0)
        if lag<0 or lag and a[name]==value:
            raise ValueError('Смещение допустимо только для изменяемого входа')
        if a[name]!=value:
            changes.setdefault(lag,{})[name]=value
    period=max(period,sum(max(u)for u in clock.values())+max(changes,default=0)+waves.TICKS)
    scene=[(0,a,True)]
    state=dict(a)
    for lag,deltas in sorted(changes.items()):
        state=state|deltas
        scene.append((period+lag,state,True))
    scene.append((period*2,b,False))
    theory=waves.analytical(m,net,scene,clock)
    direct=waves.simulate(m,net,scene,clock)
    before=[key for key in m['order']if waves._value(direct['Y.'+key],period)!=left['expected'][key]]
    after=[key for key in m['order']if waves._value(direct['Y.'+key],period*2)!=right['expected'][key]]
    log={k:transfers._edges(values,period)for k,values in direct.items()}
    gaps=[]
    for name in m['order']:
        seq=log['Y.'+name]
        expected=int(left['expected'][name]!=right['expected'][name])
        for index in range(expected,len(seq)-1,2):
            first,level=seq[index]
            last=seq[index+1][0]
            gaps.append(dict(output=name,bit=int(level),begin_us=first,end_us=last,width_us=last-first))
    # Use simulated rather than requested output states at each instant.
    points=transfers.switched.Samples(m,net)
    changes_at=sorted({0,*changes,*(t for values in log.values() for t,_ in values)})
    ext=dict(a)
    for stamp in changes_at:
        ext.update(changes.get(stamp,{}))
        at=period+stamp+1
        positions={k:waves._value(direct[k],at) for k in net['devices']}
        outputs={k:waves._value(direct['Y.'+k],at) for k in m['order']}
        points.independent(ext,outputs,positions,(0,start,end,0),stamp)
    power,_=points.check()
    sample={k:power[k]for k in ('ok','issues','frames','peak','points','peak_error')}
    sample['profile']=power['curves'][0]['points']
    return dict(start=start,end=end,adjust=adjust,skews=extras,match=theory==direct and not before and not after,
                power=sample,
                unexpected_start=before,unexpected_end=after,pulses=gaps,events=waves.event_list(log),
                inputs=[[lag,delta]for lag,delta in sorted(changes.items())])


def find_witness(m,net,rows,period,edge,step=1):
    """Look for an actual counterexample. A missing proof alone is not a failure trace."""
    i,j=edge['start'],edge['end']
    owners={c['id']:c for c in net['contacts']}
    for side,direction in (('first',step),('last',-step)):
        pole=owners[edge[side]]
        dev=pole['relay']
        source=pole['drive']
        signal=rows[j]['inputs']|rows[j]['expected']
        bit=int(signal[source])
        delta=[0,0]
        delta[bit]=direction
        nominal=m['lib'][net['devices'][dev]['code']]['operate_typ_ms'if bit else 'release_typ_ms']
        if round(nominal*waves.TICKS)+direction<=0:continue
        replay=observe(m,net,rows,period,i,j,{dev:delta})
        if not replay['match'] or any(p['output']==edge['output'] for p in replay['pulses']):
            return replay
    return None


def probe_edges(m,net,rows,period,profile,required):
    """Replay an adversarial point for each distinct limiting contact pair.

    One shared armature has one delay. A pair of derived edges need not attain
    both analytical extrema together. In that case show what the replay actually
    reached, never add the unattained extremum to the evidence.
    """
    contacts={c['id']:c for c in net['contacts']}
    intervals=waves.delays(m,net)
    spread=profile['tolerance_us']
    skew=profile['skew_us']
    invalid=sorted(k for k,v in intervals.items() if min(min(t)for t in v)<=spread)
    summary=dict(tested=0,invalid=invalid,records=[],errors=[],pulses=0)
    if invalid:
        return summary
    for num,edge in enumerate(profile['edges']):
        name=edge['output']
        if name not in required:continue
        i,j=edge['start'],edge['end']
        before=rows[i]['inputs']
        target=rows[j]['inputs']|rows[j]['expected']
        adjust={}
        shifts={}
        devices=[]
        seen=set()
        for side,sign in (('first',1),('last',-1)):
            p=contacts[edge[side]]
            source=p['drive']
            dev=p['relay']
            devices.append(dev)
            direction=int(target[source])
            if (dev,direction) in seen:continue
            seen.add((dev,direction))
            card=m['lib'][net['devices'][dev]['code']]
            mid=round(card['operate_typ_ms'if direction else 'release_typ_ms']*waves.TICKS)
            limits=intervals[dev][direction]
            bound=(max(limits) if sign>0 else min(limits))+sign*spread
            if sign<0 and card.get('time_basis')=='upper':
                bound=1
            adjust.setdefault(dev,[0,0])[direction]=bound-mid
            if skew and sign>0 and source in before and target[source]!=before[source]:
                shifts[source]=skew
        exp=observe(m,net,rows,period,i,j,adjust,shifts)
        times=[[round(ms*waves.TICKS)for ms,tag,_ in exp['events'] if tag==d]for d in devices]
        observed=times[1][0]-times[0][0] if all(len(x)==1 for x in times) else None
        pulses=[p for p in exp['pulses'] if p['output']==name]
        worst=profile['outputs'][name]['worst']
        verdict='sample'
        if not exp['match']:
            verdict='drift'
        elif worst and worst['gap_us']>=0 and pulses:
            verdict='contradiction'
        elif pulses:
            verdict='pulse'
        if verdict in ('drift','contradiction'):
            summary['errors'].append(num)
        summary['tested']+=1
        summary['pulses']+=len(pulses)
        summary['records'].append(dict(index=num,output=name,gap_us=observed,verdict=verdict,
                                       samples=times,devices=devices,experiment=exp))
    return summary


def supply_guard(m,net,rows,period,probes):
    """Bound simultaneous demand and seek a concrete overload if the bound fails.

    A passive DC network cannot exceed the sum obtained by putting every load
    directly across the source. Including the common line resistance gives a
    second conservative limit. No mutual exclusion is assumed during skew.
    """
    from math import fsum
    cfg=m['supply']
    spec=cfg.get('r_minus_pct',0)
    skew=max([x['skew_us'] for x in m.get('separation',[])]+[0])
    scatter=max([x['tolerance_us']for x in m.get('separation',[])]+[0])
    coils=fsum(m['lib'][k['code']]['ma_typ']for k in net['devices'].values())
    loads=fsum(x['load_ma']for x in m['functions'].values())
    ma=(coils+loads)/(1.-spec/100.)
    limit=cfg['limit_ma']
    upper=ma/(1.+cfg['feed_mohm']*ma/(1000.*cfg['mv']))
    required=bool(skew or scatter or spec)
    state='bounded' if upper<=limit+1.e-7 else ('open' if required else 'nominal')
    detail=dict(status=state,required=required,coil_ma=round(coils,6),loads_ma=round(loads,6),
                drop_pct=spec,skew_us=skew,tolerance_us=scatter,limit_ma=limit,
                direct_ma=round(ma,6),upper_ma=round(upper,6),reserve_ma=round(limit-upper,6),
                tests=0,probe_peak_ma=None,probe_issues=[],experiment=None)
    for key,suite in probes.items():
        for test in suite['records']:
            exp=test['experiment']
            sample=exp['power']
            detail['tests']+=1
            detail['probe_peak_ma']=max(detail['probe_peak_ma'] or 0,sample['peak']['ma'])
            if not sample['ok']:
                detail['status']='failed'
                detail['probe_issues'].append(dict(profile=key,index=test['index'],issue=sample['issues'][0]))
                if detail['experiment'] is None:
                    detail['experiment']=exp
    if detail['status']!='open' or not skew:
        return detail
    # First let all rising command inputs become live. Fall the others later.
    # The observed contact positions at t=0 are still those of the old word.
    # Choose the largest load for each start, then replay it with both engines.
    from . import dc,continuity
    weights={k:fsum(m['lib'][d['code']]['ma_typ'] for d in net['devices'].values() if d['drive']==k)
             for k in m['inputs']}
    tree=continuity.groups(net)
    worst=0
    candidate=None
    for i,first in enumerate(rows):
        a=first['inputs']
        initial=continuity.snapshot(net,m['order'],tree,a)
        k=max((j for j in range(len(rows)) if i!=j),
              key=lambda j:sum(weights[n] for n,v in rows[j]['inputs'].items() if v and not a[n]),default=None)
        if k is None:continue
        target=rows[k]['inputs']
        union={n:a[n] or target[n] for n in a}
        answer=dc.reduce_network(m,net,union,initial['positions'])
        if answer['total']>worst:
            worst=answer['total']
            candidate=(i,k,{n:skew for n,v in a.items()if v and not target[n]})
    if candidate:
        exp=observe(m,net,rows,period,*candidate[:2],{},candidate[2])
        detail['experiment']=exp
        detail['tests']+=1
        if not exp['power']['ok'] or not exp['match']:
            detail['status']='failed'
    return detail


def audit(m,net,rows,checks):
    """Keep nominal sensitivity distinct from required margins and from observed pulses."""
    tr=checks['transfers']
    if tr['state']!='complete' or not checks['pins']['ok'] or not checks['continuity']['ok']:
        return dict(ok=True,complete=False,profiles={},rules={},issues=[],witnesses=[],
                    reason='transfer_first')
    settings={(0,0)}
    for rule in m.get('separation',[]):
        settings.add((rule['skew_us'],rule['tolerance_us']))
    profiles={f'{s}:{t}':evaluate(m,net,rows,s,t) for s,t in sorted(settings)}
    critical=[k for k in m['order'] if m['functions'][k]['role']!='alarm']
    risks=[v for v in profiles['0:0']['edges'] if v['gap_us']<=0 and v['output'] in critical]
    witnesses=[]
    period=round(checks['waves']['switch_ms']*waves.TICKS)
    issues=[]
    for edge in risks[:32]:
        if len(witnesses)>=8:break
        result=find_witness(m,net,rows,period,edge)
        if result:
            witnesses.append(dict(edge=edge,experiment=result))
            if not result['match']:
                issues.append(dict(reason='separation_drift',output=edge['output']))
    probes={}
    for key,profile in profiles.items():
        needed={o for r in m.get('separation',[])
                if key==f"{r['skew_us']}:{r['tolerance_us']}" for o in r['outputs']}
        if needed:
            probes[key]=probe_edges(m,net,rows,period,profile,needed)
            for number in probes[key]['errors']:
                edge=profile['edges'][number]
                issues.append(dict(reason='separation_drift',profile=key,output=edge['output'],index=number))
    rules={}
    for rule in m.get('separation',[]):
        profile=f"{rule['skew_us']}:{rule['tolerance_us']}"
        check=profiles[profile]
        worst={k:check['outputs'][k]['worst']for k in rule['outputs']}
        untested=[k for k,v in worst.items()if v is None]
        losses=[k for k,v in worst.items() if v and v['gap_us']<rule['minimum_us']]
        tested=probes[profile]
        invalid=tested['invalid']
        if invalid:
            issues.append(dict(reason='invalid_tolerance',ref=rule['ref'],profile=profile,devices=invalid))
        probes_for_rule=[x for x in tested['records'] if x['output'] in rule['outputs']]
        drift=any(x['verdict'] in ('drift','contradiction') for x in probes_for_rule)
        rules[rule['ref']]=dict(profile=profile,minimum_us=rule['minimum_us'],checked=check['checked'],
                               worst=worst,untested=untested,losses=losses,invalid=invalid,
                               probes=len(probes_for_rule),pulses=sum(x['verdict']=='pulse'for x in probes_for_rule),drift=drift)
        for name in losses:
            hit=worst[name]
            issues.append(dict(reason='separation',ref=rule['ref'],minimum_us=rule['minimum_us'],
                               profile=profile,**hit))
    guard=supply_guard(m,net,rows,period,probes)
    if guard['status']=='failed':
        e=guard['experiment']
        issues.append(dict(reason='supply_overlap',ref=m['supply']['ref'],start=e['start'],end=e['end'],
                           peak=e['power']['peak'],limit=m['supply']['limit_ma']))
    return dict(complete=True,ok=not issues,profiles=profiles,rules=rules,issues=issues,supply=guard,
                critical=critical,nominal_risks=len(risks),witnesses=witnesses,probes=probes)
