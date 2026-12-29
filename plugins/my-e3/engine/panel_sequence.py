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
        self.paths=defaultdict(list);self.rows={q['signal']:q for q in ctrl['receivers']}
        for q in ctrl['contacts']: self.paths[(q['output'],q['branch'])].append(q)
        self.rules={k:body(k,dict(q,expr=q.get('intent',q['expr']))) for k,q in m['logic'].items()}
        self.context={}
        self.watch=ctrl.get('_watch')if physical else None
        self.compiled=ctrl.get('_compiled')if physical else None
    def sample(self,t,update):
        ensure(t>=self.now,'Время убывает')
        ensure(set(update)<=set(self.inputs),'Только входные сигналы разрешены в эксперименте')
        self.inputs.update(update);self.wakes=set()
        c=self.inputs.copy()
        for k in self.m['order']:
            q=self.m['logic'][k];a=self.rows[k];s=q.get('behavior','comb')
            if self.compiled is not None and k in self.compiled.rows:
                seton=self.compiled.conduct(k,'SET',c)
                clear=self.compiled.conduct(k,'RESET',c)if 'reset'in q else False
            elif self.physical:
                seton=traverses(closed(self.paths[k,'SET'],c),a['first'],a['left'])
                clear=bool('reset'in q and traverses(closed(self.paths[k,'RESET'],c),a['first'],'RESET.'+k))
            else:
                seton=F.ref(self.rules[k],c)
                clear='reset'in q and val(q['reset'],c)
            powered='supply'not in q or c[q['supply']]
            on=bool(seton)
            if self.compiled is not None and k in self.compiled.cells:
                from .panel_cells import actuate
                cell=self.compiled.cells[k]
                raw=(self.compiled.conduct(k,'TRIGGER',c) if cell['raw']!=cell['start'] else seton) if cell['edge'] else False
                kept=self.hist.setdefault(k,{})
                on,next_time=actuate(cell,kept,t,powered,seton,clear,raw,getattr(self,'pulse_error',0))
                if next_time is not None and next_time>t:self.wakes.add(next_time)
            elif s not in ('comb','threshold'):
                mem=self.hist.setdefault(k,dict(last=True,on=False,since=None,until=None))
                raw=val(q['expr'],c)
                edge=raw and not mem['last']
                mem['last']=raw or not powered
                if clear or not powered:
                    mem.update(on=False,since=None,until=None)
                elif s in ('hold','edge','latch'):
                    if mem['until']!=None and t>=mem['until']:mem.update(on=False,since=None,until=None)
                    if seton and (s=='latch' or edge):
                        mem.update(on=True,since=t)
                        width=q.get('release_ms',1 if s=='edge'else None)
                        if width:mem['until']=t+width+(getattr(self,'pulse_error',0) if width==250 else 0)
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
        changed={k:int(c[k])for k in sorted(c) if c[k]!=self.context.get(k,False)}
        self.context=c
        if self.watch is not None:self.watch.save(t,c)
        self.now=t
        return changed

def simulate(m,ctrl,case,extra=()):
    validate_sequence(case)
    if '_watch'in ctrl:ctrl['_watch'].label=case['id']
    scheduled={s['t']:s['set']for s in case['steps']}
    wanted=defaultdict(list)
    intervals=[]
    for check in case['expect']:
        if 'until'in check:
            intervals.append(check);wanted[check['t']];wanted[check['until']]
        else:wanted[check['t']].append(check['expr'])
    ensure(wanted,'Для испытания требуется независимый критерий')
    probes={0,*scheduled,*wanted};finish=max(*probes,case.get('duration',0))
    recorded=[];mistakes=[];checks=[];seen=set();effects=[];tested=set(extra)
    ia=Runtime(m,ctrl);ib=Runtime(m,ctrl,False)
    env=simpy.Environment()
    def run():
        while probes:
            t=min(probes);probes.remove(t)
            yield env.timeout(t-env.now)
            phase=scheduled.get(t,{})
            da=ia.sample(t,phase);db=ib.sample(t,phase)
            if da!=db:
                for k in sorted(da.keys()|db.keys()):
                    if ia.context[k]!=ib.context[k]:
                        mistakes.append(dict(t=t,signal=k,contacts=ia.context[k],intent=ib.context[k]))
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
            for q in ctrl['actions']:
                k=q['sender']
                if k in da:effects.append(dict(t=t,signal=k,command=da[k],target=q['receiver'],role=q['role']))
            seen.update(k for k in da if k in m['logic'])
    env.process(run());env.run()
    bad=[x for x in checks if not x['passed']]
    return dict(id=case['id'],title=case['title'],refs=case['refs'],duration=finish,trace=recorded,
         checked=sorted(tested),switched=sorted(seen),events=effects,checks=checks,errors=bad+mistakes[:5],
         equivalents=not mistakes,passed=bool(checks and not bad and not mistakes),boundary=case.get('objective','Стимулы на входах, контакты и фактические команды модели'))
def run_all(m,ctrl):
    records=[simulate(m,ctrl,x)for name,x in sorted(m['scenarios'].items())]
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
    return dict(scenarios=records,states=states,times=timing)
