"""Pin-to-pin motor commands. Separate measured motion from a conditional dwell.

The auxiliary relay budget in a selected timer already includes one last
armature. Never add that relay twice. No section switch is closed as a way to
obtain a favourable sample in an otherwise live installation.
"""
from itertools import product
from math import isclose,isfinite
from .common import digest


def interval(cell,contact,minimum):
    dev=cell.get('device') or {}
    stage=cell.get('buffer') or {}
    if not (cell.get('backed') and cell.get('kind')=='hold' and cell.get('edge')
            and cell.get('stop') and dev.get('chosen') and dev.get('eligible')
            and dev.get('nominal')==cell['ms'] and dev.get('mode')=='hold'
            and dev.get('signal')==cell['signal'] and dev.get('buffer',{}) and stage.get('eligible')):
        return
    fields=[dev.get(k) for k in ('nominal','tolerance','additional','lower','upper')]
    fields+=[stage.get('make_ms'),stage.get('open_ms'),contact.get('make'),contact.get('release'),minimum]
    if not all(type(v) in (int,float) and isfinite(v) and v>=0 for v in fields):return
    t,dt,budget,lower,upper,rise,fall,make,drop,limit=fields
    if (min(t,make,drop,rise,fall,limit)<=0 or max(make,drop)>budget
            or not isclose(lower,t-dt-rise-budget,abs_tol=1.e-6)
            or not isclose(upper,t+dt+fall+budget,abs_tol=1.e-6)
            or not all(dev['buffer'].get(k)==stage.get(k) for k in ('article','make_ms','open_ms','rail'))
            or cell.get('strict_min_ms')!=limit):
        return
    # Reachability here is conditional on an armed start without reset or
    # STOP, adequate supplies and uninterrupted authorization. Both delays
    # on each side can differ, so the conservative box uses zero as minimum.
    values=[round(v-a-b+c+d,6) for v,a,b,c,d in
            product((t-dt,t+dt),(0,rise),(0,budget),(0,fall),(0,budget))]
    lo,hi=min(values),max(values)
    return dict(logic_ms=t,tolerance_ms=dt,lag_budget_ms=budget,make_ms=make,release_ms=drop,
                buffer_make_ms=rise,buffer_release_ms=fall,minimum_ms=limit,corners=len(values),
                low_ms=lo,high_ms=hi,margin_ms=round(lo-limit,6),strict=lo>limit,
                source=dev.get('origin'),buffer_source=stage.get('source'),independent_time=False,
                conditions=['armed','ready','power','enable','no_cancel','undisturbed','within_budget'],
                physical_approval=False)


def selector(face,contacts):
    # Verify the point of changeover rather than trusting a schematic label.
    m=[c for c in contacts if c.get('host')==face['duty']]
    nodes={c['terminal']:c for c in m}
    if (len(m)!=3 or set(nodes)!={'open','close','permit'} or not face.get('routed')
            or not face.get('mapped') or set(face.get('ids',()))!={c['id'] for c in m}):return False
    for name,w in nodes.items():
        p=face['contacts'].get(name,{})
        if (w['id']!=p.get('arm') or not p.get('owner') or w['owner']!=p['owner']
                or w.get('pins')!=p.get('poles') or len(w.get('pins') or [])!=2
                or w.get('drive')!=face['commands']['close' if name=='close' else 'open']
                or w.get('mechanical')!=('nc' if name=='permit' else 'no')
                or w.get('kind')!=w.get('mechanical') or not all(w['pins'])):
            return False
    a,b,c=nodes['open'],nodes['permit'],nodes['close']
    return (a['owner']==b['owner']!=c['owner'] and a['pins'][0]==b['pins'][0]
            and len(set(a['pins']+b['pins']))==3 and c['pins'][0]!=c['pins'][1]
            and a.get('pair') and a.get('pair')==b.get('pair')
            and a['left']==b['left']==face['common'] and b['right']==c['left']
            and a['right']==face['open'] and c['right']==face['close']
            and len({a['left'],a['right'],c['left'],c['right']})==4) is True


