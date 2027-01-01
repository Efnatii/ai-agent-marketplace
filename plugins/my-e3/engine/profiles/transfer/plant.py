"""Closed-loop functional bench. Operates generated plant recipes against generated control circuits.
No sensor history, power feedback or expected actions are imported from a previous drawing.
"""
from __future__ import annotations
from collections import defaultdict,Counter
from itertools import product
from functools import lru_cache
import simpy
from ...common import ensure,digest
from ...panel_sequence import Runtime
from ...panel_electric import values
from ...panel_flow import propagate
from ...panel_power import linked
def build_plant(m,net,c):
    """Match logical functions to compiler-owned classes, never to an editable network."""
    def role(kind,zone=None):
        d=[k for k,q in m['duties'].items()if q['class']==kind and (zone is None or q['zone']==zone)]
        ensure(len(d)==1,'Требуется однозначная роль '+kind+' '+str(zone))
        return d[0]
    entry={k:role('entry',k) for k in ('A','B')}
    sec=role('tie');out=role('ups_out');send=role('ups_in')
    moves={};drives={};moves_real={};used=set()
    sense={}
    for item in c['actions']:
        receiver=item['receiver'];request=item['role'];sender=item['sender']
        if receiver not in m['duties']:continue
        family=m['duties'][receiver]['class']
        effect=None
        if request in ('fast','main','reserve'):
            effect=receiver+'_'+request.upper()
        elif request=='allow':effect=receiver+'_OUTPUT'
        elif request in ('normal','cold'):effect=receiver+'_PATH'
        if effect:
            ensure(effect in net['default']and effect not in moves,'Конфликт исполнительного назначения '+effect)
            moves[effect]=sender
            if request=='cold':moves[receiver+'_AUTHORIZE']=sender
        elif request in ('close','open','undervoltage_hold','shunt'):
            drives.setdefault(receiver+'_CB',{})[request]=sender
        elif request.startswith('select_'):
            moves_real.setdefault(receiver+'_SELECT',{})[request[7:]]=sender
        else:raise ValueError('Не описано действие механизма '+request)
        used.add(sender)
    for k in (sec,*entry.values()):
        ensure(set(drives[k+'_CB'])=={'close','open','undervoltage_hold'},'Неполное управление '+k)
    ensure(len(moves_real)==2 and all(set(x)=={'I','Z','II'}for x in moves_real.values()),'Два селектора I–0–II')
    for s,q in m['inputs'].items():
        if q['kind']=='supply'and 'source'in q:sense[s]=q['source']
    ensure(all(k in net['default'] for k in list(moves)+list(moves_real)+list(drives)),'Нет соответствующего привода')
    measurement={}
    for z,svc in entry.items():
        instruments=[d['id']for d in m['duties'].values()if d['class']=='premeasure'and d.get('service')==svc]
        ensure(len(instruments)==2,'Нужны линии контроля и синхронизма')
        meter=next(d['id']for d in m['duties'].values()if d['id']in instruments and d.get('mode')=='line')
        measurement[z]=dict(feed=meter,sync=next(k for k in instruments if k!=meter),residual=role('residual',z),bus=role('bus_meter',z))
    return dict(entry=entry,tie=sec,out=out,send=send,moves=moves,breakers=drives,selectors=moves_real,inputs=sense,senders=sorted(used),measurement=measurement)

def snapshots(net,sim):
    @lru_cache(maxsize=4096)
    def snapshot(keys,grids,mode,cap,weld):
        cmd=dict(keys)
        live,g=propagate(net,cmd,grids,mode,cap,dict(weld),observe=sim['actual_feeds'])
        live['backfeed']=linked(g,'BUS.U.L','BUS.B.L2')or linked(g,'BUS.U.N','BUS.B.N')
        live['parallel']=all(linked(g,'BUS.A.'+p,'BUS.B.'+p)for p in ('L1','L2','L3','N')) and all(cmd[x+'_CB']for x in sim['entry'].values()) and len(grids)>1
        return live
    return snapshot

