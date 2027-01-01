"""Adjacent protective devices on generated paths and burden of actual current measuring channels.

Time bands are engineering assumptions over the supplied interval. Do not
extrapolate them or infer short-circuit discrimination from a trip ordering.
"""
from collections import defaultdict
from math import log,exp,isfinite
import re
import networkx as nx
from .common import ensure,fields,number,integer,string
from .panel_power import live_network
from . import panel_pair

MEASURES={
    **panel_pair.TYPES,
    'time_band':('DEVICE','IN_A','IR_A','MODEL'),
    'grading_case':('UP','DOWN','MIN_A','MAX_A','GAP_MS'),
    'ct_loop':('SERVICE','CHANNEL','PHASE','PRIMARY_A','SECONDARY_A','RATED_VA','METER_VA','LOOP_OHM')
}


def validate(x):
    role=x['category']
    ensure(('band'in x)==(role=='time_band'),'Таблица срабатывания задаётся для time_band')
    if role not in MEASURES:return
    from .panel_rules import sig
    ensure(x.get('source'),'Укажите источник измерения или характеристики '+x['id'])
    if role in panel_pair.TYPES:return panel_pair.validate(x)
    v=x['values']
    fields(v,MEASURES[role])
    for k,t in v.items():
        if k in ('DEVICE','UP','DOWN','SERVICE'):sig(t)
        elif k=='MODEL':string(t,200)
        elif k=='CHANNEL':integer(t,1,20)
        elif k=='PHASE':ensure(t in ('L','L1','L2','L3'),'Укажите фазу вторичной цепи')
        else:number(t,0 if k in ('GAP_MS','METER_VA','LOOP_OHM') else 1e-7,1e9)
    if role=='grading_case':
        ensure(v['MIN_A']<v['MAX_A'] and v['UP']!=v['DOWN'],'Задайте ненулевой интервал тока и два разных аппарата')
    if role=='ct_loop' and 'ESTIMATE' in x.get('limits',{}):
        lim=x['limits']
        fields(lim,('ESTIMATE','MIN_VA','OBS_LOW_VA'),('STRESS_VA',))
        ensure(lim['ESTIMATE'] is True,'Для расчётной петли укажите ESTIMATE=true')
        number(lim['MIN_VA'],0,v['RATED_VA'])
        number(lim['OBS_LOW_VA'],0,v['METER_VA']+v['SECONDARY_A']**2*v['LOOP_OHM'])
        if 'STRESS_VA' in lim:number(lim['STRESS_VA'],0,1e9)
    if role!='time_band':return
    ensure(2<=len(x['band'])<=5000,'Укажите минимум две точки характеристики')
    last=0
    for row in x['band']:
        fields(row,('a','min_ms','max_ms'))
        for a in row.values():number(a,1e-7,1e10)
        ensure(row['a']>last and row['min_ms']<=row['max_ms'],'Проверьте порядок токов и границы времени')
        last=row['a']


def coverage(m,declared):
    bands=set();loops=set()
    for key,x in m['measures'].items():
        kind=x['category'];v=x['values']
        if kind not in MEASURES:continue
        for target in ('SERVICE','DEVICE','UP','DOWN'):
            if target in v:declared('measure',key+'.'+target,{v[target]},set(m['duties']))
        if kind=='time_band':
            name=v['DEVICE']
            ensure(name not in bands,'Две характеристики аппарата '+name)
            bands.add(name)
            if name in m['duties']:
                d=m['duties'][name]
                ensure(d.get('amps')==v['IN_A'] and d.get('trip',d.get('amps'))==v['IR_A'],
                       'Характеристика относится к другому номиналу или уставке '+name)
        elif kind=='ct_loop':
            channel=(v['SERVICE'],v['CHANNEL'],v['PHASE'])
            ensure(channel not in loops,'Повтор канала измерения '+key)
            loops.add(channel)


