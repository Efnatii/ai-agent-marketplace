"""Separate a threshold exercise from a physically observable insulation alarm.

A declaration says which system is observed and which independent health bit
belongs to it. It cannot change a pole, a rating, an energy source or a test.
Proposals describe circuits already present in the compiled model.
"""
from collections import defaultdict
import z3

from . import formula as F
from .common import ensure,fields,symbol
from .panel_technology import devices


def validate(q,n):
    cfg=q['instrument']
    fields(cfg,('quantity','monitored','health'))
    ensure(cfg['quantity']=='insulation' and q.get('kind')=='analog' and
           q.get('direction')=='below' and q.get('unit') in ('Ом','Ω','ohm') and
           q.get('threshold',0)>0 and q.get('domain')=='DRY',
           'Нужен нижний порог сопротивления изоляции в омах '+n)
    for k in ('monitored','health'):symbol(cfg[k])
    ensure(len({n,cfg['monitored'],cfg['health']})==3,'Разделите выдачу, исправность и объект контроля')


def declare(item,n,cfg):
    fields(cfg,('refs','instrument'))
    rows=[b['inputs'][n] for b in item['modules'] if n in b.get('inputs',{})]
    ensure(rows,'Неизвестный вход '+n)
    for q in rows:
        ensure(type(cfg['refs']) is list and set(cfg['refs'])==set(q['refs']) and q['refs'],
               'Состав оснований сигнала изменён '+n)
        ensure(q.get('state') in ('hypothesis','model','pending') and
               ('instrument' not in q or q['instrument']==cfg['instrument']),
               'Повторное назначение требует пересмотра основания '+n)
        validate(dict(q,instrument=cfg['instrument']),n)
    for q in rows:q['instrument']=cfg['instrument']


def bind(m,declared):
    used=set()
    for n,q in sorted(m['inputs'].items()):
        if 'instrument' not in q:continue
        cfg=q['instrument']
        a,b=cfg['monitored'],cfg['health']
        declared('instrument',n,{a,b},set(m['inputs']))
        if a not in m['inputs'] or b not in m['inputs']:continue
        rail,healthy=m['inputs'][a],m['inputs'][b]
        ensure(rail.get('kind')=='supply' and rail.get('source') and rail.get('domain','').startswith('AC'),
               'Нет контролируемой сети переменного тока '+a)
        ensure(healthy['kind']=='feedback' and healthy.get('domain')=='DRY' and
               not healthy.get('device_function'),'Требуется независимый сигнал исправности '+b)
        ensure(set(q['refs']) & set(healthy['refs']) & set(rail['refs']),'Нет общего основания '+n)
        ensure(any(t.get('supply')==a and {n,b}<=F.names(F.parse(t['expr']))
                   for t in m['logic'].values()),'Нет совместного приёмника на контролируемой сети '+n)
        aliases={('monitor',rail['source']),('health',b)}
        ensure(not aliases&used,'Повторный контроль одного участка или повтор сигнала исправности '+n)
        used.update(aliases)


def uncertainty(setting,card):
    rel=setting*card['percent']/100
    floor=card['floor_ohm']
    # Some manuals give both numbers without saying "at least". Use a
    # conservative envelope and also check the optimistic bound separately.
    return (rel+floor if card['uncertainty']=='floor_or_sum' else max(rel,floor))


def attainable(card,rows):
    """Can any *continuous* setting discriminate both fresh pickup decisions?

    Unsat is decisive for a discrete knob. Sat is only a necessary condition.
    No hysteresis, delays or plant feedback in this optimistic test.
    """
    fresh=[r for r in rows if r['mode']=='measurement' and r.get('valid') and r.get('before') is False and
           not r.get('uncertain') and r.get('value') is not None]
    on=max((r for r in fresh if r['output']),key=lambda r:r['value'],default=None)
    off=min((r for r in fresh if not r['output']),key=lambda r:r['value'],default=None)
    if not on or not off:return dict(possible=None,reason='missing_pair')
    s=z3.Real('set_ohm')
    lo,hi=card['ohms']
    solver=z3.Solver()
    solver.add(s>=lo,s<=hi)
    # Even equality is accepted on the off boundary in this relaxation.
    for u in (s*card['percent']/100,card['floor_ohm']):
        solver.add(s-u>on['value'],s+u<=off['value'])
    res=solver.check()
    keys=('case','t','value','output')
    return dict(possible=True if res==z3.sat else False if res==z3.unsat else None,
                scope='ideal_setpoint',pair=[{k:r[k] for k in keys} for r in (on,off)],
                gap_ohm=round(off['value']-on['value'],6))