def experiments(m,net,ctrl,run=None,supplies=None,pickups=None):
    cases=values(m,'rig')
    if not cases:return {}
    timing=values(m,'apparatus');ensure(timing,'Нет временных параметров')
    sim=build_plant(m,net,ctrl)
    sim['actual_feeds']={k:s['pair']for k,s in (supplies or {}).items()if s['found'] and k in sim['inputs']}
    sim['instruments']=pickups or {}
    snapshot=snapshots(net,sim)
    from ...panel_jobs import evaluate_batch
    # Establish onset on the undisturbed transfer before choosing exposure
    # points. No failed trial may choose its own pass criterion.
    def execute(records):
        return evaluate_batch(run,'rig',m,ctrl,records,
            lambda arg:experiment(m,net,ctrl,sim,snapshot,*arg),plant=sim)
    baseline=[(x,t) for x,t in product(cases,timing) if x.TEST=='transfer']
    base=execute([(x.id+'_'+t.id,[vars(x),vars(t),sim],(x,t)) for x,t in baseline]) if baseline else []
    starts={(x.LOST,t.id):r['pulse'][0]['begin'] for (x,t),r in zip(baseline,base)
            if hasattr(x,'LOST') and r['passed'] and len(r['pulse'])==1}
    tasks=[]
    for x,t in product(cases,timing):
        if x.TEST=='transfer':continue
        stamp=starts.get((getattr(x,'LOST','A'),t.id))
        cause=2920 if x.TEST=='stop' else 2910
        early=x.TEST in ('stop','fire','drive_loss') and stamp is not None and cause<=stamp
        name=x.id+'_'+t.id
        if early:
            tasks.append((name,[vars(x),vars(t),sim,'before',stamp],(x,t,None,stamp)))
            tasks.append((name+'_ACTIVE',[vars(x),vars(t),sim,'active',stamp],(x,t,stamp)))
        else:
            tasks.append((name,[vars(x),vars(t),sim],(x,t)))
    rows=base+(execute(tasks) if tasks else [])
    table={q['id']:q for q in rows}
    ensure(len(table)==len(rows),'Неоднозначная метка стенда')
    result=[table[x.id+'_'+t.id] for x,t in product(cases,timing)]
    result.extend(row for row in rows if row.get('trigger')=='inside')
    ensure(len(result)==len(rows),'Не все моменты подачи отказа проверены')
    freq=Counter(x['result']for x in result)
    return dict(plant=sim,bench=result,bench_stats=dict(total=len(result),passed=sum(x['passed']for x in result),status=dict(freq),
                  causal='Агрегатные датчики, задержки по заданным точкам, без непрерывной дуги, дребезга и расчёта мощности КЗ'))
