"""Conditional engineering checks at identifiable equipment and on actual paths.

Entered observations are proposals. No value supplied by an MCP client
confers owner verification or manufacturing approval.
"""
import math
from collections import Counter
from .common import string,number,integer,fields,ensure

SHAPES={
 'loop_route':(('service','channel','phase','arc','segments','meter_va','source'),()),
 'bond_test':(('service','endpoint','path','milliohm','limit_milliohm','instrument','source'),()),
 'cable_stress':(('service','side','device','article','sizing','fault_ka','source'),
                  ('integral_a2s','clearing_ms','setup','waveform')),
 'operating_voltage':(('resource','article','profile','u_min','u_max','source'),('duration_ms','utilization','current_a')),
}


def validate(q,model):
    string(q['source'],900)
    kind=q['kind']
    ensure(q.get('use','diagnostic')=='diagnostic','Внешние показания остаются диагностическими до независимого решения')
    if 'service'in q:
        string(q['service'],80)
        if model is not None:ensure(q['service']in model['duties'],'Проверьте выбранное назначение')
    if kind=='loop_route':
        integer(q['channel'],1,20)
        ensure(q['phase'] in ('L1','L2','L3','L'),'Нужна фаза комплекта')
        string(q['arc'],180)
        number(q['meter_va'],0,1e6)
        ensure(type(q['segments']) is list and 1<=len(q['segments'])<=128,'Нужен путь от вторичной обмотки через прибор и обратно')
        seen=set()
        for s in q['segments']:
            fields(s,('id','r_ohm','leg'),('x_ohm',))
            string(s['id'],100)
            ensure(s['leg'] in ('send','return','pair','contacts'),'Неизвестный участок измерительной петли')
            ensure(s['id'] not in seen,'Один участок измерительной петли учтён дважды')
            number(s['r_ohm'],0,1e6)
            if 'x_ohm'in s:number(s['x_ohm'],-1e6,1e6)
            seen.add(s['id'])
        legs={s['leg'] for s in q['segments']} - {'contacts'}
        ensure(legs in ({'pair'},{'send','return'}),'Задайте омическую петлю целиком или оба проводника отдельно')
    elif kind=='bond_test':
        for s in ('instrument','endpoint'):string(q[s],180)
        number(q['milliohm'],0,1e9);number(q['limit_milliohm'],1e-8,1e9)
        p=q['path']
        ensure(type(p)is list and 1<=len(p)<=256,'Укажите точный путь к точке измерения')
        for v in p:string(v,150)
        ensure(len(set(p))==len(p),'В пути PE повторён участок')
    elif kind=='cable_stress':
        for s in ('device','article','sizing'):string(q[s],240)
        ensure(q['side'] in ('upstream','downstream'),'Для участка до или после местной защиты задайте сторону')
        if q['side']=='downstream':string(q.get('setup'),240)
        number(q['fault_ka'],1e-7,1e5)
        ensure(sum(k in q for k in ('clearing_ms','integral_a2s','waveform'))==1,
               'Укажите один вид данных о полном отключении')
        if 'clearing_ms'in q:number(q['clearing_ms'],1e-6,1e7)
        if 'integral_a2s'in q:number(q['integral_a2s'],1.e-7,1.e15)
        if 'waveform'in q:
            w=q['waveform']
            ensure(type(w)is list and 2<=len(w)<=5000,'Нужны отсчёты тока до завершения отключения')
            last=-1
            for point in w:
                fields(point,('t_ms','a'))
                number(point['t_ms'],0,1e7);number(point['a'],-1e8,1e8)
                ensure(point['t_ms']>last,'Время в отсчётах должно строго возрастать')
                last=point['t_ms']
            ensure(w[0]['t_ms']==0 and w[-1]['a']==0 and any(x['a']for x in w),'Нужны начальная точка и завершение отключения')
    elif kind=='operating_voltage':
        for k in ('resource','article','profile'):string(q[k],240)
        if model is not None:ensure(q['resource'] in model['resources'],'Нет указанного исполнения')
        number(q['u_min'],0,1e6);number(q['u_max'],q['u_min'],1e6)
        if 'duration_ms'in q:integer(q['duration_ms'],1,10**8)
        if 'utilization'in q:string(q['utilization'],100)
        if 'current_a'in q:number(q['current_a'],1e-9,1e6)


