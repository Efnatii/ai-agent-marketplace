"""Synthesize a maintained operator from one or two logical position indications.

An input reports continuity, not the shaft angle. The complementary readings
describe two stable positions. A failed block or contact travel may produce
neither or both. Never impose mutual exclusion on user stimuli.
"""
from collections import Counter
from .common import ensure,fields
from .panel_technology import devices


def validate(q,n):
    x=q['selector']
    fields(x,('other','position'))
    ensure(q.get('kind')=='selector' and q.get('domain')=='DRY'
           and q.get('state') in ('pending','hypothesis','model')
           and not set(q).intersection({'contact_resource','contact_capacity','contact_policy','contact_form',
                                        'feedback_supply','sensing','observe','device_function','instrument'}),
           'Нельзя заменить установленный аппарат переключателем '+n)
    ensure(x['position'] in ('normal','turned') and (x['other'] is None or
           (type(x['other']) is str and x['other'] and x['other']!=n)),
           'Нужны разные состояния фиксируемого переключателя '+n)


def declare(item,n,cfg):
    ensure(set(cfg)=={'selector','refs'},'Укажите положение, второе состояние и основания переключателя')
    rows=[r['inputs'][n] for r in item['modules'] if n in r.get('inputs',{})]
    ensure(rows,'Неизвестное состояние '+n)
    for q in rows:
        ensure(type(cfg['refs']) is list and set(cfg['refs'])==set(q['refs']) and q['refs'],
               'Изменены основания положения '+n)
        validate(dict(q,selector=cfg['selector']),n)
    for q in rows:q['selector']=cfg['selector']


def bind(m,settings,*,draft=False):
    picked={}
    keys=set()
    units=[]
    for n,q in sorted(m['inputs'].items()):
        if 'selector' not in q or n in keys:continue
        validate(q,n)
        spec=q['selector']
        other=spec['other']
        states={spec['position']:n}
        if other is not None:
            peer=m['inputs'].get(other,{})
            if draft and 'selector' not in peer:continue
            ensure('selector' in peer and other not in keys,'Нужна вторая группа переключателя '+n)
            validate(peer,other)
            ensure(peer['selector']['other']==n and peer['selector']['position']!=spec['position']
                   and set(peer['refs']).intersection(q['refs']),'Нужны встречные состояния с общим основанием')
            states[peer['selector']['position']]=other
        ensure(not set(states.values()).intersection(settings.get('controls',{})),'Аппарат уже задан другим правилом')
        part=next((x for x in devices()['selectors'] if x['motion']=='maintained' and
                   x['positions']==2 and set(x['groups'])>=states.keys()),None)
        ensure(part,'Нет совместимого переключателя')
        host='OP.'+states.get('normal','')+'.'+states.get('turned','')
        ensure(host not in m.get('duties',{}) and all(u['id']!=host for u in units),'Повтор механизма')
        groups=[]
        for position,s in sorted(states.items()):
            g=part['groups'][position]
            role='selector_'+position
            meta=dict(article=part['article'],function=role,kind=g['kind'],pins=g['pins'],
                      block=g['block'],meaning='Рукоятка в исходном положении' if position=='normal' else
                      'Рукоятка повёрнута',manual_sha256=part['manual_sha256'],
                      source=part['catalogue'],rating=part['rating'],mount='operator')
            picked[s]=(host,g['block'],meta,list(m['inputs'][s]['refs']))
            groups.append(dict(signal=s,position=position,**g))
        spares=[dict(position=position,**g) for position,g in part['groups'].items() if position not in states]
        pins=[p for g in groups+spares for p in g['pins']]
        ensure(len(pins)==len(set(pins))==2*len(part['groups']),'Повтор вывода переключателя')
        keys.update(states.values())
        units.append(dict(id=host,signals=states,groups=groups,unwired=spares,initial={s:bool(m['inputs'][s].get('default',False)) for s in states.values()},
            **{k:part[k] for k in ('article','head','contact_body','motion','angle_deg','mounting_mm',
                 'catalogue','markings','datasheet','manual_sha256','datasheet_sha256','rating')},
            quantity=1,verified=False,scope='Проверить маркировку блоков при комплектации и коммутацию малых токов.'))
    if picked and not draft:
        ensure('distribution' in settings.get('synthesis',{}).get('technology',()),
               'Для групп аппарата включите проверку распределения сигналов')
    return picked,units


def audit(d):
    """Count complete traces, not just encounters with the two intended modes."""
    units=[]
    for unit in d.get('selector_units',()):
        active=unit['initial']
        bysignal={p['signal']:p for p in d.get('repeaters',()) if p.get('parent')==unit['id']}
        for point in d.get('wire_contacts',()):
            if point.get('operator')==unit['id']:
                bysignal[point['drive']]=dict(assigned=True,origin=point['supply'],gate=point['kind'],
                   mechanical=point.get('mechanical'),released_input=point.get('released_input'),pins=point['pins'])
        checks=[]
        for group in unit['groups']:
            port=bysignal.get(group['signal'],{})
            checks.append(dict(signal=group['signal'],physical=group['kind'],feed=port.get('origin'),
                actual=port.get('pins'),valid=bool(port.get('assigned') and port.get('mechanical')==group['kind']
                    and port.get('pins')==group['pins'] and port.get('gate')=='no'
                    and port.get('released_input')==(group['kind']=='nc'))))
        seen=Counter()
        examples={}
        normal=unit['signals'].get('normal')
        turned=unit['signals'].get('turned')
        for run in d.get('scenarios',()):
            state=active.copy()
            modes=set()
            for step in run['trace']:
                for k in active:state[k]=bool(step['delta'].get(k,state[k]))
                if normal is None or turned is None:
                    key='closed' if state[normal or turned] else 'open'
                else:key=('neither','turned','normal','both')[2*int(state[normal])+int(state[turned])]
                modes.add(key)
                examples.setdefault(key,dict(case=run['id'],ms=step['t'],passed=run['passed']))
            seen.update(sorted(modes))
        units.append(dict(**unit,channels=checks,states=dict(seen),examples=examples,
                          connected=all(q['valid'] for q in checks),motion_confirmed=False))
    return units
