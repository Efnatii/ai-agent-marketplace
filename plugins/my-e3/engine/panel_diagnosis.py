"""First disagreement, including the exact generated circuit. No ability to supply connections."""
from .common import digest


class ContactConflict(ValueError):
    """JSON-compatible detail survives SimPy and a process-pool exception round trip."""
    def __init__(self, detail):
        self.detail=detail
        super().__init__(detail)

    def __str__(self):
        d=self.detail
        return (f"Функции и контакты разошлись в замкнутом контуре, {d['case']}, "
                f"{d['profile']}, {d['t']} мс. Контакты/логика {d['signal']}="
                f"{int(d['contacts'])}/{int(d['intent'])}. Питание {d.get('supply') or 'не задано'}")


def witness(m,left,right,case,t,signal=None,profile=None):
    """No recomputation of relay state. Read the contact owner, rail and actual drive on this tick."""
    a,b=left.context,right.context
    diff=[s for s in m['order'] if a.get(s)!=b.get(s)]
    s=signal or next(iter(diff),None)
    out=dict(case=case,profile=profile,t=t,signal=s,contacts=bool(a.get(s)),intent=bool(b.get(s)),
             affected=diff[:40],affected_count=len(diff),path=[],supply=None,owner=None)
    if not s:return out
    form=m['logic'][s]
    out.update(formula=form.get('intent',form['expr']),implementation=form['expr'],refs=form.get('refs',[]),
               behavior=form.get('behavior','comb'),reset=form.get('reset'))
    graph=left.compiled
    if graph is None or s not in graph.rows:
        out['level']='functional'
        return out
    row=graph.rows[s]
    source=row['supply']
    out.update(level='contacts',supply=source,
               live=a.get(source) if source!='DRY' else None,pair=graph.lines.get(source,{}).get('pair'),
               feed=graph.lines.get(source,{}).get('source'),return_net=row.get('back'))
    import networkx as nx
    seen=set()
    routes=[]
    for branch in ('SET','RESET','TRIGGER'):
        slot=(s,branch)
        if slot not in graph.legs:continue
        start_net,sink_net,rail,_=graph.conditions[slot]
        active=nx.Graph()
        active.add_nodes_from((start_net,sink_net))
        for cid,edge in zip(graph.contact_ids[slot],graph.legs[slot]):
            if (cid,branch) in seen:continue
            seen.add((cid,branch))
            start,end,driver,power,invert,no=edge
            dev=graph.parts[cid]
            drive=graph.drivers.get(cid,bool(a.get(driver)))!=invert
            on=bool(drive and (not power or a.get(power)))
            held=graph.positions.get(cid,on)
            if held==no and not active.has_edge(start,end):active.add_edge(start,end,point=cid)
            out['path'].append(dict(id=cid,branch=branch,owner=dev['owner'],pins=dev.get('pins'),
                left=start,right=end,drive=driver,actual=a.get(driver),reference=b.get(driver),
                rail=power,energized=a.get(power) if power else None,closed=held==no,form='NO' if no else 'NC'))
        path=[]
        if nx.has_path(active,start_net,sink_net):
            nodes=nx.shortest_path(active,start_net,sink_net)
            path=[active[u][v]['point'] for u,v in zip(nodes,nodes[1:])]
        frontier=nx.node_connected_component(active,start_net)
        cuts=[] if sink_net in frontier else [pt['id']for pt in out['path'] if pt['branch']==branch and
                                              (pt['left']in frontier)!=(pt['right']in frontier)]
        routes.append(dict(branch=branch,source=start_net,sink=sink_net,closed_route=path,
                           frontier=cuts,connected=sink_net in frontier,
                           powered=(bool(a.get(rail)) and sink_net in frontier) if rail!='DRY' else None))
    selected={key for r in routes for key in r['closed_route']+r['frontier']}
    out['point_count']=len(seen)
    out['routes']=routes
    out['owners']=sorted({x['owner'] for x in out['path']})
    out['path'].sort(key=lambda x:x['id'] not in selected)
    part=next((x for x in out['path'] if x['id']in selected and
               (x['actual']!=x['reference'] or x['energized'] is False)),None)
    if part:
        out.update(owner=part['owner'],point=part['id'],driver_supply=part['rail'],
                   driver_live=part['energized'],driver_feed=graph.lines.get(part['rail'],{}).get('pair'))
    out['path']=out['path'][:max(64,len(selected))]
    return out


