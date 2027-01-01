"""Detailed spill-back of equipment demand into the immutable power intent and the second selection pass."""
from collections import Counter, defaultdict
from copy import deepcopy
from math import ceil
import numpy as np
from ...common import digest,ensure
from ...panel_power import power
from .energy import Power
from ...panel_electric import inputs,values
from .dispatch import headroom,alternate,accept_bank

def parallel(mods,card,spec):
    """Configure an additional homogeneous bank option. Keep single-module results."""
    from ...common import fields,string
    fields(spec,('count','source','url','previous_a','charging_a'))
    n=spec['count']
    ensure(card and card.get('article') and card['category']=='buffer_bank' and
           'parallel' not in card and type(n) is int and 2<=n<=8,'Укажите один тип накопителя и число модулей')
    string(spec['source'],360)
    string(spec['url'],520)
    ensure(spec['url'].startswith('https://'),'Нужен паспорт на совместную работу')
    t={v['id']:v for m in mods for v in m.get('measures',[])}
    bounds=t['STORE_DESIGN']['values'];buffer=t['BUFFER']['values']
    old,new=spec['previous_a'],spec['charging_a']
    ensure(old==bounds['MAX_CHARGE_A']==buffer['PS_CHARGE'] and
           type(new) in (int,float) and old<=new<=buffer['I_RATED'] and
           abs(n*card['limits']['current']-new)<1e-8,'Сверьте ток одновременного заряда с номиналом источника')
    cases=[r['values'] for m in mods for r in m.get('modes',[]) if 'EP_A' in r.get('values',{})]
    ensure(cases and all(r['EP_A'] in (0,old) for r in cases) and
           any(r['EP_A']==old for r in cases),'Проверьте все режимы заряда накопителя')
    for c in cases:
        if c['EP_A']==old:c['EP_A']=new
    bounds['MAX_CHARGE_A']=new
    buffer['PS_CHARGE']=new
    card['parallel']=dict(spec)

def banks(cards):
    for base in cards:
        if base['category']!='buffer_bank':continue
        yield base,1
        if 'parallel' not in base:continue
        p=base['parallel'];qty=p['count']
        alt=deepcopy(base)
        alt.update(id=base['id']+'_PAR',title=str(qty)+' × '+base['title'],source=p['source'],url=p['url'])
        # No current-sharing credit. Each unit must be able to support the full current.
        for k in ('current','capacity','nominal'):alt['limits'][k]*=qty
        yield alt,qty

def equipment_demand(m,selectednet,load,charging,lo,high):
    x=Power(m,selectednet)
    eta=x.e
    initial=x.buffer()
    watts=initial[3]+(load-eta.AUX_COILS*eta.COIL_MA)*eta.V/1000/eta.ETA
    coil_w=initial[0]+(load-eta.AUX_COILS*eta.COIL_MA)*eta.V/1000
    def feed(charge=0):
        a=watts/(eta.ETA_DC*lo)+min(charge,charging)+eta.LEAK
        return coil_w,a,high*a/eta.ETA_AC,watts
    x.buffer=feed
    return x


