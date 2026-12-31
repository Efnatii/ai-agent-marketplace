"""Separate intent, the selected transport and observations at the product boundary.

A declared end, a level in the control model, a cabinet terminal and a returned
state are four different things. No field here grants an operator's acceptance.
"""
from collections import defaultdict, Counter
from .common import fields, ensure, pick, string, integer, sequence, unique
from . import formula as F

SHAPES={
    'port_profile':(('interface','carrier','origin','sink','points'),('channel','address','watchdog_ms')),
    'pair_bank':(('bundle','size','members'),()),
    'reply_path':(('interface','ack','signal','feedback','cases'),('limit_ms',)),
}
CARRIER=('level','bus','loop','measurement','transit','permit','command','outside')
ROLES=('signal','quality','alarm','measurement','status','permission','setpoint','command','receipt','protection','trip','passive')
STATES=('low','high','hold','unknown','invalid','zero')
BASIC=('signal','meaning','role')
DETAIL=('quantity','unit','source','line','address','register','quality','convert','normal','on_break','on_stale','consumer','physical')

def members(port):
    return set(port.get('receives',())) | (F.names(F.parse(port['expression'])) if port.get('expression') else set())


def validate(q,model):
    def port(k):
        string(k,32)
        if model is not None:
            ensure(k in model['external'],'Нет стыка '+k)
            return model['external'][k]
    kind=q['kind']
    if kind=='pair_bank':
        string(q['bundle'],180)
        size=integer(q['size'],1,65536)
        used=set()
        for row in sequence(q['members'],1024):
            fields(row,('interface',),('slot','same_as'))
            name=row['interface']
            source=port(name)
            if source:
                ensure(source['direction']!='outside','Нельзя назначить внешнюю цепь изделию')
            ensure(name not in used,'Повтор канала в одном пучке')
            if 'slot'in row:integer(row['slot'],1,size)
            if 'same_as'in row:
                ensure('slot' not in row,'У общего канала номер пары задают один раз')
                parent=port(row['same_as'])
                ensure(row['same_as'] in used,'Нет ранее указанного общего канала')
                if source:
                    ensure(parent['direction']==source['direction'] and members(source) and
                           (parent.get('expression'),parent.get('receives'))==(source.get('expression'),source.get('receives')),
                           'У независимых состояний разное назначение. Нужен мультиплексор или отдельная пара.')
            used.add(name)
        return
    src=port(q['interface'])
    if kind=='reply_path':
        target=port(q['ack'])
        for k in ('signal','feedback'):string(q[k],16)
        unique(q['cases'],160)
        if 'limit_ms'in q:integer(q['limit_ms'],1,10**8)
        if src:
            ensure(src['direction'] in ('out','both') and target['direction']in ('in','both'),
                   'Нужны выход и отдельный возврат')
            ensure(q['signal'] in members(src) and q['signal'] in model['logic'] and src.get('expression')==q['signal'],
                   'На выходе требуется прямая команда')
            ensure(q['feedback']in members(target) and q['feedback']in model['inputs'] and target.get('expression')==q['feedback'],
                   'Подтверждение должно поступать по отдельному входу')
            ensure(set(q['cases'])<=model['scenarios'].keys(),'Нет опыта для регистрации ответа')
        return
    pick(q['carrier'],CARRIER)
    for k in ('origin','sink','address','channel'):
        if k in q:string(q[k],220)
    if 'watchdog_ms' in q:integer(q['watchdog_ms'],1,10**8)
    if src:
        ensure((src['direction']=='outside')==(q['carrier']=='outside'),'Внешняя функция остаётся на стороне смежника')
    keys=set()
    for item in sequence(q['points'],128):
        fields(item,BASIC,DETAIL)
        key=string(item['signal'],60)
        ensure(key not in keys,'Повторное описание одной величины')
        keys.add(key)
        string(item['meaning'],250)
        pick(item['role'],ROLES)
        for k in ('normal','on_break','on_stale'):
            if k in item:pick(item[k],STATES)
        for k in set(item)&set(DETAIL)-{'normal','on_break','on_stale'}:string(item[k],200)
        if item['role'] in ('measurement','setpoint'):
            ensure('quantity' in item and 'unit' in item,'Укажите величину и единицу')
        if src:
            ensure(key in members(src) or item['role']in ('measurement','setpoint','passive'),
                   'Величина не связана с объявленным стыком '+key)
            if 'line'in item:ensure(item['line']in model['duties'],'Нет указанной линии')
            if 'convert'in item:ensure(item['convert']in model['resources'],'Преобразователь должен иметь карточку')
            if 'quality'in item:ensure(item['quality']in model['inputs'],'Нет первичного сигнала качества')
            if model['inputs'].get(key,{}).get('kind')=='telemetry':
                ensure(q['carrier']=='bus','Телеметрия требует отдельного преобразования из протокола')
    if src:ensure(members(src)<=keys,'Есть неописанные сигналы стыка')


