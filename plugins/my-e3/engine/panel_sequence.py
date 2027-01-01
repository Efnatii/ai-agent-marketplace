"""Deterministic event execution of the compiled contact circuits. No project data may provide an output, net or result."""
from __future__ import annotations
from collections import defaultdict,deque
from itertools import product
from copy import deepcopy
import simpy
from .common import ensure,digest
from . import formula as F
from .panel_control import traverses,closed,parse,body
from .panel_rules import validate_sequence

def val(expression,context):
    return bool(F.ref(parse(expression),context))
def samples(model):
    return {k:q.get('default',False)for k,q in model['inputs'].items()}
class Runtime:
    def __init__(self,m,ctrl,physical=True):
        self.m=m;self.c=ctrl;self.physical=physical
        self.inputs=samples(m);self.state={};self.hist={};self.wakes=set();self.now=-1
        template=ctrl.get('_runtime_template')
        if template is None or template[0] is not m:
            paths=defaultdict(list)
            for q in ctrl['contacts']:paths[(q['output'],q['branch'])].append(q)
            rules={k:body(k,dict(q,expr=q.get('intent',q['expr']))) for k,q in m['logic'].items()}
            from .panel_cells import pulse_spec
            template=(m,paths,{q['signal']:q for q in ctrl['receivers']},rules,
                      {k for k,q in m['logic'].items()if pulse_spec(m,q)})
            ctrl['_runtime_template']=template
        _,self.paths,self.rows,self.rules,self.pulse_targets=template
        self.context={}
        self.watch=ctrl.get('_watch')if physical else None
        self.compiled=ctrl.get('_compiled')if physical else None
        self.timer_reads=ctrl.get('_timer_reads')
    def sample(self,t,update):
        ensure(t>=self.now,'Время убывает')
        ensure(set(update)<=set(self.inputs),'Только входные сигналы разрешены в эксперименте')
        hook=self.c.get('_experiment') if self.physical else None
        if hook is not None:
            hook(t,self.context,self.compiled)
        incremental=self.compiled is not None and hook is None and bool(self.context) and not (self.compiled.positions or self.compiled.drivers)
        prev=self.context
        self.inputs.update(update);self.wakes=set()
        c=self.inputs.copy()
        # The physical conductor solver follows the actual mechanical poles.
        # An inline expression or a protocol view has no separate poles. Its
        # input is the reported indication, not the healthy source behind it.
        report=self.compiled.reported_inputs if hook is not None and self.compiled is not None else {}
        observed={**c,**report} if report else c
        dirty={n for n,v in c.items()if prev.get(n,False)!=v} if incremental else None
        for k in self.m['order']:
            q=self.m['logic'][k];a=self.rows[k] if self.physical else None;s=q.get('behavior','comb')
            if incremental and s in ('comb','threshold') and k in self.compiled.rows and self.compiled.depends[k].isdisjoint(dirty):
                c[k]=prev[k]
                continue
            if self.compiled is not None and k in self.compiled.protocols:
                from .panel_channels import evaluate
                seton=evaluate(self.compiled.protocols[k]['program'],observed)
                clear=False
            elif self.compiled is not None and k in self.compiled.instruments:
                device=self.compiled.instruments[k]
                ensure(device['method']=='all' and device['inputs'],'Неизвестный прибор')
                seton=all(observed[x] for x in device['inputs'])
                clear=False
            elif self.compiled is not None and k in self.compiled.rows and k not in self.compiled.predicates:
                if self.compiled.rows[k].get('self_hold'):
                    # The prior armature position is the only stored bit.
                    # An interrupted coil cannot restart from hidden state.
                    c[k]=bool(prev.get(k,False))
                    seton=self.compiled.conduct(k,'SET',c)
                    clear=False
                else:
                    seton=self.compiled.conduct(k,'SET',c)
                    clear=self.compiled.conduct(k,'RESET',c)if 'reset'in q else False
            elif self.physical:
                seton=traverses(closed(self.paths[k,'SET'],observed),a['first'],a['left'])
                clear=bool('reset'in q and traverses(closed(self.paths[k,'RESET'],observed),a['first'],'RESET.'+k))
            else:
                seton=F.ref(self.rules[k],c)
                clear='reset'in q and val(q['reset'],c)
            powered='supply'not in q or c[q['supply']]
            on=bool(seton)
            # Record in the network AND in the independent intent runtime.
            # No timed state can exist before its first demand. Record even a
            # demand cancelled by a lack of power, not just a successful edge.
            if self.timer_reads is not None and s not in ('comb','threshold') and on:
                self.timer_reads.add(k)
            if self.compiled is not None and self.compiled.rows.get(k,{}).get('self_hold'):
                on=bool(powered and seton)
            elif self.compiled is not None and k in self.compiled.cells:
                from .panel_cells import actuate
                cell=self.compiled.cells[k]
                if k in self.c.get('_hardware_time',{}):
                    cell=dict(cell,ms=self.c['_hardware_time'][k])
                raw=(self.compiled.conduct(k,'TRIGGER',c) if cell['raw']!=cell['start'] else seton) if cell['edge'] else False
                kept=self.hist.setdefault(k,{})
                offset=getattr(self,'pulse_error',0) if k in self.pulse_targets else 0
                failure=self.c.get('_lost_cell')
                if failure and failure[0]==k and t>=failure[1]:
                    # Test-only inhibition of one physical timer. The reference
                    # interpreter and every other timer keep their own supply.
                    powered=False
                on,next_time=actuate(cell,kept,t,powered,seton,clear,raw,offset)
                # Private counterfactual on a timer's *output*. Its clock,
                # inputs, other actuators and independent oracle run as usual.
                damage=self.c.get('_timer_output_fault')
                if damage and k==damage[0] and t>=damage[1]:
                    on=powered and damage[2]
                if next_time is not None and next_time>t:self.wakes.add(next_time)
            elif s not in ('comb','threshold'):
                mem=self.hist.setdefault(k,dict(last=True,on=False,since=None,until=None))
                raw=val(q['expr'] if self.physical else q.get('intent',q['expr']),c)
                edge=raw and not mem['last']
                mem['last']=raw or not powered
                if clear or not powered:
                    mem.update(on=False,since=None,until=None)
                elif s in ('hold','edge','latch'):
                    if mem['until']!=None and t>=mem['until']:mem.update(on=False,since=None,until=None)
                    if seton and (s=='latch' or edge):
                        mem.update(on=True,since=t)
                        width=q.get('release_ms',1 if s=='edge'else None)
                        if width:
                            duration=width+(getattr(self,'pulse_error',0) if k in self.pulse_targets else 0)
                            ensure(duration>0,'Неверная длительность команды '+k)
                            mem['until']=t+duration
                elif s in ('ton','qualify','watchdog'):
                    if not seton:mem.update(on=False,since=None,until=None)
                    else:
                        if mem['since']==None:mem['since']=t
                        when=mem['since']+q['delay_ms']
                        mem.update(on=t>=when,until=when if t<when else None)
                elif s=='tof':
                    if seton:mem.update(on=True,until=None)
                    elif mem['on']:
                        if mem['until']==None:mem['until']=t+q['delay_ms']
                        if t>=mem['until']:mem.update(on=False,until=None)
                else:raise ValueError('Не поддержано поведение '+s)
                if mem['until']!=None and mem['until']>t:self.wakes.add(mem['until'])
                on=mem['on']
            c[k]=bool(on)
            if report:observed[k]=c[k]
            if incremental and c[k]!=prev[k]:dirty.add(k)
        # The reference interpreter above intentionally executes every rule.
        changed={k:int(c[k])for k in sorted(dirty)} if incremental else {k:int(v) for k,v in c.items() if v!=prev.get(k,False)}
        self.context=c
        if self.watch is not None:self.watch.save(t,c,getattr(self,'pulse_error',0))
        self.now=t
        return changed

