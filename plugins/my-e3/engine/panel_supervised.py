"""Screen conditional remote line supervision without assigning an OEM output.

Approximate equivalent source only. Bounds are resistance margins under
that approximation, not guaranteed trip limits. No new input is accepted.
"""
from functools import lru_cache
import json
from .common import ROOT,ensure


@lru_cache(None)
def devices():
    data=json.loads((ROOT/'resources'/'catalogues'/'line-detectors.json').read_text('utf-8'))
    ensure(data['version']==1,'Неизвестная карта контроля шлейфа')
    return data['receivers']


def predict(card,series,parallel,copper=0):
    ensure(0<=copper and card['series_ohm'][0]<=series<=card['series_ohm'][1]
           and parallel==card['parallel_ohm'],'Пределы карты шлейфа')
    u=card['open_typ_v']
    ri=1000*u/card['short_typ_ma']
    def model(name,ohm):
        i=0. if ohm is None else 1000*u/(ri+ohm)
        flag=('broken' if i<=card['line_break_le_ma'] else
              'shorted' if i>card['line_short_gt_ma'] else
              'open' if i<card['low_ma'] else 'closed' if i>card['high_ma'] else 'transition')
        return dict(case=name,resistance_ohm=ohm,ma=round(i,6),class_name=flag,
                    permits=flag=='closed' if flag!='transition' else None,fault=flag in ('broken','shorted'))
    statuses=[model('normal',series+copper),model('demand',series+parallel+copper),
          model('broken',None),model('wire_short',copper),model('stuck_closed',series+copper),
          model('shunted_switch',series+copper),model('lost_series',copper),
          model('lost_parallel',None),model('short_parallel_during_demand',series+copper)]
    by={s['case']:s for s in statuses}
    return dict(series_ohm=series,parallel_ohm=parallel,copper_ohm=copper,states=statuses,
          detect_short_under_ohm=round(1000*u/card['line_short_gt_ma']-ri,4),
          normal_under_ohm=round(1000*u/card['high_ma']-ri-series,4),
          collision=[s['case'] for s in statuses if s['case']!='normal'
                     and s['ma']==by['normal']['ma']],weld_visible=False,
          separated_nominally=(by['normal']['permits'] and by['demand']['permits'] is False
                               and by['broken']['fault'] and by['wire_short']['fault']))


def common_faults():
    """Compare the same command with no assumed additional conductors."""
    result=[]
    for n in (1,2):
        for name in ('plain','end_of_line'):
            for issue in ('healthy','first_contact_stuck','bridge_at_switch','pair_shorted',
                          'pair_broken','shared_origin_stuck','output_weld'):
                contacts=[False]*n
                if issue=='first_contact_stuck':contacts[0]=True
                if issue in ('bridge_at_switch','shared_origin_stuck'):contacts=[True]*n
                held=all(contacts)
                if issue=='pair_broken':held=False
                elif issue=='pair_shorted':held=name=='plain'
                if issue=='output_weld':held=True
                result.append(dict(channels=n,method=name,issue=issue,released=not held,
                    upstream_change=n>1,conditional=True))
    return result


def proposals(model,d,proofs):
    records=[]
    taken=set()
    coils={q['id']:q for q in d.get('coils',())}
    for obs in proofs:
        name=obs['source']
        if name in taken or not obs['opening']:continue
        taken.add(name)
        rail=d['supply_map'].get(obs['rail'],{})
        if not rail.get('found') or rail.get('domain')!='DC24':continue
        loads=next((g['feeds'] for g in d.get('group_usage',()) if g.get('owner')==obs['contact']
                    and 'feeds'in g and g.get('drive')==name),[])
        known=bool(loads) and len(loads)==obs['receivers'] and all(
            coils.get(k,{}).get('ma') and coils[k]['supply']==obs['rail'] for k in loads)
        normal=round(sum(coils[k]['ma'] for k in loads),4) if known else None
        low=[]
        for item in proofs:
            if item['source']!=name:continue
            r=model['scenarios'][item['case']]
            at=item['ms']
            recovery=next((a['t']for a in r['steps'] if a['t']>at and a['set'].get(name)),None)
            low.append(dict(id=item['case'],actual_ms=recovery-at if recovery else None,
                     model_gap_ms=item['deadline']-at))
        for dev in devices():
            if not dev.get('nc'):continue
            # Compare finite standard values at zero lead resistance.
            options=[predict(dev,r,dev['parallel_ohm'])for r in (470,680,1000,1500,1800)
                     if dev['series_ohm'][0]<=r<=dev['series_ohm'][1]]
            def margin(r):
                a,b=r['states'][:2]
                return min(a['ma']-dev['high_ma'],dev['line_short_gt_ma']-a['ma'],
                           dev['low_ma']-b['ma'],b['ma']-dev['line_break_le_ma'])
            best=max(options,key=margin)
            records.append(dict(source=name,rail=obs['rail'],loads=loads,device=dev,ma=normal,
                extra_max_ma=dev['max_input_ma'],selected_ohm=best['series_ohm'],
                evaluated=[dict(ohm=o['series_ohm'],margin_ma=round(margin(o),6))for o in options],
                facts=best,events=low,reviewed=False,results=common_faults(),
                limitations=['remote_contact','lead_resistance','resistor_tolerance','inductive_load',
                     'timing','independence','installation','suitability'],approval=False,applied=False))
    return records
