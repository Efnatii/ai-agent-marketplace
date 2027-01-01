"""Synthesize a passive extension for one-hot indication, with an independent error model."""
from collections import Counter
from itertools import product
from .common import ensure
from .panel_control import traverses


def propose(m,network,group,options=None):
    """Match the selected breaker, all auxiliary positions, sense and consumers."""
    if options is None:
        from .panel_technology import devices
        options=devices().get('indicators',[])
    if not options or not group.get('table') or len(group['names'])!=4:return
    duty=group['id']
    names=set(group['table'][0]['inputs'])
    if len(names)!=3:return
    def signals(path):
        if isinstance(path,list):
            yield path[0]
            for node in path[1:]:yield from signals(node)
    uses=Counter(signals(group['tree']))
    members=[d for d in network['devices'] if d['id']==duty+'.CB']
    if len(members)!=1:return
    model=members[0].get('candidate') or ''
    kit=next((k for k in options if model.startswith(k['prefix']) and
              len(model)==len(k['prefix'])+4 and model[-4:].isdigit()),None)
    if not kit:return
    rcd=[d.get('candidate') or '' for d in network['devices'] if d['id']==duty+'.RCD']
    if rcd and not all(s.startswith('2CSF202') for s in rcd):return
    fitted={}
    for n,q in m['inputs'].items():
        card=m['resources'].get(q.get('contact_resource'),{})
        r=card.get('require',{})
        if r.get('duty')!=duty or not r.get('mount'):continue
        obs=q.get('observe')
        if (n not in names or obs in fitted or obs!=r.get('kind') or r.get('model')!=model
                or q.get('contact_policy','auto')!='auto' or q.get('sensing')!=duty
                or card.get('category')!='feedback' or len(card.get('contact_sets',[]))!=1):return
        fitted[obs]=(n,card['article'],r['mount'],card['contact_sets'][0])
    if set(fitted)!={'closed','open','tripped'} or len(fitted)>kit['right_limit']:return
    for obs,location in (('closed','H1'),('open','H2'),('tripped','S')):
        n,article,mount,pole=fitted[obs]
        expected='alarm' if obs=='tripped' else 'driver'
        pins=['95','96','98'] if obs=='tripped' else ['11','12','14']
        if (mount!=location or kit[expected]!=article or uses[n]!=(2 if obs=='closed' else 1)
                or [pole.get(s) for s in ('common','nc','no')]!=pins):return
    if any(n in names and out not in group['names'] for n,out in m['arcs']):return
    if any(n in group['names'] for n,_ in m['arcs']):return
    if any(m['logic'][n].get('target') or m['logic'][n]['role'] not in ('indicator','alarm')
           for n in group['names']):return
    return dict(kit,signal=fitted['closed'][0],parent=duty+'.CB',duty=duty,model=model,points=[],
                rail=group['source'],verified=False,scope='indication_only')


def exercise(kit,group,points,start,*,rated=False):
    """Do not presume the opposite module tracks the right-hand contact during travel."""
    subset=set(kit['points'])
    ensure(len(subset)==2 and {t['kind'] for t in points if t['id'] in subset}=={'nc','no'},
           'Физически раздельные группы индикации')
    cases=[];targets=group['names']
    for state in group['table']:
        bits=state['inputs'];primary=bits[kit['signal']]
        positions=[(not primary,primary)] if rated else product((False,True),repeat=2)
        for nc,no in positions:
            legs={'nc':nc,'no':no}
            edges=[(p['left'],p['right']) for p in points if
                   (legs[p['kind']] if p['id'] in subset else bool(bits[p['drive']])==(p['kind']=='no'))]
            actual=[x for x in targets if traverses(edges,start,'A.'+x)]
            matched=actual==[state['output']]
            mode=('aligned' if no==primary and nc!=primary else 'gap' if not (nc or no)
                  else 'overlap' if nc and no else 'lag')
            cases.append(dict(inputs=bits,expected=state['output'],actual=actual,
                              mode=mode,nc=nc,no=no,matched=matched))
    normal=[q for q in cases if q['mode']=='aligned']
    ensure(len(normal)==len(group['table']) and all(c['matched'] for c in normal),
           'Устойчивые показания дополнительного блока изменяют функцию')
    return dict(normal=len(normal),abnormal=len(cases)-len(normal),rated_only=rated,
                deviation=dict(Counter(c['mode'] for c in cases if not c['matched'])),
                counterexamples=[x for x in cases if not x['matched']],qualified=False)


