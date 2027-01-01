"""Compile a declared potential-free output on the local side only."""
from collections import defaultdict
import re
import z3
from . import formula as F,formal
from .common import digest,ensure
from .panel_control import body,query

EXPLICIT={'сухой контакт','dry contact','volt-free contact','potential-free contact'}
FORMULAS=('expr','required','reset','intent','admit')


def declared(port):
    return ' '.join(str(port.get('medium','')).lower().split()) in EXPLICIT


def users(logic,n):
    return {k:[s for s in FORMULAS if s in q and n in F.names(F.parse(q[s]))]
            for k,q in logic.items() if k!=n}


def eligible_permits(data, signals):
    """Only compare a declared binary permission with no assigned transport.

    Do not derive an electrical interface from a title, equipment family, or
    an unconfirmed endpoint already specifying a voltage or bus.
    """
    forms={'разрешение','разрешения','разрешений','допуск','допуска','допусков',
           'permit','permits','permission','permissions'}
    qualifiers={'independent','separate','binary','discrete','one','two','three','four',
                'дискретное','дискретных','независимое','независимых','независимые',
                'раздельные','раздельных','два','три','четыре'}
    selections={}
    for n in signals:
        q=data['logic'].get(n,{})
        port=data['external'].get(q.get('target'),{})
        terms=set(port.get('medium','').casefold().split())
        ensure(terms & forms and terms<=forms|qualifiers and port.get('confirmed') is False
               and port.get('direction')=='out' and port.get('expression')==n
               and not set(port).intersection(('remote','exclusion','line','read_basis','receives'))
               and q.get('role')=='permit' and q.get('domain')=='DC24' and q.get('supply')
               and q.get('behavior','comb')=='comb' and set(q['refs']).intersection(port.get('refs',())),
               'Для опыта требуется дискретное разрешение без закреплённого интерфейса · '+n)
        selections[n]=dict(kind='dry_permit',previous_domain=q['domain'],medium=port['medium'],
             confirmed=False,declared=False,numeric_setpoint=False,source=digest(port))
    ensure(selections and len(selections)==len(signals),'Укажите разные разрешения')
    return selections


def isolate(data,modules,owners,*,permits=()):
    """Rewrite terminal requests only. Authored names keep their observable value."""
    logic=data['logic']
    trials=eligible_permits(data,permits) if permits else {}
    changed=[]
    for n in sorted(logic):
        q=logic[n]
        port=data['external'].get(q.get('target'),{})
        if not ((declared(port) or n in trials) and port.get('direction')=='out' and port.get('expression')==n):continue
        feed=q.get('supply')
        if (not feed or q['domain']=='DRY' or q.get('behavior','comb')!='comb' or
            q['role'] not in ('command','permit','trip','alarm','state','interlock') or
            any(k in q for k in ('load_ma','pickup_ma','pulse_ref','group','admit','reset','intent','required'))):continue
        # Check the original rail before changing the domain of the public terminal.
        power=data['inputs'].get(feed,{})
        ensure(power.get('kind')=='supply' and power.get('domain','DC24')==q['domain'],
               'Питание выхода не соответствует источнику '+n)
        original=body(n,q)
        term=F.parse(q['expr'])
        local={k:v for k,v in users(logic,n).items() if v}
        reuse=(isinstance(term,str) and term in logic and term!=n and
               logic[term].get('supply')==feed and logic[term]['domain']==q['domain']
               and logic[term].get('behavior','comb')=='comb'
               and logic[term].get('target') is None and not local)
        if reuse:
            driver=term
            powered=body(driver,logic[term])
        else:
            driver='TX_'+digest([n,q['expr'],feed])[:12].upper()
            ensure(driver not in logic and driver not in data['inputs'],'Совпадение имени передатчика '+n)
            unit=dict(title='Команда · '+q['title'][:75],role='command',domain=q['domain'],
                      refs=list(q['refs']),expr=q['expr'],behavior='comb',critical=True,supply=feed)
            powered=body(driver,unit)
        terminal=dict(q,expr=driver,domain='DRY')
        terminal.pop('supply')
        # The powered actuator implies its own rail. Prove equivalence including that rail.
        env={name:z3.Bool(name) for name in sorted(F.names(original)|F.names(powered))}
        expanded={**env,driver:formal.expr(powered,env)}
        proof,_=query(formal.expr(original,expanded)!=formal.expr(body(n,terminal),expanded),env)
        ensure(proof=='unsat','Не доказано равенство при отделении выхода '+n)
        if not reuse:
            module=owners['logic.'+n][0]
            logic[driver]=unit
            owners['logic.'+driver]=[module]
            modules[module]['functions']=sorted(modules[module]['functions']+[driver])
            # No external contact becomes part of a local circuit. Substitute complete identifiers.
            pat=re.compile(r'\b'+re.escape(n)+r'\b')
            for k,fields in local.items():
                item=dict(logic[k])
                for field in fields:
                    before=item[field]
                    after=pat.sub(driver,before)
                    tree=F.parse(after)
                    ensure(driver in F.names(tree) and n not in F.names(tree),'Не отделена локальная команда '+k)
                    item[field]=after
                logic[k]=item
        logic[n]=terminal
        changed.append(dict(signal=n,target=q['target'],driver=driver,derived=not reuse,
                  refs=list(q['refs']),supply=feed,source=q['expr'],local=sorted(local),
                  proof=proof,approval=False))
        if n in trials:changed[-1]['hypothesis']=trials[n]
    ensure(set(trials)<={r['signal'] for r in changed},'Нет развязанного варианта для разрешения')
    return changed