def band(setting,card):
    """Outer envelope, with hysteresis referred to either actual or set value."""
    u=uncertainty(setting,card)
    lo,hi=max(0,setting-u),setting+u
    h=lambda x:max(card['band_min_ohm'],x*card['band_pct']/100)
    return dict(pickup_ohm=[round(lo,6),round(hi,6)],
                recovery_ohm=[round(lo+h(lo),6),round(hi+h(hi),6)],
                uncertainty_ohm=round(u,6),assumption=card['uncertainty'])


def replay(envelope,rows):
    """All reachable *settled* bits. No time guarantee or per-product approval."""
    prior=defaultdict(lambda:{False,True})
    out=[]
    for r in rows:
        states=prior[r['case']]
        good=r['mode']=='measurement' and r.get('valid') and r.get('value') is not None
        allow=set()
        if good:
            for was in states:
                lo,hi=envelope['recovery_ohm' if was else 'pickup_ohm']
                if r['value']<=hi:allow.add(True)
                if r['value']>=lo:allow.add(False)
        else:
            allow={False,True}
        prior[r['case']]=allow
        status=(None if not good or len(allow)>1 else r['output'] in allow)
        out.append(dict(case=r['case'],t=r['t'],value=r.get('value'),mode=r['mode'],
                        valid=r.get('valid'),formal=r['output'],possible=sorted(allow),settled=status))
    return out


def evaluate(m,d):
    from .panel_rules import VOLTAGES
    out=[]
    for n,q in sorted(m['inputs'].items()):
        if 'instrument' not in q:continue
        mon=q['instrument']['monitored']
        health=q['instrument']['health']
        origin=m['inputs'][mon]
        volts=VOLTAGES[origin['domain']]
        samples=[x for x in d.get('measurements',[]) if x['signal']==n]
        paths=[dict(signal=x['drive'],supply=x['supply'],consumer=x['output'],
                    contact=x['id'],owner=x['owner'],kind=x['kind'])
               for x in d.get('wire_contacts',[]) if x['drive'] in (n,health)]
        # A changeover shares a common. Its throws cannot switch unrelated
        # conductors on two different supplies. Repetition is never implicit.
        floor=len({(p['signal'],p['supply']) for p in paths})
        tap=next((x for x in d.get('shared_monitors',()) if x['signal']==n),None)
        options=[]
        for card in devices()['insulation']:
            using=bool(tap and tap['article']==card['article'])
            setting=q['threshold']
            in_range=card['ohms'][0]<=setting<=card['ohms'][1]
            voltage_ok=card['ac_v'][0]<=volts<=card['ac_v'][1]
            envelope=band(setting,card) if in_range else None
            traces=replay(envelope,samples) if envelope else []
            split=attainable(card,samples)
            missing=max(0,max(floor,2)-card['contacts'])
            direct=card['supply']=='line' or ('aux_ac_v' in card and
                    card['aux_ac_v'][0]<=volts<=card['aux_ac_v'][1])
            issues=[]
            if not voltage_ok:issues.append('measuring_voltage')
            if not in_range:issues.append('threshold')
            if not direct:issues.append('independent_supply')
            if missing and not using:issues.append('separate_poles')
            if using:issues.extend(tap['open'])
            if volts<=50:issues.append('protective_separation')
            issues.extend(['profile','power_failure','load_category','capacitance','fault_latency'])
            options.append(dict(article=card['article'],model=card['model'],manual=card['manual'],
                                pages=card['pages'],voltage_ok=voltage_ok,in_range=in_range,
                                auxiliary=card['supply'],line_compatible=direct and voltage_ok,
                                shortfall=missing,available=card['contacts'],issues=issues,
                                response=card['response'],band=envelope,split=split,
                                trace=traces,settled=sum(t['settled'] is True for t in traces),
                                ambiguous=sum(t['settled'] is None for t in traces if t['valid']),
                                invalid=sum(t['mode']=='measurement' and not t['valid'] for t in traces),
                                proposed=card.get('groups',[]),assigned=using,confirmed=False))
        out.append(dict(signal=n,monitored=mon,domain=origin['domain'],source=origin['source'],
                        health=health,volts=volts,threshold_ohm=q['threshold'],paths=paths,
                        direct_floor=floor,shared=tap,options=options,refs=q['refs'],approval=False))
    return out
