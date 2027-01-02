"""Independent motor and undervoltage operating paths.

No delivery-time guarantee is inferred from a voltage threshold. A named
compatibility observation is kept beside the two limiting experiments.
"""
from .panel_technology import devices
from .common import ensure


def catalogue(m,duty,coil):
    from .panel_rules import VOLTAGES
    breaker=m['resources'].get(duty.get('breaker_resource'),{})
    domain=coil['domain']
    choices=[]
    for part in devices().get('minimum_voltage',()):
        if (part['class']!=coil.get('strategy') or breaker.get('article')not in part['family']
                or domain.startswith('AC')!=part['ac']
                or not part['min_v']<=VOLTAGES[domain]<=part['max_v']):
            continue
        cards=set()
        for x in m['inputs'].values():
            if x.get('sensing')!=duty['id'] or x.get('observe') not in ('closed','open','tripped'):continue
            cards.add(m['resources'].get(x.get('contact_resource'),{}).get('article'))
        slots=part.get('companions',{})
        known={code for slot in slots.values() for code in slot}
        chosen={key:sorted(cards.intersection(options)) for key,options in slots.items()}
        fits=bool(cards) and cards<=known and all(len(options)<=1 for options in chosen.values())
        choices.append(dict(profile=part['article'],pins=part['pins'],slot=part['mount'],
                fits_declared_aux=fits,selected_slots=chosen,service_v=VOLTAGES[domain],
                opening_ms=part.get('opening_ms'),name=part['label'],manual=part['manual'],
                dropout=part['release_pu'],reset_above=part['reset_above_pu'],
                max_va_exclusive=part['max_va_exclusive'],approval=False))
    return choices


class Opener:
    """Distinct clocks. The loss of one command cannot lend time to another."""
    def __init__(self,plan,overrides=None):
        self.plan=plan
        self.assumptions=overrides or {}
        self.starts={}
        for name,value in self.assumptions.items():
            ensure(name in plan and 'undervoltage_hold'in plan[name]['commands'] and
                   (value is None or type(value)is int and value>0),'Укажите физический канал отключения')
    def clear(self,d):
        self.starts.pop(d,None)

    def sample(self,d,t,motor,power,lost):
        info=self.plan[d]
        now=info['timings']['open_ms']
        clocks=self.starts.setdefault(d,{})
        held=bool(power and 'motor' in clocks and info['kind']=='pulse'
                  and info.get('open_min_ms') is not None and t-clocks['motor']>info['open_min_ms'])
        if power and (motor or held):clocks.setdefault('motor',t)
        else:clocks.pop('motor',None)
        # With no independently documented time the existing movement point
        # only supplies a comparative trace. It may never qualify a release.
        delay=self.assumptions.get(d,now)
        if lost and delay is not None:clocks.setdefault('voltage',t)
        else:clocks.pop('voltage',None)
        if not clocks:return None
        due,reason=min((at+(now if key=='motor' else delay),key)for key,at in clocks.items())
        return dict(start=clocks[reason],due=due,close=False,open_command=reason=='motor',mechanism=reason,
                    reference_only=reason=='voltage' and d not in self.assumptions)