def experiment(m,net,ctrl,plant,snapshot,case,cfg,reference=None,early=None,*,initial=False):
    suffix='_ACTIVE' if reference is not None else ''
    if '_watch'in ctrl:
        ctrl['_watch'].label=case.id+'_'+cfg.id+suffix
        ctrl['_watch'].outage=case.TEST if case.TEST.startswith('blackout') else None
    g=plant['entry'];a,b=g['A'],g['B'];sec=plant['tie'];out=plant['out'];send=plant['send']
    act=plant['moves'];mot=plant['breakers'];selectors=plant['selectors']
    state=net['default'].copy();pending={};cmd_since={};traces=[];stim=defaultdict(dict)
    grids=set(('A','B'));runtime=Runtime(m,ctrl,True);shadow=Runtime(m,ctrl,False)
    replay=None
    if ctrl.get('_hardware_time'):
        # The corner is a read-only experiment. Give the reference its own
        # timer schedule for the same tolerances. An unobserved wake in the
        # actual plant remains visible to the reference.
        from ...panel_clock_replay import ClockReplay
        replay=ClockReplay(m,ctrl['_hardware_time'])
        shadow=replay.runtime
    real={};signals={};weld={};locks=set()
    test=case.TEST;loss=getattr(case,'LOST','A');opposite='B'if loss=='A'else'A';bad=getattr(case,'FAULT','none')
    runtime.pulse_error=shadow.pulse_error=getattr(cfg,'PULSE_ERROR_MS',0)
    current_mode=case.MODE
    blackout=test.startswith('blackout')
    end=603300 if blackout else 6200 if test!='epo'else 3600
    fast=sec+'_FAST';tie=sec+'_CB';inlet=g[loss]+'_CB'
    upstream=out+'_CB';cut1=out+'_MAIN';cut2=out+'_RESERVE'
    for k in act:state[k]=False
    state[upstream]=False
    if current_mode=='repair':
        for k in selectors:state[k]='II'
    if test in ('cold','off','start'):
        for k in g.values():state[k+'_CB']=False
    if test=='off':grids.clear()
    if test=='start':grids.discard('A')
    state[tie]=state[fast]=False
    mode='service'if current_mode=='service'else'line'if current_mode=='repair'else current_mode
    if mode=='battery':
        grids.discard('A');state[a+'_CB']=False
    def add(t,**q):stim[t].update(q)
    def push(t,k,width=20):add(t,**{k:True});add(t+width,**{k:False})
    ext=dict(AUTO=True,LOCAL_OK=True,REMOTE_OK=True,BF_LINE=True,WD_OK=True,WD_FEED=True,MECH_C=True,
        SERVICE_OK=True,M_AUTO_A=True,M_AUTO_B=True,M_AUTO_C=True,IMD_OK_IT=True,IMD_OK_LV=True)
    if 'WD_FEED'in plant['inputs']:ext.pop('WD_FEED',None)
    add(0)
    if test in ('cold','start'):
        add(70,manual_b=True)
        if test=='cold':add(130,manual_a=True)
    push(180,'EP_RESET')
    if test in ('cold','start','auto','off'):
        if test!='auto':add(270,KEY=True)
    if test not in ('start','off','auto'):
        push(230,'BP_SET');add(420,manual_load=True)
    push(1750,'ARM')
    if test=='epo':
        add(2350,REMOTE_OK=False);add(2950,REMOTE_OK=True)
        if bad in ('weld_main','weld_both','all_stuck'):locks.add(cut1)
        if bad in ('weld_backup','weld_both','all_stuck'):locks.add(cut2)
        if bad in ('shunt','all_stuck'):locks.add(upstream)
    elif blackout:
        add(2200,blackout=True)
        for t in (2300,2499,2900,3200,3500,10000,30000,62000,302200,602199): add(t)
        if test=='blackout_cap':add(2500,deadcap=True)
        if test=='blackout_ups':add(2500,deadups=True)
        if test=='blackout_stop':add(2500,REMOTE_OK=False);add(3200,REMOTE_OK=True)
        add(602200,gridback=True);add(602400)
    elif test not in ('cold','start','off','auto'):
        add(2200,lose=True)
        add(4000,restore=True,SYNC=test!='sync',SH_OK=True,SYNC_GO=True)
        push(4200,'SB_BACK',100)
        if test=='feedback':add(2240,feedback=True)
        if test in ('measure_open','measure_back'):
            add(2210,res_ok=False)
            if test=='measure_back':add(2710,res_ok=True)
        if test=='sync_path':add(4100,sync_ok=False)
        onset=reference+60 if reference is not None else 2920 if test=='stop' else 2910
        if test=='fire':add(onset,BF_COMMON=True)
        if test=='stop':push(onset,'STOP_C',60)
        if test=='drive_loss':add(onset,drive_loss=True);add(onset+240,drive_loss=False)
        if test in ('fast_stuck','both_stuck','lost_watch'):locks.add(fast)
        if test in ('cb_stuck','both_stuck','lost_watch'):locks.add(tie)
        if test=='lost_watch':add(4550,WD_FEED=False)
    timeline=set(stim)|{100,190,360,600,1600,2000,2210,2500,2700,3100,3300,3600}
    if end>3600:timeline.update([3870,4150,4700,5200,5600,6200])
    timeline={t for t in timeline if t<=end}
    cap=False;last={};lagged=None;sensor_due=None;held={};changed_at={};timers={}
    sensor_dirty=False;stuck_sensor=False;drive_loss=False
    from_model=set();from_request=set();overridden=set();mixed=set()
    def schedule(k,pos,when):
        if state[k]==pos:
            pending.pop(k,None);return
        if k in locks and not pos:return
        if k not in pending or pending[k][1]!=pos:
            pending[k]=(when,pos)
    def sensors(s):
        rails=s['rails'];ports=s['ports']
        f={}
        for label,source in plant['inputs'].items():
            if label in s.get('observed',{}):f[label]=s['observed'][label]
            elif source.startswith('MEASURE_'):f[label]=source[-1]in grids
            elif source in ports and source in m['duties']:f[label]=bool(ports[source])
            else:
                ensure(source in rails,'Отсутствует источник '+source)
                f[label]=bool(rails[source])
        if drive_loss:f['VDRV']=False
        f.update(MAIN_OUT=not state[cut1],RES_OUT=not state[cut2],AC_OFF=not state[upstream],
                 TRIP_AC_OK=bool(ports[out+'.TRIP']),N_OPEN=not any(state[k]for k in act if k.endswith('_PATH')and m['duties'][k[:-5]]['class']!='cold'),
                 S_OPEN=not any(state[k]for k in act if k.endswith('_PATH')and m['duties'][k[:-5]]['class']=='cold'))
        for z,service in list(g.items())+[('C',sec)]:
            k=service+'_CB';closed=state[k]
            f.update({'Q'+z+'_ON':closed,'Q'+z+'_OFF':not closed,'GAP_'+z:not closed and not (z==loss and bool(weld))})
            if z!='C':
                lines=plant['measurement'][z]
                paths_ok=bool(state[lines['residual']+'_CB'])
                if 'R_OK_'+z in m['inputs']:f['R_OK_'+z]=paths_ok
        f.update(FAST_ON=state[fast],FAST_OFF=not state[fast],FAST_GAP=not state[fast])
        for i,k in enumerate((send+'_SELECT',out+'_SELECT'),1):
            for q in ('I','Z','II'):f['B'+str(i)+'_'+q]=state[k]==q
        for label,q in m['inputs'].items():
            if q['kind']=='feedback'and q.get('sensing')in m['duties']and label.startswith('QF')and label.endswith(('_ON','_OFF')):
                op=state.get(q['sensing']+'_CB',False)
                f[label]=op if label.endswith('_ON')else not op
        from ...panel_pickup import readings
        f.update(readings(plant.get('instruments',{}),state,s,[g[loss]] if loss in g and weld else ()))
        if stuck_sensor:f['Q'+loss+'_ON']=True;f['Q'+loss+'_OFF']=True
        return f
    env=simpy.Environment()
    def task():
        nonlocal cap,mode,lagged,sensor_due,sensor_dirty,stuck_sensor,drive_loss
        while timeline:
            now=min(timeline);timeline.remove(now)
            yield env.timeout(now-env.now)
            changes=stim.get(now,{})
            for k,v in changes.items():
                if k=='manual_a':state[a+'_CB']=True
                elif k=='manual_b':state[b+'_CB']=True
                elif k=='manual_load':
                    if last.get('PATH_ARM'):state[upstream]=True
                elif k=='lose':
                    grids.discard(loss)
                    if loss=='A':mode='battery'
                    if test=='neutral':
                        ids=[x['id']for x in net['arcs']if x['gate']==inlet and x['pole']==4]
                        ensure(len(ids)==1,'Проверка точного полюса N');weld[ids[0]]=True
                elif k=='restore':grids.add(loss);mode='line'
                elif k=='blackout':grids.clear();mode='battery'
                elif k=='deadcap':cap=False
                elif k=='deadups':mode='off'
                elif k=='gridback':grids.update(('A','B'))
                elif k=='feedback':stuck_sensor=True
                elif k=='res_ok':state[plant['measurement'][loss]['residual']+'_CB']=v
                elif k=='sync_ok':state[plant['measurement'][loss]['sync']+'_OK']=v
                elif k=='drive_loss':drive_loss=v
                elif k=='WD_FEED'and k in plant['inputs']:
                    src=plant['inputs'][k]
                    gates=[d['id']+'_FUSE'for d in m['duties'].values()if d.get('output')==src and d['id']+'_FUSE'in state]
                    if src in m['duties']and src+'_CB'in state:gates=[src+'_CB']
                    ensure(len(gates)==1,'Сценарий требует защищённый независимый источник')
                    state[gates[0]]=v
                else:ext[k]=v
            for key,(when,to)in list(pending.items()):
                if when<=now:
                    if not to or not (changes.get('STOP_C')and key==tie):state[key]=to
                    pending.pop(key)
            status=snapshot(tuple(sorted(state.items())),tuple(sorted(grids)),mode,cap,tuple(weld.items()))
            cap=cap or status['rails']['EPO']
            levels=sensors(status)
            if lagged is None or cfg.READ_MS==0:lagged=levels
            elif levels!=lagged and sensor_due is None:sensor_due=now+cfg.READ_MS
            if sensor_due!=None and now>=sensor_due:
                lagged=levels;sensor_due=None
            from_model.update(lagged)
            from_request.update(ext)
            overridden.update(lagged.keys() & ext.keys())
            stimset={**lagged,**ext}
            if 'SYNC'in stimset:
                mixed.add('SYNC')
                stimset['SYNC']=stimset['SYNC'] and all(status['ports'][d['sync']]for d in plant['measurement'].values())
            diff=runtime.sample(now,stimset)
            if replay is not None:replay.observe(now,stimset,runtime.context)
            else:_shadow=shadow.sample(now,stimset)
            if replay is None and diff!=_shadow:
                from ...panel_diagnosis import witness,ContactConflict,initial_row
                detail=witness(m,runtime,shadow,case.id,now,profile=cfg.id)
                if initial:return initial_row(case.id,runtime,cfg.id,[detail])
                raise ContactConflict(detail)
            if initial:
                from ...panel_diagnosis import initial_row
                return initial_row(case.id,runtime,cfg.id)
            x=runtime.context
            for k,v in act.items():
                delay=cfg.MAKE_MS if x[v]else cfg.OPEN_MS
                if k!=fast:delay=cfg.CONTACT_MS
                schedule(k,x[v],now+delay)
            for k,cmd in mot.items():
                if 'shunt'in cmd:
                    if x[cmd['shunt']]:schedule(k,False,now+cfg.DROP_MS)
                    continue
                tripped=x[cmd['open']]or not x[cmd['undervoltage_hold']]
                close=x[cmd['close']]
                if tripped:
                    held.pop(k,None)
                    if k in pending and pending[k][1]:pending.pop(k)
                    schedule(k,False,now+cfg.DROP_MS)
                elif close and not state[k]:
                    # Spring motion can complete before the minimum acceptable control pulse. Do not mask an early close.
                    if k not in held:held[k]=now
                    schedule(k,True,held[k]+cfg.DRIVE_MS)
                else:held.pop(k,None)
            for k,by in selectors.items():
                demanded=[q for q,command in by.items()if x[command]]
                ensure(len(demanded)<=1,'Конфликт приводов селектора')
                if demanded:schedule(k,demanded[0],now+cfg.DRIVE_MS)
            rails=status['rails']
            record={'t':now,**{k:bool(x[k]) for k in ('EPO_ARM','PATH_ARM','START_PATH','WORK_PATH','VDRV','VIT','VEP','V24',
                'M1_CLOSE','M2_CLOSE','M3_CLOSE','M3_OPEN','FAST_RUN','YV_A','YV_B','YV_C','WATCH_FAIL','SPLIT_700','SPLIT_900',
                'ARMED','TRIP_A','TRIP_B','REPO_CH1','REPO_CH2','DROP_AC','STILL_LIVE','AVR_OK','EM_STOP','FAST_STOP','CF_TRIP')},
                'A':rails['A'],'B':rails['B'],'LOAD':rails['U'],'CROSS':status['backfeed'],'PAR':status['parallel'],
                'Qa':state[a+'_CB'],'Qb':state[b+'_CB'],'Qc':state[tie],'K':state[fast],'Main':state[cut1],'Reserve':state[cut2],'Qout':state[upstream]}
            last={**x};traces.append(record)
            timeline.update(when for when,pos in pending.values()if when>now)
            if sensor_due!=None:timeline.add(sensor_due)
            timeline.update(runtime.wakes)
            timeline.intersection_update({t for t in timeline if now<t<=end})
            ensure(len(traces)<800,'Зацикливание на приводе временной модели')
    if initial:return env.run(until=env.process(task()))
    env.process(task());env.run()
    report=judge(case,cfg,traces,plant,early)
    if replay is not None:
        report['clock_replay']=replay.result()
        if not report['clock_replay']['matched']:
            report['errors'].append('Расхождение независимых часов')
            report['passed']=False
    report['origin']=dict(calculated=sorted(from_model-from_request-mixed),
        supplied=sorted(from_request-mixed),combined=sorted(mixed),overrides=sorted(overridden),
        stimulus=sorted({k for delta in stim.values() for k in delta}))
    if early is not None:
        report.update(trigger='before_start',reference_start=early,intervention=onset,
                      counterpart=report['id']+'_ACTIVE')
    if reference is not None:
        exposure=report['pulse']
        live=bool(len(exposure)==1 and exposure[0]['begin']==reference and
                  exposure[0]['end'] is not None and exposure[0]['end']>=onset)
        report.update(id=report['id']+suffix,title=report['title']+' · после начала',trigger='inside',
                      reference_start=reference,intervention=onset)
        gate='Отказ подан после начала непрерывной команды'
        report['checkpoints'].append(dict(criterion=gate,passed=live))
        if not live:
            report['errors'].append(gate)
            report['passed']=False
    return report
