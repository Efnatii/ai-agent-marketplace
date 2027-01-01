"""Physical realizations of aggregate separation feedback, with independently rated poles.

The receiving circuit sees one contact. A refinement of that contact is
admissible only if *every* position of the main mechanisms gives the same
continuity, both boundary nodes agree and no terminal is reused. A welded
main contact and an ordinary auxiliary indication are distinct observations.
"""
from functools import lru_cache
from itertools import product
import json
from .common import ROOT,ensure
from .panel_control import traverses
from .panel_pickup import catalog


@lru_cache(None)
def choices():
    data=json.loads((ROOT/'resources'/'catalogues'/'switch-groups.json').read_text('utf-8'))
    ensure(data['version']==1,'Изменился формат силовых групп')
    for card in data['cards']:
        pins=[x for name in ('no','mirror','nominal_poles')for a in card[name]for x in a]
        ensure(len(pins)==len(set(pins)) and all(pins),'Дублирование выводов аппарата')
    return data['cards']


def rating(card,members,legs):
    """Necessary envelope only. Inrush, arc energy, actual utilisation and type coordination remain open."""
    demand=sum(z['kind']=='no'for z in legs)
    blocks=[]
    if len(card['mirror'])<demand:blocks.append('mirror_count')
    if len(card['no'])<len(legs)-demand:blocks.append('no_count')
    for m in members:
        if m.get('article') and m['article']!=card['article']:blocks.append('existing_article')
        if not m['dc'] or card['coil']!=m['coil_v']:blocks.append('voltage')
        if card['open_ms']>m['open_ms']:blocks.append('opening')
        if card['make_ms']>m['make_ms']:blocks.append('closing')
        if card['rated_ac1_a']<m['amps']:blocks.append('thermal_screen')
        if len(card['nominal_poles'])<len(m['poles']):blocks.append('poles')
    return dict(article=card['article'],model=card['model'],blocks=sorted(set(blocks)),
                matched=not blocks,urls=card['urls'],qualified=False)


def refine(card,members,legs,depth=1):
    """Emit series mirror contacts for ALL OPEN, parallel NO for ANY CLOSED."""
    ensure(depth in (1,2),'Не задано число последовательных датчиков')
    slots={'no':iter(card['mirror']),'nc':iter(card['no'])}
    housings={tuple(pair):s['article'] for s in card.get('components',())
              for pair in s.get('nc',[])+s.get('no',[])}
    result=[];assigned=set()
    for leg in legs:
        ensure(leg['left']!=leg['right'] and leg['kind'] in slots,'Не определена ветвь проверки положения')
        chain=leg['kind']=='no'
        series=depth if chain else 1
        pins=[next(slots[leg['kind']],None)for _ in range(series)]
        ensure(all(pins),'Нет свободной группы')
        edges=[]
        for j,(host,index) in enumerate(product(members,pins)):
            def node(i):
                if i==0:return leg['left']
                if i==len(members)*series:return leg['right']
                return 'LINK.'+leg['id']+'.'+str(i)
            for pin in index:
                ensure((host['id'],pin)not in assigned,'Полюс уже использован')
                assigned.add((host['id'],pin))
            edges.append(dict(device=host['id'],pins=index,actual='nc' if chain else 'no',
                              module=housings.get(tuple(index),card['article']),
                              mirror=chain,left=node(j) if chain else leg['left'],
                              right=node(j+1) if chain else leg['right']))
        result.append(dict(**leg,wires=edges,method='series' if chain else 'parallel'))
    return result


