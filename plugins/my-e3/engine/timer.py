"""MY E3. Symbolic pair bounds and a separate, event-driven checker. Integer ms for simulation."""
from itertools import product
from collections import Counter
from functools import lru_cache

POLICY=('cmd','sum','run')
MODES=('normal','gap','stop','tie')
NAMES=('request','current','position','resume','end','grant')
DEFAULT=dict(min_ms=150,normal_max_ms=220,gap_max_ms=310,first_ms=[5,15],
             pos_ms=[30,50],tol_ms=5,follow_ms=[10,30],gap_start_ms=60,
             gap_end_ms=90,stop_ms=90,setting_ms=[140,210])
def integer(x,lo=0,hi=1000000):
    if type(x) is not int or not lo<=x<=hi:raise ValueError(f'Ожидается целое число {lo}…{hi}')
    return x
def check_time(cfg):
    if type(cfg) is not dict or set(cfg)-DEFAULT.keys():raise ValueError('Неизвестное поле условий времени')
    z=DEFAULT|cfg
    for k,v in z.items():
        if isinstance(DEFAULT[k],list):
            if type(v) is not list or len(v)!=2 or integer(v[0])>integer(v[1]):raise ValueError(k)
        else:integer(v)
    if z['setting_ms'][1]-z['setting_ms'][0]>500:raise ValueError('Диапазон больше 501 уставки')
    if not z['pos_ms'][1]<z['gap_start_ms']<z['gap_end_ms']:raise ValueError('Порядок положения и паузы не фиксирован. Нужна иная событийная модель.')
    earliest=z['setting_ms'][0]-z['tol_ms']
    i=z['first_ms'][1]
    if not i+z['pos_ms'][1]<z['stop_ms']<earliest or i+z['gap_end_ms']>=earliest:
        raise ValueError('Привод требует нескольких порядков событий. Однозначная модель неприменима.')
    return z

def envelope(c,policy,d,gap):
    """Matrix of maximum differences. No acceptance limit is used as an assumption."""
    inf=10**12
    M=[[0 if i==j else inf for j in range(6)]for i in range(6)]
    def edge(a,b,l,h):
        M[a][b]=min(M[a][b],h)
        M[b][a]=min(M[b][a],-l)
    edge(0,1,*c['first_ms']);edge(1,2,*c['pos_ms'])
    offset=c['gap_end_ms'] if gap else 0
    edge(1,3,offset,offset)
    z=d+(c['gap_end_ms']-c['gap_start_ms'] if gap and policy=='sum' else 0)
    edge(dict(cmd=0,sum=1,run=3)[policy],4,z-c['tol_ms'],z+c['tol_ms'])
    edge(4,5,*c['follow_ms'])
    for k in range(6):
        for i in range(6):
            for j in range(6):
                M[i][j]=min(M[i][j],M[i][k]+M[k][j])
    if any(M[i][i]<0 for i in range(6)):raise ValueError('Несовместимы исходные задержки')
    return [[[-M[j][i],M[i][j]]for j in range(6)]for i in range(6)]

def simulate(c,p,stop_first,d,mode,bounds,late=0):
    """Run state transitions in chronological order; never use envelope() here."""
    arr,mechanism,err,delay=bounds
    budget=d+err
    t=0;remaining=budget;clock=p=='cmd';position=False
    events=[(0,'request'),(arr,'current'),(arr+mechanism,'position')]
    if mode=='gap':
        events.extend([(arr+c['gap_start_ms'],'break'),(arr+c['gap_end_ms'],'resume')])
    if mode=='stop':events.append((c['stop_ms'],'STOP'))
    trace=[];last=None;grant=None;wrong=False;stopped=False
    for when,name in events+[(10**12,'limit')]:
        if clock and t+remaining<=when:
            t+=remaining
            if mode=='tie' and stop_first:stopped=True;trace.append([t,'STOP'])
            trace.append([t,'end'])
            if not stopped:
                if mode=='tie':
                    wrong=True;stopped=True;trace.extend([[t,'grant_edge'],[t,'STOP']])
                else:grant=t+delay+late;trace.append([grant,'grant'])
            break
        if name=='limit':raise RuntimeError('Отсутствует завершение')
        if clock:remaining-=when-t
        t=when;trace.append([t,name])
        if name in ('current','resume'):last=t;clock=True
        if name=='position':position=True
        if name=='break':
            clock=p=='cmd'
            if p=='run':remaining=budget
        if name=='STOP':
            stopped=True;trace.append([t,'end']);break
    return dict(marks=[0,arr,arr+mechanism if position else None,last,t,grant],
                wrong=wrong,stopped=stopped,trace=trace,inputs=list(bounds))

