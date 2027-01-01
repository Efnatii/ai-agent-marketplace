"""Lower event conditions into reset-priority cells with their own powered paths and a separate execution backend."""
from collections import Counter
from decimal import Decimal
from itertools import product
from .common import ensure
from .panel_rules import VOLTAGES

PICKUP=('ton','qualify','watchdog')


def pulse_spec(model,q):
    """An actuator pulse is a role with a basis, not a magic duration."""
    if q.get('behavior')!='hold'or not q.get('release_ms'):return
    name=q.get('pulse_ref','SAFETY_PULSE')
    record=model.get('measures',{}).get(name)
    if not record:return
    if 'pulse_ref' not in q:
        # Only a single directly identified actuator may inherit the legacy
        # threshold. An operator request, memory or return command can cite
        # the same paragraph without being the actual actuator output.
        def match(sig):
            return bool(sig.get('behavior')=='hold' and sig.get('release_ms') and
                sig.get('role')=='command' and sig.get('strategy')=='close' and
                sig.get('target') in model.get('duties',{}) and
                set(record['refs']).intersection(sig.get('refs',())))
        if not match(q) or sum(match(a)for a in model.get('logic',{}).values())!=1:return
    return record


def actuate(p,state,t,powered,demand,cancel,trigger,offset=0):
    """Edge pickup needs an observed LOW on energized rails. Every command request is consumed, including a refused request."""
    can=state.get('ready',False)
    state['ready']=bool(powered and not trigger)
    if not powered or cancel:
        state.pop('run',None);state.pop('cut',None)
        return False,None
    if p['kind'] in PICKUP:
        if not demand:state.pop('run',None);return False,None
        due=state.setdefault('run',t+p['ms'])
        return due<=t,due if due>t else None
    if p['kind']=='tof':
        if demand:
            state['run']=t
            state.pop('cut',None)
        elif 'run' in state:
            due=state.setdefault('cut',t+p['ms'])
            if due<=t:
                state.pop('run')
                state.pop('cut')
        return 'run' in state,state.get('cut')
    if p['edge'] and not (can and trigger):demand=False
    if state.get('cut',t+1)<=t:state.pop('run',None);state.pop('cut',None)
    if demand:
        state['run']=t
        if p['ms']:
            ensure(p['ms']+offset>0,'Поправка длительности поглощает команду')
            state['cut']=t+p['ms']+offset
    return 'run'in state,state.get('cut')

def timing_bounds(spec,timing,lag,buffer=None):
    """Use one tolerance model for selection, alternate parts and validation."""
    margin=round((spec.get('capacity',timing)*spec['tolerance'])+spec.get('open_ms',0)
                 +timing*spec.get('range',0.),6)
    lower=round(timing-margin-lag-(buffer['make_ms'] if buffer else 0),6)
    upper=round(timing+margin+lag+(buffer['open_ms'] if buffer else 0),6)
    return margin,lower,upper