def envelope(up,down,lo,hi,required):
    """Minimum of earliest upstream operation minus latest downstream clearing.

    On a union interval u = a exp(p*x), d = b exp(q*x), x = log(I/I0).
    Include the interior extremum p*u = q*d when it exists.
    """
    from bisect import bisect_right
    if lo<max(up[0]['a'],down[0]['a'])or hi>min(up[-1]['a'],down[-1]['a']):
        return dict(passed=None,reason='Весь диапазон токов не покрыт обеими характеристиками')
    keys=[r['a']for r in up];other=[r['a']for r in down]
    def segment(data,xs,field,x):
        i=min(len(data)-2,bisect_right(xs,x)-1)
        a=data[i];b=data[i+1]
        slope=log(b[field]/a[field])/log(b['a']/a['a'])
        return a[field]*exp(log(x/a['a'])*slope),slope
    samples=[]
    edges=sorted({lo,hi}|{x for x in keys+other if lo<x<hi})
    minimum=float('inf');worst=None
    for a,b in zip(edges,edges[1:]):
        u,p=segment(up,keys,'min_ms',a)
        d,q=segment(down,other,'max_ms',a)
        end=log(b/a)
        points=[0,end]
        if p*q>0 and p!=q:
            root=log((d*q)/(u*p))/(p-q)
            if 0<root<end:points.append(root)
        for t in sorted(points):
            if t==0 and samples:continue
            x,y=u*exp(p*t),d*exp(q*t)
            gap=x-y-required
            ensure(isfinite(gap),'Неопределённый зазор характеристики')
            sample=dict(a=round(a*exp(t),9),min_up_ms=round(x,9),max_down_ms=round(y,9),
                        margin_ms=round(gap,9),inside=0<t<end)
            samples.append(sample)
            if gap<minimum:minimum=gap;worst=sample
    # A rounding artefact at a touching boundary must not be counted as a margin.
    passed=bool(worst and minimum>1e-9)
    return dict(passed=passed,worst=worst,points=samples,
                reason='Огибающие разделены в заданной области' if passed else 'Нет требуемого запаса времени')


def profiles(m,net):
    entries=[k for k,x in m['duties'].items()if x['class']=='entry']
    tie=next((k for k,x in m['duties'].items()if x['class']=='tie'),None)
    ports=[p for p in net['ports']if p['kind']=='entry']
    ordinary={k+'_CB':True for k,x in m['duties'].items()if x['class']=='spare'}
    def roots(ps):
        return [v for item in ps for v in item['conductors']if not v.endswith('.N')]
    yield 'normal',ordinary,roots(ports)
    if tie:
        for active in sorted(entries):
            cmd={**ordinary,tie+'_CB':True,tie+'_FAST':True,**{k+'_CB':k==active for k in entries}}
            yield 'from_'+active,cmd,roots([p for p in ports if p['service']==active])
    returns=[p for p in net['ports']if p['kind']=='external_return']
    if returns:
        yield 'return',ordinary,roots(returns)
        bypass={k+'_SELECT':'II' for k,x in m['duties'].items()if x['class']in ('ups_in','ups_out')}
        yield 'bypass',{**ordinary,**bypass},roots(ports)
        # The supplying incomer and the service path are independent.
        # Record the actual path through the tie in combination as well.
        if tie and bypass:
            for active in sorted(entries):
                cmd={**ordinary,**bypass,tie+'_CB':True,tie+'_FAST':True,
                     **{k+'_CB':k==active for k in entries}}
                yield 'bypass_from_'+active,cmd,roots([p for p in ports if p['service']==active])
    for x in net['actions']:
        if x['kind']=='conversion' and x['output']:
            yield 'secondary_'+x['start'],ordinary,[x['output'][0]]


def adjacent(m,net):
    """List adjacent breakers along radial paths. Keep actual conductor witnesses."""
    parts={q['id']:q for q in net['devices']}
    arcs={a['id']:a for a in net['arcs']}
    pairs=defaultdict(dict)
    for profile,cmd,roots in profiles(m,net):
        g=live_network(net,cmd)
        if not roots:continue
        graph=g.to_undirected()
        bridges={frozenset(edge)for edge in nx.bridges(graph)}
        singles=set()
        for component in nx.connected_components(graph):
            origins=component.intersection(roots)
            if len(origins)==1:singles.update(origins)
        for root in roots:
            if root not in g:continue
            routes=nx.single_source_shortest_path(g,root)
            for node,path in routes.items():
                if len(path)<3:continue
                devices=[];witness=[]
                for first,last in zip(path,path[1:]):
                    edges=g[first][last]
                    if len(edges)!=1:devices=[];continue
                    key=next(iter(edges))
                    arc=arcs[key]
                    if arc['kind']in ('fuse','protective','diode'):devices=[];continue
                    witness.append(key)
                    if arc['kind']=='breaker':devices.append(arc['device'])
                if len(devices)<2 or arcs[witness[-1]]['kind']!='breaker':continue
                k=tuple(devices[-2:])
                radial=root in singles and all(frozenset(edge)in bridges for edge in zip(path,path[1:]))
                pairs[k].setdefault((profile,root),(witness,radial))
    rows=[]
    for (first,last),traces in sorted(pairs.items()):
        from .panel_breaker import gaps
        a,z=parts[first],parts[last]
        ia=a.get('trip',a.get('amps'));iz=z.get('trip',z.get('amps'))
        delta=round(ia-iz,8) if None not in (ia,iz) else None
        rows.append(dict(upstream=a['label'],downstream=z['label'],first=first,last=last,
                    source=a['service'],receiver=z['service'],i_up=ia,i_down=iz,delta=delta,settings_screen=gaps(a,z),
                    long_time_reserve=None if delta is None else delta>0,tests=[],accepted=None,
                    paths=[dict(profile=p,root=r,arcs=keys,radial=radial)for(p,r),(keys,radial) in traces.items()],
                    refs=sorted(set(a['refs']+z['refs']))))
    return rows