def corners(c):
    return list(product(c['first_ms'],c['pos_ms'],[-c['tol_ms'],c['tol_ms']],c['follow_ms']))

def audit_phase(c,p,s,d,mode,inputs=None,details=False,late=0):
    g=mode=='gap';off=mode in ('stop','tie')
    plan=None if off else envelope(c,p,d,g)
    trials=[simulate(c,p,s,d,mode,x,late) for x in (inputs or corners(c))]
    reasons=[];measures=[];observed=None;witness=None
    if off:
        bad=[t for t in trials if (not t['stopped'] or t['wrong'] or t['marks'][5] is not None)]
        if bad:reasons.append('stop')
        witness=(bad or trials)[0]
        measures.append(dict(check='stop',limit='0',calculated=[int(mode=='tie' and not s)]*2,
                             simulated=[int(bool(bad))]*2,ok=not bad,margin=None))
    else:
        # Independently recover empirical bounds for all 36 ordered pairs from event timestamps.
        vals=list(zip(*(t['marks']for t in trials)))
        observed=[]
        for i in range(6):
            rr=[]
            for j in range(6):
                delta=[v-u for u,v in zip(vals[i],vals[j])]
                rr.append([min(delta),max(delta)])
            observed.append(rr)
        limit=c['gap_max_ms']if g else c['normal_max_ms']
        for ch,i,j,rel,u in [('continuous',3,4,'>',c['min_ms']),('position',2,4,'>=',0),
                              ('deadline',0,5,'<=',limit),('response',4,5,'within',c['follow_ms'])]:
            a,b=plan[i][j];x,y=observed[i][j]
            if rel=='within':
                margin=min(x-u[0],u[1]-y);applies=margin>=0
            else:
                margin=u-max(b,y) if rel=='<=' else min(a,x)-u
                applies=margin>0 if rel=='>' else margin>=0
            fits=x>=a and y<=b
            if not applies:
                reasons.append(ch)
                if not witness:
                    select=max if rel in ('<=','within') else min
                    witness=select(trials,key=lambda t:t['marks'][j]-t['marks'][i])
            measures.append(dict(check=ch,pair=[i,j],limit=rel+str(u),calculated=[a,b],
                                 simulated=[x,y],ok=applies and fits,margin=margin))
        if any(observed[i][j][0]<plan[i][j][0] or observed[i][j][1]>plan[i][j][1] for i in range(6)for j in range(6)):
            reasons.append('drift')
        if not witness:witness=min(trials,key=lambda t:t['marks'][4]-t['marks'][3])
    result=dict(mode=mode,ok=not reasons,reasons=reasons,measures=measures,witness=witness,count=len(trials))
    if details:result.update(plan=plan,observed=observed,trials=trials)
    return result

def review(c,p,s,d,detail=False):
    if p not in POLICY or s not in (0,1)or not c['setting_ms'][0]<=d<=c['setting_ms'][1]:raise ValueError('Вариант вне диапазона')
    cases=[audit_phase(c,p,s,d,m,details=detail) for m in MODES]
    margin=min(q['margin'] for r in cases[:2] for q in r['measures'] if q['check']in ('continuous','deadline'))
    return dict(key=f'{p}-{s}-{d}',policy=p,stop_first=s,d=d,ok=all(m['ok']for m in cases),
                mask=''.join(str(int(m['ok']))for m in cases),margin=margin,
                cause=list(dict.fromkeys(u for m in cases for u in m['reasons'])),cases=cases)
