"""Functional graph boundary. Keep opens, protection, metering and mode changes."""
from collections import Counter,defaultdict
from .common import ensure

PASS_THROUGH={'terminal','terminal_block','junction','junction_box','distribution_box',
              'connector','splice','wire_joint','feed_through','feedthrough','pass_through',
              'passthrough','coupler','ferrule','клемма','клеммник','распредкоробка','проходная'}
BEHAVIOUR={'protective','neutral','return','solid','breaker','rcd','rcd_sensor','fuse','isolator',
           'diode','contactor','switch','converter','acdc','storage','transfer','regulated',
           'current_sensor','shunt','stabilizer','limiter','isolation','disconnect','meter','relay',
           'voltage_sensor','test_switch','test_block','fused_terminal','surge','dc_block'}


def classify(item,poles=(),used=False):
    """Only explicit identity transport can be treated as a wiring detail.

    A normally closed switch can still interrupt. One physical pole is never
    joined to the next by a shared product ID.
    """
    attributes={str(item.get(key,'')).strip().casefold().replace('-','_').replace(' ','_')
                for key in ('kind','class','role','function','behavior','connection','category')}
    # An owner identifies a party, not an electrical action by itself.
    signal=bool(item.get('drive') or item.get('target') or used or
                item.get('coil') or item.get('sensor') or item.get('gate') or item.get('disconnect') or
                item.get('protection') or item.get('fuse') or item.get('sensing') or item.get('switching'))
    if (signal or attributes&BEHAVIOUR or
            any(q.get('gate') is not None or q.get('when',True) is not True or
                q.get('kind') in BEHAVIOUR or q.get('directional') for q in poles)):
        return 'functional'
    if (attributes&PASS_THROUGH or item.get('continuity')=='permanent'
            or item.get('identity_transport') is True or item.get('wiring_only') is True):
        return 'installation'
    # Never discard an unknown function from the circuit.
    return 'unclassified'


def verify(data):
    net=data.get('network',{})
    links=defaultdict(list)
    for edge in net.get('arcs',[]):links[edge.get('device')].append(edge)
    tied={a.get(k)for a in net.get('actions',[]) for k in ('start','end') if a.get(k)}
    excluded=[]
    unknown=[]
    permanent=[]
    count=Counter()
    for where,entries in (('network',net.get('devices',[])),('repeaters',data.get('repeaters',[])),
                          ('receivers',data.get('receivers',[]))):
        for v in entries:
            key=v.get('id',v.get('signal'))
            kind=classify(v,links[key],key in tied)
            if kind=='unclassified' and where=='repeaters' and v.get('signal') and v.get('gate'):kind='functional'
            if kind=='unclassified' and where=='receivers' and v.get('signal') and v.get('behavior'):kind='functional'
            count[where]+=1
            if kind=='installation':
                excluded.append(key)
                permanent.extend(dict(device=key,pole=a.get('pole'),left=a['left'],right=a['right'])
                                 for a in links[key] if 'left'in a and 'right'in a)
            elif kind=='unclassified':unknown.append(key)
    n=sum(count.values())
    passed=False if excluded else None if not n or unknown else True
    return passed,dict(unwanted=excluded,unclassified=unknown,individual_conductors=permanent,
                       devices=count['network'],control=n-count['network'],scope=dict(count))


def check_emission(network):
    """Stop a bad recipe before a passive joint could appear as a switchable device."""
    _,scope=verify({'network':network})
    ensure(not scope['unwanted'],'В электрическую модель попал монтажный посредник. '
           'Оставьте непрерывную сеть каждого полюса в правиле синтеза. '
           +', '.join(map(str,scope['unwanted'][:8])))
    return network
