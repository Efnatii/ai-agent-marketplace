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
    fed={'EPO'}|{k for k,v in m.get('duties',{}).items() if v.get('zone')=='EPO' and v.get('domain')=='DC24'}
    reserve_rails=sorted(k for k,v in voltages.items() if v.get('source') in fed and v.get('domain')=='DC24')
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
        currents[key]=(seq,combined,bool(inputs.get('VEP')))
        breaks=[]
        for case in pack['circuits']:
            k=case['signal'];q=raw[k];source=case['supply']
            supplied=source=='DRY'or bool(inputs[source])
            for action,endpoint in [('SET',case['request']),('RESET',case['reset']),('TRIGGER',case.get('trigger') if case.get('trigger')!=case['request']else None)]:
                if not endpoint:continue
                if action!='SET'and not supplied:continue
                want=F.ref(formulas[k],inputs)if action=='SET'else F.ref(parse(q['reset'if action=='RESET'else'expr']),inputs)
                steps=trees[case['group']]if case['group']else paths[(k,action)]
                got=supplied and (case['source']==endpoint or traverses(paths_of(steps),case['source'],endpoint))
                checked[k]+=1
                if case.get('supply_unassigned'):open_tests[k]+=1
                if got!=want:
                    key2=(k,action)
                    if key2 not in fault:
                        why=sorted(set(p['drive']+'@'+owners[p['owner']]['supply']for p in steps if p['owner']in owners and
                            on[p['owner']]!=(bool(inputs[p['drive']])!=owners[p['owner']]['invert'])))
                        fault[key2]=dict(signal=k,branch=action,scenario=name,t=t,state=seq,given=int(want),actual=int(got),drivers=why,hits=0)
                    fault[key2]['hits']+=1
                    breaks.append(k)
                else:good+=1
        if breaks:failstates+=1
        if name.startswith(('CUT_','INIT_','RUN_','DARK_')) and {'PRE_A','PRE_B','EPO_ARM'}<=inputs.keys():
            load_cases.append(dict(scenario=name,t=t,seq=seq,active=len([x for x in on if on[x]]),
                ma={k:round(v,5)for k,v in sorted(amps.items())},grid_a=bool(inputs['PRE_A']),grid_b=bool(inputs['PRE_B']),allow=bool(inputs['EPO_ARM'])))
        sim_cases.append(dict(seq=seq,scenario=name,t=t,flags=key.hex(),faults=sorted(set(breaks))))
    from .panel_electric import values
    outage={c.id+'_'+p.id:c.TEST for c in values(m,'rig') if c.TEST.startswith('blackout')
            for p in values(m,'apparatus')}
    blackout=[dict(name=label,lost=outage[label]=='blackout_cap',
        events=[dict(t=t,seq=currents[key][0],ma=currents[key][1],present=currents[key][2])
        for t,key in entries]) for label,entries in sorted(watch.histories.items())]
    return dict(blackout_current=blackout,reserve_rails=reserve_rails,reserve_peak=reserve_peak,
        observed_power=[power[n]for n in sorted(power)],observed_failures=[fault[k]for k in sorted(fault)],
        observed_checks=[dict(signal=k,checks=v,conditional=open_tests[k],failed=sum(x['hits'] for key,x in fault.items()if key[0]==k))for k,v in sorted(checked.items())],
        measured_coils=[dict(id=k,energized=active[k],lost=loss[k],measured=owners[k]['ma']is not None)for k in sorted(owners)],
        frame_signals=watch.keys,frames=sim_cases,consumption=load_cases,conduction=dict(checked=sum(checked.values()),agree=good,
           frames=len(watch.reports),events=watch.samples,violations=sum(checked.values())-good,failed_states=failstates,open_coils=len(missing),
           without_supply=sum(open_tests.values()),conditional_signals=sorted(open_tests)))