def attach(kit,uses,spec,make,bind):
    """Two independent poles, both supplied by the same upstream tap. No fictitious CO."""
    extra=[u for u in uses if all(p in kit['points'] for p in u['points'])]
    keep=[u for u in uses if u not in extra]
    ensure(spec and spec['article']==kit['driver'] and len(keep)==1 and keep[0]['kind']=='co'
           and len(extra)==2 and {x['kind'] for x in extra}=={'nc','no'}
           and all(len(x['points'])==1 and x['load']==kit['duty'] and x['supply']==kit['rail']
                   for x in extra),'Назначение комплектов индикации изменилось')
    owner=make(extra)
    pins=kit['poles']
    ensure(len(set(pins['no']+pins['nc']))==4,'Общий вывод у независимых контактов')
    for u in extra:
        p=pins[u['kind']]
        bind(owner,u,1 if u['kind']=='no' else 2,[p[0],None,p[1]] if u['kind']=='no' else [*p,None])
    spec.update(available=dict(co=1,no=1,nc=1),verified=False,
                extension=dict(owner=owner,article=kit['article'],side=kit['side'],groups=pins))
    return keep


def width(data):
    return round(sum(c['width_mm'] for c in data.get('side_indication',{}).values()),3)


def differential(base,pack):
    """Diagnose the *same* local window on old and new assemblies.

    Compare a delayed whole mechanism, then an interruption of the secondary
    switching group alone. Both traces start with the actual lamp fan-out.
    A simultaneous make/break is a fault challenge, not a nominal transfer.
    """
    def definition(data,kit):
        lamp=next((x for x in data.get('shared_lamps',[])if x['id']==kit['duty']),None)
        if not lamp:return None
        keep=set(lamp['contacts'])
        rows=[p for p in data['wire_contacts'] if p['id'] in keep]
        driven=[p for p in rows if p['drive']==kit['signal']]
        if len(driven)!=4 or {x.get('kind') for x in driven}!={'no','nc'}:return None
        body={x['id']:x for x in data['bodies']}
        if any(w['owner'] not in body for w in driven):return None
        tags={p['right'] for p in driven[-2:]}
        expected={t['output'] for t in lamp['table']}
        secondary={p['id'] for p in driven if p['left']==driven[-1]['left']}
        if not (len(tags)==len(secondary)==2 and all('A.'+n in {x['right'] for x in rows} for n in expected)):return None
        return dict(start=data['supply_map'][lamp['source']]['pair'][0],wires=rows,
                    secondary=secondary,driven=driven,body=body,lamp=lamp)
    def trial(defn,t,mode,is_aux):
        drive=defn['driven'][0]['drive'];edges=[]
        for p in defn['wires']:
            no=p['kind']=='no'
            closed=no==t['inputs'][p['drive']]
            second=p['id'] in defn['secondary']
            if p['drive']==drive:
                if mode=='common_lag' and (not is_aux or second):closed=not closed
                if mode=='secondary_lag' and second:closed=not closed
                if mode in ('break','overlap') and second:closed=mode=='overlap'
            if closed:edges.append((p['left'],p['right']))
        return sorted(x for x in defn['lamp']['names'] if traverses(edges,defn['start'],'A.'+x))
    report=[]
    for kit in pack.get('side_indication',{}).values():
        old,new=(definition(data,kit) for data in (base,pack))
        row=dict(parent=kit['parent'],driver=kit['signal'],available=False)
        report.append(row)
        if not old or not new or new['secondary']!=set(kit['points']):continue
        owners={leg['owner'] for leg in old['driven']}
        if len(owners)!=1 or not old['body'][next(iter(owners))].get('coil'):continue
        common=[(t['inputs'],t['output']) for t in old['lamp']['table']]
        if common!=[(t['inputs'],t['output']) for t in new['lamp']['table']]:continue
        evidence=[]
        for mode in ('normal','common_lag','secondary_lag','break','overlap'):
            for t in old['lamp']['table']:
                a,b=(trial(d,t,mode,new_kit) for d,new_kit in ((old,False),(new,True)))
                if a==b==[t['output']]:continue
                evidence.append(dict(mode=mode,inputs=t['inputs'],expected=t['output'],before=a,after=b))
        def score(mode,field):
            return sum(c['mode']==mode and c[field]!=[c['expected']] for c in evidence)
        row.update(available=True,reference=old['body'][next(iter(owners))]['article'],
                   source=kit['article'],rows=len(common),exposures=evidence,qualified=False,
                   cases={k:dict(before=score(k,'before'),after=score(k,'after')) for k in
                          ('normal','common_lag','secondary_lag','break','overlap')})
        ensure(row['cases']['normal']==dict(before=0,after=0),'Изменилось устойчивое состояние ламп')
    return report
