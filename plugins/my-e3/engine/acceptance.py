"""Function progress, adjacent interfaces and comparable change accounting."""
from __future__ import annotations
from .common import digest


def _basis(m,name,requirements):
    return digest([m['review_keys'][name],{i:m['active'][i]['check']for i in requirements}])


def incomplete(m,tests):
    """A failed input gate or empty domain cannot inherit a verified output."""
    functions={}
    for out in m['order']:
        refs={k for k,v in tests.items() if out in v['area']}|set(m['logic'][out]['refs'])
        refs.add(m['functions'][out]['ref'])
        bad=sorted(k for k in refs if tests[k]['state']=='failed')
        pending=sorted(k for k in refs if tests[k]['state']=='open')
        functions[out]=dict(requirements=sorted(refs),failed=bad,open=pending,connections=[],groups=[],
            interfaces_ok=False,passed=False,evidence=[],assumptions=_basis(m,out,refs),own='open')
    return dict(id=None,complete=[],count=0,total=len(functions),functions=functions,connections=[],
        connected=0,broken=[],verified_transitions=0,
        requirements=sorted(k for k,v in tests.items()if v['state']=='passed'),
        problems=sorted(k for k,v in tests.items()if v['state']=='failed'),
        open=sorted(k for k,v in tests.items()if v['state']=='open'))


def progress(m,case,stages,tests,net):
    functions={}
    aliases=m['functions']
    links=[]
    holes=[]
    positions={p['id']:p for p in net['contacts']}
    inputs={key:[] for key in m['order']}
    for pole in net['contacts']:
        inputs[pole['owner']].append(pole)
    for name in m['order']:
        required={k for k,v in tests.items()if name in v['area']}
        required.update(m['logic'][name]['refs'])
        required.add(aliases[name]['ref'])
        bad=sorted(k for k in required if tests[k]['state']=='failed')
        pending=sorted(k for k in required if tests[k]['state']=='open')
        own=tests[aliases[name]['ref']]['state']
        contact_ids=[p['id']for p in inputs[name]]
        functions[name]=dict(requirements=sorted(required),failed=bad,open=pending,own=own,
                             bench=stages['units']['by_name'][name],
                             groups=contact_ids,connections=[],evidence=[])
    # Check a physical claim against the assigned terminals AND its two endpoints.
    # An equivalent expanded expression has no invented physical contact.
    for name in m['order']:
        groups=inputs[name]
        feed=net.get('feeds',{}).get(name)
        sources=set(m['predecessors'][name])|{p['drive']for p in groups}
        if feed:sources.add(feed)
        for src in sorted(sources):
            hits=[p for p in groups if p['drive']==src]
            if src==feed:
                direct=any(q['left']=='Y.'+src for q in groups)
                mode='feed'
            elif hits:
                port=('IN.' if src in m['inputs'] else 'Y.')+src
                direct=all(net['devices'][p['relay']]['coil']==[port,'0V'] and
                           p['id'] in net['devices'][p['relay']]['uses'] for p in hits)
                mode='drive'
            else:
                direct=True
                mode='equivalent'
            check=direct and functions[name]['own']=='passed' and (
                src not in functions or functions[src]['own']=='passed')
            item=dict(source=src,target=name,kind=mode,groups=[g['id']for g in hits],
                      trace=direct,ok=check)
            links.append(item)
            if not direct:holes.append([src,name])
    # A common armature is a dependency even if the outputs do not feed each other.
    for label,dev in sorted(net['devices'].items()):
        used=[positions[k]for k in dev['uses']]
        owners=sorted({p['owner']for p in used})
        if len(owners)<2:continue
        good=len({p['group']for p in used})==len(used)
        for idx,src in enumerate(owners):
            for name in owners[idx+1:]:
                both=good and all(functions[a]['own']=='passed'for a in (src,name))
                links.append(dict(source=src,target=name,kind='shared',relay=label,
                                  groups=[p['id']for p in used if p['owner'] in (src,name)],trace=good,ok=both))
                if not good:holes.append([src,name])
    for i,link in enumerate(links):
        for x in (link['source'],link['target']):
            if x in functions:functions[x]['connections'].append(i)
    complete=[]
    sweep=stages['transfers']
    valid=sweep['state']=='complete' and stages['waves']['full_corners']
    for name,item in functions.items():
        item['interfaces_ok']=all(links[k]['ok'] for k in item['connections'])
        eligible=bool(item['groups']) and item['interfaces_ok'] and item['bench']['ok'] and valid
        item['passed']=bool(eligible and not item['failed'] and not item['open'])
        if item['passed']:
            complete.append(name)
            item['evidence']=['unit','pins','continuity','dc','waves','transfers']
            if any(tests[i]['kind']=='analog' for i in item['requirements']):item['evidence'].append('analog')
            if any(tests[i]['kind']=='pulse' for i in item['requirements']):item['evidence'].append('matrix')
            if any(tests[i]['kind']=='separation' for i in item['requirements']):item['evidence'].append('separation')
        item['assumptions']=_basis(m,name,item['requirements'])
    return dict(id=case,complete=sorted(complete),count=len(complete),total=len(functions),functions=functions,
                connections=links,connected=sum(x['ok']for x in links),broken=holes,
                verified_transitions=sweep['count'] if valid else 0,
                requirements=sorted(k for k,v in tests.items()if v['state']=='passed'),
                problems=sorted(k for k,v in tests.items()if v['state']=='failed'),
                open=sorted(k for k,v in tests.items()if v['state']=='open'))


def delta(old,new):
    """Never classify a replacement or removal as a newly solved technical issue."""
    if not old or not new:return None
    a=set(old['functions'])
    b=set(new['functions'])
    retained=a&b
    changed={n for n in retained if old['functions'][n]['assumptions']!=new['functions'][n]['assumptions']}
    now,before=set(new['complete']),set(old['complete'])
    previous_problems=set(old['problems'])
    current_problems=set(new['problems'])
    return dict(previous=old['id'],current=new['id'],
        gained_requirements=sorted(set(new['requirements'])-set(old['requirements'])),
        lost_requirements=sorted(set(old['requirements'])-set(new['requirements'])),
        new_issues=sorted(current_problems-previous_problems),
        gained=sorted((now-before)&retained),lost=sorted((before-now)&retained),
        stable=sorted((now&before)-changed),reproved=sorted(now&before&changed),
        added=sorted(b-a),removed=sorted(a-b),unchanged_issues=sorted(current_problems&previous_problems),
        fixed=sorted(previous_problems&set(new['requirements'])),
        broken=sorted(set(old['requirements'])&current_problems),
        unverified=sorted(set(old['requirements'])&set(new['open'])),
        previous_count=old['count'],current_count=new['count'],
        pending=sorted(set(new['open'])&set(old['open'])))