def bank(q):
    slots=defaultdict(list)
    paths={}
    rows=[]
    for r in q['members']:
        k=r['interface']
        parent=paths.get(r.get('same_as'),k)
        paths[k]=parent
        if 'slot'in r:slots[r['slot']].append(k)
    numbers={t:v for v,keys in slots.items() for t in keys}
    overlaps={str(k):v for k,v in sorted(slots.items()) if len(v)>1}
    for k,v in paths.items():
        slot=numbers.get(v)
        rows.append(dict(interface=k,slot=slot,same_as=v if k!=v else None,
                         duplicate=slot is not None and str(slot)in overlaps))
    required=len(set(paths.values()))
    missing=sum(x['slot']is None for x in rows)
    excess=max(required-q['size'],0)
    return (False if overlaps or excess else None if missing else True),dict(
        bundle=q['bundle'],items=rows,size=q['size'],needed=required,used=len(slots),
        without_slot=missing,excess=excess,conflicts=overlaps,physical_approval=False)


def _line(ref,data):
    if not ref:return None
    cols=[x for x in data.get('instrument_channels',[]) if x.get('service')==ref or x.get('duty')==ref]
    channels=[x for x in data.get('ct_circuits',[])if x.get('service')==ref]
    return dict(id=ref,pickups=sorted({x['signal'] for x in cols if x.get('signal')}),
                ct=sorted({x['device']for x in channels}),phases=sorted({x['phase']for x in channels}))


def profile(q,model,data):
    name=q['interface']
    role=next((x for x in data.get('interface_roles',())if x['id']==name),{})
    active=members(model['external'][name])
    result=[]
    for item in q['points']:
        key=item['signal']
        incoming=model['inputs'].get(key,{}) if key in active else {}
        outgoing=model['logic'].get(key,{}) if key in active else {}
        live=bool(incoming or outgoing)
        transport=q['carrier']
        line=_line(item.get('line'),data)
        missing=[]
        if transport not in ('measurement','outside') and not (item.get('address') or q.get('address')):
            missing.append('address')
        if item['role'] in ('measurement','setpoint'):
            if not (line and (line['ct'] or line['pickups']) or item.get('source')):missing.append('source')
            if item['role']=='setpoint' and not live:missing.append('numeric_transmission')
            if item['role']=='measurement' and not live:missing.append('value')
        if incoming and not item.get('source',incoming.get('source')):missing.append('origin')
        if incoming and transport not in ('outside','measurement','transit'):
            for k in ('normal','on_break'):
                if item.get(k,'unknown')=='unknown':missing.append(k)
        if transport=='bus' or item['role']=='setpoint':
            if 'register'not in item:missing.append('register')
            if 'quality'not in item and item['role']!='quality':missing.append('quality')
            if item.get('on_stale','unknown')=='unknown':missing.append('on_stale')
            if not q.get('watchdog_ms'):missing.append('watchdog_ms')
        consumers=sorted(t for s,t in model.get('arcs',[]) if s==key) if incoming else []
        if incoming.get('kind')=='telemetry' and consumers:
            # Even a catalogued converter cannot prove its protocol settings.
            converter=model['resources'].get(item.get('convert'),{})
            if not (converter.get('article') and converter.get('source')):missing.append('conversion')
            else:missing.append('mapping_review')
        result.append(dict(**item,source_description=incoming.get('source'),kind=incoming.get('kind') or outgoing.get('role'),
            mapped=live,basis=line,consumers=consumers,expression=outgoing.get('expr'),missing=missing))
    missing=sorted({k for p in result for k in p['missing']})
    return (None if missing or not role or role['role']=='outside' else True),dict(
        interface=name,carrier=q['carrier'],origin=q['origin'],sink=q['sink'],channel=q.get('channel'),
        address=q.get('address'),watchdog_ms=q.get('watchdog_ms'),points=result,missing=missing,
        physical_approval=False,declared_only=True)