def inspect(m,d):
    """Trace the local pair only. All throws, terminal IDs and common nets must stay private."""
    import networkx as nx
    plans={p['signal']:p for p in m.get('dry_port_plan',())}
    bodies={x['id']:x for x in d.get('bodies',())}
    circuits=defaultdict(list)
    runs=defaultdict(list)
    pins=defaultdict(set)
    nets=defaultdict(set)
    groups=defaultdict(set)
    for q in d.get('circuits',()):
        circuits[q['signal']].append(q)
        for net in ('source','back','request','reset','trigger'):
            if q.get(net):nets[q[net]].add(q['signal'])
    for rail,item in d.get('supply_map',{}).items():
        for pin in item.get('pair',()):nets[pin].add('@'+rail)
    for w in d.get('wire_contacts',()):
        driver=w['output']
        runs[driver].append(w)
        for pin in w.get('pins',()):pins[w['owner'],pin].add(w['id'])
        groups[w['owner'],w.get('group_no')].add(w['id'])
        for pin in ('left','right'):nets[w[pin]].add(driver)
    rows=[]
    for key,port in sorted(m.get('external',{}).items()):
        name=port.get('expression')
        if port.get('direction')!='out':continue
        q=m['logic'].get(name,{})
        if not (declared(port) or q.get('domain')=='DRY'):continue
        actual=circuits.get(name,())
        path=actual[0] if len(actual)==1 else {}
        issues=set()
        if q.get('target')!=key or len(actual)!=1:issues.add('endpoint')
        if path.get('supply')!='DRY' or path.get('kind')!='dry' or path.get('back') is not None:
            issues.add('powered')
        if not path.get('proof') or not path.get('closed_supply'):issues.add('unproved')
        graph=nx.Graph()
        drawn=[]
        for w in runs.get(name,()):
            g=w.get('group_no')
            owner=w['owner']
            unit=bodies.get(owner,{})
            group=unit.get('groups',())
            legs=w.get('pins',())
            if (type(g) is not int or not 1<=g<=len(group) or len(set(legs))!=2 or
                not set(legs)<=set(group[g-1]) or not unit.get('article') or
                w['id'] not in unit.get('pins',())):issues.add('terminals')
            if len(groups[owner,g])!=1 or any(len(pins[owner,z])!=1 for z in legs):issues.add('group')
            if w['supply']!='DRY':issues.add('powered')
            graph.add_edge(w['left'],w['right'])
            drawn.append(dict(id=w['id'],owner=owner,article=unit.get('article'),drive=w['drive'],
                pins=legs,kind=w['kind'],left=w['left'],right=w['right'],group=g))
        if any(nets[z]-{name} for z in graph):issues.add('shared')
        first,last=path.get('source'),path.get('request')
        if (not first or not last or first==last or first not in graph or last not in graph or
                not nx.is_connected(graph) or {w['id'] for w in drawn}!=set(path.get('points',()))):
            issues.add('route')
        rows.append(dict(id=key,title=port.get('title'),signal=name,declared=declared(port),
                  confirmed=port.get('confirmed') is True,refs=port['refs'],source=first,end=last,
                  supply=path.get('supply'),contacts=drawn,issues=sorted(issues),isolated=not issues,
                  transform=plans.get(name),approval=False))
    return dict(rows=rows,summary=dict(outputs=len(rows),contacts=sum(len(q['contacts']) for q in rows),
        isolated=sum(q['isolated'] for q in rows),open=[q['id'] for q in rows if not q['isolated']],
        proposed=[q['id'] for q in rows if (q['transform'] or {}).get('hypothesis')],
        receiver_pending=[q['id'] for q in rows if not q['confirmed']],approval=False))