def phases(run,target,at):
    """Attribute only the parallel interval active at the studied loss.

    The power graph proves separation. A switch command, an indication
    and a predicted stroke do not prove it. Two simultaneous mechanisms
    are recorded as simultaneous, not selected by model iteration order.
    """
    records=run.get('plant_events',())
    active=None
    broken=None
    separated_at=None
    first_parallel=None
    changed=[]
    for i,e in enumerate(records):
        if e['event']!='parallel':continue
        if e['active']:
            active=e['t']
        elif active is not None:
            if active<=at<=e['t']:
                first_parallel=active
                separated_at=i
                broken=e['t']
                break
            active=None
    if first_parallel is None and active is not None and active<=at:
        first_parallel=active
    fast=fast_command=None
    final_fast=final_main=None
    restart=False
    for i,e in enumerate(records):
        t=e['t']
        if first_parallel is None or t<first_parallel:continue
        if separated_at is not None and i>separated_at and e['event']=='parallel' and e['active']:
            restart=True
            break
        same=e.get('duty')==target
        if same and e['event']=='motion' and not e.get('welded',False):
            final_main=e.get('close')
        if e.get('role')=='fast' and same:
            if e['event']=='switch':final_fast=e.get('position')
            if e['event']=='command' and not e.get('to',True) and fast_command is None:fast_command=t
            if e['event']=='switch' and not e.get('position',True) and fast is None:fast=t
        if broken is None or t!=broken or i>=separated_at:continue
        if e['event']=='motion' and not e.get('welded',False) and e.get('close') is False:
            changed.append(dict(duty=e['duty'],mechanism=e.get('mechanism','unidentified'),
                            reference_only=bool(e.get('reference_only'))))
        elif e['event']=='switch' and e.get('position') is False:
            changed.append(dict(duty=e['duty'],mechanism=e.get('role','unidentified'),reference_only=False))
    mechanisms=sorted({q['mechanism'] for q in changed if q['duty']==target})
    method='concurrent' if len(mechanisms)>1 else mechanisms[0] if mechanisms else None
    confirmed=(broken is not None and bool(changed) and
               all(q['duty']==target and q['mechanism'] in ('motor','voltage','fast')for q in changed))
    return dict(parallel=first_parallel,break_at=broken,fast_at=fast,fast_command=fast_command,
                duration_ms=broken-first_parallel if broken is not None else None,
                break_events=changed,attributed=confirmed,first_mechanism=method if confirmed else None,
                parallel_reappeared=restart,
                dual_open=bool(confirmed and final_fast is False and final_main is False and not restart),
                event_check=run.get('event_observation',{}).get('passed'))


def bindings(m,data):
    """Resolve the actual two wires without changing the selected sequence."""
    result=[]
    duties={d['duty']:d for d in data.get('drive_models',()) if 'undervoltage_hold'in d['commands']}
    if not duties:return []
    ports={p['id']:p['conductors'] for p in data['network']['ports']}
    for target,drive in duties.items():
        name=drive['commands']['undervoltage_hold']
        coil=m['logic'][name]
        options=catalogue(m,m['duties'][target],coil)
        release=[d['id'] for d in m['duties'].values() if d['class']=='release' and d.get('service')==target]
        feed=data.get('supply_map',{}).get(coil['supply'],{}).get('pair')
        actual=next((x for x in data.get('circuits',()) if x['signal']==name),{})
        pair=[actual.get('source'),actual.get('back')]
        required=ports.get(release[0]) if len(release)==1 else None
        report=dict(duty=target,signal=name,profile=options,actual=pair,required=required,
                    same_supply=bool(required and feed==required==pair),traces=[],approval=False,
                    assumption_ms=drive['timings']['open_ms'],verified_open_ms=None,
                    scope='Питание и предел тока по выбранному исполнению. Время не подтверждено.')
        result.append(report)
    return result


def probe(m,data):
    """Accelerated and mechanically unavailable UVR are sensitivity endpoints.

    They are not certified delay bounds and never become acceptance scenarios.
    """
    from .panel_sequence import simulate
    from .panel_wired import Compiled
    result=[]
    ctrl=None
    for report in bindings(m,data):
        target=report['duty']
        report['scope']='Чувствительность к отпусканию. 1 мс — шаг модели. Отказ — расцепитель не действует.'
        result.append(report)
        def stamp(a):
            first=next((z for z in a['plant_events'] if z['duty']==target and
                    z['event']=='motion' and not z['close'] and not z['welded'] and z['t']>=at),None)
            return dict(**phases(a,target,at),open_at=first['t'] if first else None,
                        path=first.get('mechanism') if first else None,
                        matched=a['passed'],equivalent=a['equivalents'],
                        failed=[x['t']for x in a['checks'] if not x['passed']][:8])
        for a in data.get('scenarios',()):
            case=m['scenarios'].get(a['id'])
            if not case or 'field'not in case:continue
            event=next((x for x in a.get('plant_events',()) if x['duty']==target and
                        x['event']=='release_loss'),None)
            if event is None:continue
            if ctrl is None:ctrl={**data,'_network':data['network'],'_compiled':Compiled(m,data)}
            at=event['t']
            row=dict(id=a['id'],at=at,reference=stamp(a))
            for key,delay in [('first_step',1),('failure',None)]:
                row[key]=stamp(simulate(m,{**ctrl,'_release_response':{target:delay}},case))
            report['traces'].append(row)
    return result
