"""Ordered transition checks after the cheap screening and before selection."""
from __future__ import annotations
from collections import Counter
from . import waves,switched

def pair_table(outputs,calc,sim):
    names=['ΔX']+[f'{k}{suffix}' for k in outputs for suffix in ('↑','↓')]
    result=[]
    for a in names:
        row=[]
        for b in names:
            u=calc.get((a,b))
            v=sim.get((a,b))
            if not u and not v:
                row.append(None)
            else:
                row.append(dict(predicted=[x/waves.TICKS for x in u[:2]] if u else None,
                                observed=[x/waves.TICKS for x in v[:2]] if v else None,
                                extremes=v[3:] if v else None,count=v[2]if v else 0,ok=bool(u and v and u[:3]==v[:3])))
        result.append(row)
    return dict(labels=names,matrix=result,mode='transfer')


def _edges(seq,t):
    return [(x-t,bool(y))for x,y in seq if t<=x<t*2]


def _times(events):
    times={'ΔX':0}
    for key,record in events.items():
        for t,bit in record:
            times.setdefault(key+('↑'if bit else '↓'),t)
    return times


def _display(record):
    return [[t/waves.TICKS,int(v)] for t,v in record]


def admission(m,net,rows,pre):
    conditions=[pre[k]['ok']for k in ('pins','continuity','dc','waves')]
    n=len(rows)
    corners=list(waves.corners(m,net))
    pairs=n*(n-1)
    expected=pairs*len(corners)
    # A previously rejected candidate does not consume a full campaign.
    return dict(required=expected,enabled=all(conditions),limit=m['options']['transition_limit'])


def _motion(book,net,a,b,observed,be,stop):
    """Intern the measured position trace by the *actual* transition of each drive.

    A steady start and a fixed delay corner imply one history per such profile.
    Check that the recorded simulation really has that property on every pair.
    """
    for ref,device in net['devices'].items():
        source=device['drive']
        if source in a['inputs']:
            before=a['inputs'][source]
            after=b['inputs'][source]
            events=[(0,after)] if before!=after else []
        else:
            before=a['expected'][source]
            events=be[source]
        opening=waves._value(observed[ref],stop)
        if before!=opening:
            return False
        profile=str(int(before))+''.join(f'|{t}:{int(v)}' for t,v in events)
        motion=_display(_edges(observed[ref],stop))
        if book[ref].setdefault(profile,motion)!=motion:
            return False
    return True


def sweep(m,net,rows,pre):
    setup=admission(m,net,rows,pre)
    if not setup['enabled']:
        return dict(ok=False,state='screened_out',total=setup['required'],count=0,issues=[],warning_count=0)
    stop=round(pre['waves']['switch_ms']*waves.TICKS)
    n=len(rows)
    expected=setup['required']
    failures=[]
    notices=[]
    guards=set(k for k,r in m['functions'].items() if r['role'] in ('control','interlock'))
    failures_by=Counter()
    notes_by=Counter()
    theory_pairs={}
    sim_pairs={}
    log=[]
    patterns=[]
    trajectories=[]
    keys={}
    bad=0
    warnings=0
    summary=Counter()
    checked=0
    electrical=switched.Samples(m,net)
    for corner,(d,complete) in enumerate(waves.corners(m,net)):
        if checked>=setup['limit']:
            break
        book={ref:{} for ref in net['devices']}
        trajectories.append(book)
        for i,first in enumerate(rows):
            if checked>=setup['limit']:
                break
            for j,last in enumerate(rows):
                if checked>=setup['limit']:
                    break
                if i==j:
                    continue
                idx=checked
                checked+=1
                scenario=[(0,first['inputs'],True),(stop,last['inputs'],True),(stop*2,last['inputs'],False)]
                a=waves.analytical(m,net,scenario,d)
                b=waves.simulate(m,net,scenario,d)
                electrical.pair(corner,idx,i,j,rows,b,stop)
                ae={k:_edges(a['Y.'+k],stop)for k in m['order']}
                be={k:_edges(b['Y.'+k],stop)for k in m['order']}
                waves._pairs(_times(ae),theory_pairs,idx)
                waves._pairs(_times(be),sim_pairs,idx)
                errors=[]
                hints=[]
                if not _motion(book,net,first,last,b,be,stop):
                    errors.append(dict(reason='profile_mismatch'))
                if a!=b:
                    errors.append(dict(reason='transition_drift',signals=[k for k in a if a[k]!=b[k]]))
                for k,c in be.items():
                    old=first['expected'][k]
                    target=last['expected'][k]
                    seq=b['Y.'+k]
                    if (waves._value(seq,stop)!=old or waves._value(seq,stop*2)!=target or waves._value(seq,stop*3)):
                        errors.append(dict(reason='wrong_final',output=k))
                    if len(c)>int(old!=target):
                        item=dict(reason='transient',output=k,transitions=_display(c))
                        (errors if k in guards else hints).append(item)
                for lock in m['mutex']:
                    timeline=sorted({t for k in lock['outputs']for t,v in be[k]})
                    for t in timeline:
                        on=[k for k in lock['outputs']if waves._value(b['Y.'+k],t+stop+1)]
                        if len(on)>1:
                            hints.append(dict(reason='overlap',outputs=on,at=t/waves.TICKS,ref=lock['ref']))
                            break
                # Every transition has a compact event sequence. Equal waveforms share storage.
                pattern=tuple((k,tuple(c))for k,c in sorted(be.items()) if c)
                if pattern not in keys:
                    keys[pattern]=len(patterns)
                    patterns.append({k:_display(c) for k,c in pattern})
                state=2 if errors else 1 if hints else 0
                log.append([keys[pattern],state])
                summary[str(state)]+=1
                for items,counts,samples in ((errors,failures_by,failures),(hints,notes_by,notices)):
                    for item in items:
                        token=item.get('output',item['reason'])
                        counts[token]+=1
                        if len(samples)<32 or counts[token]==1:
                            samples.append(dict(item,case=idx,row=i,next=j,corner=corner,
                                                events=waves.event_list({k:_edges(v,stop)for k,v in b.items()})))
                bad+=len(errors)
                warnings+=len(hints)
    if expected>checked:
        failures.append(dict(reason='transition_budget',expected=expected,actual=checked))
    power,flagged=electrical.check()
    failures.extend(power['issues'])
    for k in sorted(flagged):
        if k<0:continue
        old=log[k][1]
        summary[str(old)]-=1
        log[k][1]=2
        summary['2']+=1
    bad+=power['violating']
    result=pair_table(m['order'],theory_pairs,sim_pairs)
    result['switching']=power
    return dict(result,ok=not failures and bad==0 and checked==expected,count=checked,total=expected,
                violations=bad,issues=failures,warning_count=warnings,warnings=notices,
                failures_by=dict(failures_by),notes_by=dict(notes_by),summary=dict(summary),patterns=patterns,
                index=log,profiles=trajectories,states=n,state='complete' if checked==expected else 'partial',
                scope='Все упорядоченные пары разных состояний в пределах бюджета. '
                      'Одновременная смена входов после установления, затем сброс питания. '
                      'Время от смены входов. Случайная задержка входных датчиков не моделируется.')
