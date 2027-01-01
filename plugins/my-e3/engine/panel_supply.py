"""Supply availability and common upstream failures on the generated plant.

This stage interrupts complete generated devices, never project-defined edges.
A positive result is for a specific operating point and the listed open faults.
"""
from collections import defaultdict
from itertools import combinations
import networkx as nx
from .panel_flow import propagate
from .panel_power import poles, LP
from .common import ensure


def profiles(m):
    by=defaultdict(list)
    for k,v in m['duties'].items():by[v['class']].append(k)
    sections=tuple(sorted(m['duties'][k]['zone']for k in by['entry']))
    yield 'normal',dict(grids=sections,mode='line')
    for s in sections:yield 'only_'+s,dict(grids=(s,),mode='line')
    yield 'dark',dict(grids=(),mode='off')
    if by['emergency']:yield 'stored',dict(grids=(),mode='off',store=True)
    if by['ups_out']:
        yield 'battery',dict(grids=(),mode='battery')
        yield 'return_off',dict(grids=sections,mode='off')
        # Counterfactual operating envelope with an independent external return.
        # It does not assert that a real external source will start.
        yield 'backed',dict(grids=sections,mode='battery',store=bool(by['emergency']))
    if by['cold']:
        routes={k+'_PATH':False for k in by['aux']+by['isolated']}
        for startup in by['cold']:routes[startup+'_PATH']=True
        for enabled in (False,True):
            cmd=dict(routes)
            for startup in by['cold']:cmd[startup+'_AUTHORIZE']=enabled
            yield 'start_key' if enabled else 'start_locked',dict(grids=('B',),mode='off',cmd=cmd)


def routes(b,g,conditions,base,points):
    """One actual shortest witness per energised origin per pole.

    Do not bridge isolated converters. Instead cite the inputs supplying each
    converter in a separate layer. Grid returns stop at the external boundary.
    """
    origins={}
    def add(pin,kind,device,required=()):
        origins[pin]=dict(kind=kind,device=device,required=list(required))
    for p in b['ports']:
        if p['kind']=='entry' and p['zone'] in conditions['grids']:
            for pin in p['conductors']:add(pin,'entry',p['id'])
    for a in b['actions']:
        if a['kind']=='conversion' and a['start'] in base['active']:
            for pin in a['output']:add(pin,'conversion',a['start'],a['input'])
        if a['kind']=='source' and conditions.get('store'):
            for pin in a['output']:add(pin,'stored',a['start'])
    if base['external_out']:
        req=[] if conditions['mode']=='battery' else poles('EXT.FEED',LP)
        for pin in poles('EXT.RETURN',LP):add(pin,'external','EXT.RETURN',req)
    shortest={pin:nx.single_source_shortest_path(g,pin) for pin in origins if pin in g}
    resolved={}
    def explain(pin):
        if pin in resolved:return
        resolved[pin]=[]
        for source,paths in sorted(shortest.items()):
            if pin not in paths:continue
            ns=paths[pin]
            edges=[min(g[x][y])for x,y in zip(ns,ns[1:])]
            resolved[pin].append(dict(origin=source,arcs=edges,**origins[source]))
            for feed in origins[source]['required']:explain(feed)
    for k,pair in points.items():
        for pin in pair:explain(pin)
        if base['observed'][k]:
            ensure(all(resolved[pin] for pin in pair),'Источник не прослежен по обоим проводникам '+k)
    return resolved