def replies(q,data):
    # A level already high before the command is not evidence of its execution.
    # A return at the same simulated instant does not establish causal order.
    replies=[]
    for name in q['cases']:
        case=next((x for x in data.get('scenarios',()) if x['id']==name),None)
        if case is None:
            replies.append(dict(case=name,status='absent',passed=None))
            continue
        command=feedback=False
        step=None
        count=0
        def close(record,t,how):
            elapsed=t-record['begin']
            record.update(end=t,elapsed_ms=elapsed,status=how,passed=None)
            limit=q.get('limit_ms')
            if how=='returned' and limit and not record['preset']:
                record['passed']=elapsed<=limit
                if elapsed>limit:record['status']='late'
            if how=='unanswered' and limit and elapsed>=limit and not record['preset']:
                record.update(passed=False,status='timeout')
            if case.get('uncertain') or not case.get('equivalents',True):record['passed']=None
            replies.append(record)
        for ev in case['trace']:
            t=ev['t'];delta=ev['delta']
            new=bool(delta.get(q['signal'],command))
            ack=bool(delta.get(q['feedback'],feedback))
            if step and not new:
                close(step,t,'cancelled' if not q.get('limit_ms') or t-step['begin']<=q['limit_ms'] else 'unanswered')
                step=None
            if new and not command:
                count+=1
                step=dict(case=name,begin=t,preset=feedback,initial=t==0)
            if step and ack:
                close(step,t,'preexisting' if step['preset'] else 'simultaneous' if t==step['begin'] else 'returned')
                step=None
            command,feedback=new,ack
        if step:close(step,case['duration'],'unanswered')
        if not count:replies.append(dict(case=name,status='not_requested',passed=None))
    verdicts={x['passed']for x in replies}
    return (False if False in verdicts else True if verdicts=={True} else None),dict(
        interface=q['interface'],ack=q['ack'],signal=q['signal'],feedback=q['feedback'],
        limit_ms=q.get('limit_ms'),events=replies,scope='События на входах модели. Факт останова смежного механизма проверяют отдельно.',
        physical_approval=False)


def measure(q,model,data):
    if q['kind']=='pair_bank':return bank(q)
    if q['kind']=='reply_path':return replies(q,data)
    return profile(q,model,data)


