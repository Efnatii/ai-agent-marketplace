"""Plant response to formal commands, separate from Boolean stimuli.

The panel compiler resolves duties into actual mechanisms. A test may ask
an operator to reset a manual breaker or hold a mechanism in a fault. It
cannot write an arc, pole, terminal, measured bit or expected result.
"""
from .common import ensure, fields, integer, symbol


SIGNALS={
    'fast':({'tie'},('FAST',)), 'main':({'ups_out'},('MAIN',)),
    'reserve':({'ups_out'},('RESERVE',)), 'shunt':({'ups_out'},('CB',)),
    'normal':({'aux','isolated'},('PATH',)), 'cold':({'cold'},('AUTHORIZE','PATH')),
    'allow':({'transform','feeder'},('OUTPUT',)),
    'transfer':({'ups_in','ups_out'},('SELECT',))
}


def plan(m):
    result={}
    for card in m['resources'].values():
        if card.get('category')!='switch_response':continue
        req=card['require']
        fields(req,('duty','kind'))
        name=symbol(req['duty'])
        role=req['kind']
        d=m['duties'].get(name,{})
        ensure(role in SIGNALS and d.get('class') in SIGNALS[role][0],
               'Функция аппарата несовместима с назначением '+name)
        ensure(set(d['refs']).intersection(card['refs']),'Нет общего основания для времени движения '+name)
        times=card['limits']
        fields(times,('make_ms','open_ms','coil_v','dc'))
        for k in ('make_ms','open_ms'):integer(times[k],1,10**7)
        ensure(type(times['dc']) is bool,'Укажите род тока управления')
        kinds=['select_I','select_Z','select_II'] if role=='transfer' else [role]
        choices={}
        from .panel_rules import VOLTAGES
        for k in kinds:
            tab=[(out,q) for out,q in m['logic'].items() if q.get('target')==name and q.get('strategy')==k]
            ensure(len(tab)==1,'Требуется одна команда на механизм '+name+' · '+k)
            out,q=tab[0]
            ensure(q.get('supply') and VOLTAGES[q['domain']]==times['coil_v'] and
                   q['domain'].startswith('DC')==times['dc'],'Проверьте питание механизма '+name+' · '+out)
            choices[k]=out
        key=(name,role)
        ensure(key not in result,'Повтор отклика механизма '+name+' · '+role)
        result[key]=dict(card=card['id'],source=card['source'],verified=bool(card.get('verified')),
                         commands=choices,times=times,keys=tuple(name+'_'+k for k in SIGNALS[role][1]))
    for name,bank in sorted(m.get('mechanisms',{}).items()):
        times=bank['values']
        for route in bank['channels']:
            role=route['role']
            result[name,role]=dict(card=bank['card'],source=bank['source'],verified=False,
                                   commands={role:route['command']},times=times,keys=(route['gate'],),
                                   exclusion=tuple((s['gate'],s['command']) for s in bank['channels'] if s!=route))
    return result


def validate_field(m,case,declared):
    items=plan(m)
    targets={next(iter(q['commands'].values())) for (_,role),q in items.items() if role not in ('transfer','shunt')}
    if 'mechanisms' not in m:
        # Draft validation sees formal roles before device selection.
        # Full validation below the joint assignment uses actual channels.
        targets.update(n for n,cmd in m['logic'].items()
                       if m['duties'].get(cmd.get('target'),{}).get('class')=='controlled'
                       and cmd.get('strategy'))
    for row in case['field']:
        for k in ('close_manual','open_manual'):
            for n in row.get(k,()):
                ensure((n,'shunt') in items,'Ручной аппарат с расцепителем не определён '+n)
        ensure(not(set(row.get('close_manual',()))&set(row.get('open_manual',()))),
               'Противоречивое действие оператора')
        for k in ('stuck_on','stuck_off'):
            names=set(row.get(k,()))
            declared('actuator',case['id']+'.'+k,names,targets)
        ensure(not(set(row.get('stuck_on',()))&set(row.get('stuck_off',()))),
               'Несовместимые отказы одного механизма')