def catalog(m,pack):
    from .panel_timerports import profile
    from .panel_timerbuffer import select,attach
    resources=[q for q in m['resources'].values() if q['category']=='time_unit']
    items=[];plans=[];checks=[]
    limit=m['measures'].get('SAFETY_PULSE',{}).get('values',{})
    for cell in pack['memories']:
        k=cell['signal'];c=cell['behavior']
        pulse=pulse_spec(m,m['logic'][k])
        limits=pulse['values'] if pulse else {}
        release=limits.get('LIMIT',0)
        lag=limits.get('RELAY_LAG',limit.get('RELAY_LAG',0))
        if c not in (*PICKUP,'tof','latch','hold','edge'):continue
        enable=cell['supply']
        feed=pack['supply_map'].get(enable)
        voltage=VOLTAGES[feed['domain']] if feed else None
        timing=cell['delay'] if c in (*PICKUP,'tof') else cell['width']
        if c=='edge' and timing is None:timing=1
        available=[]
        if timing and voltage:
            for q in resources:
                a=q.get('limits',{})
                if not (q.get('article') and {'model','ms','low_v','high_v','min_ms','tolerance'}<=a.keys()):continue
                style=a['model'];domain='dc'if voltage==24 else'ac'
                env=bool(a.get(domain)and a['low_v']<=voltage<=a['high_v'])
                # Voltage compatibility is not evidence of an off-delay, a
                # retriggerable pulse or an arbitrary timing program.
                explicit=q.get('behaviors')
                ports=profile(q,c)
                fn=(c in explicit if explicit is not None else
                    (style=='AC/DC' and c in ('ton','hold') or style in ('E','ANALOG') and c=='hold'))
                ensure(a['ms']>0 and a['min_ms']>=0 and a['tolerance']>=0,'Параметры реле времени '+q['id'])
                step=Decimal(str(timing))%Decimal(str(a['ms']))==0 and timing>=a['ms']and timing<=a.get('capacity',1e12)
                stage=select(q,pack['supply_map'],c)
                tol,least,upper=timing_bounds(a,timing,lag,stage)
                allowed=m['settings'].get('timers',{}).get(k)
                cond=dict(voltage=env,mode=fn,precision=step,duration=least>release,
                          permitted=not allowed or q['id'] in allowed)
                if stage:cond['output_stage']=stage['eligible']
                v=dict(signal=k,device=q['id'],article=q['article'],origin=q.get('url'),nominal=timing,step=a['ms'],tolerance=tol,
                       additional=lag,lower=least,upper=upper,minimum=max(a['min_ms'],ports.get('input_min',0)),tests=cond,eligible=all(cond.values()),chosen=False,
                       mode=c,explicit=explicit is not None,confirmed=q.get('verified') is True and explicit is not None
                            and not (ports['mismatch']or ports['guard']) and ports.get('setting_known',True),
                       reset_min=max(a.get('release_ms',0),ports['reset_min']) if 'reset_min'in ports else a.get('release_ms'),
                       interface=ports,supply=domain)
                if stage:v.update(buffer=stage,confirmed=False)
                items.append(v)
                if v['eligible']:available.append(v)
        picked=min(available,key=lambda x:(x['interface']['mismatch'],not x['confirmed'],not x['explicit'],
                   x['tolerance'],x['article'],x['device']))if available else None
        if picked:picked['chosen']=True
        edge=c in ('hold','edge');track='M.'+k
        path=[dict(role='supply',inputs=[cell['source'],cell['returned']],to=track),
              dict(role='start',inputs=[cell['set_input']],to=track)]
        if edge:path.append(dict(role='low_before_edge',inputs=[cell['trigger']],to=track))
        if cell['reset_input']:path.append(dict(role='reset_priority',inputs=[cell['reset_input']],to=track))
        path.append(dict(role='output',inputs=[track],to=cell['output']))
        plan=dict(signal=k,id=track,kind=c,edge=edge,raw=cell['trigger'],supply=enable,start=cell['set_input'],stop=cell['reset_input'],
            output=cell['output'],pair=[cell['source'],cell['returned']],ms=timing,device=picked,volts=voltage,ports=path,refs=m['logic'][k]['refs'],
            pulse_ref=pulse['id'] if pulse else None,strict_min_ms=release if pulse else None,
            pulse_basis=('declared' if 'pulse_ref'in m['logic'][k] else 'legacy_role') if pulse else None,
            implementation=('Задержка включения, сброс при размыкании' if c=='ton'else
             'Выдержка после снятия сигнала' if c=='tof'else
             'Непрерывное подтверждение условия' if c=='qualify'else
             'Истечение срока без квитирования' if c=='watchdog'else
             'Подхват с приоритетным размыканием'if c=='latch'else
             'Взвод по отпусканию, по фронту с отдельным сбросом'if timing else'Взвод по отпусканию, подхват до отмены'),
            limit='Функциональный контактный узел. Исполнение развязки, возврат питания, длительность импульсов на входах и монтаж проверить на аппаратах.',
            backed=bool(feed and feed['found'] and (not timing or picked)),physical_approval=False)
        if cell.get('holding_contact'):
            pin=cell['holding_contact']
            ensure(c=='latch' and not timing and plan['output']==plan['start'],
                   'Самоподхват допустим только на собственной цепи катушки')
            plan.update(holding_contact=pin,implementation='Самоподхват через общий разрыв и собственный контакт',
                        ports=[path[0],dict(role='coil',inputs=[cell['set_input'],cell['returned']],to=track),
                               dict(role='feedback',inputs=[track],to=pin)])
        plans.append(plan)
        # Falsification tests independent of the surrounding scenario generator.
        ok=0;count=0;errors=[]
        for supply,clear,ready,high,prev,want in product((0,1),repeat=6):
            # A rising request cannot be qualified when its raw contact is open.
            request=bool(want and (high or not edge))
            state=dict(ready=ready)
            if prev:state['run']=0
            a,when=actuate(plan,state,5,supply,request,clear,high)
            on=bool(supply and not clear and (prev or request and(not edge or ready)))if c not in PICKUP else bool(supply and not clear and prev and request)
            correct=bool(a==on and state['ready']==bool(supply and not high))
            count+=1;ok+=int(correct)
            if not correct:errors.append([supply,clear,ready,high,prev,want])
        def test(seq):
            h={}
            return [int(actuate(plan,h,t,p,d,r,y)[0])for t,p,d,r,y in seq]
        if edge:
            samples=[(0,0,0,0,1),(1,1,1,0,1),(2,1,0,0,0),(3,1,1,1,1),(4,1,1,0,1),(5,1,0,0,0),(6,1,1,0,1),(7,1,1,1,1),(8,1,1,0,1)]
            expected=[0,0,0,0,0,0,1,0,0]
        elif c in PICKUP:
            samples=[(0,1,1,0,0),(timing-.5,1,0,0,0),(timing,1,1,0,0),(2*timing-.5,1,1,0,0),(2*timing,1,1,0,0),(2*timing+1,0,1,0,0)]
            expected=[0,0,0,0,1,0]
        elif c=='tof':
            samples=[(0,1,1,0,0),(1,1,0,0,0),(timing+.5,1,1,0,0),(timing+1,1,0,0,0),
                     (2*timing+.5,1,0,0,0),(2*timing+1,1,0,0,0),(2*timing+2,1,1,0,0),(2*timing+3,0,0,0,0)]
            expected=[1,1,1,1,1,0,1,0]
        else:
            samples=[(0,1,1,0,1),(1,1,0,0,0),(2,1,1,1,1),(3,0,1,0,1),(4,1,0,0,0)]
            expected=[1,1,0,0,0]
        got=test(samples)
        checks.append(dict(signal=k,checked=count,ok=ok,faults=errors,sequence=got,expected=expected,test=[list(t)for t in samples],passed=ok==count and got==expected))
    unresolved=sorted({x['signal'] for x in pack['memories']}-{x['signal'] for x in plans})
    from .panel_timers import choose
    compatible=choose(m,plans,items)
    attach(pack,plans)
    mapped={p['signal']for p in plans if p['device']}
    unmet=sorted(set(m['settings'].get('timers',{}))-mapped)
    return dict(cell_plan=plans,timer_choices=items,cell_proof=checks,timer_sets=compatible,
         cell_summary=dict(cells=len(plans),types=dict(Counter(t['kind']for t in plans)),timed=sum(bool(t['ms']) for t in plans),
             restricted_missing=unmet,unchecked=[t['signal']for t in plans if t['device'] and not t['device']['confirmed']],
             selected=sum(bool(t['device']) for t in plans),unselected=[t['signal']for t in plans if not t['backed']],
             configurations=sum(t['checked']for t in checks),unresolved=unresolved,passed=not unresolved and all(t['passed']for t in checks)))
