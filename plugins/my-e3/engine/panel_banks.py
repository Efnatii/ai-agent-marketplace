"""Structure search for a 24 V control service.

The request describes availability and the load, never series/parallel links.
Each active source is sized for the whole request. No current sharing is assumed.
The envelope is conditional on the supplied equipment cards and input states.
"""
from itertools import combinations
from .common import ensure,fields,integer,number,digest
from .panel_power import AC,DC,LP,poles,bar,domain,linked,live_network


def validate_duty(d):
    x=d['continuity']
    fields(x,('states','steady_ma','peak_ma','peak_ms','low_v','high_v','ready_ms'),
           ('survive','phase','require_verified'))
    ensure(d['domain']=='DC24' and d['phase']=='DC' and d['zone'] in ('CONTROL','COMM','AUX'),
           'Служба управления требует шины 24 В')
    rows=x['states']
    ensure(type(rows)is list and 0<len(rows)<=7 and all(isinstance(t,str) for t in rows)
           and len(set(rows))==len(rows),'Нужны разные режимы питания')
    ensure(all(s and s==''.join(sorted(set(s))) and set(s)<=set('ABU')for s in rows),
           'Режим питания указывает доступные секции, например AB или U')
    number(x['steady_ma'],.001,1e7)
    number(x['peak_ma'],x['steady_ma'],1e7)
    number(x['low_v'],.1,24)
    number(x['high_v'],24,100)
    integer(x['peak_ms'],0,10**7)
    integer(x['ready_ms'],0,10**7)
    integer(x.get('survive',0),0,2)
    ensure(x.get('phase','L1')in AC[:3],'Фаза питания источника')
    ensure(type(x.get('require_verified',False))is bool,'Достоверность данных')
    ensure(x['peak_ma']==x['steady_ma'] or x['peak_ms']>0,'Укажите продолжительность пика')


def validate_card(q):
    a=q.get('limits',{})
    src=q['category']=='dc_source'
    keys=['rated','current','peak_a','peak_ms']
    if src:keys+=['low_v','high_v','make_ms','input_v']
    else:keys+=['loss_v']
    ensure(all(k in a for k in keys),'Недостаточно параметров канала '+q['id'])
    for k in keys:number(a[k],0,10**7)
    if 'blocking' in a:ensure(type(a['blocking'])is bool,'Требуется признак запрета обратного тока')
    ensure(0<a['current']<=a['peak_a'],'Неверные пределы тока '+q['id'])
    if src:
        ensure(a['low_v']<=a['rated']<=a['high_v'],'Диапазон выходного напряжения')
    for k in ('width','watts'):
        if k in a:number(a[k],0,10**7)


def provisions(model):
    out={d['zone']:domain(d) for d in model['duties'].values()if d['class']=='entry'}
    if any(d['class']=='ups_out'for d in model['duties'].values()):out['U']=LP
    return out


def evaluate(model,d):
    x=d['continuity'];options=[]
    rails=provisions(model)
    states=x['states']
    use=sorted(set(''.join(states))&rails.keys())
    problem=sorted(set(''.join(states))-rails.keys())
    sources=[q for q in model['resources'].values() if q['category']=='dc_source']
    buffers=[q for q in model['resources'].values() if q['category']=='dc_block']
    rank=model['settings']['objectives']
    def row(feed,s=None,v=None):
        channels=''.join(feed)
        failures=[z for z in states if len(set(z)&set(feed))<=x.get('survive',0)]
        why=[];pending=[]
        if failures:why.append('Не выдерживает режимы '+', '.join(failures))
        if s is None:why.append('Нет карточки преобразователя')
        components=[p for p in (s,v) if p]
        verified=bool(components)and all(p.get('verified')and p.get('article')for p in components)
        if not verified:
            pending.append('карточки')
            if x.get('require_verified'):why.append('Нужна подтверждённая карточка')
        details={}
        if s:
            a=s['limits']
            if a['input_v']!=240 or a['rated']!=24:why.append('Номинальное напряжение')
            if len(feed)>1 and not (v or a.get('blocking')):
                why.append('Нет развязки выходов')
            if v and (not v['limits'].get('blocking') or v['limits']['rated']!=24):
                why.append('Нет подтверждения развязки 24 В')
            low=a['low_v']-(v['limits']['loss_v'] if v else 0)
            least=min(p['limits']['current'] for p in components)*1000
            worst=min((p['limits']['peak_a'] if p['limits']['peak_ms']>=x['peak_ms'] else
                       p['limits']['current'])for p in components)*1000
            if low<x['low_v'] or a['high_v']>x['high_v']:why.append('Напряжение нагрузки')
            if least<x['steady_ma']:why.append('Длительная нагрузка')
            if worst<x['peak_ma']:why.append('Пусковой ток')
            if a['make_ms']>x['ready_ms']:why.append('Срок пуска')
            details=dict(low_v=round(low,6),high_v=a['high_v'],continuous_ma=least,
                         peak_ma=worst,max_wait_ms=a['make_ms'],peak_ms=x['peak_ms'])
        def sum_if(field):
            if components and all(field in q['limits'] for q in components):
                return len(feed)*sum(q['limits'][field]for q in components)
        label=channels+' · '+(' + '.join(p['id'] for p in components)or'—')
        options.append(dict(id=label,feeds=channels,source=s['id']if s else None,block=v['id']if v else None,
                            denied=why,pending=pending,eligible=not why,selected=False,verified=verified,**details,
                            width=sum_if('width'),watts=sum_if('watts'),count=len(feed)*len(components),
                            refs=sorted(set(d['refs']).union(*(q['refs']for q in components)))))
    for count in range(1,len(use)+1):
        for choice in combinations(use,count):
            if not sources:row(choice)
            for s in sorted(sources,key=lambda t:t['id']):
                row(choice,s)
                if count>1 and not s['limits'].get('blocking'):
                    for dec in sorted(buffers,key=lambda t:t['id']):row(choice,s,dec)
    def score(q):
        by=dict(verified=int(not q['verified']),count=q['count'],width=q['width'],delay=q['max_wait_ms'],
                power=q['watts'],isolation=-len(q['feeds']))
        return tuple((by[k] is None,by[k])for k in rank if k in by)+(q['count'],digest([model['settings']['seed'],q['id']]))
    valid=[z for z in options if z['eligible']]
    winner=min(valid,key=score) if valid and not problem else None
    if winner:winner['selected']=True
    return dict(id=d['id'],bus=d['zone'],request=x,variants=options,available=sorted(rails),missing=problem,
                selected=winner,ready=bool(winner),refs=d['refs'],
                scope='Каждый источник несёт полную нагрузку. Селективность защиты и переходный процесс переключения требуют отдельной проверки.')