class Motion:
    def __init__(self,loop):
        self.plan=plan(loop.m)
        self.pending={}
        self.manual=set()
        self.stuck={}
        self.gaps={}
        self.denied={}
        self.loop=loop
        for (name,role),info in self.plan.items():
            for gate in info['keys']:
                ensure(gate in loop.state,'Генератор не создал аппарат '+name+' · '+role)
                if role not in ('transfer','shunt'):loop.state[gate]=False

    def field(self,row):
        self.manual=set(row.get('close_manual',()))
        self.stuck={s:k=='stuck_on' for k in ('stuck_on','stuck_off') for s in row.get(k,())}
        for n in row.get('open_manual',()):
            self.loop.state[n+'_CB']=False
            self.loop.note(row['t'],n,'manual_open')

    def update(self,t,signals):
        loop=self.loop
        state=loop.state
        changes=[]
        for key,info in sorted(self.plan.items()):
            name,role=key
            gates=info['keys']
            now=state[gates[0]]
            choices=info['commands']
            seq=info['times']
            if role=='transfer':
                requests=[x[7:] for x,n in choices.items() if signals[n]]
                ensure(len(requests)<=1,'Противоречивые команды выбора '+name)
                demand=requests[0] if requests else now
                ensure(now==demand or 'Z' in (now,demand),'Попытка перевода без нулевого положения '+name)
            elif role=='shunt':
                deny=signals[choices['shunt']] or name in loop.trips
                demand=False if deny else now
                if name in self.manual:
                    enable=all(signals.get(q['commands'][k],False) for (n,k),q in self.plan.items()
                               if n==name and k in ('main','reserve'))
                    if deny or not enable:
                        loop.note(t,name,'blocked_manual_close',trip=bool(deny),permission=enable)
                    else:demand=True
                    self.manual.remove(name)
                elif not deny and key in self.pending and self.pending[key]['to']:
                    demand=all(signals.get(q['commands'][k],False) for (n,k),q in self.plan.items()
                               if n==name and k in ('main','reserve'))
            else:
                signal=choices[role]
                demand=bool(signals[signal])
                if signal in self.stuck:
                    # A welded contact cannot close a previously open path.
                    demand=(now or demand) if self.stuck[signal] else False
            if 'exclusion' in info:
                # Read actual positions, including a welded path. A simultaneous
                # pair of requests must never make both mechanisms at once.
                rivals=info['exclusion']
                why=None
                if demand and not now:
                    if any(state[gate] for gate,other in rivals):why='mechanical'
                    elif any(signals[other] for gate,other in rivals):why='conflict'
                    elif t<self.gaps.get(name,0):why='dead_time'
                if why and self.denied.get(key)!=why:
                    loop.note(t,name,'interlock',role=role,reason=why)
                if why:
                    self.denied[key]=why
                    demand=False
                else:self.denied.pop(key,None)
            pending=self.pending.get(key)
            if pending and demand!=pending['to']:
                self.pending.pop(key)
                loop.note(t,name,'withdraw',role=role,duration=t-pending['start'])
                pending=None
            if now==demand:continue
            if not pending:
                delay=seq['open_ms'] if demand in (False,'Z') else seq['make_ms']
                pending=dict(start=t,due=t+delay,to=demand)
                self.pending[key]=pending
                loop.note(t,name,'command',role=role,card=info['card'],**pending)
            if t>=pending['due']:
                self.pending.pop(key)
                changes.append((name,role,gates,demand,pending['start']))
        for name,role,gates,demand,start in changes:
            if not demand and 'exclusion' in self.plan[name,role]:
                self.gaps[name]=t+self.plan[name,role]['times']['gap_ms']
            for gate in gates:state[gate]=demand
            loop.note(t,name,'switch',role=role,position=demand,duration=t-start)
        return bool(changes)

    def wakes(self):
        return {q['due'] for q in self.pending.values()} | set(self.gaps.values())

    def outstanding(self):
        return {n+'.'+r:v for (n,r),v in self.pending.items()}
