"""Replay joint operating states with contact polarity, coil supplies and the emitted switch trees."""
from __future__ import annotations
from collections import defaultdict, Counter
from . import formula as F
from .panel_control import traverses,parse,body
from .common import digest,ensure
class Watch:
    def __init__(self,m,chronology=False):
        self.keys=sorted(set(m['inputs'])|set(m['logic']))
        self.reports={};self.histories=defaultdict(list)
        self.ordered=[] if chronology else None
        self.episodes=[]
        self.outage=None
        self.label='Общая проверка';self.samples=0
    def save(self,t,c,offset=0):
        self.samples+=1
        key=bytes(c[k]for k in self.keys)
        if key not in self.reports:self.reports[key]=(self.label,t)
        if self.ordered is not None:self.ordered.append((t,key,offset))
        if self.outage:self.histories[self.label].append((t,key))
def observed(m,pack,watch):
    owners={r['id']:r for r in pack['coils']}
    paths=defaultdict(list);trees=defaultdict(list)
    for p in pack['wire_contacts']:
        if p['branch']=='TREE':trees[p['output']].append(p)
    actual={p['id']:p for p in pack['wire_contacts']}
    for r in pack['circuits']:
        for branch,terms in r.get('branches',{}).items():
            paths[r['signal'],branch]=[actual[term]for term in terms]
    raw=m['logic']
    formulas={k:body(k,dict(s,expr=s.get('intent',s['expr']))) for k,s in raw.items()}
    active=Counter();loss=Counter();fault={};checked=Counter();power={};voltages=pack['supply_map']
    load_cases=[];failstates=0;good=0;sim_cases=[];missing=set();currents={}
    # Protected DC branches fed by the same buffer contribute at the SAME
    # instant. Adding peaks from different states would count incompatible loads.
    from .profiles import observation_inputs,outages
    probe=observation_inputs(m,voltages)
    reserve_rails=probe['rails'] if probe else []
    reserve_peak=0.
    open_tests=Counter()
    for seq,(key,(name,t))in enumerate(watch.reports.items(),1):
        inputs=dict(zip(watch.keys,key))
        on={};amps=Counter();nof=Counter();parts=defaultdict(list)
        for id,d in owners.items():
            charged=bool(inputs[d['driver']])!=d['invert']
            on[id]=charged and bool(inputs[d['supply']])
            if charged and not on[id]:loss[id]+=1
            if on[id]:
                active[id]+=1
                amps[d['supply']]+=d['ma']or 0.;parts[d['supply']].append(id)
                if d['ma']is None:missing.add(id);nof[d['supply']]+=1
        for rail,ma in amps.items():
            rr=power.setdefault(rail,dict(source=rail,maximum_ma=-1,maximum_va=None,scenario='',seq=None,unknown=0))
            if rr['maximum_ma']<ma:
                rr.update(maximum_ma=round(ma,5),maximum_va=round(ma*{'DC24':24,'AC12':12,'AC240':240,'AC220IT':220}[voltages[rail]['domain']]/1000,5),scenario=name,t=t,seq=seq,unknown=nof[rail],coils=parts[rail])
        def paths_of(edges):
            return [(p['left'],p['right'])for p in edges if on.get(p['owner'],bool(inputs[p['drive']])!=p.get('released_input',False))==(p.get('mechanical',p['kind'])=='no')]
        combined=round(sum(amps[k] for k in reserve_rails),5)
        reserve_peak=max(reserve_peak,combined)
        currents[key]=(seq,combined,bool(probe and inputs.get(probe['bus'])))
        breaks=[]
        for case in pack['circuits']:
            k=case['signal'];q=raw[k];source=case['supply']
            supplied=source=='DRY'or bool(inputs[source])
            for action,endpoint in [('SET',case['request']),('RESET',case['reset']),('TRIGGER',case.get('trigger') if case.get('trigger')!=case['request']else None)]:
                if not endpoint:continue
                if action!='SET'and not supplied:continue
                want=F.ref(formulas[k],inputs)if action=='SET'else F.ref(parse(q['reset'if action=='RESET'else'expr']),inputs)
                if case.get('predicate'):want=bool(want and supplied)
                steps=trees[case['group']]if case['group']else paths[(k,action)]
                got=supplied and (case['source']==endpoint or traverses(paths_of(steps),case['source'],endpoint))
                comparisons=[]
                if case.get('self_hold') and action=='SET':
                    # Both counterfactual prior positions, independent of the
                    # recorded armature position, must implement the specified
                    # set/reset rule. A permanent short must fail the OFF test.
                    cc=case['holding_contact']
                    pin=actual[cc]
                    route=paths_of(x for x in steps if x['id']!=cc)
                    closed=route+[(pin['left'],pin['right'])]
                    can_hold=supplied and not F.ref(parse(q['reset']),inputs)
                    comparisons.extend([('PICKUP',want,supplied and traverses(route,case['source'],endpoint)),
                                        ('RETAIN',can_hold,supplied and traverses(closed,case['source'],endpoint))])
                    want=bool(want or can_hold and inputs[k])
                comparisons.append((action,want,got))
                for label,expected,actual_level in comparisons:
                    checked[k]+=1
                    if case.get('supply_unassigned'):open_tests[k]+=1
                    if actual_level!=expected:
                        key2=(k,label)
                        if key2 not in fault:
                            why=sorted(set(p['drive']+'@'+owners[p['owner']]['supply']for p in steps if p['owner']in owners and
                                on[p['owner']]!=(bool(inputs[p['drive']])!=owners[p['owner']]['invert'])))
                            fault[key2]=dict(signal=k,branch=label,scenario=name,t=t,state=seq,given=int(expected),actual=int(actual_level),drivers=why,hits=0)
                        fault[key2]['hits']+=1
                        breaks.append(k)
                    else:good+=1
        if breaks:failstates+=1
        if (probe and name.startswith(probe['cases'])
            and {*probe['grid'],probe['enable']}<=inputs.keys()):
            load_cases.append(dict(scenario=name,t=t,seq=seq,active=len([x for x in on if on[x]]),
                ma={k:round(v,5)for k,v in sorted(amps.items())},grid_a=bool(inputs[probe['grid'][0]]),
                grid_b=bool(inputs[probe['grid'][1]]),allow=bool(inputs[probe['enable']])))
        sim_cases.append(dict(seq=seq,scenario=name,t=t,flags=key.hex(),faults=sorted(set(breaks))))
    outage=outages(m)
    blackout=[dict(name=label,lost=outage[label],
        events=[dict(t=t,seq=currents[key][0],ma=currents[key][1],present=currents[key][2])
        for t,key in entries]) for label,entries in sorted(watch.histories.items())]
    return dict(blackout_current=blackout,reserve_rails=reserve_rails,reserve_peak=reserve_peak,
        observed_power=[power[n]for n in sorted(power)],observed_failures=[fault[k]for k in sorted(fault)],
        observed_checks=[dict(signal=k,checks=v,conditional=open_tests[k],failed=sum(x['hits'] for key,x in fault.items()if key[0]==k))for k,v in sorted(checked.items())],
        measured_coils=[dict(id=k,energized=active[k],lost=loss[k],measured=owners[k]['ma']is not None)for k in sorted(owners)],
        frame_signals=watch.keys,frames=sim_cases,consumption=load_cases,conduction=dict(checked=sum(checked.values()),agree=good,
           frames=len(watch.reports),events=watch.samples,violations=sum(checked.values())-good,failed_states=failstates,open_coils=len(missing),
           without_supply=sum(open_tests.values()),conditional_signals=sorted(open_tests)))