def simulate(m,ctrl,case,extra=(),*,initial=False):
    validate_sequence(case)
    if '_watch'in ctrl:
        ctrl['_watch'].label=case['id']
        ctrl['_watch'].outage=None
    from .panel_events import prepare
    scheduled,analog=prepare(m,case['steps'])
    uncertain=[a for a in analog if a['uncertain']]
    wanted=defaultdict(list)
    intervals=[]
    for check in case['expect']:
        if 'until'in check:
            intervals.append(check);wanted[check['t']];wanted[check['until']]
        else:wanted[check['t']].append(check['expr'])
    observation=case.get('_observation')
    clock_rule=case.get('_clock_rule')
    if clock_rule and clock_rule.get('previous'):wanted[clock_rule['previous']['t']]
    if observation:
        for t in (observation['from_ms'],observation['until_ms'],case['_historical']['t']):
            wanted[t]
    ensure(wanted,'Для испытания требуется независимый критерий')
    from .panel_loop import Loop
    loop=Loop(m,ctrl,case) if 'field'in case else None
    probes={0,*scheduled,*wanted}
    if loop:probes.update(loop.schedule)
    finish=max(*probes,case.get('duration',0))
    for moment in ctrl.get('_probes',()):
        ensure(0<=moment<=finish,'Диагностика вне исходного сценария')
        probes.add(moment)
    recorded=[];mistakes=[];checks=[];seen=set();effects=[];tested=set(extra)
    ia=Runtime(m,ctrl);ib=Runtime(m,ctrl,False)
    replay=None
    if ctrl.get('_hardware_time') and not initial:
        from .panel_clock_replay import ClockReplay
        replay=ClockReplay(m,ctrl['_hardware_time'])
    poles=ctrl.get('_pole_trial')
    env=simpy.Environment()
    def run():
        while probes:
            t=min(probes);probes.remove(t)
            yield env.timeout(t-env.now)
            phase=scheduled.get(t,{})
            if loop:phase={**phase,**loop.field(t)}
            before=ia.context
            # An external stop at the mechanical deadline wins. All simultaneous
            # motions then commit together. Only a changed indication causes a second sample.
            for sweep in range(2 if loop else 1):
                if poles is not None:poles.advance(t)
                da=ia.sample(t,phase);db=ib.sample(t,phase)
                if poles is not None:
                    poles.update(t,ia.context,da,ia.wakes)
                    delivered=poles.plant(t,ia.context)
                if replay is not None:replay.observe(t,phase,ia.context)
                if da!=db:
                    for k in sorted(da.keys()|db.keys()):
                        if ia.context[k]!=ib.context[k]:
                            if not mistakes and not ctrl.get('_experiment') and poles is None:
                                from .panel_diagnosis import witness
                                mistakes.append(witness(m,ia,ib,case['id'],t,k))
                            else:mistakes.append(dict(t=t,signal=k,contacts=ia.context[k],intent=ib.context[k]))
                if not loop or not loop.update(t,delivered if poles is not None else ia.context):break
                ensure(sweep==0,'Нулевая длительность второго движения')
                phase=loop.measure(t)
            if loop:
                probes.update(x for x in loop.wakes()if t<x<=finish)
                da={k:int(v)for k,v in ia.context.items() if v!=before.get(k,False)}
            for k in ia.wakes|ib.wakes:
                if t<k<=finish:probes.add(k)
            if da or t==0 or t in wanted:
                recorded.append(dict(t=t,delta=da))
            # Discrete state is constant between scheduled transitions. Check closed intervals at every change.
            for expr in wanted.get(t,[])+[q['expr'] for q in intervals if q['t']<=t<=q['until']]:
                passed=val(expr,ia.context)
                names=sorted(F.names(parse(expr)))
                tested.update(names)
                observed={k:ia.context[k]for k in names}
                checks.append(dict(t=t,expr=expr,state=observed,passed=passed))
            if initial:
                from .panel_diagnosis import initial_row
                errors=mistakes+[c for c in checks if not c['passed']]
                return initial_row(case['id'],ia,errors=errors)
            for q in ctrl['actions']:
                k=q['sender']
                if k in da:effects.append(dict(t=t,signal=k,command=da[k],target=q['receiver'],role=q['role']))
            seen.update(k for k in da if k in m['logic'])
    if initial:return env.run(until=env.process(run()))
    env.process(run());env.run()
    additional={}
    if replay is not None:additional['clock_replay']=replay.result()
    pulse_violations=[]
    if clock_rule:
        from .panel_clock_acceptance import observation as timed_result
        commands=timed_result(clock_rule,recorded)
        additional['clock_observation']=commands
        if not commands['passed']:pulse_violations.append(dict(t=clock_rule['by'],signal='clock_window',commands=commands))
    if observation:
        from .panel_observer import apply
        report,observations,names=apply(case,loop.records,recorded,samples(m))
        checks.extend(observations)
        checks.sort(key=lambda i:i['t'])
        tested.update(names)
        additional['event_observation']=report
    bad=[x for x in checks if not x['passed']]+pulse_violations
    return dict(id=case['id'],title=case['title'],refs=case['refs'],duration=finish,trace=recorded,**additional,
         **(dict(plant_events=loop.records,pending={**loop.pending,**loop.motion.outstanding()})if loop else {}),
         analog=analog,uncertain=uncertain,observed=not uncertain or bool(bad or mistakes),
         checked=sorted(tested),switched=sorted(seen),events=effects,checks=checks,errors=bad+mistakes[:5],
         equivalents=not mistakes,passed=bool(checks and not bad and not mistakes and not uncertain),boundary=case.get('objective','Стимулы на входах, контакты и фактические команды модели'))
def run_all(m,ctrl,run=None):
    from .panel_jobs import evaluate_batch
    records=evaluate_batch(run,'scenario',m,ctrl,
                           [(name,x,x) for name,x in sorted(m['scenarios'].items())],lambda x:simulate(m,ctrl,x))
    states=[];timing=[]
    for n,r in enumerate(records):
        for item in r['checks']:
            states.append(dict(scenario=r['id'],**item))
        active={}
        for item in r['events']:
            f=item['signal']
            if item['command']:active[f]=item['t']
            elif f in active:
                start=active.pop(f)
                timing.append(dict(scenario=r['id'],signal=f,begin=start,end=item['t'],ms=item['t']-start,held=False))
        for f,t in active.items():
            timing.append(dict(scenario=r['id'],signal=f,begin=t,end=None,ms=r['duration']-t,held=True))
    return dict(scenarios=records,states=states,times=timing,
                event_observations=[r['event_observation'] for r in records if r.get('event_observation')],
                plant_events=[dict(case=q['id'],**row)for q in records for row in q.get('plant_events',())],
                measurements=[dict(case=q['id'],**m) for q in records for m in q['analog']])