def verify(members,branches):
    """Test normal, arrested and single detector failures at physical terminals."""
    normal=[];welds=[];failures=[]
    positions=[m['id'] for m in members]
    def read(s,stuck,failed=None,common=None):
        results=[]
        for branch in branches:
            closed=[]
            for p in branch['wires']:
                name=p['device']
                # A weld must inhibit a mirror contact. It need not operate NO.
                on=(not s[name] and name not in stuck)if p['actual']=='nc' else s[name]
                if failed and failed[:2]==(name,p['pins']):on=failed[2]
                if common and common[0]==name and p['actual']=='nc' and (
                        common[1] is None or common[1]==p.get('module')):on=True
                if on:closed.append((p['left'],p['right']))
            state=traverses(closed,branch['left'],branch['right'])
            target=not(any(s.values()) or stuck) if branch['kind']=='no' else bool(any(s.values()) or stuck)
            results.append(dict(branch=branch['id'],expected=target,actual=state,
                                unsafe=branch['kind']=='no' and not target and state))
        return results
    for bits in product((False,True),repeat=len(positions)):
        s=dict(zip(positions,bits))
        nominal=read(s,set())
        normal.append(dict(main=bits,states=nominal,passed=all(t['actual']==t['expected']for t in nominal)))
        for host in positions:
            if s[host]:continue
            observations=read(s,{host})
            welds.append(dict(main=bits,welded=host,unsafe=any(t['unsafe'] for t in observations),
                       undetected=[t['branch']for t in observations if t['actual']!=t['expected']]))
        for branch in branches:
            for pin in branch['wires']:
                for frozen in (False,True):
                    states=read(s,set(),(pin['device'],pin['pins'],frozen))
                    wrong=[t for t in states if t['actual']!=t['expected']]
                    if wrong:failures.append(dict(main=bits,device=pin['device'],pins=pin['pins'],
                        stuck=frozen,unsafe=any(t['unsafe'] for t in wrong),wrong=[t['branch']for t in wrong]))
    common_faults=[]
    for name in positions:
        modules={p.get('module') for br in branches for p in br['wires']
                 if p['device']==name and p['actual']=='nc' and p.get('module')}
        for module in [None]+sorted(modules):
            # Stuck indication despite movement of the main mechanism. This
            # is different from a welded pole holding a mirror contact open.
            s={key:key==name for key in positions}
            unsafe=[p['branch']for p in read(s,set(),common=(name,module)) if p['unsafe']]
            common_faults.append(dict(device=name,module=module,unsafe=unsafe))
    return dict(nominal=normal,welds=welds,indication_faults=failures,
        common=common_faults,unsafe_common=sum(bool(f['unsafe']) for f in common_faults),
        equivalent=all(t['passed']for t in normal),unsafe_welds=sum(t['unsafe']for t in welds),
        blind=sum(bool(t['undetected'])for t in welds),unsafe_signals=sum(t['unsafe']for t in failures))


def _members(model,data,observation):
    net=data['network']
    linked=[]
    for key in observation['members']:
        poles=sorted((r for r in net['arcs']if r.get('gate')==key),key=lambda a:a.get('pole',0))
        if not poles or len({q['device'] for q in poles})!=1 or any(
                q['kind']!='contactor' or q.get('when') is not True for q in poles):return
        n=poles[0]['service']
        duty=model['duties'][n]
        if duty.get('domain')!='AC240' or not duty.get('amps') or duty.get('poles')!=len(poles):return
        actions=[q for q in data['actions']if q['receiver']==n and q['role'] in ('normal','cold')]
        if len(actions)!=1:return
        sender=actions[0]['sender']
        cmd=next((r for r in data['circuits']if r['signal']==sender),None)
        if not cmd or not cmd['closed_supply'] or not cmd['back']:return
        resources=[q for q in model.get('resources',{}).values()if q['category']=='switch_response'
                   and q['require'].get('duty')==n and q['require'].get('kind')==actions[0]['role']]
        if len(resources)!=1:return
        spec=resources[0];lim=spec['limits']
        if not {'dc','coil_v','make_ms','open_ms'}<=lim.keys():return
        device=next((d for d in net['devices'] if d['id']==poles[0]['device']),{})
        if device.get('auxiliaries'):return
        linked.append(dict(id=poles[0]['device'],gate=key,command=sender,source=cmd['supply'],
             pair=[cmd['request'],cmd['back']],response=spec['id'],article=spec.get('article') or device.get('candidate'),
             amps=duty['amps'],poles=[dict(arc=q['id'],left=q['left'],right=q['right'])for q in poles],
             dc=lim['dc'],coil_v=lim['coil_v'],make_ms=lim['make_ms'],open_ms=lim['open_ms']))
    return linked


def _ports(data,inp):
    entries={r['id']:r for r in data['wire_contacts']}
    picks={r['id']:r for r in data['repeaters']}
    outputs=[]
    for x in inp['uses']:
        if x['assigned'] or x['kind'] not in ('no','nc') or len(x['contacts'])!=1:return
        name=x['contacts'][0]
        if x['assignment']=='pickup':
            y=picks.get(x['owner'],{})
            if y.get('gate')!=x['kind'] or y.get('signal')!=inp['signal']:return
            a,z=y['supply'],y['after']
        elif x['assignment']=='direct':
            y=entries.get(name,{})
            if y.get('drive')!=inp['signal'] or y.get('kind')!=x['kind'] or y.get('pair'):return
            a,z=y['left'],y['right']
        else:return
        outputs.append(dict(id=name,rail=x['source'],kind=x['kind'],left=a,right=z,consumers=x['targets']))
    return outputs