def prepare_batch(c,p,s,first):
    """For admissible ranges all input, pause and ordinary STOP events
    precede the earliest scheduled end. Apart from STOP, only end and
    grant move when d changes. A tied STOP moves with the end.
    Preserve independent bracket and simulation values and witnesses.
    """
    anchor=review(c,p,s,first,True)
    stages=[]
    for q in anchor['cases']:
        if 'drift'in q['reasons']:return None
        samples=q['trials']
        limits=[]
        for measure in q['measures']:
            change=0;sample=q['witness']
            if 'pair'in measure:
                i,j=measure['pair'];change=int(j>=4)-int(i>=4)
                select=max if measure['check']in ('deadline','response')else min
                sample=select(samples,key=lambda t:t['marks'][j]-t['marks'][i])
            limits.append((measure,change,sample))
        stages.append((q['mode'],limits))
    return stages
def apply_batch(stages,p,s,d,first):
    shift=d-first
    reasons=[];margin=[];details=[];mask=''
    for mode,limits in stages:
        detail=[];why=[];winner=None
        for q,change,trace in limits:
            ch=q['check'];dx=shift*change
            calc=[v+dx for v in q['calculated']]
            sim=[v+dx for v in q['simulated']]
            slack=q['margin']
            if slack is not None:slack+=(-dx if ch=='deadline'else dx)
            ok=q['ok'] if not dx else (slack>0 if ch=='continuous'else slack>=0)
            if ch in ('continuous','deadline'):margin.append(slack)
            if not ok:
                if winner is None:winner=trace
                why.append(ch)
            detail.append([ch,q['limit'],calc,sim,slack,ok])
        if winner is None:winner=limits[0][2]
        events=[[t+(shift if mode!='stop' and name in ('end','grant','grant_edge','STOP')else 0),name]for t,name in winner['trace']]
        reasons.extend(why);mask+='0'if why else'1'
        details.append([detail,events,winner['inputs']])
    return dict(key=f'{p}-{s}-{d}',policy=p,stop_first=s,d=d,ok=not reasons,mask=mask,
                margin=min(margin),cause=list(dict.fromkeys(reasons)),detail=details)
def all_timing(c,seed=27,*,batch=True):
    import random
    c=check_time(c);records=[];templates={}
    first,last=c['setting_ms']
    order=list(product(POLICY,(0,1),range(first,last+1)))
    random.Random(seed).shuffle(order)
    for p,s,d in order:
        if batch and (p,s)not in templates:templates[p,s]=prepare_batch(c,p,s,first)
        if batch and templates[p,s]is not None:
            z=apply_batch(templates[p,s],p,s,d,first)
        else:
            z=review(c,p,s,d)
            z['detail']=[[[[q['check'],q['limit'],q['calculated'],q['simulated'],q['margin'],q['ok']] for q in m['measures']],
                          m['witness']['trace'],m['witness']['inputs']]for m in z.pop('cases')]
        records.append(z)
    return sorted(records,key=lambda r:(POLICY.index(r['policy']),r['stop_first'],r['d']))
def choose_time(records,opt):
    scope=opt['timer']
    eligible=[z for z in records if z['policy'] in scope['policies'] and scope['ms'][0]<=z['d']<=scope['ms'][1] and z['stop_first']in scope['priority']]
    ok=[z for z in eligible if z['ok']]
    def key(z):
        if scope['objective']=='fastest':return (z['d'],-z['margin'],z['key'])
        return (-z['margin'],z['d'],z['key'])
    return min(ok,key=key)if ok else None,len(eligible),len(ok)