def initial(m,ctrl,net,pack,pickups):
    """Compute t=0 using the exact event / plant runtimes, not ideal truth tables."""
    from itertools import product
    from .panel_sequence import simulate
    from .profiles import plant as selected_plant
    from .panel_electric import values
    from .common import ensure
    rows=[]
    for case in m['scenarios'].values():
        rows.append(simulate(m,ctrl,case,initial=True))
    cases=values(m,'rig')
    if cases:
        cfgs=values(m,'apparatus')
        ensure(cfgs,'Нет временных параметров')
        rig=selected_plant(m,required=True)
        sim=rig.build_plant(m,net,ctrl)
        sim['actual_feeds']={k:s['pair']for k,s in pack.get('supply_map',{}).items()if s['found'] and k in sim['inputs']}
        sim['instruments']=pickups or {}
        snapshot=rig.snapshots(net,sim)
        for case,cfg in product(cases,cfgs):
            rows.append(rig.experiment(m,net,ctrl,sim,snapshot,case,cfg,initial=True))
    bad=[x for x in rows if not x['passed']]
    return dict(observed=len(rows),scenarios=len(m['scenarios']),rig=len(rows)-len(m['scenarios']),
        distinct=len({r['state']for r in rows}),t=0,passed=not bad if rows else None,
        failed=len(bad),first=next(iter(bad),None),affected=[x['case']for x in bad[:32]])


def initial_row(case,runtime,profile=None,errors=()):
    return dict(case=case,profile=profile,passed=not errors,state=digest(runtime.inputs),first=next(iter(errors),None))


def screening(m,ctrl,b,pack,pickups,summary,scope):
    """A failure blocks early. A pass never promotes an incomplete build."""
    unmet=[]
    details={}
    if not summary['passed']:unmet.append('compiler_checks')
    constraints={}
    if summary.get('invalid'):constraints['logic']=summary['invalid']
    if summary.get('ac',{}).get('passed') is False:constraints['ac']=summary['ac']
    if summary.get('cells',{}).get('passed') is False:constraints['memory']=summary['cells']
    if summary.get('cells',{}).get('restricted_missing'):
        constraints['timer_restriction']=summary['cells']['restricted_missing']
    for k,item in summary.get('flow',{}).items():
        if item['ok']<item['total']:constraints['feed.'+k]=item['total']-item['ok']
    if pack:
        details=dict(allocation=pack['allocation'],uncovered=pack['hardware_status']['overdrawn'],
                     controls=pack['control_summary']['missing'],paths=summary['physical'])
        if details['uncovered']:unmet.append('contact_capacity')
        if details['controls']:unmet.append('control_match')
        if details['allocation']['unmatched']:unmet.append('assignment')
        contact=pack.get('contact_window',{})
        if contact.get('rejected'):
            unmet.append('contact_rating')
            bad=[row for row in pack.get('contact_margins',[]) if row['assessment']=='rejected']
            by_type={}
            for row in bad:
                key=(row['article'],row['domain'],row['minimum_ma'],tuple(row['reasons']))
                if key not in by_type:
                    by_type[key]=dict(first=row['owner'],group=row['group'],nominal_ma=row['current_ma'],
                                      minimum_ma=row['minimum_ma'],article=row['article'],domain=row['domain'],
                                      reasons=row['reasons'],count=0)
                by_type[key]['count']+=1
            constraints['contacts']=dict(total=contact['rejected'],open=contact.get('open'),families=len(by_type),
                                        examples=list(by_type.values())[:10])
        for kind in ('rail_choices','separation','shared_lamps','wire_proof'):
            failed=sum(q.get('passed') is not True for q in pack.get(kind,[]))
            if failed:constraints[kind]=failed
    if ctrl:ctrl['_network']=b
    first=initial(m,ctrl,b,pack,pickups) if ctrl and scope in ('initial','all') else None
    if first and first['failed']:unmet.append('initial')
    joint=bool(m.get('settings',{}).get('synthesis',{}).get('joint'))
    return dict(hardware=details,initial=first,stopped=unmet,eligible=not unmet,
                base_conflicts=constraints,assignment_search_pending=joint and bool(constraints.get('contacts')),
                assessment_scope='base_before_search',
                verification_open=bool(not details or details['allocation'].get('unconfirmed') or
                     pack.get('hardware_status',{}).get('unverified')),
                reviewed=['distribution','assignment','symbolic'] if pack else ['distribution','symbolic'],
                missing=['dynamics','balance','external_evidence','faults','replay'],
                manufacturing=False)