def measure(q,m,d):
    kind=q['kind']
    def result(ok,reason,**reading):
        return (None if ok is not False else False),dict(model_ok=ok,reason=reason,source=q['source'],
             approved=False,receipt_required=True,**reading)
    if kind=='loop_route':
        addr=(q['service'],q['channel'],q['phase'],q['arc'])
        matching=[x for x in d.get('ct_circuits',[]) if (x['service'],x['channel'],x['phase'],x['arc'])==addr]
        if len(matching)!=1:return result(None,'channel_changed')
        circuit=matching[0]
        if not circuit.get('ratio_match') or not circuit.get('rated_va'):return result(None,'scale_missing')
        sec=circuit['scale'][1]
        z=sum(complex(p['r_ohm'],p.get('x_ohm',0)) for p in q['segments'])
        line=abs(z)*sec**2
        max_va=line+q['meter_va']
        min_va=abs(line-q['meter_va'])
        ok=max_va<=circuit['rated_va'] and min_va>=circuit.get('minimum_va',0)
        return result(ok,'impedance_bound',service=q['service'],channel=q['channel'],phase=q['phase'],arc=q['arc'],
                conductor_va=line,instrument_va=q['meter_va'],max_va=max_va,min_va=min_va,segments=q['segments'],
                lower_limit_va=circuit.get('minimum_va',0),current_a=sec,r_ohm=z.real,x_ohm=z.imag,
                assumed_resistive=any('x_ohm'not in p for p in q['segments']),margin_va=circuit['rated_va']-max_va)
    if kind=='bond_test':
        routes=[x for x in d.get('pe_routes',[])if x['service']==q['service']
                and x.get('endpoint')==q['endpoint'] and x.get('path')==q['path']]
        if len(routes)!=1:return result(None,'route_changed')
        topology=routes[0]['passed']
        return result(topology and q['milliohm']<=q['limit_milliohm'],'resistance',endpoint=q['endpoint'],
            path=q['path'],topology=topology,measured_mohm=q['milliohm'],limit_mohm=q['limit_milliohm'],instrument=q['instrument'])
    if kind=='operating_voltage':
        card=m['resources'][q['resource']]
        rows=[x for x in d.get('voltage_limits',[])if x['id']==q['resource'] and x['source']==q['profile']]
        if len(rows)!=1 or card.get('article')!=q['article']:return result(None,'execution_changed')
        r=rows[0]
        if bool('duration_ms'in q)!=(r.get('ms')is not None):return result(None,'duration_class')
        ok=q['u_min']<=r['lo']<=r['hi']<=q['u_max'] and (r.get('ms') is None or r['ms']<=q['duration_ms'])
        return result(ok,'working_window',id=q['resource'],profile=q['profile'],article=q['article'],rated_ms=q.get('duration_ms'),
                      ms=r.get('ms'),u_min=q['u_min'],u_max=q['u_max'],lo=r['lo'],hi=r['hi'],
                      utilization=q.get('utilization'),current_a=q.get('current_a'),switching_ok=None)
    bounds=d.get('short_limit')
    duty=m['duties'][q['service']]
    if not bounds or duty['class']!='entry' or duty.get('sizing')!=q['sizing'] or bounds['required_ka']!=q['fault_ka']:
        return result(None,'cable_changed')
    local=next((x for x in d.get('network',{}).get('devices',[]) if x.get('service')==q['service'] and x.get('role')=='CB'),None)
    if q['side']=='downstream':
        if not local or (local['id'],local.get('candidate'),duty.get('breaker_setup'))!=(q['device'],q['article'],q['setup']):
            return result(None,'protection_changed')
    elif any(x['id']==q['device'] for x in d.get('network',{}).get('devices',[])):
        return result(False,'not_upstream')
    if 'waveform' in q:
        # Exact integral of squared piecewise-linear instantaneous current.
        w=q['waveform']
        energy=math.fsum((b['t_ms']-a['t_ms'])*(a['a']**2+a['a']*b['a']+b['a']**2)/3000 for a,b in zip(w,w[1:]))
        mode='sampled_linear'
    elif 'integral_a2s' in q:energy=q['integral_a2s'];mode='integral'
    else:energy=(1000*q['fault_ka'])**2*q['clearing_ms']/1000;mode='constant_rms'
    cap=(1000*bounds['thermal_ka'])**2
    declared=bounds.get('sizing')
    compatible=declared==q['sizing']
    return result(energy<=cap if compatible else None,'thermal' if compatible else 'section_unbound',
       bound_section=declared,service=q['service'],side=q['side'],device=q['device'],article=q['article'],mode=mode,
       required_ka=q['fault_ka'],sizing=q['sizing'],integral_a2s=energy,limit_a2s=cap,margin_a2s=cap-energy)


