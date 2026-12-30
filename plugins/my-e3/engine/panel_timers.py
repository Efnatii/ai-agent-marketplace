"""Compare declared timer configurations and actual signals at their inputs.

Neither a changed catalogue part nor an observed nominal setting replaces the
independent requirements. Only pairs on a direct hold -> on-delay are eligible.
"""
from collections import Counter, defaultdict
from . import formula as F
from .panel_wired import Compiled


def pairs(model,cells):
    for a,b in model.get('arcs',[]):
        if a not in cells or b not in cells:continue
        x,y=cells[a],cells[b]
        if x['kind']!='hold' or not x['ms'] or y['kind']!='ton':continue
        if F.parse(model['logic'][b]['expr'])==a:yield a,b


def choose(model, plans, catalogue):
    """Keep a single sender for all of its receivers at fixed user timings.

    For a fixed sender the receivers have no shared part. Each can therefore be
    chosen independently. The largest guaranteed lower bound across weakest
    receivers is only a tie breaker, never a relaxation of an explicit choice.
    """
    cells={c['signal']:c for c in plans}
    groups=defaultdict(list);eligible=defaultdict(list)
    for a,b in pairs(model,cells):groups[a].append(b)
    for t in catalogue:
        if t['eligible']:eligible[t['signal']].append(t)
    rows=[]
    def rank(x,ok):
        return (not ok,not x['confirmed'],not x['explicit'],x['upper'],x['article'],x['device'])
    for a,sinks in sorted(groups.items()):
        alternatives=[]
        options=[]
        for x in eligible[a]:
            picks=[]
            for b in sorted(set(sinks)):
                pool=[]
                for y in eligible[b]:
                    need=max(y['upper'],y['minimum'])
                    reserve=round(x['lower']-need,6)
                    duration_ok=x['lower']>y['upper'] and x['lower']>=y['minimum']
                    mode_ok=not (x['interface']['mismatch'] or y['interface']['mismatch'])
                    fits=duration_ok and mode_ok
                    row=dict(source=a,sink=b,sender=x['device'],receiver=y['device'],
                             source_ms=x['nominal'],sink_ms=y['nominal'],minimum_ms=x['lower'],
                             maximum_ms=y['upper'],trigger_min_ms=y['minimum'],margin_ms=reserve,
                             documented=bool(x['confirmed']and y['confirmed']),fits=fits,chosen=False,
                             duration_ok=duration_ok,mode_ok=mode_ok)
                    alternatives.append(row)
                    pool.append((rank(y,fits),y,row))
                if pool:
                    _,target,edge=min(pool,key=lambda z:z[0])
                    picks.append((target,edge))
            if len(picks)!=len(set(sinks)):continue
            all_good=all(t['fits'] for _,t in picks)
            documented=all(t['documented'] for _,t in picks)
            worst=min(t['margin_ms']for _,t in picks)
            score=(not all_good,not documented,-sum(int(y['explicit'])for y,_ in picks)-int(x['explicit']),
                   -worst,x['article'],x['device'])
            options.append((score,x,picks))
        best=min(options,key=lambda q:q[0]) if options else None
        replaced=[]
        if best and not best[0][0]:
            for unit in [best[1],*(y for y,_ in best[2])]:
                cell=cells[unit['signal']]
                if cell['device'] is not unit:
                    replaced.append(dict(signal=unit['signal'],old=cell['device']['device'] if cell['device'] else None,
                                         new=unit['device']))
                    if cell['device']:cell['device']['chosen']=False
                    cell['device']=unit
                    unit['chosen']=True
        chosen={k:q['device']['device']for k,q in cells.items() if q['device']}
        for q in alternatives:q['chosen']=chosen.get(a)==q['sender'] and chosen.get(q['sink'])==q['receiver']
        selected=[v for v in alternatives if v['chosen']]
        covered=bool(best and not best[0][0])
        rows.append(dict(source=a,sinks=sorted(set(sinks)),checked=len(alternatives),viable_senders=sum(not o[0][0] for o in options),
                    changed=replaced,compatible=covered if best else None,minimum_ms=min((v['margin_ms']for v in selected),default=None),
                    documented=covered and all(v['documented']for v in selected),
                    refs=sorted({r for k in [a,*sinks]for r in cells[k]['refs']}),
                    options=alternatives,scope='Уставки и тип функции фиксированы. Проверка полного импульса учитывает допуски обеих ступеней и минимальную длительность на входе. Отмена и повторный пуск проверяются отдельно.'))
    return rows