def evaluate(m,b,feeds):
    scope={k:item for k,item in sorted(feeds.items())if m['inputs'][k]['kind']=='supply' or item.get('measurement')}
    points={n:q['pair']for n,q in scope.items() if q['found']}
    pending=sorted(set(scope)-points.keys())
    states=[]
    outages=[]
    overlaps=[]
    if not points:
        return dict(source_states=[],source_losses=[],source_pairs=[],source_routes=[],
                    source_analysis=dict(monitored=0,unknown=pending,devices=0,common=0))
    if m.get('operating_scope'):
        profile,conditions=next(profiles(m))
        base,graph=propagate(b,**conditions,observe=points)
        pins=routes(b,graph,conditions,base,points)
        state=dict(id=profile,grid=list(conditions['grids']),mode='line',stored=False,
                   commands={},state=base['observed'],unresolved=pending,tested=0)
        return dict(source_states=[state],source_losses=[],source_pairs=[],
                    source_routes=[dict(profile=profile,pins=pins)],
                    source_analysis=dict(monitored=len(points),unknown=pending,profiles=1,devices=0,
                        trials=0,recorded_changes=0,common=0,gains=0,nominal_only=True,
                        scope='Питание в штатном положении аппаратов'))
    groups=defaultdict(dict)
    # A ring current sensor is not a disconnect in its primary circuit.
    # Continuity of copper, PE and N is outside this single-device experiment.
    for x in b['arcs']:
        if x['kind'] not in ('protective','current_sensor','return','neutral','solid'):
            groups[x['device']][x['id']]=False
    for x in b['actions']:
        if x['kind'] in ('conversion','source'):groups.setdefault(x['start'],{})
    parts={r['id']:r for r in b['devices']}
    traces=[]
    for profile,conditions in profiles(m):
        base,graph=propagate(b,**conditions,observe=points)
        before=base['observed']
        active=sorted(n for n,ok in before.items() if ok)
        traces.append(dict(profile=profile,pins=routes(b,graph,conditions,base,points)))
        states.append(dict(id=profile,grid=list(conditions['grids']),mode=conditions['mode'],
                       stored=conditions.get('store',False),commands=conditions.get('cmd',{}),
                       state=before,unresolved=pending,tested=len(groups)))
        losses=defaultdict(set)
        for device,off in sorted(groups.items()):
            now,_=propagate(b,**conditions,observe=points,forced=off,disabled={device})
            after=now['observed']
            lost=[n for n in active if not after[n]]
            unexpected=sorted(n for n,v in after.items() if v and not before[n])
            if not lost and not unexpected:continue
            for n in lost:losses[n].add(device)
            outages.append(dict(profile=profile,device=device,duty=parts[device]['service'],
                                lost=lost,unexpected=unexpected,kind=parts[device]['kind'],
                                refs=parts[device]['refs']))
        for a,z in combinations(active,2):
            common=sorted(losses[a]&losses[z])
            overlaps.append(dict(profile=profile,first=a,second=z,common=common,
                                 same_pair=set(points[a])==set(points[z]),
                                 tested=len(groups),survive=not common))
    return dict(source_states=states,source_losses=outages,source_pairs=overlaps,source_routes=traces,
                source_analysis=dict(monitored=len(points),unknown=pending,profiles=len(states),devices=len(groups),
                    trials=sum(q['tested']for q in states),recorded_changes=len(outages),
                    common=sum(bool(x['common'])for x in overlaps),
                    gains=sum(bool(x['unexpected'])for x in outages),
                    scope='Проверены оба полюса питания при разрыве одного аппарата. Внутренности соседних систем и запас энергии не моделируются этим опытом.'))


def check(q,data):
    state=next((x for x in data.get('source_states',[])if x['id']==q['profile']),None)
    if not state:return None,dict(profile=q['profile'],missing='Режим не построен')
    first=q['input']
    if q['kind']=='supply_state':
        actual=state['state'].get(first)
        return (None if actual is None else actual==(q['expected']=='on')),dict(
            input=first,actual=actual,expected=q['expected'],profile=q['profile'],commands=state['commands'])
    z=q['second']
    witness=next((x for x in data.get('source_pairs',[])if set((x['first'],x['second']))=={first,z}
                  and x['profile']==q['profile']),None)
    if witness is None:
        return None,dict(profile=q['profile'],input=state['state'].get(first),second=state['state'].get(z),
                         missing='Нужен исходный режим с питанием обеих цепей')
    return (witness['survive'] if witness['tested'] else None),witness