def clock_corner(m,d,proposal,slot):
    """Fastest backup against the latest primary in each relevant motion case."""
    from ...panel_wired import Compiled
    peer=proposal['clock']
    samples=[r for r in d['bench'] if (r.get('clock_witness') or {}).get('clock')==peer]
    if not samples:return []
    rigs={r.id:r for r in values(m,'rig')}
    drives={r.id:r for r in values(m,'apparatus')}
    net=d['network']
    sim=d['plant']
    snapshot=snapshots(net,sim)
    upper=(slot.get('primary_setting') or {}).get('latest_ms',proposal['coordination']['peer_latest_ms'])
    bounds={peer:upper,slot['signal']:slot['earliest_ms']}
    rows=[]
    for base in samples:
        ctrl={k:d[k] for k in ('receivers','contacts','actions')}
        ctrl.update(_compiled=Compiled(m,d),_hardware_time=bounds)
        report=experiment(m,net,ctrl,sim,snapshot,rigs[base['case']],drives[base['profile']])
        w=report.get('clock_witness') or {}
        rows.append(dict(case=base['id'],passed=report['passed'],errors=report['errors'],
                         separated=w.get('break_detected',False),indicated=w.get('named_before_open',False),
                         interval=w,replay=report['clock_replay'],trace_digest=digest(report['trace'])))
    return rows


