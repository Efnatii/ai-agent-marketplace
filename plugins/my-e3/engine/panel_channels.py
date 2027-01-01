"""Model read-only protocol exports separately from copper.

The compiled expression is an expected payload, not a PLC program or a
fabricated register address. A missing reply, an unbound address, a missing
power supply and a received zero have different quality states.
"""
from collections import defaultdict, Counter
import z3

from . import formula as F, formal
from .common import digest,ensure
from .panel_control import body,parse,query


def quality(*,powered,registered,online,value):
    if not powered:return 'no_supply',None
    if not registered:return 'register_missing',None
    if online is not True:return 'no_reply',None
    if type(value) is not bool:return 'invalid_payload',None
    return 'good',value


def medium(raw):
    name=''.join(raw.casefold().split()).replace('-','')
    return {'modbusrtu':'modbus_rtu','modbustcp':'modbus_tcp',
            'canopen':'canopen','profinet':'profinet','profibusdp':'profibus_dp'}.get(name)


def outputs(m,feed):
    """Only exclusively transmitted, read-only data sinks qualify.

    Keep any physical user, safety/actuation path, mixed medium, timer,
    dry contact, explicit load or shared device in the normal compiler.
    """
    uses=defaultdict(list)
    for endpoint in m.get('external',{}).values():
        if endpoint.get('expression'):
            for key in F.names(parse(endpoint['expression'])):uses[key].append(endpoint)
    local={s for s,_ in m.get('arcs',[])}
    for table in ('duties','actions'):
        for row in m.get(table,{}).values():
            local.update(s for s in row.values() if isinstance(s,str) and s in m['logic'])
    channels={}
    for n,endpoints in sorted(uses.items()):
        q=m['logic'].get(n,{})
        if (q.get('role')!='data' or n in local or q.get('behavior','comb')!='comb'
                or any(z in q for z in ('group','target','required','reset','strategy','load_ma','pickup_ma'))
                or q.get('critical') or any(n in z for z in m['settings'].get('separate',[]))):continue
        bus=q.get('supply')
        if not (bus and feed.get(bus,{}).get('found')):continue
        if not all(e.get('direction')=='out' and medium(e.get('medium',''))
                   and parse(e['expression'])==n for e in endpoints):continue
        # The installed register and remote reader require independent
        # acceptance. Mere protocol support never discharges this obligation.
        ports=[dict(id=e['id'],bus=medium(e['medium']),owner=e.get('owner'),purpose=e.get('purpose'),
                    register=None,confirmed=False,declared=e.get('confirmed',False)) for e in endpoints]
        spec=body(n,dict(q,expr=q.get('intent',q['expr'])))
        planned=body(n,q)
        term=F.simplify(F.normalize(planned))
        variables=sorted(F.names(spec)|F.names(planned))
        env={x:z3.Bool(x) for x in variables}
        st,ex=query(formal.expr(term,env)!=formal.expr(spec,env),env)
        ensure(st=='unsat','Не подтверждена формула передаваемого значения '+n)
        channels[n]=dict(signal=n,title=q.get('title'),supply=bus,source=feed[bus].get('source'),
                         variables=variables,ports=ports,program=term,expected=q.get('intent',q['expr']),
                         status=st,formula_verified=True,transmission_verified=False,
                         refs=sorted(set(q.get('refs',[])).union(*(e.get('refs',[]) for e in endpoints))),
                         proof=digest([spec,planned,term,ports,feed[bus]]))
    return channels


def evaluate(term,levels):
    op=term[0]
    if op=='no':return bool(levels[term[1]])
    if op=='nc':return not levels[term[1]]
    if op=='&':return all(evaluate(x,levels) for x in term[1:])
    if op=='|':return any(evaluate(x,levels) for x in term[1:])
    raise ValueError('Операция в передаваемом значении не определена')


def observe(channels,watch):
    """Compare every distinct sampled model level. No observation here is
    an acknowledgement from a real remote device."""
    index={name:i for i,name in enumerate(watch.keys)}
    result=[]
    for key,c in channels.items():
        counts=Counter()
        for row in watch.reports:
            bits={name:bool(row[index[name]]) for name in c['variables']}
            level=evaluate(c['program'],bits)
            counts['mismatches']+=int(level!=bool(row[index[key]]))
            if not bits[c['supply']]:counts['without_supply']+=1
            else:counts['ones' if level else 'zeros']+=1
        result.append(dict(signal=key,frames=len(watch.reports),ports=[e['id'] for e in c['ports']],
                   with_supply_false=counts['zeros'],with_supply_true=counts['ones'],
                   without_supply=counts['without_supply'],mismatches=counts['mismatches'],
                   passed=bool(watch.reports and not counts['mismatches']),transport='register_missing'))
    return result
