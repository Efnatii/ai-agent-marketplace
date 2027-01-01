"""Inertial motion of actual contact owners in a separate simulation.

The same mechanical state is used for all poles on one coil, including
normally closed and inverse inputs. External feedback stays exogenous unless
a case actually has a plant. This experiment cannot authorize a design.
"""
from collections import defaultdict,Counter
from .common import ensure


def timings(data,*,downstream=False):
    stock={body['id']:body for body in data['bodies']}
    columns=defaultdict(list)
    for arm in data['wire_contacts']:columns[arm['owner']].append(arm['id'])
    ports={r['owner'] for row in data['motor_interfaces']if row.get('routed')
           for r in row['contacts'].values()}
    buffers={x['buffer']['id']:x for x in data.get('cell_plan',()) if x.get('buffer')} if downstream else {}
    result={}
    for c in data['coils']:
        name=c['id']
        if name not in ports and name not in columns and name not in buffers:continue
        body=stock[name]
        make,release=body.get('make'),body.get('release')
        if not (make and release):continue
        ensure(make>0 and release>0,'Ожидалось положительное время движения')
        result[name]=dict(signal=c['driver'],supply=c['supply'],invert=c['invert'],
            pins=columns.get(name,[]),make=make,release=release,terminal=name in ports,
            article=body['article'])
    for relay,cell in buffers.items():
        ensure(relay in result and result[relay]['signal']==cell['signal'] and
               result[relay]['supply']==cell['buffer']['rail'] and
               any(v['role']=='isolated_output' and relay in v['inputs'] and v['to']==cell['output']
                   for v in cell['ports']),'Проверьте выходную ступень таймера')
        for c in data['coils']:
            if c['id'] in result and c['start']==cell['output']:
                dest=result[c['id']]
                ensure(dest['signal']==cell['signal'] and 'preceding' not in dest and
                       c['id']!=relay,'Несовместимый контакт выходной ступени')
                dest['preceding']=relay
    return result


