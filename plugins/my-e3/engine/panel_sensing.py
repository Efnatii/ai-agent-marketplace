"""Fail-high and fail-low envelopes of measurement assemblies.

These are separately compiled contact arrangements for a receiving instrument
port. They are never substituted into a released bill. A fault of a single
measuring unit freezes every pole of that unit, not one pole per consumer.
"""
from itertools import product

from .common import digest
from .panel_control import traverses


def propose_ports(pack):
    """Use demanded poles of actual assignments, including a repeater primary."""
    probes={}
    for signal in pack.get('instruments',{}):
        r=next((x for x in pack['input_demand'] if x['signal']==signal),None)
        if not r:continue
        probes[signal]=dict(ports=[{k:g.get(k) for k in ('owner','group','source','kind','targets','pins')}
                                     for g in r['uses']],
            repeaters=sum(c['driver']==signal for c in pack.get('coils',())),
            fits=r['fits'],verified=r['verified'])
    return probes


def _net(template,number):
    """Return contact roles, including fanout in the majority network."""
    end=number
    if template in ('all','pair','single'):
        return [(i,i,i+1) for i in range(number)],end
    # (x0 AND x1) OR (x2 AND (x0 OR x1)). Each pole switches once.
    assert template=='two_of_three' and number==3
    return [(0,0,1),(1,1,end),(2,0,2),(0,2,end),(1,2,end)],end


def _bind(template,contacts,port_rows):
    """Allocate real poles. An NO/NC crossover may not serve two outputs."""
    edges,end=_net(template,len(contacts))
    free={i:list(parts) for i,parts in enumerate(contacts)}
    arrangements=[]
    for j,port in enumerate(port_rows):
        if port['kind']!='no':
            return [],'polarity'
        if not port['source'] or not port['targets']:return [],'destination'
        branch=[]
        for i,a,b in edges:
            slots=free[i]
            pole=next((c for c in slots if c.get('common') and c.get('no')),None)
            if not pole:return [],'poles'
            if pole['common']==pole['no']:return [],'terminal_alias'
            slots.remove(pole)
            # If a catalogue has repeated terminal legends, the
            # corresponding contact is not a second isolated pole.
            if any({c.get('common'),c.get('no')}.intersection({pole['common'],pole['no']}) for c in slots):
                return [],'terminal_alias'
            branch.append(dict(unit=i+1,poles=[pole['common'],pole['no']],left=a,right=b))
        arrangements.append(dict(index=j,source=port['source'],targets=sorted(port['targets']),
                                 edges=branch,start=0,end=end))
    return arrangements,''


def table(template,count):
    """One failed unit per experiment. The shared network is always a separate hypothesis."""
    individual=template=='all'
    units=count if individual else {'single':1,'pair':2,'two_of_three':3}[template]
    net,end=_net(template,units)
    def conduct(active):
        return bool(traverses([(a,b) for i,a,b in net if active[i]],0,end))
    unsafe=[];availability=[];truth=[];results=[]
    for vector in product((False,True),repeat=count):
        demanded=all(vector)
        healthy=list(vector) if individual else [demanded]*units
        actual=conduct(healthy)
        truth.append(dict(inputs=list(map(int,vector)),output=int(actual),correct=demanded==actual))
        for index in range(units):
            for stuck in (False,True):
                failed=list(healthy)
                failed[index]=stuck
                observed=conduct(failed)
                tag='unchanged' if observed==demanded else 'false_admit' if observed else 'denied'
                if tag=='false_admit':unsafe.append(vector)
                if tag=='denied':availability.append(vector)
                results.append(dict(row=len(truth)-1,unit=index+1,fixed=int(stuck),output=int(observed),result=tag))
    return dict(method=template,units=units,groups_per_port=len(net),truth=truth,experiments=results,
        combinations=len(truth),tested=len(results),nominal=all(r['correct']for r in truth),
        false_admits=len(set(unsafe)),unavailable=len(set(availability)),approved=False)


def signatures(actual):
    """Match witnessed effects at the same instant, without trusting the component ID.

    A digest covers only observations of a given stimulus. Unobserved faults
    and different stimuli must be compared separately.
    """
    seen=[]
    for x in actual:
        first=x.get('first') or {}
        losses=[{k:v[k] for k in ('expr','t','state','comparison','event_index') if k in v}
                for v in x.get('all_losses',()) if v.get('baseline_passed') is True]
        changes=first.get('changes',{})
        record=dict(case=x['case'],at_ms=x.get('at_ms'),first_ms=first.get('t'),changes=changes,
                    losses=losses,held=x.get('selection',{}).get('before'),
                    signals=sorted(x.get('affected',())))
        complete=bool(x.get('complete_log') and losses and len(losses)==x.get('lost'))
        seen.append(dict(record,owner=x['part'],signal=x['signal'],complete=complete,
                         effect=digest(record) if complete else None))
    return seen


def analyse(m,data):
    if m.get('operating_scope') or not data.get('mappings'):return []
    from .panel_technology import instruments
    observed={}
    for trial in data['mappings']:
        if not trial.get('instrument_wiring'):continue
        for signal,r in trial['instrument_wiring'].items():
            if not r['fits'] or not r['ports']:continue
            if signal not in observed or r['repeaters']<observed[signal][1]['repeaters']:
                observed[signal]=(trial['id'],r)
    if not observed:return []
    cards=instruments(m,data['supply_map'])
    answer=[]
    for signal,(candidate,assignment) in sorted(observed.items()):
        card=cards.get(signal)
        if not card or not card['condition_proven'] or card['method']!='all':continue
        sensors=sorted(v['signal'] for v in card['measurements'].values())
        if not 2<=len(sensors)<=6:continue
        actual=[x for x in data.get('failure_cases',()) if x['signal'] in sensors+[signal] and x.get('lost')]
        trials=[]
        base=table('all',len(sensors))
        base['parts']=[v['model'] for v in sorted(card['measurements'].values(),key=lambda x:x['signal'])]
        base['nominal_replay']='selected' if signal not in data.get('instruments',{}) else 'prior'
        trials.append(base)
        for template in ('single','pair','two_of_three'):
            attempt=table(template,len(sensors))
            arrangement,block=_bind(template,[card['contact_sets']]*attempt['units'],assignment['ports'])
            over=[u for u in attempt['experiments'] if u['result']=='false_admit' and
                  attempt['truth'][u['row']]['inputs'].count(0)>1]
            attempt.update(parts=[card['model']]*attempt['units'],assignments=arrangement,
                double_fault_condition=bool(over),wiring_available=not block,
                local_possibility=not block and attempt['nominal'] and attempt['false_admits']<=base['false_admits'],
                blocker=block,applied=False)
            trials.append(attempt)
        answer.append(dict(signal=signal,rail=card['feed'],conditions=sensors,source=candidate,
            ports=assignment['ports'],pickup_count=assignment['repeaters'],
            branches=trials,assemblies=len(trials),catalogue=card['source'],refs=card['refs'],
            seen=signatures(actual),
            catalogue_digest=card['checked'],basis=digest([assignment,card]),
            approval=False,individual_failure=True,supply_present=True,
            limits=['common_reference','separation','settings','delay','actual_coils','site_approval']))
    return answer