def assemble(model,data):
    if not data.get('network') or not data.get('input_demand'):return []
    observed=catalog(model,data['network'])
    out=[];occupied=set()
    for item in data['input_demand']:
        source=observed.get(item['signal'],{})
        if not 2<=len(source.get('members',()))<=4:continue
        if occupied.intersection(source['members']):continue
        members=_members(model,data,source)
        legs=_ports(data,item)
        if not members or not legs:continue
        options=[rating(x,members,legs)for x in choices()]
        candidates=[(x['hold_w'],x['begin_w'],x['article'],x)
                    for x,y in zip(choices(),options)if y['matched']]
        spec=dict(signal=item['signal'],role=source['role'],refs=item['refs'],members=members,
                  options=options,eligible=len(candidates),selected=None,applied=False,approval=False)
        out.append(spec)
        if not candidates:continue
        # Compare complete assemblies. The choice belongs only to this
        # refinement study until the interfaces and timings are qualified.
        comparisons=[];best=None
        for _,__,article,card0 in sorted(candidates):
            nc=sum(z['kind']=='no'for z in legs)
            for depth in ((1,2)if nc and 2*nc<=len(card0['mirror'])else (1,)):
                wires0=refine(card0,members,legs,depth)
                checks0=verify(members,wires0)
                detail=dict(article=article,depth=depth,used=sum(len(z['wires'])for z in wires0),
                            **{k:checks0[k] for k in ('equivalent','unsafe_welds','blind','unsafe_signals','unsafe_common')})
                comparisons.append(detail)
                if not checks0['equivalent'] or checks0['unsafe_welds']:continue
                score=(checks0['unsafe_signals'],checks0['blind'],checks0['unsafe_common'],
                       card0['hold_w'],card0['begin_w'],detail['used'],article)
                if best is None or score<best[0]:best=score,card0,wires0,checks0,depth
        spec['comparisons']=comparisons
        if best is None:continue
        _,card,wires,check,spec['depth']=best
        for host in members:
            for pole,pins in zip(host['poles'],card['nominal_poles']):pole['pins']=pins
            host['coil_pins']=['A1','A2']
        spec.update(selected=card['article'],card=card,wiring=wires,checks=check,
                    pickup_w=len(members)*card['begin_w'],hold_w=round(len(members)*card['hold_w'],4),
                    used=sum(len(z['wires'])for z in wires),
                    pending=['utilisation','sensor_latency','clearance','welding','source_margin','minimum_current',
                             'common_detector','assembled_response','auxiliary_block_mount'])
        occupied.update(source['members'])
    return out


def interlock_pairs(listing,network,*,observed=None):
    """Pair by all switched output conductors and distinct incoming nodes, never by name."""
    from collections import defaultdict
    ends=defaultdict(set)
    for edge in network.get('arcs',[]):
        if edge.get('kind')=='contactor':ends[edge['right']].add(edge['device'])
    grouped=defaultdict(list)
    for bundle in listing:
        if not bundle.get('selected') or not bundle['card'].get('interlock'):continue
        for host in bundle['members']:
            key=tuple(p['right']for p in host['poles'])
            grouped[key].append((bundle,host))
    pairs=[]
    for nets,candidates in grouped.items():
        if len(nets)!=len(set(nets)) or len(candidates)!=2:continue
        (a,x),(b,y)=candidates
        if a['selected']!=b['selected'] or {a['role'],b['role']}!={'cold_separated','work_separated'}:continue
        if any(ends[n]!={x['id'],y['id']}for n in nets):continue
        if {p['left'] for p in x['poles']}&{p['left'] for p in y['poles']}:continue
        if a['role']=='cold_separated':x,y=y,x
        lock=a['card']['interlock']
        # An engaged armature excludes the other mechanism. A single welded
        # main pole can remain live after release of the armature: no credit.
        states=[]
        if observed is None:
            for m,n in product((False,True),repeat=2):
                states.append(dict(work=m,cold=n,admissible=not(m and n)))
        else:
            for run in observed:
                for pt in run['samples']:
                    pos=pt['value']['gates']
                    m,n=pos[x['gate']],pos[y['gate']]
                    states.append(dict(work=m,cold=n,admissible=not(m and n),t=pt['t'],case=run['key'],
                                       command=run.get('command')))
        pairs.append(dict(**lock,nets=nets,work=x['id'],cold=y['id'],commands=[x['command'],y['command']],
             width_mm=2*a['card']['mm'][0]+lock['distance_mm'],states=states,
             weld_credit=False,verified_on_hardware=False))
    return pairs


def summary(listing):
    chosen=[a for a in listing if a.get('selected')]
    return dict(groups=len(listing),selected=len(chosen),hosts=sum(len(t['members'])for t in chosen),
          branches=sum(len(t['wiring'])for t in chosen),poles=sum(t['used'] for t in chosen),
          equivalent=sum(t['checks']['equivalent']for t in chosen),
          missed_indications=sum(t['checks']['blind'] for t in chosen),
          dangerous_indications=sum(t['checks']['unsafe_signals'] for t in chosen),
          common_loss=sum(t['checks']['unsafe_common']for t in chosen),
          compared=sum(len(t['comparisons'])for t in listing if 'comparisons'in t),approval=False)