class PoleBank:
    """Committed movements first, then changes of excitation.

    A coil that returns to the resting condition before the due event
    cancels that pending movement. Events on the boundary are reported.
    """
    def __init__(self,inventory,compiled,motors,cut=None):
        self.cut=cut
        ensure(not compiled.positions and not compiled.drivers and not compiled.reported_inputs,
               'Для испытания нужен собственный граф без подмен')
        self.compiled=compiled
        self.inventory=inventory
        self.motors=[]
        for d in motors:
            if not d.get('routed'):continue
            parts=d['contacts']
            a=parts['close']['owner']
            z=parts['open']['owner']
            if a not in inventory or z not in inventory:continue
            ensure(z==parts['permit']['owner'] and z!=a,'Распределение полюсов привода изменилось')
            self.motors.append((d['commands']['close'],d['commands']['open'],d['feed'],a,z))
        self.arrivals=Counter()
        self.excitation=dict.fromkeys(inventory,False)
        self.actual=self.excitation.copy()
        self.pending={}
        self.cancelled=Counter()
        self.ties=[]
        self.transfer=[]
        self.winding_log=None
        self.travel_log=[]
        self.now=-1
        self.changed=set()
        self.level={}
        self.trace=[]
        self.points={arm:False for card in inventory.values() for arm in card['pins']}
        compiled.observe_failure(self.points)
        self.dispatch=defaultdict(list)
        self.followers=defaultdict(list)
        for key,card in inventory.items():
            if 'preceding'in card:
                ensure(card['preceding'] in inventory,'В цепи нет промежуточного аппарата')
                self.followers[card['preceding']].append(key)
            else:self.dispatch[card['signal']].append(key)
            self.dispatch[card['supply']].append(key)
        # A common predicate can become true before the poles feeding
        # its physical repeater have moved. Re-evaluate those supplies at
        # armature instants as well as changes of the logical indication.
        predicates=getattr(compiled,'predicates',set())
        self.feeds={key:card['signal'] for key,card in inventory.items()
                    if 'preceding' not in card and card['signal'] in predicates}
        self.ready=False
        self.gates={}
        self.windows={}

    def buttons(self,model):
        for name,cell in self.compiled.cells.items():
            expr=model['logic'][name].get('expr','').strip()
            if (name in self.compiled.rows and cell.get('edge') and
                    model['inputs'].get(expr,{}).get('kind')=='button'):
                self.gates[name]=(expr,cell['supply'])
                self.windows[name]=[]

    def openness(self,t,state):
        """Read a direct request contact without energizing other loads."""
        for name,(expr,feed) in self.gates.items():
            values=dict(state)
            values[expr]=True
            available=bool(state[feed] and self.compiled.conduct(name,'SET',values) and
                           not self.compiled.conduct(name,'RESET',values) and
                           ((name,'TRIGGER') not in self.compiled.legs or self.compiled.conduct(name,'TRIGGER',values)))
            spans=self.windows[name]
            if available:
                if not spans or spans[-1][1] is not None:spans.append([t,None])
            elif spans and spans[-1][1] is None:
                if spans[-1][0]==t:spans.pop()
                else:spans[-1][1]=t

    def advance(self,t):
        ensure(t>=self.now,'Нарушен порядок физических событий')
        if t!=self.now:self.changed.clear()
        self.now=t
        for name,due in tuple(self.pending.items()):
            ensure(due>=t,'Пропущено движение контактной группы')
            if due>t:continue
            value=self.excitation[name]
            self.actual[name]=value
            del self.pending[name]
            self.arrivals[name]+=1
            if self.winding_log is not None:
                self.travel_log.append(dict(t=t,owner=name,excited=value))
            self.changed.add(name)
            for pin in self.inventory[name]['pins']:self.points[pin]=value
        if self.changed:self.compiled.memo.clear()

    def update(self,t,state,changed,wakes):
        names=self.inventory if not self.ready else sorted(
            self.feeds.keys()|{q for k in changed for q in self.dispatch.get(k,())}|
            {q for k in self.changed for q in self.followers.get(k,())})
        self.ready=True
        for name in names:
            row=self.inventory[name]
            if name in self.feeds:
                driver=self.compiled.conduct(self.feeds[name],'SET',state)
            elif 'preceding'in row:driver=self.actual[row['preceding']]
            else:driver=state[row['signal']]
            live=bool(state[row['supply']] and bool(driver)!=row['invert'])
            if self.excitation[name]==live:continue
            if name in self.changed:self.ties.append(dict(t=t,owner=name))
            self.excitation[name]=live
            if self.winding_log is not None:
                log=self.winding_log
                if not log or log[-1]['t']!=t:log.append(dict(t=t,delta={}))
                log[-1]['delta'][name]=int(live)
            if live==self.actual[name]:
                self.pending.pop(name,None)
                self.cancelled[name]+=1
            else:
                self.pending[name]=t+(row['make'] if live else row['release'])
        wakes.update(self.pending.values())
        self.openness(t,state)

    def plant(self,t,state):
        """Only the plant sees the terminal signal instead of coil demand."""
        commands={}
        for close,opened,feed,motor,select in self.motors:
            commands[opened]=bool(state[feed] and self.actual[select])
            commands[close]=bool(state[feed] and not self.actual[select] and self.actual[motor])
        if self.cut:
            n=self.cut['close']
            ensure(n in commands and self.cut['interlock'],'Нет цепи управляемого механизма')
            # Drive the trial from the synthesized throw graph itself,
            # including the return common and both actual relay movements.
            from .panel_motor_io import path
            _,opened,feed,motor,select=next(m for m in self.motors if m[0]==n)
            row=dict(common=self.cut['common'],close=self.cut['leg'],open=self.cut['open'],
                     commands=dict(close=n,open=opened))
            tip,ring=path(row,self.cut['paths'],self.actual[motor],self.actual[select],
                          additional={self.cut['signal']:state[self.cut['signal']]})
            commands[n]=bool(state[feed] and tip)
            ensure(bool(state[feed] and ring)==commands[opened],'Изменился путь отключения')
        delta={k:int(v)for k,v in commands.items() if self.level.get(k,False)!=v}
        if delta:self.trace.append(dict(t=t,delta=delta))
        self.level=commands
        return {**state,**commands}

    def measure_external(self,t,mode,supply,output):
        # Keep the actual network observations, including two at the same time.
        values=dict(mode=mode,energized=supply,returning=output)
        if self.transfer and all(self.transfer[-1][k]==v for k,v in values.items()):return
        self.transfer.append(dict(t=t,**values))

    def receipt(self):
        return dict(transfer=self.transfer,poles=len(self.points),coils=len(self.inventory),arrivals=sum(self.arrivals.values()),
                    cancelled=dict(self.cancelled),coincident=self.ties,terminal_trace=self.trace,
                    gates={k:dict(button=v[0],spans=self.windows[k])for k,v in self.gates.items()},
                    pending=dict(self.pending),approval=False)

    def close(self):
        self.compiled.observe_failure({})


def domain(stock,policy,data,scope):
    unit=policy['unit']
    channels=set(unit['commands'].values())
    if scope=='all':return stock
    local={a['owner']for a in data['wire_contacts']if a['output'] in channels}
    return {k:c for k,c in stock.items()if c['terminal'] or
            c['signal']==policy['watch']or (scope=='inputs' and k in local)}