def collect(model,data,checks):
    active=[t for t in checks if not t['retired']and t['kind'] in SHAPES]
    def checked(t):
        return dict(t['result'],test=t['id'],ref=t['ref'],passed=t['passed'],use=t['use'])
    banks=[checked(t)for t in active if t['kind']=='pair_bank']
    answers=[checked(t)for t in active if t['kind']=='reply_path']
    profiles=defaultdict(list)
    points=[]
    for t in active:
        if t['kind']!='port_profile':continue
        row=checked(t)
        profiles[row['interface']].append(row)
        for v in row['points']:
            points.append(dict(v,interface=row['interface'],test=t['id'],ref=t['ref'],carrier=row['carrier'],
                               sender=row['origin'],receiver=row['sink'],watchdog_ms=row['watchdog_ms'],
                               endpoint=v.get('address') or row['address'],complete=not v['missing'],verified=False))
    reactions=defaultdict(list)
    for t in checks:
        if t.get('retired') or t['kind']!='contrast':continue
        r=t['result']
        for k in sorted({p['input']for p in r.get('changes',())}):
            reactions[k].append(dict(id=t['id'],case=r.get('case'),passed=t['passed'],points=r.get('points',[])))
    signals=set()
    lead=[]
    by_key=defaultdict(list)
    for p in points:by_key[p['interface'],p['signal']].append(p)
    for v in data.get('interface_roles',()):
        k=v['id']
        port=model['external'][k]
        info=profiles[k]
        lead.append(dict(id=k,owner=v['owner'],direction=port['direction'],title=v['title'],role=v['role'],
            purpose=port['purpose'],declared_medium=port['medium'],receives=v['inputs'],local=v['local'],
            scope_confirmed=port['confirmed'],outside=port['direction']=='outside',downstream=v['downstream'],
            impacts=v['affected'],targets=v['targets'],references=v['refs'],missing=sorted(set(v['flags']) |
            ({'profile'}if not info and port['direction']!='outside' else set()) |
            {z for i in info for z in i['missing']} | ({'multiple_profiles'}if len(info)>1 else set())),
            profiles=[x['test']for x in info],banks=[x['test']for x in banks if any(p['interface']==k for p in x['items'])],
            replies=[x['test']for x in answers if k in (x['interface'],x['ack'])],
            physical_approval=False))
        signals.update(v['inputs'])
    inputs=[]
    for key in sorted(model['inputs']):
        src=model['inputs'][key]
        if key not in signals and src['kind'] not in ('telemetry','external'):continue
        sides=[v for v in lead if key in v['receives']]
        linked=[p for v in sides for p in by_key.get((v['id'],key),())]
        demand=next((x for x in data.get('input_demand',()) if x['signal']==key),{})
        inputs.append(dict(signal=key,title=src['title'],kind=src['kind'],sources=[x['id']for x in sides],
            designation=src.get('source'),initial=src.get('default'),inputs_mapped=bool(sides),state=src.get('state'),
            converted_by=sorted({v['convert']for v in linked if v.get('convert')}),
            dry_requested=None if src['kind']=='telemetry' else demand.get('groups'),
            abstract_positions=demand.get('groups')if src['kind']=='telemetry' else None,
            declaration=src.get('contact_form'),terminals=demand.get('ports',[]),profiles=[x['test']for x in linked],
            reactions=reactions[key],targets=sorted({t for a,t in model['arcs']if a==key}),physical_approval=False))
    conflicts=[]
    owners=defaultdict(list)
    for v in points:
        if v['carrier']=='bus' and v.get('register') and v.get('endpoint'):
            owners[(v['sender'],v['endpoint'],v['register'])].append(v['interface']+'.'+v['signal'])
    for (sender,node,register),keys in sorted(owners.items()):
        if len(keys)>1:conflicts.append(dict(sender=sender,address=node,register=register,keys=keys))
    clashes={k for group in conflicts for k in group['keys']}
    duplicates={v['interface'] for bank in banks for v in bank['items'] if v['duplicate']}
    for p in points:
        reasons=[]
        if p['interface']+'.'+p['signal'] in clashes:reasons.append('register_conflict')
        if p['interface'] in duplicates:reasons.append('pair_conflict')
        if len(profiles[p['interface']])>1:reasons.append('multiple_profiles')
        if reasons:
            p.update(missing=sorted(set(p['missing'])|set(reasons)),complete=False)
    for row in lead:
        reasons={v for p in points if p['interface']==row['id'] for v in p['missing']}
        if row['id'] in duplicates:reasons.add('pair_conflict')
        row['missing']=sorted(set(row['missing'])|reasons)
    stats=dict(interfaces=len(lead),scope_confirmed=sum(r['scope_confirmed']for r in lead),
        declared=sum(bool(v['profiles'])for v in lead),points=len(points),unresolved=sum(bool(p['missing'])for p in points),
        physical_approval=False,unlinked=[x['signal']for x in inputs if not x['inputs_mapped']],
        inputs=sum(v['direction']=='in'for v in lead),role_only=sum('role_only'in v['missing']for v in lead),
        buses=sum(x['kind']=='telemetry' for x in inputs),collisions=len(conflicts),
        bus_points=sum(p['carrier']=='bus' for p in points),
        comparable_registers=sum(len(v) for v in owners.values()),
        shared_slots=sum(len(x['conflicts']) for x in banks),affected_interfaces=sorted(duplicates),
        missing_pairs=sum(x['excess']for x in banks),
        events=dict(Counter(t['status'] for v in answers for t in v['events'])))
    return dict(port_profiles=lead,port_points=points,port_inputs=inputs,port_conflicts=conflicts,port_banks=banks,
                port_answers=answers,port_counts=stats)
