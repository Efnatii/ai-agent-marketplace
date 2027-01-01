"""Event coupling for arbitrary named breakers on a compiler-generated distribution.

Field conditions name sources and failed services only. Neither stimuli nor
formal commands may write a feedback bit, contact, terminal or graph edge.
"""
from .common import ensure,fields,integer,number
from .panel_pickup import readings,catalog


def schema(case):
    rows=case['field']
    ensure(isinstance(rows,list) and 1<=len(rows)<=1500,'Нужна последовательность условий опыта')
    from .panel_rules import tokens,sig
    last=-1
    for row in rows:
        fields(row,('t','live'),('store','mode','welded','jammed','trip','start_open','close_manual',
                                  'open_manual','stuck_on','stuck_off'))
        t=row['t']
        integer(t,0,10**7)
        ensure(t>last and (last!=-1 or t==0),'Первое состояние в 0 мс. Совпадающие события объедините.')
        last=t
        ensure('start_open'not in row or t==0,'Начальное положение задаётся один раз')
        if 'store' in row:ensure(type(row['store'])is bool,'Состояние накопителя')
        ensure(row.get('mode','line')in ('line','battery','static','service','off'),'Режим внешнего источника')
        for key in ('live','welded','jammed','trip','start_open','close_manual','open_manual','stuck_on','stuck_off'):
            for name in tokens(row.get(key,[])):sig(name)
    if 'duration'in case:ensure(last<=case['duration'],'Событие за пределами опыта')


def generated(m):
    return {k for k,q in m['inputs'].items() if q['kind']=='supply' or q.get('observe')}


def conditions(m,case,declared):
    from .panel_motion import validate_field
    validate_field(m,case,declared)
    for step in case['steps']:
        forbidden=set(step['set']) & generated(m)
        ensure(not forbidden,'Запрещено задавать состояние, вычисляемое по схеме · '+', '.join(sorted(forbidden)))
    for row in case['field']:
        for key in ('live','welded','jammed','trip','start_open'):
            names=set(row.get(key,()))
            declared('field',case['id']+'.'+key,names,set(m['duties']))
            for name in names&m['duties'].keys():
                d=m['duties'][name]
                ensure((d['class']=='entry')if key=='live' else
                       (d['class'] in ('entry','feeder','tie','spare','bus_meter','residual','ups_in','ups_out','watch','test_light','aux','cold','transform')),
                       'Условие опыта несовместимо с типом устройства '+name)
                if key=='jammed':ensure('drive_resource'in d,'Нет привода для заклинивания '+name)


def drive_card(card):
    ensure(card['category']=='motor_drive','Укажите карточку моторного привода')
    ensure(card['require'].get('kind') in ('maintained','pulse'),'Укажите принцип работы привода maintained или pulse')
    limits=card.get('limits',{})
    ensure({'make_ms','open_ms','coil_v','dc'}<=limits.keys(),'Нет параметров времени или питания привода')
    for k in ('make_ms','open_ms'):integer(limits[k],1,10**7)
    if 'min_ms'in limits:integer(limits['min_ms'],0,10**7)
    number(limits['coil_v'],0.01,1000)
    ensure(type(limits['dc']) is bool,'Укажите род тока привода')


