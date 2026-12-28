"""Pairwise time windows on the common system clock, including driven actuators."""
from __future__ import annotations

from . import timer
from .common import ensure

def _combine(case,channels,phase,side):
    # The drive clock starts on the first rising edge of its assigned output.
    origins=case['calculated' if side=='plan' else 'observed']
    values={k:(v,v,None,None) for k,v in origins.items()}
    for key,r in channels.items():
        source='Y.'+key
        if source not in origins:
            continue
        limits=r['selected']['cases'][phase][side]
        clock=origins[source]
        for idx,label in enumerate(timer.NAMES[1:],1):
            a,b=limits[0][idx]
            values[key+'.'+label]=(clock+a,clock+b,key,idx)
    return values


def _bounds(row,addr,start,end,channels,phase,side):
    a,b=row[start],row[end]
    # Events in the same actuator share a delay. Do not subtract unrelated extremes.
    if a[2] is not None and a[2]==b[2]:
        return channels[a[2]]['selected']['cases'][phase][side][a[3]][b[3]]
    return round(b[0]-a[1],6),round(b[1]-a[0],6)


def joint(waves,timing,phase=0):
    """Only pair events in the same start, crossing independent corner ranges.

    Each bound is recovered twice. Simulation times originate in the SimPy
    histories and drive trials. Millisecond bounds are never acceptance limits.
    """
    keys=sorted(k for k,v in timing.items() if v['ok'])
    labels=list(waves['labels'])+[k+'.'+n for k in keys for n in timer.NAMES[1:]]
    channels={k:timing[k] for k in keys}
    matrix=[[None for _ in labels]for _ in labels]
    positions={k:i for i,k in enumerate(labels)}
    paired={k:0 for k in keys}
    failures=[]
    for idx,case in enumerate(waves['cases']):
        x=_combine(case,channels,phase,'plan')
        y=_combine(case,channels,phase,'observed')
        for n in keys:
            if 'Y.'+n in y:
                paired[n]+=1
        if set(x)!=set(y):
            failures.append(dict(reason='unmatched_events',case=idx,keys=sorted(set(x)^set(y))))
        seen=sorted(x.keys() & y.keys())
        for a in seen:
            i=positions[a]
            for b in seen:
                j=positions[b]
                # Existing power-to-power bounds were calculated directly over all cases.
                if x[a][2] is None and x[b][2] is None:
                    continue
                l,h=_bounds(x,idx,a,b,channels,phase,'plan')
                p,q=_bounds(y,idx,a,b,channels,phase,'observed')
                ok=p>=l-1.e-8 and q<=h+1.e-8
                if not ok and len(failures)<48:
                    failures.append(dict(reason='pair_escape',case=idx,start=a,end=b,predicted=[l,h],observed=[p,q]))
                cell=matrix[i][j]
                if cell is None:
                    matrix[i][j]=dict(predicted=[l,h],observed=[p,q],extremes=[idx,idx],count=1,ok=ok)
                else:
                    cell['predicted'][0]=min(cell['predicted'][0],l)
                    cell['predicted'][1]=max(cell['predicted'][1],h)
                    if p<cell['observed'][0]:
                        cell['observed'][0],cell['extremes'][0]=p,idx
                    if q>cell['observed'][1]:
                        cell['observed'][1],cell['extremes'][1]=q,idx
                    cell['count']+=1
                    cell['ok'] &= ok
    for key,count in paired.items():
        if not count:
            failures.append(dict(reason='missing_trigger',output=key,ref=timing[key]['ref']))
    for i,row in enumerate(waves['matrix']):
        for j,cell in enumerate(row):
            matrix[i][j]=cell
            if cell and not cell['ok'] and len(failures)<48:
                failures.append(dict(reason='wave_drift',start=labels[i],end=labels[j]))
    return dict(labels=labels,matrix=matrix,starts=paired,issues=failures,ok=not failures,
                mode=timer.MODES[phase],unresolved=sorted(set(timing)-set(channels)),
                scope='Первое включение. Окно привода отсчитывается от его команды. '
                      'Сравнение внутри каждого пуска. Независимые разбросы разных приводов.')


def band(spec,settings):
    from . import comparator
    criteria={**spec,**settings}
    result=comparator.analogue(criteria)
    return dict(result,ref=spec['ref'],criteria=criteria)


def timer_run(c,opt,*,direct=False):
    c=timer.check_time(c)
    # One shared pool allows reprioritizing and narrowing without another simulation.
    return timer.all_timing(c,batch=not direct)


def select_timer(spec,opts,pool):
    c=timer.check_time(spec['limits'])
    option=opts or dict(policies=list(timer.POLICY),ms=c['setting_ms'],priority=[0,1],objective='margin')
    winner,tested,accepted=timer.choose_time(pool,dict(timer=option))
    listed=[x for x in pool if x['policy'] in option['policies'] and x['stop_first'] in option['priority']
            and option['ms'][0]<=x['d']<=option['ms'][1]]
    best=winner or max(listed,key=lambda x:(x['margin'],x['key']))
    review=timer.review(c,best['policy'],best['stop_first'],best['d'],True)
    ensure(all(review[k]==best[k] for k in ('key','ok','cause','margin','mask')),'Групповой расчёт расходится с повтором сценария')
    return dict(ok=bool(winner),examined=tested,passed=accepted,selected=review,ref=spec['ref'],settings=option)
