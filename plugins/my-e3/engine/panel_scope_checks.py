"""Cross-check quoted boundary data against the actual candidate, including omissions.

The project chooses what a dimension or an offered unit represents. Such an
interpretation never confirms a supply, performance or acceptance by itself.
"""
from collections import Counter,defaultdict
from decimal import Decimal, ROUND_CEILING
import re
from .common import digest,ensure,fields,integer,rid,sequence,string
from .panel_trace import anchors

TYPES={
    'stack_mm':('limit','parts','total'),
    'capacity_n_plus':('reserve','offered','measure','channels','unit_va','demand_va'),
    'loss_inventory':(),
}


def designation(text):
    """Match complete catalogue values with typographic variations only."""
    from unicodedata import normalize
    value=normalize('NFKC',str(text)).casefold()
    return re.sub(r'\s*([-/])\s*',r'\1',re.sub('[‐‑‒–—−]','-',value.strip()))


def mm(value,quote):
    s=string(value,24)
    ensure(re.fullmatch(r'[0-9]+(?:[.,][0-9]+)?',s),'Укажите исходный размер в мм')
    nums=re.findall(r'(?<![\d.,+\-])\d+(?:[.,]\d+)?(?!\d|[.,]\d)',quote)
    ensure(s in nums,'В выдержке нет отдельного размера '+s)
    q=Decimal(s.replace(',','.'))
    ensure(0<q<=100000,'Проверьте размер в мм')
    return q


def conditions(plan,source):
    out=[]
    seen=set()
    for q in sequence(plan.get('comparisons',[]),512,True):
        fields(q,('id','kind','owner','basis','interpretation','use'),
               tuple(n for req in TYPES.values()for n in req))
        rid(q['id'])
        ensure(q['id'] not in seen,'Повтор сопоставления')
        seen.add(q['id'])
        kind=string(q['kind'])
        ensure(kind in TYPES,'Неизвестный вид сопоставления')
        fields(q,('id','kind','owner','basis','interpretation','use')+TYPES[kind])
        ensure(q['use']in ('diagnostic','condition'),'Укажите назначение проверки')
        string(q['owner'],120);string(q['interpretation'],800)
        texts=[]
        for r in sequence(q['basis'],32):
            fields(r,('ref','quote'))
            string(r['ref'],180);string(r['quote'],4000)
            item=source.get(r['ref'])
            ensure(item and len(r['quote'].strip())>=4 and
                   r['quote'] in item.get('text',''),'Нет фразы в основании · '+r['ref'])
            texts.append(r['quote'])
        if kind=='stack_mm':
            ensure(len(texts)==2,'Первое основание задаёт предел, второе содержит размеры')
            mm(q['limit'],texts[0]);mm(q['total'],texts[1])
            used=Counter()
            for item in sequence(q['parts'],100):
                fields(item,('role','value'))
                ensure(item['role'] in ('enclosure','support','clearance','unknown'),'Неизвестная часть габарита')
                mm(item['value'],texts[1]);used[item['value']]+=1
            ensure(all(count<=re.findall(r'(?<![\d.,+\-])\d+(?:[.,]\d+)?(?!\d|[.,]\d)',texts[1]).count(n)
                       for n,count in used.items()),'Повтор одного и того же размера')
        elif kind=='capacity_n_plus':
            ensure(len(texts)==2,'Укажите требование к резерву и отдельное основание о составе поставки')
            integer(q['reserve'],1,100);integer(q['offered'],0,10000)
            ensure(re.search(r'(?i)[nн]\s*\+\s*'+str(q['reserve'])+r'(?!\d)',texts[0]),
                   'В требовании нет указанной кратности резерва n+k')
            for n in ('measure','channels','unit_va','demand_va'):rid(q[n])
            ensure(len({q[n]for n in ('channels','unit_va','demand_va')})==3,
                   'Число каналов, номинал модуля и нагрузка должны браться из разных полей')
        out.append(dict(q,anchor=digest(q)))
    return out


def _stack(q,m,d):
    parts=[dict(x,mm=float(Decimal(x['value'].replace(',','.'))))for x in q['parts']]
    num=lambda s:Decimal(s.replace(',','.'))
    limit,total=(num(q[k]) for k in ('limit','total'))
    sum_mm=sum(num(x['value']) for x in parts)
    known=sum((num(x['value']) for x in parts if x['role']=='enclosure'),Decimal(0))
    missing=sum((num(x['value']) for x in parts if x['role']=='unknown'),Decimal(0))
    # A height of the whole stack by itself is not a violation of the housing limit.
    ok=False if total!=sum_mm or known>limit else None if not known or missing else True
    return ok,dict(parts=parts,sum_mm=float(sum_mm),stated_mm=float(total),matches_total=sum_mm==total,
        limit_mm=float(limit),identified_mm=float(known),unassigned_mm=float(missing),
        least_mm=float(known),most_mm=float(known+missing),stack_minus_limit_mm=float(total-limit))