def channels(m,net,tests,budget,*,rated_only=False):
    chans={}
    for d in net['devices']:
        if d['kind']!='current_sensor':continue
        service=d['service']
        ratio=re.fullmatch(r'\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*[AА]?\s*',d.get('ratio',''))
        circuit=int(d['role'][2:])
        for a in net['arcs']:
            if a['device']!=d['id']:continue
            phase='L'+str(a['pole']) if m['duties'][service]['phase']=='3L' else 'L'
            key=(service,circuit,phase)
            chans[key]=dict(service=service,channel=circuit,phase=phase,device=d['id'],arc=a['id'],ratio=d.get('ratio'),
                    scale=[float(s.replace(',','.'))for s in ratio.groups()]if ratio else None,
                    limit_ohm=budget.get('max_loop_ohm'),passed=None,reason='Нет данных о петле',refs=d['refs'])
    for sample in tests:
        x=sample['values'];key=(x['SERVICE'],x['CHANNEL'],x['PHASE'])
        ensure(key in chans,'Нет такого комплекта ТТ на выбранной фазе '+sample['id'])
        row=chans[key];sec=x['SECONDARY_A']
        line_va=x['LOOP_OHM']*sec**2
        spare=x['RATED_VA']-x['METER_VA']
        margin=spare-line_va
        match=row['scale']==[x['PRIMARY_A'],sec] if row['scale'] else None
        row.update(test=sample['id'],source=sample['source'],line_va=round(line_va,9),instrument_va=x['METER_VA'],
                rated_va=x['RATED_VA'],loop_ohm=x['LOOP_OHM'],limit_ohm=round(spare/sec**2,9),
                reserve_va=round(margin,9),ratio_match=match,passed=match and round(margin,9)>=0,
                refs=sorted(set(row['refs']+sample['refs'])),
                reason='Нет точного коэффициента ТТ' if match is None else 'Расхождение коэффициента ТТ' if not match
                    else 'Перегрузка вторичной цепи' if round(margin,9)<0 else 'Нагрузка в пределах заданной мощности')
        lim=sample.get('limits',{})
        if lim.get('ESTIMATE'):
            within=lim['OBS_LOW_VA']>=lim['MIN_VA']
            row.update(estimated=True,low_va=lim['OBS_LOW_VA'],minimum_va=lim['MIN_VA'],
                       low_reserve_va=round(lim['OBS_LOW_VA']-lim['MIN_VA'],9),
                       total_max_va=round(line_va+x['METER_VA'],9),physical_approval=False)
            if not within:
                row.update(passed=False,reason='Ниже заданной нижней границы нагрузки')
            if not rated_only and 'STRESS_VA' in lim:
                row.update(stress_va=lim['STRESS_VA'],stress_margin_va=round(x['RATED_VA']-lim['STRESS_VA'],9))
            row['reason']='Расчёт при указанных условиях. '+row['reason']+'. Монтаж не измерен.'
    return list(chans.values())


