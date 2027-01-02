"""Use one changeover predicate for set/reset of one memory cell.

The existing drive, trigger edge, feed and two receiver terminals are retained.
Each decision has a single movable common. Only the selected path can conduct
to the next decision. The isolation proof allows independent pole positions
and open gaps, even when several poles use the same signal.
"""
from collections import Counter,defaultdict
from .common import ensure
from .panel_control import stage,width,query


def request(raw):
    if (isinstance(raw,tuple) and raw[0]=='&' and isinstance(raw[-1],tuple)
            and raw[-1][0]=='!'):
        return raw[1] if len(raw)==3 else raw[:-1]
    return None


def build(signal,rail,source,run,clear,tree,guard):
    paths=[]
    def route(t,inlet,low,high):
        if t[0] in ('nc','no'):
            pole='CO.'+signal+'.'+str(len(paths)//2+1)
            if t[0]=='nc':low,high=high,low
            for kind,target in [('nc',low),('no',high)]:
                paths.append(dict(id=pole+'.'+kind,output=signal,branch='RESET',
                    drive=t[1],kind=kind,left=inlet,right=target,supply=rail,
                    pair=pole,tap_for=['RESET','SET']))
            return
        ensure(t[0] in ('&','|') and len(t)>2,'Некорректное условие сброса')
        for sub in t[1:-1]:
            joint='J.CO.'+signal+'.'+str(next(nodes))
            route(sub,inlet,low,joint) if t[0]=='&' else route(sub,inlet,joint,high)
            inlet=joint
        route(t[-1],inlet,low,high)
    from itertools import count
    nodes=count(1)
    pickup='J.SET.'+signal
    route(tree,source,pickup,clear)
    tail=[]
    stage(Counter(),signal,pickup,run,guard,tail,'SET')
    for edge in tail:edge['supply']=rail
    return paths,tail


def isolation(paths,run,clear):
    import z3
    from .panel_equivalence import path
    poles=defaultdict(list)
    variables={e['id']:z3.Bool(e['id']) for e in paths}
    for edge in paths:
        if edge.get('pair'):poles[edge['pair']].append(edge)
    ensure(len(variables)==len(paths) and poles,'Нет уникальных контактов')
    limits=[]
    for group in poles.values():
        ensure(len(group)==2 and {p['kind'] for p in group}=={'no','nc'}
            and len({(p['left'],p['drive'],p['output'],p['supply']) for p in group})==1,
            'Нет общего полюса переключения')
        limits.append(z3.Not(z3.And(*(variables[p['id']] for p in group))))
    net=[(e['left'],e['right'],e['id'],None,False,True) for e in paths]
    backfeed=path((run,clear,'DRY',()),net,variables.__getitem__)
    status,example=query(z3.And(backfeed,*limits),variables)
    return dict(poles=len(poles),solver=status,passed=status=='unsat',counterexample=example)


def inputs_eligible(m,sources,excluded,feedback):
    if sources & excluded:return False
    for k in sources:
        control=m['settings'].get('controls',{}).get(k)
        raw=m['inputs'].get(k,{})
        if control:
            if not feedback or control.get('policy') not in ('open_repeater','closed_repeater'):return False
        if raw.get('contact_resource') or raw.get('contact_capacity'):
            if not feedback or raw.get('contact_policy')=='direct':return False
    return True


def compile_cells(m,batch,qualifiers,pressed,select,prove,rows,points,valid,*,feedback=False):
    grouped=defaultdict(dict)
    for rec in batch:grouped[rec['signal']][rec['branch']]=rec
    excluded={x for family in m['settings'].get('separate',()) for x in family}
    selections={}
    for n,raw in qualifiers.items():
        if n in pressed or n in excluded:continue
        a=grouped[n].get('SET')
        z=grouped[n].get('RESET')
        if not a or not z or a['supply']=='DRY' or (a['origin'],a['supply'])!=(z['origin'],z['supply']):continue
        tree=z['parts'][0] if len(z['parts'])==1 else ('&',*z['parts'])
        from .formula import names
        sources=names(z['expected'])
        # A fixed contact on an operator or sensor cannot be turned into a CO.
        if not inputs_eligible(m,sources,excluded,feedback):continue
        guard=select(n,'PICKUP',raw)
        old=sum(width(t)[0] for r in (a,z) for t in r['parts'])
        cost=width(tree)[0]+width(guard)[0]
        if cost>=old:continue
        switches,tail=build(n,a['supply'],a['origin'],a['end'],z['end'],tree,guard)
        all_edges=switches+tail
        isolate=isolation(all_edges,a['end'],z['end'])
        ensure(isolate['passed'],'Не доказана развязка установки и сброса '+n)
        checks=[]
        for rec,edges in ((a,all_edges),(z,switches)):
            proof=prove(n,rec['origin'],rec['end'],edges,rec['expected'])
            ensure(proof['passed'],'Не доказана проводимость '+n+' '+rec['branch'])
            checks.append(dict(proof,branch=rec['branch']))
        valid.extend(checks)
        row=rows[n]
        points.extend(all_edges)
        row['points'].extend(e['id'] for e in all_edges)
        row['branches']=dict(SET=[e['id'] for e in all_edges],RESET=[e['id'] for e in switches])
        selections[n]=dict(cell=n,original=old,groups=cost,saved=old-cost,isolation=isolate,
            secondary=sorted(k for k in sources if feedback and not inputs_eligible(m,{k},set(),False)),
            contacts=[p['id'] for p in switches],supply=a['supply'])
    return selections


def verify_assignment(data):
    """Reject one-sided pin assignments or two unrelated groups labelled as a selector."""
    selected=data.get('reset_selectors',{})
    if not selected:return
    contacts={p['id']:p for p in data['wire_contacts']}
    coils={p['id']:p for p in data.get('coils',())}
    for key,r in selected.items():
        pins=defaultdict(list)
        for k in r['contacts']:
            p=contacts[k]
            pins[p['pair']].append(p)
        ensure(len(pins)==r['isolation']['poles'],'Изменено число групп сброса '+key)
        for pair,p in pins.items():
            for e in p:
                if e.get('drive') in r.get('secondary',()):
                    unit=coils.get(e.get('owner'),{})
                    ensure(unit.get('driver')==e['drive'] and unit.get('start') and unit.get('back'),
                           'Нужен назначенный промежуточный аппарат '+pair)
            ensure(len(p)==2 and all(e.get('owner') and e.get('group_no') is not None
                and len(e.get('pins',()))==2 for e in p) and
                len({(e['owner'],e['group_no'],e['pins'][0],e['left']) for e in p})==1 and
                len({j for e in p for j in e['pins']})==3 and
                {e['kind'] for e in p}=={'nc','no'},'Не подтверждены выводы переключателя '+pair)
        r['assigned']=len(pins)
