"""Independent static cuts, reserve-supported paths and signalling limits.

A holding path can preserve the trip circuitry without restoring the system
that initiated the command. No storage state is inferred from a dry contact.
"""
import json
from .common import ROOT,ensure


def card(data):
    group=data.get('battery_selection') or {}
    chosen=[q for q in data.get('reserve_options',()) if q.get('chosen')]
    if len(chosen)!=1 or not chosen[0].get('article') or not group.get('selected'):return
    bank=chosen[0]
    rows=json.loads((ROOT/'resources'/'catalogues'/'functional-devices.json').read_text('utf-8')).get('storage',[])
    return next((r for r in rows if r['article']==bank['article']==group.get('article')
                 and r['model']==bank.get('mode')),None)


def criteria(bank,unit,settings,peak):
    """Check energy at the declared stress. Do not equate state of charge with usable energy."""
    count=bank['units']
    duration=settings['RESERVE']
    ensure(count>=1 and peak>0 and bank['available']>0 and duration>0,'Нужны нагрузка, время и запас')
    samples=[]
    for lost in sorted({0,1}):
        rest=count-lost
        net=bank['available']*rest/count
        need=peak*duration
        samples.append(dict(lost=lost,live_units=rest,available_j=net,required_j=need,
            need_fraction=need/net if net else None,full_charge_s=net/peak,active_s=duration,
            margin_j=net-need,possible=net>=need))
    raw=bank['buffer_v']
    # Voltage error belongs to the supply. Copy it to the buffer only in
    # a separately labelled sensitivity check, never as manufacturer data.
    voltages=[]
    for label,err in (('set',0),('sensitivity',settings['V_ERR'])):
        low=raw*(1-err);high=raw*(1+err)
        threshold=max(unit['min_v'],high+unit['supply_offset_v'])
        delta=bank['min_u']-threshold
        voltages.append(dict(case=label,tolerance=err,buffer_low_v=low,buffer_high_v=high,
             minimum_v=threshold,low_v=bank['min_u'],reserve_v=round(delta,5),
             high_v=bank['high_v'],upper_margin_v=round(unit['max_v']-bank['high_v'],5),
             settable=unit['buffer_min_v']<=raw<=unit['buffer_max_v'],
             meets_input=delta>=0 and bank['high_v']<=unit['max_v'],guaranteed=False))
    pin=unit['terminals']
    active=int(unit['charging_closed'])
    thermal=settings.get('T_AMBIENT')
    shared=dict(supply_ok=1,buffer=0,output_on=1,temperature_ok=1)
    ambiguity=[dict(kind='charged',connected=True,charging=1-active,**shared),
               dict(kind='charging_with_open_wire',connected=False,charging=0,**shared)]
    return dict(energy=samples,voltage=voltages,states=ambiguity,
        status_pair=[pin['charging'],pin['common']],threshold=unit['threshold'],
        open_wire_indistinguishable=ambiguity[0]['charging']==ambiguity[1]['charging'],
        warning=unit['warning_c'],thermal_limit=unit['max_c'],ambient_c=thermal,
        warning_possible=thermal is not None and thermal>=unit['warning_c'],
        derate_conflict=len(set(unit['derate_c']))>1,
        confirmed_ready=None,control_credit=False,body_mass_kg=round(count*unit['mass_kg'],3),
        advisory='Готовность по размыканию не установлена. Проверьте целостность линии и разряд под нагрузкой.')