def evaluate(m,net,data):
    source=m['measures']
    rows=adjacent(m,net)
    lookup={(r['source'],r['receiver']):r for r in rows if r['first'].endswith('.CB')and r['last'].endswith('.CB')}
    bands={q['values']['DEVICE']:q for q in source.values() if q['category']=='time_band'}
    tests=[]
    for k,q in sorted(source.items()):
        if q['category']!='grading_case':continue
        v=q['values'];a=v['UP'];b=v['DOWN']
        route=lookup.get((a,b));first=bands.get(a);last=bands.get(b)
        rec=dict(id=k,source=a,receiver=b,minimum=v['MIN_A'],maximum=v['MAX_A'],gap_ms=v['GAP_MS'],
                 basis=q['source'],refs=q['refs'],matched=bool(route),passed=None)
        if not route:rec.update(passed=False,reason='Нет подтверждённого последовательного пути на схеме')
        elif not first or not last:rec.update(reason='Нет обеих характеристик')
        else:
            rec.update(envelope(first['band'],last['band'],v['MIN_A'],v['MAX_A'],v['GAP_MS']))
            rec.update(refs=sorted(set(q['refs']+first['refs']+last['refs'])),
                       descriptions=[dict(id=s['id'],model=s['values']['MODEL'],source=s['source']) for s in (first,last)])
        if route:route['tests'].append(k)
        tests.append(rec)
    outcomes={x['id']:x['passed']for x in tests}
    for r in rows:
        vals=[outcomes[k] for k in r['tests']]
        r['band_ok']=False if False in vals else True if vals and all(vals) else None
    burden=channels(m,net,[x for x in source.values() if x['category']=='ct_loop'],data.get('ct_budget',{}))
    limits=panel_pair.assess(m,rows)
    return dict(adjacent_protections=rows,time_bands=tests,ct_circuits=burden,pair_limits=limits,
                protection_scope=dict(pairs=len(rows),cases=len(tests),curves=len(bands),
                table_rows=len(limits),table_compared=sum(x['passed']is not None and not x.get('missing_path')for x in limits),
                table_failed=sum(x['passed']is False for x in limits),table_pending=sum(x['passed']is None for x in limits),
                compared=sum(q['band_ok']is not None for q in rows),ct=len(burden),
                ct_assessed=sum(x['passed'] is not None for x in burden),
                note='Сравнение в заданных режимах с подключёнными резервными отходящими линиями. '
                     'Проверка огибающих не подтверждает энергетическую селективность.'))

def reading(q,data):
    """Observe a specific channel or pair, without borrowing evidence from a neighbour."""
    kind=q['kind']
    missing=[]
    if kind=='protection_pair':
        first=q['upstream']+'.'+q.get('up_role','CB')
        last=q['service']+'.'+q.get('down_role','CB')
        rows=[x for x in data.get('adjacent_protections',())
              if x['source']==q['upstream']and x['receiver']==q['service']
              and x['first']==first and x['last']==last]
        attr,scope={
          'current':('long_time_reserve','Уставка вышестоящей защиты строго больше уставки нижестоящей.'),
          'band':('band_ok','Разнесение временных диапазонов в заданных испытательных точках.'),
          'table':('table_ok','Строго положительный запас между паспортным пределом и заданным максимумом КЗ по каждому пути. Фактическая селективность отдельно.'),
          'selectivity':('accepted','Требуется независимое подтверждение селективности в фактическом диапазоне КЗ. Одной разности уставок недостаточно.')
        }[q['aspect']]
        if not rows:missing=[first+' → '+last]
        tests={k for r in rows for k in r['tests']}
        extras=[p for p in data.get('time_bands',()) if p['id']in tests]
        if q['aspect']=='table':
            extras=[x for x in data.get('pair_limits',()) if x['first']==first and x['last']==last]
    elif kind=='supply_range':
        rows=[x for x in data.get('voltage_limits',()) if x['id']==q['resource']and x['source']in q['profiles']]
        missing=sorted(set(q['profiles'])-{x['source']for x in rows})
        attr='passes_range';extras=[]
        scope='Пределы напряжения выбранного исполнения в указанных режимах. Иные источники и цепи не проверялись этим условием.'
    else:
        rows=[x for x in data.get('ct_circuits',()) if x['service']==q['service'] and x['channel']==q['channel']and x['phase']==q['expected']]
        attr='passed';extras=[]
        if not rows:missing=[q['service']+' · '+str(q['channel'])+' · '+q['expected']]
        scope='Нагрузка вторичной обмотки выбранного ТТ с учётом обоих проводников петли.'
        if any(r.get('estimated') for r in rows):
            scope+=' Расчётная граница. Требуется измерение действительной петли.'
    flags=[r.get(attr)for r in rows]
    result=False if False in flags else None if missing or not flags or None in flags else True
    return result,dict(rows=rows,field=attr,missing=missing,tests=extras,scope=scope)
