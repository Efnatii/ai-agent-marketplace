"""Independent fuse cuts and a restricted change of the release supply.

The experiment only replaces an explicit positive release-voltage predicate
by the corresponding protected feed. It does not reinterpret any old stimulus.
"""
from copy import deepcopy
from itertools import product

from . import formula as F
from .common import ensure


def associations(m):
    duties=m['duties']
    for name,q in sorted(m['logic'].items()):
        entry=q.get('target')
        if q.get('strategy')!='undervoltage_hold' or duties.get(entry,{}).get('class')!='entry':continue
        by={kind:[k for k,d in duties.items() if d['class']==kind and d.get('service')==entry
                              and (kind!='premeasure' or d.get('mode')=='line')]
            for kind in ('premeasure','release')}
        if not by['premeasure'] or not by['release']:continue
        yield name,entry,by


def expression(tree):
    if isinstance(tree,str):return tree
    if tree[0]=='!':return '~'+expression(tree[1])
    return '('+(' '+tree[0]+' ').join(map(expression,tree[1:]))+')'


def without(expr,voltage):
    def terms(t):
        if isinstance(t,str) or t[0]!='&':return [t]
        return [v for i in t[1:]for v in terms(i)]
    pieces=terms(F.parse(expr))
    ensure(len(pieces)>1 and pieces.count(voltage)==1,'Вход расцепителя должен быть отдельным необходимым условием')
    pieces.remove(voltage)
    ensure(all(voltage not in F.names(t) for t in pieces),'Повтор условия напряжения в другой ветви')
    result=' & '.join(map(expression,pieces))
    F.parse(result)
    return result


def proposal(old):
    """Only alter formal intent. Do not copy, patch, or suggest individual pins."""
    from .panel_rules import join
    root=deepcopy(old)
    m=join(root)
    duties=m['duties']
    changed=set()
    for name,entry,by in associations(m):
        ensure(all(len(items)==1 for items in by.values()),'Нет однозначной пары защит у '+entry)
        release=by['release'][0]
        q=m['logic'][name]
        orig=m['inputs'][q['supply']]
        ensure(orig.get('source')==by['premeasure'][0] and orig.get('meter_phase') and
               q.get('behavior','comb')=='comb' and not set(q)&{'intent','reset','required','admit'},
               'Нет исходной измерительной цепи или есть отдельная логика у '+name)
        candidates=[k for k,u in m['inputs'].items() if u.get('sensing')==entry and
                    u.get('observe')=='undervoltage_coil']
        ensure(len(candidates)==1,'Не выделен собственный контроль напряжения '+entry)
        key=candidates[0]
        u=m['inputs'][key]
        ensure(u.get('state')!='verified' and not set(u)&{'contact_capacity','contact_resource'}
               and q['domain']==u.get('domain')==duties[release]['domain'] and
               (set(q['refs']) & set(u['refs']) & set(duties[release]['refs'])),
               'Нужны общее основание, совпадающий род тока и свободный вход')
        ensure(key not in changed and all(j==name or key not in F.names(F.parse(v[f]))
               for j,v in m['logic'].items() for f in ('expr','intent','reset','required') if f in v),
               'Напряжение используется как отдельная функция')
        for module in root['modules']:
            if key in module.get('inputs',{}):
                updated=module['inputs'][key]
                updated.pop('observe')
                updated.pop('sensing')
                updated.update(kind='supply',source=release)
            if name in module.get('logic',{}):
                module['logic'][name].update(supply=key,expr=without(q['expr'],key))
        changed.add(key)
    ensure(changed,'Нет отдельных защит измерителя и расцепителя одного ввода')
    join(root)
    return root


def audit(m,r):
    """Hold neighbouring command contacts at an observed permissive state.

    Open the *compiled* fuse gates. Read the actual phase and return pair, then
    traverse the emitted contacts. The test only attributes a loss to that path.
    """
    from .panel_wired import Compiled
    from .panel_flow import propagate
    cases=list(associations(m))
    if not cases or not r.get('circuits'):return []
    solver=Compiled(m,r)
    net=r['network']
    ports={q['id']:q['conductors'] for q in net['ports']}
    rows=[]
    def anchor(name):
        for case in r.get('scenarios',()):
            ctx={k:bool(v.get('default',False))for k,v in m['inputs'].items()}
            ctx.update(dict.fromkeys(m['logic'],False))
            for step in case['trace']:
                ctx.update(step['delta'])
                if ctx.get(name) and solver.conduct(name,'SET',ctx):
                    return case['id'],step['t'],ctx
        return None
    for name,entry,by in cases:
        row=dict(signal=name,entry=entry,tests=[],consistent=False,approval=False,
                 scope='Путь питания при сохранении разрешающих состояний остальных контактов')
        rows.append(row)
        if not all(len(x)==1 for x in by.values()) or name not in solver.rows:
            row.update(limit='Неоднозначная защита или нет пути удержания')
            continue
        meter,rel=by['premeasure'][0],by['release'][0]
        gates={k:{q['gate']for q in net['arcs'] if q['service']==k and q['kind']=='fuse' and q.get('gate')}
               for k in (meter,rel)}
        circ=solver.rows[name]
        pair=[circ['source'],circ['back']]
        row.update(measure=meter,release=rel,actual=pair,required=ports.get(rel),
                   direct=pair==ports.get(rel),supply=circ['supply'])
        if not all(len(x)==1 for x in gates.values()) or gates[meter]==gates[rel]:
            row.update(limit='Нельзя независимо разомкнуть обе защиты')
            continue
        found=anchor(name)
        if not found:
            row.update(limit='Нет состояния удержания для сравнения')
            continue
        case,t,ctx=found
        row.update(anchor=case,at=t)
        zone=m['duties'][entry]['zone']
        others=[p['zone']for p in net['ports']if p['kind']=='entry' and p['zone']!=zone]
        for live,meter_ok,rel_ok in product((False,True),repeat=3):
            commands={next(iter(gates[meter])):meter_ok,next(iter(gates[rel])):rel_ok}
            supplies=others+([zone]if live else [])
            st,_=propagate(net,commands,supplies,observe={'supply':pair})
            values=dict(ctx)
            values[circ['supply']]=st['observed']['supply']
            for pick in r.get('instrument_channels',()):
                if pick.get('role')=='undervoltage_coil' and pick.get('duty')==entry:
                    values[pick['signal']]=st['ports'][rel]
            retained=solver.conduct(name,'SET',values)
            row['tests'].append(dict(live=live,meter_ok=meter_ok,release_ok=rel_ok,
                    feed=st['observed']['supply'],protected=st['ports'][rel],held=retained,
                    expected=live and rel_ok,passed=retained==(live and rel_ok)==st['ports'][rel]))
        row.update(consistent=row['direct'] and all(q['passed'] for q in row['tests']))
    return rows