def _capacity(q,m,d):
    spec=m.get('measures',{}).get(q['measure'],{})
    row=spec.get('values',{})
    out=dict(measure=q['measure'],source=spec.get('source'),offered=q['offered'],reserve=q['reserve'])
    holes=[]
    for field in ('channels','unit_va','demand_va'):
        value=row.get(q[field])
        if type(value) not in (int,float) or value<=0 or (field=='channels' and int(value)!=value):
            holes.append(q[field])
        else:out[field]=value
    if holes:return None,dict(out,missing=holes)
    n=int((Decimal(str(out['demand_va']))/Decimal(str(out['unit_va']))).to_integral_value(rounding=ROUND_CEILING))
    required=n+q['reserve']
    groups=int(out['channels'])
    def trial(units):
        left=max(0,units-q['reserve'])
        return dict(units=units,remaining=left,after_loss_va=left*out['unit_va'],
                    difference_va=left*out['unit_va']-out['demand_va'],enough=units>=required)
    return min(groups,q['offered'])>=required,dict(out,minimum=n,required=required,
        offer_case=trial(q['offered']),model_case=trial(groups),independence_verified=False,
        capability_verified=False)


def _heat(q,m,d):
    # Coil VA are an input to a loss calculation. No AC VA -> W conversion
    # without a documented loss or power factor and a valid simultaneity case.
    loads=d.get('power_components',[])
    rails=[]
    for x in d.get('coil_power',[]):
        rails.append(dict(source=x['source'],domain=x.get('domain'),all_energised_va=x.get('VA'),
                          all_known=bool(x.get('ready'))))
    devices=d.get('network',{}).get('devices',[])
    return None,dict(component_types=dict(Counter(x['kind']for x in loads)),
        power_devices=len(devices),control_components=len(loads),coils=len(d.get('coils',[])),
        current_missing=sum(x.get('ma') is None for x in loads),rails=rails,loss_w=None,
        open_inputs=['device_losses_w','simultaneous_operation','enclosure_dissipation','ambient','mounting'])


def evaluate(it,m,d,proof):
    assigned=[]
    methods={'stack_mm':_stack,'capacity_n_plus':_capacity,'loss_inventory':_heat}
    for q in it.get('screening',{}).get('comparisons',[]):
        refs=[r['ref']for r in q['basis']]
        changed=[k for k in refs if k in proof and (not proof[k].get('active',True)
                   or proof[k].get('outdated') or proof[k].get('amendment',{}).get('amendments'))]
        status,details=methods[q['kind']](q,m,d)
        if changed:status=None
        assigned.append(dict(id=q['id'],kind=q['kind'],basis=q['basis'],anchor=q['anchor'],refs=refs,
            owner=q['owner'],interpretation=q['interpretation'],changed=changed,values=details,
            under_review=[r for r in refs if proof.get(r,{}).get('review')],passed=status,
            blocking=q['use']=='condition' and status is not True,use=q['use'],accepted=False))
    return assigned


def boundaries(it,d):
    """Expose the actual join for every screened adjacent clause.

    A shared requirement label or a signal observed in any trace does not
    establish the response to losing the corresponding input.
    """
    refs,_,_=anchors(it)
    tests=defaultdict(list)
    for x in d.get('contract_results',()):
        if not x.get('retired'):tests[x['ref']].append(x['id'])
    ports={x['id']:x for x in d.get('port_profiles',[])}
    inputs={x['signal']:x for x in d.get('port_inputs',[])}
    fields=defaultdict(list)
    for p in d.get('port_points',[]):
        fields[p['interface']].append(p)
    result=[]
    screening=it.get('screening',{})
    labels=set(screening.get('plan',{}).get('boundary_scopes',['Стык']))
    # The canonical scope is in the frozen register, not the routing projection.
    scope={v['id']:v.get('scope') for v in it.get('registry',{}).get('records',[])}
    for q in screening.get('rows',()):
        if not q.get('selected') or scope.get(q['id']) not in labels:continue
        k=q['id']
        direct=refs.get(k,{})
        names=set(direct.get('external',()))
        named={n for n in direct.get('inputs',()) if n in inputs}
        inferred={s for n in named for s in inputs[n].get('sources',())}
        points=[]
        for port in sorted(names|inferred):
            f=ports.get(port,{})
            for p in fields[port]:
                sig=p['signal']
                if port not in names and sig not in named:continue
                sensor=inputs.get(sig,{})
                checks=sensor.get('reactions',[])
                points.append(dict(interface=port,signal=sig,carrier=p['carrier'],role=p['role'],
                    origin=p.get('sender'),receiver=p.get('receiver'),on_break=p.get('on_break'),
                    normal=p.get('normal'),on_stale=p.get('on_stale'),missing=p.get('missing',[]),
                    consumers=p.get('consumers',[]),expression=p.get('expression'),
                    changes=[r['id']for r in checks],meaning=p.get('meaning'),test=p.get('test'),
                    outside=bool(f.get('outside')),mapped=p.get('mapped'),direct=port in names))
        reasons=[]
        if not points:reasons.append('no_profile')
        unresolved=sorted(named-{x['signal']for x in points})
        if unresolved:reasons.append('missing_external_signal')
        if any(x['missing']for x in points):reasons.append('incomplete')
        if any(x['outside']for x in points):reasons.append('outside')
        if any(not x['changes']for x in points if x['signal'] in inputs):reasons.append('no_intervention')
        if not tests[k]:reasons.append('no_clause_test')
        result.append(dict(id=k,row=q['row'],area=q['area'],owners=q['owners'],lead=q['lead'],
            declared=sorted(names),through_input=sorted(inferred-names),signals=sorted(named),missing_signals=unresolved,
            checks=tests[k],points=points,reasons=reasons,approved=False,loss_verified=False))
    return result
