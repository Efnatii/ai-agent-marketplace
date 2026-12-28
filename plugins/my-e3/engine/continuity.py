"""Functional checks on the terminal graph, including shared hardware faults."""
from __future__ import annotations
from collections import defaultdict, deque
from itertools import chain

from .common import ensure


def closed(q,positions):
    return positions[q['relay']]==(q['kind']=='no')


def trace(contacts,positions,out,overrides=None,source='24V'):
    """A witness is a sequence of contact IDs on a real electrical path."""
    adj=defaultdict(list)
    override=overrides or {}
    for q in contacts:
        if override.get(q['id'],closed(q,positions)):
            adj[q['left']].append((q['right'],q['id']))
            adj[q['right']].append((q['left'],q['id']))
    queue=deque([(source,[])])
    visited={source}
    while queue:
        here,path=queue.popleft()
        if here=='Y.'+out:
            return path
        for dest,who in adj[here]:
            if dest not in visited:
                visited.add(dest)
                queue.append((dest,path+[who]))
    return []


def groups(net):
    by_drive=defaultdict(list)
    by_load=defaultdict(list)
    for k,v in net['devices'].items():
        by_drive[v['drive']].append(k)
    for link in net['contacts']:
        by_load[link['owner']].append(link)
    return by_drive,by_load


def snapshot(net,order,groups_,inputs,stuck=None,power=True):
    """Feed-forward coil network at equilibrium. State is separate from the switching element."""
    drv,loads=groups_
    outputs={}
    paths={}
    positions={}
    on_contact={}
    jam={}
    if stuck:
        mode,key,bit=stuck
        if mode=='pole':
            on_contact[key]=bit
        else:
            jam[key]=bit
    for drive in chain(inputs,order):
        if drive not in inputs:
            feed=net.get('feeds',{}).get(drive)
            energized=power and (not feed or outputs[feed])
            segment=trace(loads[drive],positions,drive,on_contact,'Y.'+feed if feed else '24V') if energized else []
            paths[drive]=(paths.get(feed,[])+segment) if segment else []
            outputs[drive]=bool(paths[drive])
        status=inputs[drive] if drive in inputs else outputs[drive]
        for k in drv[drive]:
            positions[k]=jam.get(k,bool(status and power))
    return dict(outputs=outputs,paths=paths,positions=positions)


def validate(m,net,rows):
    arrangement=groups(net)
    nominal=[]
    issues=[]
    bad_guard={}
    mandatory={r['ref']:dict(cases=0,violations=0,example=None)for r in m['guards']}
    loss=0
    for i,r in enumerate(rows):
        frozen=snapshot(net,m['order'],arrangement,r['inputs'])
        if frozen['outputs']!=r['expected']:
            issues.append(dict(reason='pins',row=i,observed=frozen['outputs'],expected=r['expected']))
        no_voltage=snapshot(net,m['order'],arrangement,r['inputs'],power=False)
        if any(no_voltage['outputs'].values()):
            issues.append(dict(reason='no_power',row=i))
        else:
            loss+=1
        nominal.append(frozen)
    scenarios=[]
    for typ,items in [('pole',[q['id']for q in net['contacts']]),('drive',sorted(net['devices']))]:
        for addr in items:
            for value in (True,False):
                case={'kind':typ,'item':addr,'forced':value,'deviations':0,'hazards':0,'missed':0,
                      'mandatory_failures':[],'sample':None,'checked':len(rows)}
                for i,r in enumerate(rows):
                    actual=snapshot(net,m['order'],arrangement,r['inputs'],(typ,addr,value))
                    changes={k:y for k,y in actual['outputs'].items()if y!=r['expected'][k]}
                    if changes:
                        case['deviations']+=1
                        case['hazards']+=int(any(changes.values()))
                        case['missed']+=int(not all(changes.values()))
                        if case['sample'] is None:
                            case['sample']=dict(row=i,inputs=r['inputs'],changed=changes,
                                                paths={k:actual['paths'][k]for k in changes})
                    for guard in m['guards']:
                        if r['inputs'][guard['input']]:
                            continue
                        # A welded contact is forced closed. A jammed armature is
                        # common to all groups, both throws retain their meaning.
                        if not ((typ=='pole'and value) or (typ=='drive'and guard['fault']=='mechanism')):
                            continue
                        state=mandatory[guard['ref']]
                        state['cases']+=1
                        out=guard['output']
                        if actual['outputs'][out]:
                            state['violations']+=1
                            if guard['ref'] not in case['mandatory_failures']:
                                case['mandatory_failures'].append(guard['ref'])
                            if state['example'] is None:
                                state['example']=dict(kind=typ,item=addr,forced=value,row=i,
                                                      output=out,inputs=r['inputs'],path=actual['paths'][out])
                scenarios.append(case)
    for rule,value in mandatory.items():
        if value['violations'] or not value['cases']:
            issues.append(dict(reason='weld',ref=rule,detail=value))
    return dict(ok=not issues,issues=issues,normal=nominal,guards=mandatory,faults=scenarios,loss=loss,
                tests=len(rows)*len(scenarios),assumption='Один отказ за раз. Изменение без обязательного критерия показано отдельно.')