def signal_limits(device,start,end,duration,low,switched,uncertain):
    """Classify an actual SET window for the current or a proposed receiver."""
    need=device['minimum']
    rearm=device['reset_min']
    short=duration<need
    boundary=start==0 or end is None
    if not switched:high='no_pickup'
    elif short and boundary:high='partial'
    elif short:high='too_short'
    else:high='sufficient'
    new=low is not None and switched
    pause=('first'if low is None else 'no_pickup'if not switched else
           'unspecified'if rearm is None else 'too_short'if low<rearm else 'sufficient')
    status='violation' if 'too_short' in (high,pause) else (
        'unobserved' if not switched else 'partial' if high=='partial' or new and rearm is None else 'inside')
    return dict(required_ms=need,rearm_ms=rearm,high=high,low=pause,status='uncertain' if uncertain else status)


def pulse_intervals(model,data):
    """Measure effective SET, including supply, blocking and the actual contacts.

    A too-short input that the timer correctly filtered is not a failed demand.
    First or truncated intervals are lower bounds. They cannot prove a violation.
    """
    cells={c['signal']:c for c in data.get('cell_plan',()) if c['ms'] and c['device']}
    if not cells:return []
    actual=Compiled(model,data)
    result=[]
    for case in data.get('scenarios',()):
        spans=defaultdict(list);state=defaultdict(bool)
        active={};released={};output=set()
        for point in case['trace']:
            t=point['t'];delta=point['delta']
            state.update(delta)
            for name,cell in cells.items():
                if name not in actual.rows:continue
                if t and name not in delta and actual.depends[name].isdisjoint(delta):continue
                high=actual.conduct(name,'SET',state)
                if high and name not in active:
                    active[name]=(t,released.get(name))
                if name in active and delta.get(name)==1:output.add(name)
                if not high and name in active:
                    start,last=active.pop(name)
                    spans[name].append((start,t,last,name in output))
                    released[name]=t
                    output.discard(name)
        for name,(start,last)in active.items():
            spans[name].append((start,None,last,name in output))
        for name,windows in spans.items():
            cell=cells[name];device=cell['device']
            for start,end,last,switched in windows:
                # Only a new ON transition justifies claiming the hardware
                # successfully started. With off-delay, that is the pickup.
                duration=(case['duration']if end is None else end)-start
                low=start-last if last is not None else None
                states=signal_limits(device,start,end,duration,low,switched,
                                     case.get('uncertain')or not case.get('equivalents',False))
                result.append(dict(signal=name,case=case['id'],article=device['article'],begin=start,end=end,
                  ms=duration,low_ms=low,picked_up=switched,confirmed=device['confirmed'],refs=cell['refs'],**states))
    return result


def inputs(model,pack):
    from .panel_timerports import assess
    runs=pulse_intervals(model,pack)
    details=assess(model,pack,runs)
    grouped=defaultdict(list)
    for x in runs:grouped[x['signal']].append(x)
    rows=[]
    for c in pack.get('cell_plan',()):
        if not c['ms']:continue
        n=c['signal'];d=c['device']or{}
        records=grouped[n]
        use=[x for x in records if x['picked_up']and x['status']!='uncertain']
        starts=[q for q in use if q['begin']>0 and q['end']is not None]
        gaps=[q for q in use if q['low_ms'] is not None and not q.get('power_cycle')]
        bad=[x for x in use if x['status']=='violation']
        rows.append(dict(signal=n,article=d.get('article'),starts=len(use),complete=len(starts),repeated=len(gaps),
                 shortest=min((q['ms']for q in starts),default=None),required=d.get('minimum'),
                 low=min((q['low_ms']for q in gaps),default=None),rearm=d.get('reset_min'),
                 status=dict(Counter(z['status']for z in records)),failed=len(bad),
                 first=bad[0]if bad else None,refs=c['refs'],model_only=True,interface=d.get('interface'),
                 interface_events=sum(t['signal']==n for t in details)))
    return dict(timer_inputs=runs,timer_limits=rows,timer_port_events=details)