def reserve(m,net,result,ctrl):
    if 'STORE_DESIGN'not in m['measures']or not result.get('observed_power'):return {}
    x=Power(m,net);spec=x.data['STORE_DESIGN'];e=x.e
    rail=next(k for k,q in result['supply_map'].items()if q.get('source')=='EPO')
    rails=result.get('reserve_rails',[rail])
    ensure(rail in rails,'Шина накопителя отсутствует в балансе')
    top=result.get('reserve_peak')
    if top is None:top=next(q['maximum_ma']for q in result['observed_power']if q['source']==rail)
    installed=round(sum(q['ma']for q in result['coil_power']if q['source'] in rails),5)
    load=installed if spec.PEAK_MODE=='ALL'else top
    def watts(ma):
        return x.buffer()[3]+(ma-e.AUX_COILS*e.COIL_MA)*e.V/1000/e.ETA
    def current(ma):
        return (x.buffer()[0]+(ma-e.AUX_COILS*e.COIL_MA)*e.V/1000)/e.V
    needs=watts(load)*spec.RESERVE
    resources=list(m['resources'].values())
    supply=next(t for t in resources if t['category']=='reserve_source')
    from ...panel_output import configured
    package=configured(m)
    if package:pair,supply=package
    reg=next(t for t in resources if t['category']=='reserve_regulator')
    ps=supply['limits'];out=reg['limits']
    lo=spec.V_SET*(1-spec.V_ERR)-spec.DROP;high=spec.V_SET*(1+spec.V_ERR)
    options=[]
    for dev,qty in banks(resources):
        c=dev['limits'];backup=c['rated']
        lower=max(c['low_v'],backup+c.get('range',0.))
        stored=min(c['nominal'],c['capacity'])
        usable=stored*spec.EOL
        n=watts(load)/backup
        amp=watts(load)/(e.ETA_DC*lo)+c['current']+e.LEAK
        tests=dict(energy=needs<=usable,charge=c['current']<=spec.MAX_CHARGE_A,input=lo>=lower and high<=c['high_v'],
            source=ps['nominal']<=spec.V_SET<=ps['range']and amp<=ps['ampacity']and amp*high<=ps['watts'],
            regulation=out['low_v']<=backup<=high<=out['high_v']and current(load)<=out['ampacity'],
            current=n<=c['ampacity'])
        if package:
            v=pair['limits']
            tests['coils']=(v['low_v']<=out['nominal']*(1-out['tolerance']) and
                            out['nominal']*(1+out['tolerance'])<=v['high_v'])
            tests['watts']=current(load)*out['nominal']<=out['watts']
            # A failed-open storage unit removes its energy. A short or a
            # common loss of regulation remains a distinct failure mode.
            if qty>1:tests['loss_one']=needs<=usable*(qty-1)/qty
        value=dict(id=dev['id'],label=dev['title'],article=dev.get('article'),mode=c['model'],source=dev['source'],
              url=dev.get('url'),nominal=stored,published=c['capacity'],available=round(usable,5),need=round(needs,6),
              margin=round(usable-needs,6),seconds=round(usable/watts(load),4),buffer_a=round(n,6),output_a=round(current(load),6),
              ps_a=round(amp,5),ps_w=round(amp*high,4),min_u=round(lo,6),required_min=lower,buffer_v=backup,high_v=round(high,6),
              charging=c['current'],tests=tests,eligible=all(tests.values()),refs=dev['refs'],verified=False,chosen=False)
        if qty>1:value.update(units=qty,loss_one_s=round(usable*(qty-1)/qty/watts(load),4),
                              loss_one_ok=needs<=usable*(qty-1)/qty,unit_link=dev.get('parallel',{}).get('url'))
        options.append(value)
    fit=[v for v in options if v['eligible']and v['article'] and (not package or v.get('units',1)>1)]
    if not fit:return dict(reserve_options=options,battery_selection=dict(selected=False,passed=False,rails=rails,
        all_ma=installed,peak_ma=top,calc_ma=load,kj=round(needs/1000,6),reason='Энергетическая граница или карточка не подходит'))
    selected=min(fit,key=lambda k:(k['nominal'],k['ps_a'],k['id']));selected['chosen']=True
    source=dict(capacity=selected['nominal'],published_j=selected['published'],article=selected['article'],id=selected['id'],
       voltage=selected['buffer_v'],inlet_v=spec.V_SET,sources=supply['article'],output=reg['article'],basis='Проектный подбор, паспортная ёмкость требует нагрузочного испытания')
    if 'units' in selected:
        source.update(units=selected['units'],charge_a=selected['charging'],loss_one_ok=selected['loss_one_ok'])
    selectednet=power(m,source)
    verify={s:digest(net[s])==digest(selectednet[s])for s in ('arcs','ports','default','actions')}
    ensure(all(verify.values()),'Модель накопителя потребовала изменения пути тока. Нужна полная пересборка.')
    # Integrate every interval, including repeated frames in the 600-second blackout.
    series=[]
    for row in result['blackout_current']:
        t0=2200;t1=t0+spec.RESERVE*1000
        used=0.;peak=0.;active=0.;samples=[]
        for a,b in zip(row['events'],row['events'][1:]):
            dt=(min(t1,b['t'])-max(t0,a['t']))/1000.
            if dt<=0:continue
            w=watts(a['ma'])if a['present'] else 0
            used+=dt*w;peak=max(peak,w)
            active+=dt*int(a['present'])
            samples.append(dict(t=max(t0,a['t']),end=min(t1,b['t']),current=a['ma'],seq=a['seq'],rate=round(w,6),energy=round(used,5)))
        threshold=selected['available']
        series.append(dict(id=row['name'],active=round(active,6),kj=round(used/1000,6),peak=round(peak,6),old_ok=used<=e.CAP_J*spec.EOL,
           old_nameplate_ok=used<=e.CAP_J,old_available_j=e.CAP_J*spec.EOL,
           new_ok=used<=threshold,sufficient=abs(active-spec.RESERVE)<1e-5 and used<=threshold,lost=row['lost'],
           margin=round((threshold-used)/1000,5),samples=samples))
    # Keep the original continuous envelope for comparison. Add the separate measured-equipment sizing bound.
    # This conservative envelope uses the all-on limit on follower coils and the highest модуля charging current.
    xx=equipment_demand(m,selectednet,load,selected['charging'],lo,high)
    sized=xx.summary()
    tuned=dict(sized_limits=sized['electric_limits'],sized_peaks=sized['electric_peaks'],sized_summary=sized['loading'],
               sized_electrical=sized['electrical'],sized_cases=xx.checks(),sized_meta=sized['electric_meta'])
    if result.get('trip_study'):
        from .companions import collect
        from ...panel_loaded_grading import study as loaded
        paired=collect(xx,result['adjacent_protections'],tuned['sized_electrical'])
        if experiment:=loaded(result['trip_study'],paired):
            tuned['loaded_grading']=experiment
    if 'BALANCER'in xx.data:
        p=xx.data['BALANCER']
        ctrl['_watch'].label='Лимит после подбора'
        tuned.update({'sized_'+k:v for k,v in accept_bank(xx,sized,m,ctrl,p).items()})
        tuned['sized_recovery']=headroom(xx,p)
        from .outlets import outlet_limits
        tuned['outlet_limits']=outlet_limits(xx,tuned['sized_electrical'])
        tuned.update({'sized_'+k:v for k,v in alternate(xx,xx.data['SEARCH_LIMIT']).items()})
    from ...panel_grid_review import spot_checks
    tuned['sized_scalar_checks']=spot_checks(xx,sized,tuned.get('sized_dispatch'))
    lower_bound=needs/selected['nominal']
    sizing=dict(selected=True,article=selected['article'],title=selected['label'],rails=rails,all_ma=installed,peak_ma=top,calc_ma=load,
          max_w=round(watts(load),6),wh=round(needs/3600,6),kj=round(needs/1000,6),fraction=spec.EOL,limit_fraction=round(lower_bound,6),
          actual_min=round(selected['available']/1000,4),ps_min=round(lo,4),ps_max=round(high,4),V_DC=spec.V_SET,regulator=reg['article'],
          evidence='Для оценки взята меньшая из двух паспортных энергий. 80 % доступной энергии и ±2 % уставки — параметры испытания модели. Реальная остаточная энергия, заряд с нуля, температура и время полного восстановления требуют проверки.',
          fallthrough=verify,passed=bool(any(not s['lost'] for s in series) and
              all(s['sufficient']for s in series if not s['lost'])and all(not s['sufficient']for s in series if s['lost'])and selected['eligible']))
    if 'units' in selected:
        sizing.update(units=selected['units'],charging_a=selected['charging'],loss_one_ok=selected['loss_one_ok'],
                      loss_one_s=selected['loss_one_s'])
    if package:
        v=pair['limits']
        sizing.update(disconnect=pair['article'],pair_pull_w=2*v['pull_va'],pair_hold_w=2*v['watts'],
                      source_article=supply['article'],source_w=ps['watts'],loaded_w=selected['ps_w'],
                      loss_scope='Один накопитель отключён при сохранной общей цепи. Замыкание или потерю общей шины проверяют отдельно.')
    return dict(network=selectednet,reserve_options=options,battery_selection=sizing,backup_traces=series,**tuned)
