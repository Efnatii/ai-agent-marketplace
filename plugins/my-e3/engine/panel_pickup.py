"""Compiler-owned pickup points. A contact indication, terminal voltage and a gap are distinct."""
from .common import ensure

OBSERVATIONS={
    'terminal_voltage','supply_quality','synchronism_feed','bus_voltage','low_voltage','undervoltage_coil',
    'closed','open','fast_closed','fast_open','full_gap',
}
DOMAINS={'CONTROL':'DC24','COMM':'DC24','AUX':'DC24','EPO':'DC24','WORK':'DC24','START':'DC24',
         'DRIVES':'AC240','U':'AC240','IND':'AC220IT','WATCH':'AC220IT','IT':'AC220IT',
         'RELAY':'AC220IT','REPAIR':'AC12','BYPASS_ACT':'AC240','RETURN':'AC240'}


def validate(q,k):
    if 'observe' not in q:return
    role=q['observe']
    ensure(role in OBSERVATIONS and q.get('sensing'),'Назовите объект и роль наблюдения '+k)
    kind='feedback' if role in ('open','closed','fast_closed','fast_open','full_gap') else 'monitor'
    ensure(q['kind']==kind,'Вид входа не соответствует роли '+k)


def domain_out(d):
    if d['class'] in ('converter','charger','dc_bank'):return 'DC24'
    if d['class']=='isolated':return 'AC220IT'
    if d['class']=='aux':return 'AC240'
    return d['domain']


def catalog(m,net):
    """Resolve a requested service and measurement function. Never accept a network node."""
    duties=m['duties']
    ports={a['id']:a for a in net['ports']}
    ans={}
    for name,q in m['inputs'].items():
        if q['kind'] not in ('monitor','feedback') or q.get('sensing') not in duties:continue
        key=q['sensing'];d=duties[key];z=d['zone']
        role=q.get('observe')
        if not role:
            # Explicit, scoped reader for the archived dual-entry family. Always mark the inference.
            if q['kind']!='monitor' or d['class']!='entry':continue
            table={'U':'supply_quality','F':'supply_quality','SEQ':'supply_quality',
                   'BUS':'bus_voltage','LOW':'low_voltage','YOK':'undervoltage_coil'}
            role=next((target for prefix,target in table.items()if name==prefix+'_'+z),None)
            if role is None:continue
        device=None
        service=key
        if role in ('open','closed','fast_open','fast_closed','full_gap'):
            device=key+('_FAST' if role.startswith('fast_') else '_CB')
            ensure(device in net['default'] and type(net['default'][device])is bool,'Нет механизма обратной связи '+name)
        elif role!='terminal_voltage':
            ensure(d['class']=='entry','Измерение должно относиться к вводу '+name)
            def valid(s):
                if role in ('supply_quality','synchronism_feed'):
                    return (s['class']=='premeasure' and s.get('service')==key
                            and ((s.get('mode')=='line')==(role=='supply_quality')))
                if role=='bus_voltage':return s['class']=='bus_meter' and s['zone']==z
                if role=='low_voltage':return s['class']=='residual' and s['zone']==z
                return s['class']=='release' and s.get('service')==key
            dest=[k for k,v in duties.items()if valid(v)]
            ensure(len(dest)==1,'Нужен единственный измерительный канал для '+name)
            service=dest[0]
        point=ports.get(service,{}) if not device else {}
        pins=point.get('conductors',[])
        ensure(device or len(pins)>=2,'Для измерения '+name+' нет подходящего выхода')
        if role=='low_voltage':
            device=service+'_CB'
            ensure(device in net['default'],'Нет контроля исправности измерительной цепи '+name)
        ans[name]=dict(signal=name,duty=key,role=role,service=service,device=device,pins=pins,
                       inferred='observe' not in q,domain=point.get('domain'),refs=q['refs'])
    return ans


def readings(picks,state,status,broken=()):
    """Voltage-presence proxy. No inferred frequency, residual volts or real contact health."""
    values={}
    for k,d in picks.items():
        role=d['role']
        if role=='full_gap':
            values[k]=not state[d['device']] and d['duty'] not in broken
        elif role in ('closed','open','fast_open','fast_closed'):
            values[k]=state[d['device']]==role.endswith('closed')
        elif role=='low_voltage':
            # No supply through a disconnected sensor is not evidence for a dead bus.
            values[k]=bool(state[d['device']]) and status['dead'][d['service']] and d['service'] not in broken
        else:values[k]=bool(status['ports'][d['service']])
    return values