def trial(m,data,case,inventory,*,cut=None,release_response=None):
    from .panel_wired import Compiled
    from .panel_sequence import simulate
    compiled=Compiled(m,data)
    runner={z:data[z] for z in ('contacts','actions','receivers')}
    if data.get('network'):runner['_network']=data['network']
    if release_response is not None:runner['_release_response']=release_response
    bank=PoleBank(inventory,compiled,data['motor_interfaces'],cut)
    bank.buttons(m)
    runner.update(_compiled=compiled,_pole_trial=bank,_inspect_port=bank.measure_external)
    positions=[]
    nominal=m.get('operating_scope',{}).get('profile')=='nominal'
    if nominal:bank.winding_log=[]
    if nominal and 'field' in m['scenarios'][case]:
        from .panel_pickup import catalog
        picks=catalog(m,data['network'])
        sources={s:q['members'] for s,q in picks.items() if not q['inferred'] and q.get('members')}
        if sources:
            gates=sorted(set().union(*sources.values()))
            def observe(t,state,levels):
                moment=dict(gates={g:state[g] for g in gates},signals={s:levels[s] for s in sources})
                if not positions or positions[-1]['value']!=moment:
                    positions.append(dict(t=t,value=moment))
            runner['_inspect_positions']=observe
    try:
        result=simulate(m,runner,m['scenarios'][case])
        result['pole_events']=bank.receipt()
        if positions:result['separation']=positions
        if nominal:
            ensure(len(bank.travel_log)==result['pole_events']['arrivals'],
                   'Не все перемещения якорей вошли в журнал')
            result.update(windings=bank.winding_log,armatures=dict(
                events=bank.travel_log,ties=bank.ties,tracked=sorted(bank.inventory)))
        return result
    finally:
        bank.close()


def later_button(model,reference,run):
    """One isolated, equally long, external push within an observed window.

    No action at the very instant a relay lands. Never move an automatic
    stimulus, output, criterion or a contact; keep the original test too.
    """
    from .panel_windows import _edges
    from math import floor
    scenario=model['scenarios'][reference['id']]
    if scenario.get('field'):return
    gates=run['pole_events']['gates']
    wanted=_edges(reference,set(gates)|{g['button'] for g in gates.values()})
    actual=_edges(run,set(gates))
    options=[]
    for k,h in gates.items():
        if not wanted[k] or actual[k]:continue
        btn=h['button']
        if model['inputs'][btn].get('kind')!='button':continue
        if len(wanted[btn])!=1:continue
        start,end=wanted[btn][0]
        if end is None or not start or not end>start:continue
        if not any(a==start for a,b in wanted[k]):continue
        if any(lo<=start and (hi is None or hi>start)for lo,hi in h['spans']):continue
        for lo,hi in h['spans']:
            tick=floor(lo)+1
            until=tick+(end-start)
            if not start<lo or not until<(hi or run['duration']):continue
            options.append((start,tick,k,btn,end,until,lo,hi))
    if not options:return
    start,tick,name,btn,end,until,lo,hi=min(options)
    old=[e for e in scenario['steps']if btn in e['set']]
    if len(old)!=2 or any(len(e['set'])!=1 for e in old):return
    if {e['t']for e in old}!={start,end}:return
    occupied={e['t']for e in scenario['steps'] if btn not in e['set']}
    if tick in occupied or until in occupied:return
    steps=[dict(e,t=tick if e['t']==start else until) if btn in e['set']else e for e in scenario['steps']]
    steps.sort(key=lambda e:e['t'])
    spec=dict(scenario,steps=steps)
    return dict(model,scenarios={spec['id']:spec}),dict(button=btn,cell=name,was=[start,end],
            sample=[tick,until],window=[lo,hi],approved=False)


def settling(run):
    """Show propagation after a missed observation. Keep the verdict untouched."""
    from . import formula as F
    chain=run.get('event_observation')
    if not chain:return []
    delays=[]
    for i,item in enumerate(chain['events']):
        t=item.get('observed_ms')
        if item['passed'] or t is None or 'condition' not in item['reasons']:continue
        step=chain['events'][i+1:i+2]
        end=step[0]['observed_ms'] if step else chain['until_ms']
        expr=F.parse(item['expr'])
        state=dict(item['state'])
        selected={}
        for change in run['trace']:
            u=change['t']
            if t<u and end is not None and u<=end:
                selected.setdefault(u,{}).update({k:bool(v)for k,v in change['delta'].items() if k in state})
        first=None
        for u,dx in sorted(selected.items()):
            state.update(dx)
            if F.ref(expr,state):
                first=u
                break
        delays.append(dict(event=i,at=t,until=end,observed=first,ms=None if first is None else first-t,
            changed=sorted(k for k in state if state[k]!=item['state'][k]),accepted=False))
    return delays


