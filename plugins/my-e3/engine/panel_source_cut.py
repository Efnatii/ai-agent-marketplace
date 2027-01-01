"""Feasibility screen before allocating more AC/DC converters to the same dead bus.

AC taps are confined to load sides of the existing main breakers and to
the protected outgoing supply. No measurement circuit can become a source.
More than one live input is an availability bound, never permission to tie
outputs together or to claim load sharing.
"""
from collections import defaultdict
from itertools import combinations

from functools import lru_cache
import z3
from .panel_power import bar,poles,domain,LP
from .panel_wired import Compiled
from .panel_equivalence import path
from .panel_links import solver_model
from .panel_flow import propagate
from .panel_supply import profiles


def taps(model):
    out={}
    for d in model['duties'].values():
        if d['class']=='entry':
            group=d['zone']
            present=domain(d)
            if 'N' not in present:continue
            for leg in present:
                if leg!='N':
                    out[group+'.'+leg]=(group,list(poles(bar(group),(leg,'N'))))
        if d['class']=='ups_out':
            out['U.L']=('U',list(poles(bar('U'),LP)))
    return out


def sets(available,all_groups):
    """Exact nonempty combinations. The closed form also covers large switchboards."""
    groups=sorted(set(all_groups))
    live=sorted(set(available)&set(groups))
    total=(1<<len(groups))-1
    dead=(1<<(len(groups)-len(live)))-1
    listing=[]
    if len(groups)<=6:
        for size in range(1,len(groups)+1):
            for pattern in combinations(groups,size):
                listing.append(dict(sources=list(pattern),available=sorted(set(pattern)&set(live))))
    return dict(examined=total,energizable=total-dead,without_energy=dead,examples=listing,
                any_feed=bool(live),live=live,multiple_available=len(live)>1)


def possible(s,expr):
    """A necessary condition is not an execution witness."""
    high=s.check(expr)
    low=s.check(z3.Not(expr))
    if high==z3.unsat and low==z3.sat:return 'low'
    if high==z3.sat and low==z3.unsat:return 'high'
    if high==z3.sat and low==z3.sat:return 'conditional'
    return 'unknown'


def remaining(model,data,levels):
    """Bound command opportunities with internal memories free except for reset and supply.

    A dry contact passes a state. Under no circumstances is it credited as
    delivered energy or as confirmation that an external actuator moved.
    """
    if not data.get('actions') or not data.get('wire_contacts'):return []
    s,x,_=solver_model(model)
    for n,level in levels.items():
        if n in x and model['inputs'][n]['kind']=='supply':s.add(x[n]==bool(level))
    if s.check()!=z3.sat:return []
    board=Compiled(model,data)
    @lru_cache(None)
    def value(n):
        if n in board.predicates:
            slot=n,'SET'
            return path(board.conditions[slot],board.legs[slot],value)
        if n in board.instruments:
            return z3.And(*(value(k)for k in board.instruments[n]['inputs']))
        return x[n]
    status=[]
    for a in data['actions']:
        n=a['sender'];slot=n,'SET'
        if slot not in board.conditions or n not in x:continue
        leg=board.conditions[slot]
        gate=path(leg,board.legs[slot],value)
        wire=possible(s,gate)
        digital=possible(s,x[n])
        dynamic=model['logic'][n].get('behavior','comb')not in ('comb','threshold')
        check='memory' if dynamic else str(s.check(gate!=x[n]))
        status.append(dict(signal=n,device=a['receiver'],action=a['role'],supply=leg[2],
                   dry=leg[2]=='DRY',live=levels.get(leg[2]),drive=wire,command=digital,
                   relation=check,delivered=None))
    return status


def evaluate(model,data,checks):
    requested=defaultdict(list)
    for row in checks:
        if row.get('retired') or row.get('kind')!='independent' or row.get('passed')is not False:continue
        result=row.get('result') or {}
        for item in result.get('common',()):
            requested[result['profile'],item].append(dict(id=row['id'],ref=row['ref'],pair=[result['first'],result['second']]))
    if not requested:return []
    context=dict(profiles(model));net=data['network']
    eligible=taps(model)
    look={k:q['pair']for k,q in data['supply_map'].items()if q['found']}
    lookup={k:v for k,(_,v) in eligible.items()}
    groups={g for g,_ in eligible.values()}
    grids=sorted(d['zone']for d in model['duties'].values()if d['class']=='entry')
    has_store=any(v['kind']=='source'for v in net['actions'])
    has_ups=any(d['class']=='ups_out'for d in model['duties'].values())
    result=[]
    for (key,device),targets in sorted(requested.items()):
        settings=context.get(key)
        if not settings or any(set(r['pair'])-look.keys()for r in targets):continue
        pairs={k:look[k]for r in targets for k in r['pair']}
        off={a['id']:False for a in net['arcs']if a['device']==device and
             a['kind'] not in ('protective','current_sensor','return','neutral','solid')}
        probes={'tap:'+n:p for n,p in lookup.items()}
        signals={n:q for n,q in look.items()if model['inputs'].get(n,{}).get('kind')=='supply'}
        def run(action,edit=None,fault=True):
            cond=dict(settings,**(edit or {}))
            state,_=propagate(net,**cond,observe={**pairs,**signals,**probes},forced=off if fault else {},
                              disabled={device} if fault else set())
            active=state['observed']
            live=[s for s in lookup if active['tap:'+s]]
            status=sets({eligible[x][0]for x in live},groups)
            valid=not state['multiple']
            power={n:active[n]for n in signals}
            can=remaining(model,data,power) if valid and action in ('fault','charged') else []
            return dict(action=action,changed=edit or {},failure=fault,valid=valid,conflict=state['multiple'],
                supplies=power,commands=can,
                live_pairs=live,selection=status,existing=[dict(id=row['id'],live=[n for n in row['pair'] if active[n]])
                    for row in targets],approval=False)
        source=run('before',fault=False)
        current=run('fault')
        samples=[]
        for other in grids:
            if other not in settings['grids']:
                samples.append(run('entry',dict(grids=sorted(set(settings['grids'])|{other}))))
        if has_store and not settings.get('store'):samples.append(run('charged',dict(store=True)))
        if has_ups and settings.get('mode')!='battery':samples.append(run('external',dict(mode='battery')))
        lost=all(not r['live']for r in current['existing'])
        witness=(source['valid'] and current['valid'] and bool(lookup)
                 and all(len(r['live'])==2 for r in source['existing']) and lost)
        result.append(dict(profile=key,device=device,targets=targets,taps=lookup,source=source,current=current,
              hypotheses=samples,reproduced=witness,impossible=bool(witness and not current['selection']['any_feed']),
              approval=False,scope='Только блоки питания от существующих силовых выходов с развязкой. '
                  'Наличие энергии не подтверждает мощность, время запуска и возможность переоборудования.'))
    return result