def tuning(model,bank,group,unit,settings):
    """Sweep declared equipment ranges. Keep selected setpoints and related tests untouched."""
    import math
    cards=list(model['resources'].values())
    source=[q for q in cards if q.get('article')==group.get('source_article') and
            q['category'] in ('source_option','reserve_source')]
    output=[q for q in cards if q.get('article')==group.get('regulator') and q['category']=='reserve_regulator']
    spec=model['measures'].get('BUFFER',{}).get('values',{})
    if len(source)!=1 or len(output)!=1 or not {'ETA_DC','LEAK'}<=spec.keys():return
    ps=source[0]['limits'];reg=output[0]['limits']
    lo=max(unit['min_v'],bank['buffer_v']*(1+settings['V_ERR'])+unit['supply_offset_v'])
    hi=min(unit['max_v'],reg['high_v'])
    result=[]
    step=.1
    # The grid is a numerical search resolution, not the hardware knob tolerance.
    for i in range(math.ceil(ps['nominal']/step-1e-8),math.floor(ps['range']/step+1e-8)+1):
        setpoint=round(i*step,1)
        low=setpoint*(1-settings['V_ERR'])-settings['DROP']
        high=setpoint*(1+settings['V_ERR'])
        if low<=0:continue
        amps=group['max_w']/(spec['ETA_DC']*low)+bank['charging']+spec['LEAK']
        margin=min(low-lo,hi-high)
        result.append(dict(set_v=setpoint,min_margin_v=round(margin,5),low=round(low,5),high=round(high,5),
                  ps_a=round(amps,6),ps_w=round(amps*high,4),fits=margin>=0 and amps<=ps['ampacity']
                  and amps*high<=ps['watts'] and reg['low_v']<=bank['buffer_v']*(1-settings['V_ERR'])))
    if not result:return
    feasible=[x for x in result if x['fits']]
    best=max(feasible,key=lambda r:(r['min_margin_v'],-abs(r['set_v']-settings['V_SET']))) if feasible else None
    return dict(n=len(result),feasible=len(feasible),delta_v=step,existing=settings['V_SET'],balanced=best,
                lo_v=round(lo,5),hi_v=hi,applied=False,
                pending=['installed_branch_limits','auxiliary_receivers','protection','temperature','adjustment'],
                source=source[0]['article'],regulator=output[0]['article'])


def replay(model,data,checks):
    """Inject exactly the original common failure. Vary only the availability of the buffer."""
    from .panel_supply import profiles
    from .panel_flow import propagate
    selected=[q for q in checks if q['kind']=='independent' and q.get('passed') is False
              and not q.get('retired') and q.get('result',{}).get('common')]
    if not selected:return []
    b=data['network']
    conditions=dict(profiles(model))
    sources=[a['start']for a in b['actions'] if a['kind']=='source']
    if len(sources)!=1:return []
    pins={k:x['pair']for k,x in data['supply_map'].items()if x['found']}
    runs=[]
    for q in selected:
        orig=q['result']
        start=conditions.get(orig['profile'])
        if not start or start.get('store'):continue
        keys=[orig['first'],orig['second']]
        if not set(keys)<=pins.keys():continue
        for device in orig['common']:
            off={x['id']:False for x in b['arcs']if x['device']==device and
                 x['kind'] not in ('protective','current_sensor','return','neutral','solid')}
            trials=[]
            for phase,stored,disabled in [('source_loss',False,{device}),('charged',True,{device}),
                                            ('store_open',True,{device,sources[0]})]:
                state,_=propagate(b,**dict(start,store=stored),observe=pins,forced=off,disabled=disabled)
                observed=state['observed']
                trials.append(dict(phase=phase,levels={k:bool(observed[k])for k in keys},
                              live=sorted(k for k in keys if observed[k]),multiple=state['multiple']))
            cold,warm,broken=trials
            consistent=not cold['live'] and not broken['live'] and not any(r['multiple']for r in trials)
            runs.append(dict(id=q['id'],ref=q['ref'],profile=orig['profile'],device=device,
                store=sources[0],pair=keys,samples=trials,consistent=consistent,
                retained=warm['live'] if consistent else [],all_maintained=consistent and len(warm['live'])==2,
                lost_with_charge=sorted(set(keys)-set(warm['live'])),original=False,approval=False))
    return runs


def examine(it,model,data,checks):
    part=card(data)
    if not part:return
    settings=model['measures'].get('STORE_DESIGN',{}).get('values',{})
    bank=next(q for q in data['reserve_options'] if q.get('chosen'))
    group=data['battery_selection']
    if not {'RESERVE','V_ERR'}<=settings.keys() or not group.get('max_w'):return
    limits=criteria(bank,part,settings,group['max_w'])
    limits['sensitivity']=tuning(model,bank,group,part,settings)
    trials=replay(model,data,checks)
    return dict(article=part['article'],source=part['links'],limits=limits,terminals=part['terminals'],
                cuts=trials,summary=dict(cuts=len(trials),partial=sum(0<len(q['retained'])<2 for q in trials),
                retained=sum(q['all_maintained']for q in trials),inconsistent=sum(not q['consistent']for q in trials),
                static_credits=0,verified=False),
                scope='Пропадание питания, заряженный резерв и потеря накопителя проверены раздельно. '
                'Время переключения, остаточная энергия и ток при КЗ требуют проверки.')