def observation(policy,case,trial):
    """Compare forward event propagation to the independent pole observer."""
    from .panel_terminal_events import evaluate
    from .panel_windows import _edges
    from .panel_motor_io import observe
    graph=trial['pole_events']
    names=policy['unit']['commands']
    roles=set(names.values())
    issued=_edges(trial,roles)
    expected=_edges(case,roles)
    physical=_edges(dict(trace=graph['terminal_trace']),roles)
    monitor=observe(policy['unit'],trial,True)
    independent={signal:[[x['begin'],x['end']]for x in monitor['pulses']if x['role']==role]
                 for role,signal in names.items()}
    same=all(sorted(physical[n],key=lambda z:z[0])==sorted(independent[n],key=lambda z:z[0]) for n in roles)
    witness=evaluate(policy,trial)
    run=policy['name']
    missed=[]
    for start,end in _edges(trial,{policy['watch']})[policy['watch']]:
        fresh=next((a for a,b in expected[run] if a>start),None)
        late=[t for t,x in physical[run]if t>=start and(fresh is None or t<fresh)]
        if late:missed.append(dict(stop=start,starts=late))
    return dict(case=case['id'],role=run,terminal_consistent=same,
           issued={k:issued[k]for k in sorted(roles)},delivered={k:physical[k]for k in sorted(roles)},
           baseline={k:expected[k]for k in sorted(roles)},late=missed,
           lost=max(0,len(expected[run])-len(physical[run])),
           extra=max(0,len(physical[run])-len(expected[run])),
           order_sensitive=bool(graph['coincident']),ties=graph['coincident'][:5],
           commanded=bool(issued[run]),arrival_count=graph['arrivals'],
           erased=sum(graph['cancelled'].values()),verdict=witness,
           issues=witness['issues']if witness else [],pending=witness['pending']if witness else [],
           feedback='plant' if 'plant_events'in trial else 'script',approved=False,
           field_chain=trial.get('event_observation'),plant_events=trial.get('plant_events',[]),
           response=settling(trial),transfer=graph.get('transfer',[]),
           unmet=[dict(t=v['t'],expr=v['expr'])for v in trial.get('checks',())if not v['passed']][:12])


def execute(model,data,policy,stock):
    """Request the same named experiments at several physical depths."""
    names=set(policy['required'])|set(policy['cancellation'])
    a=policy['name']
    from .panel_windows import _edges
    runs=[r for r in data['scenarios']if r['id']in names or
          'plant_events'in r and _edges(r,{a})[a]]
    samples=[]
    closed=[]
    for scope in ('station','inputs','all'):
        selected=domain(stock,policy,data,scope)
        for case in runs:
            r=trial(model,data,case['id'],selected)
            item=observation(policy,case,r)
            if r.get('event_observation'):
                from .panel_event_alignment import witness
                from .panel_sequence import samples as defaults
                item['event_response']=witness(model['logic'],model['scenarios'][case['id']]['_observation'],r,defaults(model))
            samples.append(dict(item,scope=scope,coils=len(selected)))
            if scope=='all':
                if 'plant_events'in r:closed.append(r)
                next_trial=later_button(model,case,r)
                if not next_trial:continue
                changed,stimulus=next_trial
                other=trial(changed,data,case['id'],selected)
                result=observation(policy,case,other)
                samples.append(dict(result,scope='retimed',coils=len(selected),
                                    stimulus=stimulus,changed_input=True))
    def totals(rows):
        return dict(samples=len(rows),lost=sum(t['lost']for t in rows),extra=sum(t['extra']for t in rows),
                    matched=sum(t['terminal_consistent']for t in rows),late=sum(bool(t['late'])for t in rows),
                    blocked=sum(bool(t['issues'])for t in rows),ties=sum(t['order_sensitive']for t in rows),
                    calculated=sum(t['feedback']=='plant'for t in rows))
    from .panel_stop_selection import study as compare_stops
    return dict(signal=a,contract=policy['contract'],rows=samples,approved=False,
                operation=compare_stops(model,data,policy,stock,closed),
                stats={s:totals([t for t in samples if t['scope']==s])for s in sorted({v['scope']for v in samples})},
                limits='Типовые задержки, движение в момент события принято первым. Внешние входы и выдержки сохранены. '
                       'Перенос кнопки — отдельная диагностика. Удержание памяти, дребезг и длительность '
                       'переключения полюсов требуют самостоятельной проверки.')


def study(m,data,policies):
    stock=timings(data)
    result=[]
    for policy in policies:
        pins=policy['unit'].get('contacts',{})
        if policy['mapped'] and policy.get('watch') and pins and all(r['owner']in stock for r in pins.values()):
            result.append(execute(m,data,policy,stock))
    return result