def drives(m):
    from .panel_rules import VOLTAGES
    result={}
    for name,d in sorted(m['duties'].items()):
        if 'drive_resource' not in d:continue
        card=m['resources'][d['drive_resource']]
        drive_card(card)
        cfg=card['limits'];signals={}
        for k,q in sorted(m['logic'].items()):
            if q.get('target')!=name:continue
            key=q.get('strategy')
            if key not in ('open','close','undervoltage_hold'):continue
            ensure(key not in signals,'Две команды одной роли требуют явного арбитража '+name)
            if key=='undervoltage_hold':
                # Separate device, possibly fed by an isolated source. Its
                # supply must match that release, not the motor nameplate.
                releases=[v for v in m['duties'].values() if v['class']=='release' and v.get('service')==name]
                same=VOLTAGES[q['domain']]==cfg['coil_v'] and q['domain'].startswith('DC')==cfg['dc']
                ensure(q.get('supply') and ((not releases and same) or
                       (len(releases)==1 and releases[0]['domain']==q['domain'])),
                       'Сверьте отдельное питание минимального расцепителя '+k)
            else:
                ensure('supply'in q and VOLTAGES[q['domain']]==cfg['coil_v'] and
                       q['domain'].startswith('DC')==cfg['dc'],'Неверное питание привода '+k)
            signals[key]=k
        ensure({'open','close'}<=signals.keys(),'Нужны обе команды привода '+name)
        result[name]=dict(duty=name,commands=signals,card=card['id'],refs=d['refs'],kind=card['require']['kind'],
                         feed=m['logic'][signals['close']]['supply'],
                         release_feed=m['logic'][signals['open']]['supply'],
                         open_min_ms=card.get('motion_basis',{}).get('open_min_ms'),
                         timings={k:cfg.get(k,0) for k in ('make_ms','open_ms','min_ms')},
                         source=card['source'],verified=card.get('verified',False))
    return result