def bound(d,face,route):
    key=face['commands']['close']
    cell=next((q for q in d.get('cell_plan',()) if q['signal']==key),None)
    if not cell or not cell.get('strict_min_ms'):return
    name=face['contacts'].get('close',{}).get('owner')
    def pick(group,n):
        return next((v for v in d.get(group,()) if v['id']==n),{})
    body=pick('bodies',name)
    coil=pick('coils',name)
    stage=cell.get('buffer') or {}
    wires=next((q for q in d.get('timer_wiring',{}).get('rows',()) if q.get('signal')==key),{})
    term=wires.get('terminals',{})
    direct=face['contacts'].get('close',{})
    buf=pick('coils',stage.get('id'))
    needs=cell.get('device') or {}
    ready=needs.get('interface',{}).get('ready_ms')
    checks=dict(group=route,driver=bool(body and coil and body.get('driver')==coil.get('driver')==key
        and all(body.get(x)==direct.get(x) for x in ('article','make','release')) and
        coil.get('start')==cell.get('output') and not coil.get('invert') and
        direct.get('poles') and any(set(direct['poles'])<=set(g) for g in body.get('groups',()))),
        feed=cell.get('supply')==face.get('feed')==coil.get('supply') and
        cell.get('pair')==[term.get('2'),term.get('1')]==[face['power'].get(k) for k in ('P1','P2')]
        and coil.get('back')==term.get('1') and bool(term.get('1') and term.get('2')),
        buffer=bool(buf and stage.get('eligible') and term.get('4')==stage.get('drain')
              and stage.get('rail')==buf.get('supply') and stage.get('pair')==[buf.get('start'),term.get('3')]
              and buf.get('back')==term.get('4')),
        timer=bool(wires.get('id')==cell['id'] and wires.get('input_ready') and not wires.get('missing_pin')
              and cell['start']==term.get('8') and cell['stop']==term.get('7')
              and term.get('6')==wires.get('common') and term.get('6') and ready
              and wires.get('release',{}).get('assigned') and wires.get('article')==needs.get('article')))
    calc=interval(cell,direct,face.get('minimum_ms'))
    return dict(signal=key,owner=name,buffer=stage.get('id'),timer=cell['id'],ready_ms=ready,
                checks=checks,window=calc,conditional=(calc['strict'] if calc and all(checks.values()) else None),
                approval=False)


def analyse(d):
    rows=[]
    paths=d.get('service_motion',{}).get('paths',())
    for face in d.get('motor_interfaces',()):
        if not face.get('routed'):continue
        key=face['duty']
        route=selector(face,d.get('motor_contacts',()))
        calculus=bound(d,face,route)
        observed=[]
        for i,path in enumerate(paths):
            for row in path.get('orders',()):
                if row['duty']!=key:continue
                pulse=row['events']['output']
                widths=[s['end']-s['start'] for s in pulse['open'] if not s.get('pending') and s.get('end') is not None]
                target=[r for r in path['results'] if r['duty']==key and r['action']==face['commands']['open']]
                seen=len(widths)==len(pulse['open'])==1 and len(target)==1
                same=seen and target[0].get('observed')==target[0].get('expected') and bool(target[0].get('expected'))
                at_rest=bool(seen and target[0].get('status')=='already' and target[0].get('expected')
                           and target[0].get('before')==target[0]['expected'])
                if at_rest:
                    # An already-open switch has no motion front. It must
                    # remain open after the order, including the return.
                    request=target[0]['command']
                    expected=target[0]['expected']
                    stable=path.get('signal_trace') or ()
                    level=dict(target[0]['before'])
                    after=False
                    for s in stable:
                        if s['t']>=request:after=True
                        level.update(s['delta'])
                        if s['t']>=request and any(level.get(k)!=v for k,v in expected.items()):
                            at_rest=False
                            break
                    same=bool(at_rest and after and all(level.get(k)==v for k,v in expected.items()))
                ok=bool(seen and same and not pulse['close'] and widths[0]==row.get('pulse_ms')
                        and widths[0]>face['minimum_ms'] and row.get('matched') and route)
                observed.append(dict(period='link.'+str(i),duty=key,signal=row['signal'],widths=widths,
                     minimum_ms=face['minimum_ms'],other=len(pulse['close']),status=row.get('status'),
                     start_ms=row.get('arrival_ms'),end_ms=row.get('release_ms'),
                     feedback=same,no_motion=at_rest,matched=ok,arbitration_tested=row.get('arbitration_tested') is True))
        closed=sum(sum(bool(q['delta'].get(face['commands']['close'])) for q in path.get('terminal_trace',()))
                   for path in (*d.get('service_motion',{}).get('cases',()),*paths))
        rows.append(dict(duty=key,contacts=face['contacts'],source=face.get('source'),terminals=face['pins'],
                   selector=route,commands=face['commands'],open=observed,closing=calculus,close_events=closed,
                   unresolved=face.get('pending',[]),approval=False))
    if not rows:return
    pulses=[z for r in rows for z in r['open']]
    windows=[x['closing'] for x in rows if x['closing']]
    summary=dict(drives=len(rows),routes=sum(x['selector'] for x in rows),
        periods=len(paths),observations=len(pulses),matched=sum(v['matched'] for v in pulses),
        window_count=len(windows),within=sum(x['conditional'] is True for x in windows),
        close_events=sum(r['close_events'] for r in rows),physical_approval=False)
    return dict(summary=summary,rows=rows,receipt=digest(rows))