def judge(case,cfg,traces,plant,early=None):
    tests=[];test=case.TEST
    def add(criterion,truth):tests.append(dict(criterion=criterion,passed=bool(truth)))
    def at(t):return max((x for x in traces if x['t']<=t),key=lambda q:q['t'])
    def some(k,u=0,v=100000):return any(x[k] for x in traces if u<=x['t']<=v)
    def duration(k):
        on=None;items=[]
        for x in traces:
            if x[k]and on is None:on=x['t']
            if not x[k]and on is not None:items.append(dict(begin=on,end=x['t'],ms=x['t']-on));on=None
        if on is not None:items.append(dict(begin=on,end=None,ms=traces[-1]['t']-on))
        return items
    pa=duration('PAR');pulse=duration('M3_CLOSE')
    reclose=duration('M1_CLOSE'if case.LOST=='A'else'M2_CLOSE')if hasattr(case,'LOST')else[]
    add('Нет соединения рабочих и пусковых источников',not some('CROSS'))
    add('Не выдать встречные команды',not any(x['M3_CLOSE']and x['M3_OPEN']for x in traces))
    add('Ни одной команды на контактор до подтверждения автомата',not any(x['FAST_RUN']and not x['Qc'] and not x['FAST_STOP']for x in traces))
    end=traces[-1]
    result='работа'
    if test=='epo':
        add('До останова нагрузка была под напряжением',at(2000)['LOAD'])
        add('Оба канала внешней команды',at(2500)['REPO_CH1']and at(2500)['REPO_CH2'])
        if case.FAULT=='all_stuck':
            result='выявлена потеря разрыва'
            add('Видно оставшееся опасное напряжение',end['LOAD']and end['STILL_LIVE'])
        else:
            add('Фактическое снятие напряжения',not at(2600)['LOAD'] and not some('LOAD',2600))
            add('Не восстановить снятый допуск',not some('EPO_ARM',2350))
        add('Снято питание механизма и IT',not end['VDRV']and not end['VIT'])
    elif test.startswith('blackout'):
        add('Исходное питание от двух вводов подтверждено',at(2000)['LOAD'] and at(2000)['ARMED'])
        add('Вводы разомкнуты, защищённая шина от АКБ',not at(2499)['A']and not at(2499)['B']and at(2499)['LOAD']and at(2499)['VEP'])
        add('Нет команды на соединение двух обесточенных секций',not some('K') and not some('M3_CLOSE'))
        add('Восстановление напряжения до вводов не является повторной командой',not any(some(n,602200)for n in ('Qa','Qb','M1_CLOSE','M2_CLOSE','Qc')))
        if test=='blackout':
            add('При условном запасе энергии сохранено питание нагрузки все 600 с',all(z['VEP'] and z['LOAD']for z in traces if 2200<=z['t']<=602199))
            result='проверка при наличии энергии'
        else:
            add('Напряжение нагрузки снято',not some('LOAD',3200))
            if test!='blackout_ups':add('Устранение причины не взводит отключённую ветвь',not some('EPO_ARM',3200))
            result='защитный останов'
    elif test in ('cold','off','start','auto'):
        add('Исходные шины без управления',not at(0)['VDRV']and not at(0)['VIT'])
        if test in ('off','auto'):
            add('Отсутствует самопуск',not some('VDRV')and not some('START_PATH'))
            result='пуск запрещён'
        elif test=='cold':
            add('После ручного ввода пуск разрешён',at(600)['VDRV']and at(600)['VIT'])
            add('Штатный режим после разрыва',end['VDRV']and end['VIT']and end['WORK_PATH']and not end['START_PATH'])
            result='ручная подготовка'
        else:
            add('Пуск от II по ключу',end['START_PATH'] and end['VDRV']and end['VIT']and not end['LOAD'])
            result='ручная подготовка'
    else:
        add('Готовность обеих раздельных секций',at(2000)['A']and at(2000)['B']and at(2000)['ARMED']and not at(2000)['Qc']and not at(2000)['K'])
        add('Не принимать разомкнутый сигнал за исполнение',not any(x['K']and x['M3_CLOSE']and not x['Qc']for x in traces))
        if test in ('neutral','feedback','fire','stop','drive_loss','measure_open','measure_back'):
            add('Запрет связи секций',not some('K') and not some('PAR') and not end['Qc'])
            add('Начавшийся ход не считать доказательством длительности команды',not some('K') or bool(pulse) and pulse[0]['ms']>cfg.ACCEPT_MS)
            add('Запрет повторной команды',len(pulse)<=1 and not some('M3_CLOSE',3200))
            if test in ('neutral','feedback','measure_open','measure_back'):add('Нет команды M3 при недостоверном разрыве',not pulse)
            if test in ('stop','fire','drive_loss'):
                if early is not None:add('Запрет до начала включения',not pulse)
                else:add('Отмена начатого включения',bool(pulse) and pulse[0]['ms']<=cfg.ACCEPT_MS)
            result='предотвращено'
        else:
            add('Восстановлено питание по связи',at(3870)['K']and at(3870)['Qc']and at(3870)['A']and at(3870)['B'])
            add('Непрерывная команда M3',len(pulse)==1 and pulse[0]['ms']>cfg.ACCEPT_MS)
            add('Не возвращаться автоматически',not some('PAR',0,4199))
            if test in ('sync','sync_path'):
                add('Запрещён возврат без синхронизма',not pa and end['K']and end['Qc'])
                result='предотвращено'
            else:
                add('Реальный кратковременный параллельный путь сформирован',bool(pa))
                add('Команда возврата привода дольше '+str(cfg.ACCEPT_MS)+' мс',len(reclose)==1 and reclose[0]['ms']>cfg.ACCEPT_MS)
                add('Параллель прервана',len(pa)==1 and pa[0]['end']!=None and not end['PAR'])
                if test=='transfer':
                    add('Автомат и контактор отключены, вводы восстановлены',end['A']and end['B']and end['Qa']and end['Qb']and not end['Qc']and not end['K'])
                if test in ('fast_stuck','cb_stuck'):
                    add('Один работоспособный аппарат разорвал путь',end['K']!=end['Qc']and end['Qa']and end['Qb'])
                    result='резервный разрыв'
                if test in ('both_stuck','lost_watch'):
                    add('Оба ввода отключены',not end['Qa']and not end['Qb'])
                    add('Резерв сработал',some('WATCH_FAIL'if test=='both_stuck'else'SPLIT_900'))
                    result='отключены вводы'
    failed=[x['criterion']for x in tests if not x['passed']]
    small=[];prev={}
    for r in traces:
        changes={k:int(v)for k,v in r.items()if k!='t'and prev.get(k,False)!=v}
        if changes or not small:small.append(dict(t=r['t'],delta=changes))
        prev=r
    safety={}
    if test in ('both_stuck','lost_watch'):
        from ...panel_clock_windows import witness
        peer='WATCH_FAIL' if test=='both_stuck' else 'SPLIT_900'
        samples=[dict(t=r['t'],both_coils_released=not r['YV_A'] and not r['YV_B'],
                      observed=r[peer]) for r in traces]
        safety=dict(clock_witness=witness(samples,pa,peer))
    if test=='epo':
        from ...panel_safety import stop_result
        safety=dict(stop_result=stop_result(traces,2350,2600,case.MODE,case.FAULT))
    return dict(id=case.id+'_'+cfg.id,title=case.label,case=case.id,profile=cfg.id,kind=test,result=result,checkpoints=tests,errors=failed,passed=not failed,**safety,
       pulse=pulse,return_command=reclose,parallel=pa,power=duration('LOAD'),trace=small,duration=end['t'],terminal={k:int(v)for k,v in end.items()if k!='t'})