class Loop:
    def __init__(self,m,ctrl,case):
        from .panel_physical import feeds
        from .panel_power import power
        self.m=m
        self.net=ctrl.get('_network') or power(m)
        self.state=self.net['default'].copy()
        self.fuse_cut=ctrl.get('_fuse_cut')
        if self.fuse_cut:
            ensure(any(a['kind']=='fuse' and a['id']==self.fuse_cut[0] for a in self.net['arcs']),
                   'Нет такой вставки в рассчитанной цепи')
        self.schedule={e['t']:e for e in case['field']}
        self.records=[]
        self.plan=drives(m)
        from .panel_release_motion import Opener
        self.opener=Opener(self.plan,ctrl.get('_release_response'))
        self.inspect_port=ctrl.get('_inspect_port')
        self.inspect_positions=ctrl.get('_inspect_positions')
        self.pending={}
        self.locked=set()
        self.picks={k:v for k,v in catalog(m,self.net).items() if not v['inferred']}
        self.actual={}
        self.levels={}
        self.jams=set()
        self.tripped=set()
        from .panel_motion import Motion
        self.motion=Motion(self)
        for k,x in feeds(m,self.net).items():
            if m['inputs'][k]['kind']!='supply':continue
            ensure(x['found'],'Замкнутому опыту нужен физический источник '+k)
            self.actual[k]=x['pair']
        ensure(set(self.actual)|set(self.picks)==generated(m),'Не все измерения получены из модели')
        ensure(self.actual or self.picks,'Укажите питание или обратную связь для замкнутого опыта')
        for d in self.plan:ensure(d+'_CB'in self.state,'У привода нет автоматического выключателя '+d)

    def note(self,t,d,event,**x):
        self.records.append(dict(t=t,duty=d,event=event,**x))

    def field(self,t):
        if t in self.schedule:
            item=self.schedule[t]
            self.env=item
            self.live=tuple(sorted(self.m['duties'][s]['zone'] for s in item['live']))
            self.faults=set(item.get('welded',[]))
            self.stuck=set(item.get('jammed',[]))
            self.jams.intersection_update(self.stuck)
            self.trips=set(item.get('trip',[]))
            self.tripped.update(self.trips)
            self.motion.field(item)
            self.overrides={arc['id']:True for arc in self.net['arcs']
                             if arc['service']in self.faults and arc['gate']==arc['service']+'_CB'}
            for d in item.get('start_open',()):
                ensure(d+'_CB'in self.state,'У службы нет вводного аппарата '+d)
                self.state[d+'_CB']=False
            for d in sorted(self.trips):
                ensure(d+'_CB'in self.state,'Нет механизма отключения '+d)
                self.state[d+'_CB']=False
                self.cancel(t,d,'trip')
                if d in self.plan:self.locked.add(d)
                self.note(t,d,'trip')
            self.note(t,'','environment',**{k:v for k,v in item.items()if k!='t'})
        return self.measure(t)

    def measure(self,t):
        from .panel_flow import propagate
        overrides=self.overrides
        if self.fuse_cut:
            key,start,end=self.fuse_cut
            if t>=start and (end is None or t<end):
                overrides={**overrides,key:False}
        status,_=propagate(self.net,self.state,self.live,self.env.get('mode','line'),self.env.get('store',False),
                           overrides,observe=self.actual)
        if self.inspect_port:
            self.inspect_port(t,self.env.get('mode','line'),status['external_in'],status['external_out'])
        levels={**status['observed'],**readings(self.picks,self.state,status,self.faults,self.tripped)}
        if self.inspect_positions:
            self.inspect_positions(t,self.state,levels)
        parallel=bool(status['multiple'])
        if getattr(self,'parallel',False)!=parallel:
            self.note(t,'','parallel',active=parallel,rails=sorted(status['multiple']))
        self.parallel=parallel
        changed={k:v for k,v in levels.items() if self.levels.get(k)!=v}
        if changed:self.note(t,'','reading',levels=changed)
        self.levels=levels
        return levels

    def cancel(self,t,d,reason):
        if d in self.pending:
            step=self.pending.pop(d)
            self.note(t,d,'cancel',reason=reason,close=step['close'],duration=t-step['start'])

    def update(self,t,signals):
        changed=self.motion.update(t,signals)
        for d,info in self.plan.items():
            links=info['commands'];timing=info['timings']
            name=d+'_CB'
            close=signals[links['close']]
            lost='undervoltage_hold'in links and not signals[links['undervoltage_hold']]
            opening=None
            if self.state[name] and d not in self.jams:
                if lost and 'voltage' not in self.opener.starts.get(d,{}) and d not in self.opener.assumptions:
                    self.note(t,d,'release_loss',signal=links['undervoltage_hold'])
                opening=self.opener.sample(d,t,signals[links['open']],signals[info['release_feed']],lost)
            else:self.opener.clear(d)
            stop=bool(opening or signals[links['open']] or d in self.trips or lost)
            if not close and d not in self.tripped:self.locked.discard(d)
            if stop and close and d not in self.locked:
                self.locked.add(d)
                self.note(t,d,'suppressed',signal=links['close'])
            req=False if opening else True if close and not stop and d not in self.locked and d not in self.tripped else None
            prev=self.pending.get(d)
            if prev and prev['close'] and not stop and info['kind']=='pulse' and signals[info['feed']]:
                if t-prev['start']>timing['min_ms']:req=True
            if prev and not prev['close'] and opening and prev!=opening:
                self.cancel(t,d,'path_changed')
            if req==self.state[name]:req=None
            if d in self.pending and req!=self.pending[d]['close']:
                self.cancel(t,d,'priority' if stop else 'withdrawn')
            if req is None or d in self.jams:continue
            if d not in self.pending:
                # The spring can move before the guaranteed command duration.
                # Pulse qualification is independently assessed on the output trace.
                self.pending[d]=(dict(start=t,due=t+timing['make_ms'],close=True,open_command=False,
                                      mechanism='motor',reference_only=False) if req else opening)
                self.note(t,d,'request',**self.pending[d])
            step=self.pending[d]
            if step['due']>t:continue
            if d in self.stuck:
                self.jams.add(d)
                self.note(t,d,'jam',close=req)
                self.cancel(t,d,'jam')
                if req:self.locked.add(d)
                continue
            self.pending.pop(d)
            self.state[name]=req
            if req:self.locked.add(d)
            self.opener.clear(d)
            self.note(t,d,'motion',close=req,duration=t-step['start'],welded=d in self.faults,
                      mechanism=step['mechanism'],reference_only=step['reference_only'])
            changed=True
        return changed

    def wakes(self):return {s['due']for s in self.pending.values()} | self.motion.wakes()