def review(m,d,checks):
    rows=[]
    for t in checks:
        if t['retired'] or t['kind'] not in SHAPES:continue
        rows.append(dict(t['result'],test=t['id'],evidence_type='proposed',ref=t['ref'],kind=t['kind']))
    gear={x['id']:x for x in d.get('network',{}).get('devices',[])}
    def device(k):
        x=gear.get(k,{})
        card=m['resources'].get(x.get('resource'),{})
        return dict(id=k,article=x.get('candidate'),label=x.get('label'),setting=x.get('settings'),poles=x.get('poles'),
             trip=x.get('trip',x.get('amps')),neutral=x.get('neutral'),nominal=x.get('amps'),curve=x.get('curve'),
             reference=x.get('reference'),card=card.get('id'),card_verified=card.get('verified',False),url=card.get('url'))
    pairs=[]
    for i,r in enumerate(d.get('adjacent_protections',())):
        upstream,downstream=device(r['first']),device(r['last'])
        tests=[test for test in d.get('time_bands',()) if test['id']in r['tests']]
        matches=[q for q in d.get('pair_limits',()) if q['first']==r['first'] and q['last']==r['last']]
        types=Counter((k.get('profile'),k.get('root')) for k in matches if k.get('passed') is not None)
        paths=[dict(x,compared=types[x['profile'],x['root']]==1) for x in r['paths']]
        labels={x['profile'] for x in paths}
        missing=[]
        if not upstream['article'] or not downstream['article']:missing.append('article')
        if not (upstream['card_verified'] and downstream['card_verified']):missing.append('data')
        if not all(x['radial'] for x in paths):missing.append('radial')
        if not tests or r.get('band_ok') is None:missing.append('curves')
        if any(not x['compared'] for x in paths):missing.append('fault_range')
        if not matches or not all(q.get('table') for q in matches):missing.append('manufacturer')
        model_ok=(False if False in (r.get('table_ok'),r.get('band_ok')) else
                  True if r.get('table_ok') is True or r.get('band_ok') is True else None)
        pairs.append(dict(index=i,up=upstream,down=downstream,profiles=sorted(labels),paths=paths,
              long_margin_a=r['delta'],window=r.get('settings_screen'),confirmed=None,
              table_ok=r.get('table_ok'),band_ok=r.get('band_ok'),missing=missing,
              model_ok=model_ok,studies=[test['id'] for test in tests],refs=r['refs']))
    thermal=[]
    limit=d.get('short_limit')
    if limit:
        for key,duty in m.get('duties',{}).items():
            if duty['class']!='entry':continue
            local=device(key+'.CB')
            thermal.append(dict(service=key,tag=duty.get('tag',key),sizing=duty.get('sizing'),local=local,
                   heat_section=limit.get('sizing'),bound=bool(limit.get('sizing') and limit.get('sizing')==duty.get('sizing')),
                   **{k:v for k,v in limit.items() if k!='sizing'},
                   max_a2s=(1000*limit['thermal_ka'])**2,design_a2s=(1000*limit['required_ka'])**2*limit['seconds'],
                   downstream_applies_to_line=False,verified_clearance=False,
                   records=[x for x in rows if x['kind']=='cable_stress' and x.get('service')==key]))
    voltage=[]
    for x in d.get('voltage_limits',()):
        card=m.get('resources',{}).get(x['id'],{})
        voltage.append(dict(x,article=card.get('article'),role=card.get('category'),reference=card.get('url'),
             utilization_checked=None,continuous=x.get('ms') is None,approved=False,
             records=[v for v in rows if v['kind']=='operating_voltage'and v.get('id')==x['id'] and v.get('profile')==x['source']]))
    bonds=[]
    for r in d.get('pe_routes',()):
        bonds.append(dict(r,topology=r.get('passed'),property_approved=False,
             readings=[v for v in rows if v['kind']=='bond_test'and v.get('endpoint')==r.get('endpoint') and v.get('path')==r.get('path')]))
    ct=[]
    for r in d.get('ct_circuits',()):
        ct.append(dict(r,route_measured=False,
             readings=[v for v in rows if v['kind']=='loop_route'and v.get('arc')==r['arc']]))
    return dict(protection_evidence=pairs,thermal_paths=thermal,voltage_duties=voltage,bond_evidence=bonds,loop_evidence=ct,
                field_records=rows,field_counts=dict(pairs=len(pairs),paths=sum(len(v['paths'])for v in pairs),
                   no_long_gap=sum(v['long_margin_a'] is not None and v['long_margin_a']<=0 for v in pairs),
                   missing_pairs=sum(v['confirmed']is None for v in pairs),estimates=sum(bool(x.get('estimated'))for x in ct),
                   bonds=len(bonds),open_voltages=sum(r['passes_range'] is None for r in voltage),readings=len(rows)))
