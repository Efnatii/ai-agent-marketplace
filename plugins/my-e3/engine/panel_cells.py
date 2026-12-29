"""Lower event conditions into reset-priority cells with their own powered paths and a separate execution backend."""
from collections import Counter
from itertools import product
from .common import ensure
from .panel_rules import VOLTAGES
def actuate(p,state,t,powered,demand,cancel,trigger,offset=0):
    """Edge pickup needs an observed LOW on energized rails. Every command request is consumed, including a refused request."""
    can=state.get('ready',False)
    state['ready']=bool(powered and not trigger)
    if not powered or cancel:
        state.pop('run',None);state.pop('cut',None)
        return False,None
    if p['kind']=='ton':
        if not demand:state.pop('run',None);return False,None
        due=state.setdefault('run',t+p['ms'])
        return due<=t,due if due>t else None
    if p['edge'] and not (can and trigger):demand=False
    if state.get('cut',t+1)<=t:state.pop('run',None);state.pop('cut',None)
    if demand:
        state['run']=t
        if p['ms']:state['cut']=t+p['ms']+(offset if p['ms']==250 else 0)
    return 'run'in state,state.get('cut')

def catalog(m,pack):
    resources=[q for q in m['resources'].values() if q['category']=='time_unit']
    items=[];plans=[];checks=[]
    limit=m['measures'].get('SAFETY_PULSE',{}).get('values',{})
    release=limit.get('LIMIT',150);lag=limit.get('RELAY_LAG',0)
    for cell in pack['memories']:
        k=cell['signal'];c=cell['behavior']
        if c not in ('ton','latch','hold'):continue
        enable=cell['supply'];voltage=VOLTAGES[pack['supply_map'][enable]['domain']]
        timing=cell['delay']or cell['width']
        available=[]
        if timing:
            for q in resources:
                a=q['limits'];style=a['model'];domain='dc'if voltage==24 else'ac'
                env=bool(a.get(domain)and a['low_v']<=voltage<=a['high_v'])
                fn=(style=='AC/DC'or style=='E'and c=='hold'or style=='ANALOG'and c=='hold')
                step=timing%a['ms']==0 and timing>=a['ms']and timing<=a.get('capacity',1e12)
                tol=round((a.get('capacity',timing)*a['tolerance'])+a.get('open_ms',0)+timing*a.get('range',0.),6)
                least=round(timing-tol-lag,6);upper=round(timing+tol+lag,6)
                cond=dict(voltage=env,mode=fn,precision=step,duration=least>release if c=='hold'and timing==limit.get('CHG') else True)
                v=dict(signal=k,device=q['id'],article=q['article'],origin=q.get('url'),nominal=timing,step=a['ms'],tolerance=tol,
                       additional=lag,lower=least,upper=upper,minimum=a['min_ms'],tests=cond,eligible=all(cond.values()),chosen=False,
                       mode='AC' if c=='ton' else'DC'if style=='AC/DC'else'E'if style=='E'else'DI')
                items.append(v)
                if v['eligible']:available.append(v)
        picked=min(available,key=lambda x:(x['tolerance'],x['article']))if available else None
        if picked:picked['chosen']=True
        edge=c=='hold';track='M.'+k
        path=[dict(role='supply',inputs=[cell['source'],cell['returned']],to=track),
              dict(role='start',inputs=[cell['set_input']],to=track)]
        if edge:path.append(dict(role='low_before_edge',inputs=[cell['trigger']],to=track))
        if cell['reset_input']:path.append(dict(role='reset_priority',inputs=[cell['reset_input']],to=track))
        path.append(dict(role='output',inputs=[track],to=cell['output']))
        plan=dict(signal=k,id=track,kind=c,edge=edge,raw=cell['trigger'],supply=enable,start=cell['set_input'],stop=cell['reset_input'],
            output=cell['output'],pair=[cell['source'],cell['returned']],ms=timing,device=picked,volts=voltage,ports=path,refs=m['logic'][k]['refs'],
            implementation=('Задержка включения, сброс при размыкании' if c=='ton'else
             'Подхват с приоритетным размыканием'if c=='latch'else
             'Взвод по отпусканию, по фронту с отдельным сбросом'if timing else'Взвод по отпусканию, подхват до отмены'),
            limit='Функциональный контактный узел. Исполнение развязки, возврат питания, длительность импульсов на входах и монтаж проверить на аппаратах.',
            backed=not timing or bool(picked),physical_approval=False)
        plans.append(plan)
        # Falsification tests independent of the surrounding scenario generator.
        ok=0;count=0;errors=[]
        for supply,clear,ready,high,prev,want in product((0,1),repeat=6):
            # A rising request cannot be qualified when its raw contact is open.
            request=bool(want and (high or not edge))
            state=dict(ready=ready)
            if prev:state['run']=0
            a,when=actuate(plan,state,5,supply,request,clear,high)
            on=bool(supply and not clear and (prev or request and(not edge or ready)))if c!='ton'else bool(supply and not clear and prev and request)
            correct=bool(a==on and state['ready']==bool(supply and not high))
            count+=1;ok+=int(correct)
            if not correct:errors.append([supply,clear,ready,high,prev,want])
        def test(seq):
            h={}
            return [int(actuate(plan,h,t,p,d,r,y)[0])for t,p,d,r,y in seq]
        if edge:
            samples=[(0,0,0,0,1),(1,1,1,0,1),(2,1,0,0,0),(3,1,1,1,1),(4,1,1,0,1),(5,1,0,0,0),(6,1,1,0,1),(7,1,1,1,1),(8,1,1,0,1)]
            expected=[0,0,0,0,0,0,1,0,0]
        elif c=='ton':
            samples=[(0,1,1,0,0),(timing-1,1,0,0,0),(timing,1,1,0,0),(2*timing-1,1,1,0,0),(2*timing,1,1,0,0),(2*timing+1,0,1,0,0)]
            expected=[0,0,0,0,1,0]
        else:
            samples=[(0,1,1,0,1),(1,1,0,0,0),(2,1,1,1,1),(3,0,1,0,1),(4,1,0,0,0)]
            expected=[1,1,0,0,0]
        got=test(samples)
        checks.append(dict(signal=k,checked=count,ok=ok,faults=errors,sequence=got,expected=expected,test=[list(t)for t in samples],passed=ok==count and got==expected))
    return dict(cell_plan=plans,timer_choices=items,cell_proof=checks,
         cell_summary=dict(cells=len(plans),types=dict(Counter(t['kind']for t in plans)),timed=sum(bool(t['ms']) for t in plans),
             selected=sum(bool(t['device']) for t in plans),unselected=[t['signal']for t in plans if not t['backed']],
             configurations=sum(t['checked']for t in checks),passed=all(t['passed']for t in checks)))