def plans(model):
    duties=model['duties'].values()
    occupied={q.get('output')for q in duties if q['class'] in ('converter','charger')}
    banks=[]
    for item in sorted(duties,key=lambda x:x['id']):
        if item['class']!='dc_bank':continue
        ensure(item['zone'] not in occupied,'Два назначения одной шины питания '+item['zone'])
        occupied.add(item['zone'])
        banks.append(evaluate(model,item))
    return banks


def emit(model,d,plan,path,equipment,action,endpoint):
    # No user-specified pins, devices or wires.
    chosen=plan['selected']
    ensure(chosen is not None,'Нет допустимого варианта питания '+d['id'])
    src=model['resources'][chosen['source']]
    shared=poles(bar(d['zone']),DC)
    rails=provisions(model)
    single=len(chosen['feeds'])==1
    for name in chosen['feeds']:
        pair=LP if rails[name]==LP else (d['continuity'].get('phase','L1'),'N')
        inp=poles(bar(name),pair)
        first=path(d,'IN_'+name,'fuse','Защита источника '+name,inp[:1],control=d['id']+'_OK_'+name,
                   pos=True,params={'input_domain':'AC240','selection':'open'})
        rail='DC.'+d['id']+'.'+name
        output=poles(rail,DC)
        unit=equipment(d,'PS_'+name,'acdc',src['title'],article=src.get('article'),card=src['id'],output=rail)
        action(d,'conversion',unit,rail,'Источник '+name,input=list(first+inp[1:]),output=list(output))
        if single:
            path(d,'FEED_'+name,'solid','Выход источника',output,shared)
        else:
            block=model['resources'].get(chosen['block'])
            path(d,'OR_'+name,'diode','Развязка '+name,output[:1],shared[:1],
                 params={'directed':True,'card':(block or src)['id'],'integrated':not block})
            path(d,'ZERO_'+name,'return','Общий полюс',output[1:],shared[1:])
    endpoint(d,bar(d['zone']),shared,'dc_bank')


def verify(b):
    """Cross-check the OR and every generated branch in both directions."""
    out=[]
    graph=live_network(b)
    for plan in b.get('banks',[]):
        key=plan['id']
        z=plan['bus']
        sources=plan['selected']['feeds']
        supply=poles(bar(z),DC)
        for s in sources:
            origin=poles('DC.'+key+'.'+s,DC)
            present=all(linked(graph,a,c)for a,c in zip(origin,supply))
            cross=any(linked(graph,origin[j],supply[1-j])for j in (0,1))
            back=any(linked(graph,origin[0],'DC.'+key+'.'+t+'.+')for t in sources if t!=s)
            conversion=next(y for y in b['actions']if y['start']==key+'.PS_'+s and y['kind']=='conversion')
            isolated=not any(linked(graph,a,c)or linked(graph,c,a)for a in conversion['input']for c in supply)
            # An input fuse is opened by its own device gate.
            absent=live_network(b,{key+'_OK_'+s:False})
            from .panel_power import AC
            zone=poles(bar(s),AC+LP)
            connected=all(any(linked(graph,u,p)for u in zone)for p in conversion['input'])
            opened=not any(linked(absent,u,conversion['input'][0])for u in zone)
            ok=present and connected and not cross and not back and isolated and opened
            out.append(dict(id=key,feed=s,pair=present,source=connected,isolated=isolated,fuse=opened,
                            reverse=back,cross=cross,passed=ok))
    return out
