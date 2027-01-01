"""Synthesis of separately fed distributions and four-pole section transfer.
Every conducting arc is emitted by a device recipe. Isolation and information paths never conduct.
"""
from __future__ import annotations
from collections import Counter,defaultdict
from itertools import product
from functools import lru_cache
import re
import networkx as nx
from .common import ensure,digest
from . import atlas
from .panel_rules import ZONES
AC=('L1','L2','L3','N')
LP=('L','N')
DC=('+','0')
def domain(d):
    if d['phase']=='3L':return AC
    if d['phase']=='DC':return DC
    if d['phase']=='PE':return ('PE',)
    if d['phase'] in AC[:3]:return (d['phase'],'N')
    return LP
def poles(rail,pins):
    return tuple(rail+'.'+x for x in pins)
def bar(zone):return 'BUS.'+zone
def specs(c):
    return {q['property']:q['value']for q in c.get('specs',[]) if q.get('property') and q.get('value') is not None}
@lru_cache(None)
def pool():
    return sorted(atlas.view()['cards'],key=lambda t:(t.get('article','')or'',-len(t.get('groups',[])),t.get('id','')))
def candidates(function,d):
    valid=[];unknown=[];denied=[]
    for c in pool():
        if c.get('kind')not in ('BREAKER','MCB','MCCB'):continue
        p=specs(c);title=c.get('title','')
        rated=p.get('rated',p.get('rated_A'));n=p.get('poles')
        g=c.get('groups') or []
        if n is None and g:n=len(g)
        a=c.get('article')
        if not a:continue
        why=[]
        if n is not None and str(n)!=str(d['poles']):why.append('полюса')
        if rated is not None and str(rated)!=str(d['amps']):why.append('номинал')
        curve=d.get('curve','')
        found=re.search(r'(?<![A-Z])([BCD])\s?(\d+)(?:\s|$)',title)
        if found and curve in ('B','C','D') and found[1]!=curve:why.append('характеристика')
        if curve=='ETE' and 'ETE' not in title:why.append('тип расцепителя')
        if curve=='DC' and not re.search(r'\bDC\b',title,re.I):why.append('доказательство отключения постоянного тока')
        item=dict(article=a,key=c['id'],title=title,groups=g)
        if why:denied.append(dict(article=a,key=c['id'],reason=', '.join(why)))
        elif not n or not rated or (curve in ('B','C','D') and not found):unknown.append(a)
        else:valid.append(item)
    return dict(service=function,category='breaker',chosen=valid[0] if valid else None,matched=valid,unknown=sorted(set(unknown)),denied=denied,
                check='полюса, номинал и вид расцепителя',open='Проверить коммутацию N, режимы, уставки, исполнение, стойкость, селективность и аксессуары')
def break_choices(d, *, nominal=False):
    if nominal:
        # Select by the devices on each conducting path, without forcing
        # any pole or introducing additional operating conditions.
        paths={'single':(('CB',),),'parallel':(('CB',),('FAST',)),
               'series':(('CB','FAST'),),'fast_only':(('FAST',),)}
        result=[]
        for name,branches in paths.items():
            reasons=[]
            if d['separate'] and any('CB' not in p for p in branches):
                reasons.append('потерян резервный разрыв')
            if d['fast'] and any('FAST' not in p for p in branches):
                reasons.append('нет быстрого разрыва')
            result.append(dict(service=d['id'],category='topology',variant=name,eligible=not reasons,
                 reason=', '.join(reasons)or 'Независимые последовательные органы разрыва'))
        return result
    # The unrestricted profile also evaluates the independent switch states.
    checks=list(product([False,True],repeat=2))
    options={'single':lambda x,y:x,'parallel':lambda x,y:x or y,'series':lambda x,y:x and y,'fast_only':lambda x,y:y}
    choices=[]
    for name,evaluate in options.items():
        bad=[]
        for x,y in checks:
            actual=evaluate(x,y)
            if actual and not x and d['separate']:bad.append('потерян резервный разрыв')
            if actual and not y and d['fast']:bad.append('нет быстрого разрыва')
            if not actual and x and y:bad.append('нет выдачи в рабочем режиме')
        choices.append(dict(service=d['id'],category='topology',variant=name,eligible=not bad,reason=', '.join(dict.fromkeys(bad))or 'Независимые последовательные органы разрыва'))
    return choices
def power(model,capacity_choice=None,banks=None):
    duties=model['duties']
    if not duties:return dict(devices=[],arcs=[],actions=[],ports=[],choices=[],default={},gatechecks=[],banks=[])
    devices=[];arcs=[];actions=[];ports=[];choices=[];groups=defaultdict(list);owners={};default={}
    def equipment(d,role,kind,label,**params):
        k=d['id']+'.'+role
        ensure(k not in owners,'Повторное построение '+k)
        rec=dict(id=k,service=d['id'],label=label,kind=kind,role=role,domain=d['domain'],refs=d['refs'],**params)
        owners[k]=rec;devices.append(rec)
        return k
    def action(d,kind,start,end,text,**info):
        ensure(kind in ('mechanical','functional','conversion','monitor','source','data','return'),'Вид связи')
        actions.append(dict(service=d['id'],kind=kind,start=start,end=end,text=text,**info))
    def path(d,role,kind,label,origin,dest=None,control=None,when=True,pos=None,params=None):
        dev=equipment(d,role,kind,label,**(params or {}))
        if dest is None:dest=tuple('J.'+dev+'.'+str(i+1) for i in range(len(origin)))
        ensure(len(origin)==len(dest)and len(origin)>0,'Потерян полюс '+dev)
        taken=set()
        for i,(before,after) in enumerate(zip(origin,dest)):
            ensure(before!=after and before not in taken and after not in taken,'Обход или повтор полюса '+dev)
            taken.update([before,after])
            gate=control
            if type(control)==list:gate=control[i]
            if gate is not None:default.setdefault(gate,bool(pos))
            arcs.append(dict(id=dev+'.'+str(i+1),device=dev,service=d['id'],pole=i+1,left=before,right=after,gate=gate,when=when,kind=kind))
        return dest
    def residual_path(d,origin):
        from .panel_breaker import selected
        _,device=selected(d,model['resources'])
        ensure(len(origin)==d['poles'],'Каждый рабочий проводник должен проходить через УДТ')
        return path(d,'RCD','rcd','УДТ · '+d.get('tag',d['id']),origin,control=d['id']+'_RCD',pos=True,
                    params=dict(poles=d['poles'],amps=device['limits']['rated_amps'],rcd=d['rcd'],
                                candidate=device['article'],resource=device['id'],reference=device['source']))
    def auto(d,origin,dest=None):
        from .panel_breaker import selected,timing_label
        n=d['poles']
        ensure(n<=len(origin),'Слишком много полюсов '+d['id'])
        if d['class']in ('tie','entry'):ensure(n==len(origin) and n in (2,4),'Не прерывается один из полюсов')
        pk=candidates(d['id'],d);choices.append(pk)
        pr={k:d[k] for k in ('poles','amps','trip','neutral','curve','rcd','protection','reference','delay','reserve') if k in d}
        if 'breaker_resource' in d:
            offer,separate=selected(d,model['resources'])
            compatible=[x for x in pk['matched'] if x['article']==offer['article']]
            # An order code can have several representation records. A rejected
            # cut-down symbol is not the selected four-pole catalogue variant.
            rejected=[x for x in pk['denied'] if x['article']==offer['article']]
            ensure(len(compatible)<=1,'Несколько подходящих исполнений '+offer['article'])
            ensure(compatible or not rejected,'Каталог противоречит выбранному исполнению '+offer['article'])
            pk['conflicting_profiles']=[x['key'] for x in rejected]
            named=compatible[0] if compatible else dict(article=offer['article'],key=offer['id'],title=offer['title'],groups=[])
            pk.update(chosen=named,matched=[named],source=offer['source'],url=offer['url'],
                      setting=d['breaker_setup'],confirmed=False)
            pk['unknown']=[x for x in pk['unknown']if x!=offer['article']]
            pr.update(settings=offer['limits'],resource=offer['id'],reference=offer['source'])
            # Source prose belongs to the former setting. Current labels must
            # originate in the actual release linked to this circuit.
            pr.pop('delay',None)
            display=timing_label(offer['limits'])
            if display is not None:pr['delay']=display
        separate=bool(d.get('residual_resource'))
        if separate:
            ensure(dest is None and n==len(origin),'Нельзя обойти УДТ прямым присоединением')
            pr.pop('rcd',None)
        pr.update(candidate=pk['chosen']['article']if pk['chosen']else None,assignment=pk['chosen']['groups']if pk['chosen']else [])
        r=path(d,'CB','breaker',d.get('tag',d['id']),origin[:n],dest[:n] if dest else None,d['id']+'_CB',pos=(d['class'] not in ('spare','tie')),params=pr)
        if separate:r=residual_path(d,r)
        if n<len(origin):
            tail=origin[n:]
            if dest is not None:tail=path(d,'THROUGH','solid','Непрерывный проводник',tail,dest[n:])
            r=tuple(r)+tuple(tail)
        return r
    def pe(d,label):
        return path(d,'PE','protective',label,('PE',),('CASE.'+d['id'],))
    def endpoint(d,address,conductors,role='load'):
        from .panel_pickup import domain_out
        ports.append(dict(id=d['id'],kind=role,title=d['title'],zone=d['zone'],phase=d['phase'],domain=domain_out(d),
                          service=d['id'],address=address,conductors=list(conductors)))
    def conv(d,role,kind,label,src,rail,conductors):
        dst=poles(rail,conductors)
        dev=equipment(d,role,kind,label,output=rail,rating=d.get('rating',''))
        action(d,'conversion',dev,rail,d['title'],input=list(src),output=list(dst))
        return dst
    def push(d,role,src,dest,caption,rest=False):
        result=path(d,role,'contactor',caption,src,dest,d['id']+'_'+role,pos=rest)
        action(d,'mechanical',d['id']+'.'+role,d['id']+'.'+role+'.poles','Общий механизм',count=len(result))
        return result
    for d in duties.values():groups[d['class']].append(d)
    from .panel_banks import plans,emit
    if banks is None:banks=plans(model)
    entry=groups['entry'];ties=groups['tie']
    sections={d['zone']:domain(d)for d in entry}
    from .panel_rules import section,ahead
    ensure(1<=len(sections)==len(entry) and all(section(z) for z in sections),
           'Укажите один ввод на каждую используемую секцию')
    ensure(not ties or len(ties)==1 and set(sections)=={'A','B'} and all(x==AC for x in sections.values()),
           'Секционная связь требует двух четырёхполюсных вводов')
    for d in sorted(entry,key=lambda d:d['zone']):
        q=d['zone']
        ensure((d['domain'],d['phase']) in (('AC415','3L'),('AC240','L'),('DC24','DC')),
               'Поддержаны ввод 415 В 3L + N, 240 В L + N и двухполюсный ввод 24 В DC')
        conductors=sections[q]
        x=poles('GRID.'+q,conductors);endpoint(d,'GRID.'+q,x,'entry')
        if d.get('current_ratio') or d.get('separate'):
            r=auto(d,x)
            for k in range(2 if d.get('separate') else 1):
                dest=poles(bar(q),conductors)[:-1] if k==(1 if d.get('separate') else 0) else None
                phase=path(d,'CT'+str(k+1),'current_sensor','Измерение '+str(k+1),r[:-1],dest,params={'ratio':d.get('current_ratio','')})
                r=tuple(phase)+(r[-1],)
            path(d,'N','neutral','N после аппарата',(r[-1],),(bar(q)+'.N',))
        else:
            auto(d,x,poles(bar(q),conductors))
        path(d,'PE','protective','PE '+q,('GRID.'+q+'.PE',),('PE',))
        action(d,'mechanical',d['id']+'.ACT',d['id']+'.CB','Общий механизм полюсов',count=len(x))
    if ties:
        d=ties[0]
        ensure(d['domain']=='AC415' and d['phase']=='3L','У секционной связи неверна система проводников')
        ensure(d.get('fast')and d.get('separate'),'Для двух независимых органов разрыва нужны оба условия')
        assessed=break_choices(d,nominal=bool(model.get('operating_scope')))
        choices.extend(assessed)
        ensure([x['variant'] for x in assessed if x['eligible']]==['series'],'Нет однозначной реализации независимого разрыва')
        r=auto(d,poles(bar('A'),AC));push(d,'FAST',r,poles(bar('B'),AC),'Быстрый разрыв')
        action(d,'mechanical',d['id']+'.ACT',d['id']+'.CB','Привод и расцепитель',count=4)
        action(d,'monitor',d['id']+'.CB',d['id']+'.FAST','Разрешение после подтверждения всех полюсов')
    def transfer(d,group,common,one,two):
        ensure(len(common)==len(one)==len(two)==2,'Селектор должен разрывать L и N')
        dev=equipment(d,group,'transfer','I–0–II',poles=2)
        gate=d['id']+'_'+group
        default[gate]='I'
        for i in range(2):
            for j,paths in [('I',one),('II',two)]:
                arcs.append(dict(id=dev+'.'+str(i+1)+j,device=dev,service=d['id'],pole=i+1,left=common[i],right=paths[i],gate=gate,when=j,kind='transfer'))
        action(d,'mechanical',dev+'.ACT',dev,'Два полюса, разрыв через ноль',count=2)
    for code,d in sorted(duties.items()):
        kind=d['class'];q=d['zone'];tag=d.get('tag',code)
        if kind in ('entry','tie'):continue
        if kind=='dc_bank':
            plan=next(x for x in banks if x['id']==code)
            emit(model,d,plan,path,equipment,action,endpoint)
            continue
        if kind=='controlled':
            from .panel_mechanisms import emit
            emit(d,model['mechanisms'][code],path,action,endpoint,pe)
            continue
        if section(q) and kind!='pe':
            ensure(q in sections and set(domain(d))<=set(sections[q]),'Ответвление вне секции или неверная фаза '+code)
            ensure(d['domain']==('DC24' if d['phase']=='DC' else 'AC415' if d['phase']=='3L' else 'AC240'),
                   'Напряжение ответвления '+code)
            if d['phase']=='DC':
                ensure(d.get('curve')=='DC' and d.get('poles')==2,'Проверьте отключение обоих рабочих проводников DC · '+code)
        if kind=='pe':
            pe(d,tag);endpoint(d,'CASE.'+code,['CASE.'+code],'protective');continue
        if kind in ('release','premeasure'):
            if ahead(q):
                zone=q[8:]
                ensure(zone in sections and set(domain(d))<=set(sections[zone]),'Нет проводников собственного ввода '+code)
                if d.get('service'):
                    parent=duties.get(d['service'],{})
                    ensure(parent.get('class')=='entry' and parent['zone']==zone,'Контроль питается от чужого ввода '+code)
                ensure((kind=='release' and len(domain(d))==2 and domain(d)[-1]=='N' and d['domain']=='AC240')
                       or (kind=='premeasure' and domain(d)==AC and d['domain']=='AC415'),
                       'Неверный род тока для контроля до аппарата '+code)
                inp=poles('GRID.'+zone,domain(d))
            else:
                ensure(q=='IT','Условия питания контроля')
                inp=poles(bar('RELAY'),domain(d))
            if kind=='release':
                out=(path(d,'FU','fuse',tag,inp[:1],control=code+'_OK',pos=True)+tuple(inp[1:]))if q!='IT'else inp
            else:
                out=path(d,'FU','fuse',tag,inp[:3],control=code+'_OK',pos=True)
                if d.get('voltage_ref'):out=tuple(out)+(inp[-1],)
            endpoint(d,'MON.'+code,out,'control')
            if kind=='release':action(d,'mechanical',code+'.UV',d.get('service',''),'Освобождение при потере разрешения')
            continue
        ensure(not ahead(q),'Силовой отбор перед вводным аппаратом')
        src=poles(bar(q),domain(d))
        if kind in ('bus_meter','residual')and d.get('poles')==3 and not d.get('voltage_ref'):src=src[:3]
        if kind=='ups_in':
            ensure(q=='A' and len(src)==2,'Ввод внешнего источника')
            r=auto(d,src)
            transfer(d,'SELECT',r,poles('EXT.FEED',LP),poles('SERVICE',LP))
            drive=path(d,'ACTUATION','breaker','Защита приводов обхода',r,control=code+'_ACTUATION',pos=True,params=dict(poles=2,amps=6,curve='C'))
            ports.append(dict(id=code+'.ACT',kind='drive',title='Питание обоих приводов обхода',zone=q,phase=d['phase'],domain='AC240',service=code,address='ACTUATION',conductors=list(drive)))
            endpoint(d,'EXT.FEED',poles('EXT.FEED',LP),'external_input');pe(d,'PE ввода внешней системы')
        elif kind=='ups_out':
            u=poles('RETURN.SELECTED',LP)
            transfer(d,'SELECT',u,poles('EXT.RETURN',LP),poles('SERVICE',LP))
            endpoint(d,'EXT.RETURN',poles('EXT.RETURN',LP),'external_return')
            # Only actual working conductors take part in the selected single phase path.
            if d['poles']>len(u):
                spec=dict(d,poles=len(u))
                r=auto(spec,u)
                choices[-1].update(chosen=None,matched=[],unknown=[],denied=[],open='Согласовать схему использования полюсов четырёхполюсного аппарата в однофазной цепи')
                owners[code+'.CB'].update(poles=d['poles'],candidate=None,assignment=[],live_poles=len(u))
            else:r=auto(d,u)
            x=push(d,'MAIN',r,None,'Рабочий разрыв',True)
            push(d,'RESERVE',x,poles(bar('U'),LP),'Резервный разрыв',True)
            if d.get('pair_resource'):
                pair=model['resources'][d['pair_resource']]
                limits=pair['limits']
                for role in ('MAIN','RESERVE'):
                    owners[code+'.'+role].update(candidate=pair['article'],resource=pair['id'],
                      poles=limits['poles'],live_poles=len(u),amps=limits['rated_amps'],coil_v=limits['coil_v'],
                      holding_w=limits['watts'],pickup_w=limits['pull_va'],confirmed=False)
            fu=path(d,'TRIPFUSE','fuse','Защита расцепителя',u[:1],control=code+'_FUSE',pos=True)
            action(d,'mechanical',code+'.SHUNT',code+'.CB','Независимый расцепитель')
            if 'release_resource'in d:
                card=model['resources'][d['release_resource']]
                owners[code+'.CB'].update(release=card['article'],release_resource=card['id'])
                actions[-1].update(candidate=card['article'],resource=card['id'])
            ports.append(dict(id=code+'.TRIP',kind='coil',title='Цепь независимого отключения',zone='RETURN',phase='L',domain='AC240',service=code,address=code+'.SHUNT',conductors=list(fu)+[u[1]]))
            vv=path(d,'VOLT','fuse','Защита контроля напряжения',(bar('U')+'.L',),control=code+'_DETECT',pos=True,params=dict(amps=1))
            ports.append(dict(id=code+'.DETECT',kind='monitor',title='Напряжение после отключения',zone='U',phase='L',domain='AC240',service=code,address='MON.U',conductors=[vv[0],bar('U')+'.N']))
            pe(d,'PE возврата')
        elif kind in ('feeder','spare','meter','residual','bus_meter','indicator','watch','operator','thermal','alarm'):
            out=auto(d,src)
            endpoint(d,'LOAD.'+code,out,'spare'if kind=='spare'else 'load')
            if d.get('earth',True):pe(d,'PE '+tag)
        elif kind=='test_light':
            x=auto(d,src)
            y=conv(d,'SEP','isolation','Понижение и разделение',x,bar('REPAIR'),LP)
            pe(d,'Корпус первичного оборудования, изолированная вторичная сеть')
            for i in ('1','2'):ports.append(dict(id=code+'.'+i,kind='socket',title=d['title']+' '+i,zone='REPAIR',phase='L',domain='AC12',service=code,address='LOW.'+i,conductors=list(y)))
        elif kind in ('aux','isolated','cold'):
            backup=kind=='cold';regulated=kind=='aux' or (backup and d.get('output')=='DRIVES')
            dest='DRIVES'if regulated else 'IT'
            ensure(q==('B' if backup else 'U'),'Недопустимый источник оперативной ветви')
            if kind=='isolated':
                r=path(d,'ISOLATOR','switch','Разъединитель',src,control=code+'_SW',pos=True)
                r=path(d,'FU','fuse','Защита фазы',r[:1],control=code+'_FU',pos=True)+r[1:]
                if d.get('residual_resource'):r=residual_path(d,r)
                else:r=path(d,'RCD','rcd','Дифференциальная защита',r,control=code+'_RCD',pos=True)
            else:r=auto(d,src)
            if regulated:
                out=conv(d,'BOOT','acdc','Источник выбора режима',r,'SELECT.'+q,DC)
                path(d,'FSEL','fuse','Защита выбора режима',out[:1],('MODE.'+q+'.+',),control=code+'_FSEL',pos=True,params=dict(amps=2 if backup else 1))
                path(d,'FREF','return','Возврат источника выбора',out[1:],('MODE.'+q+'.0',))
            if backup:r=push(d,'AUTHORIZE',r,None,'Первый пуск по ключу')
            bus=poles('ALT.'+dest,LP);push(d,'PATH',r,bus,'Первый пуск' if backup else 'Рабочее питание',not backup)
            if not backup:
                end=conv(d,'STAGE','stabilizer'if regulated else'isolation',d['title'],bus,bar(dest),LP)
                endpoint(d,bar(dest),end,'drive' if regulated else 'isolated')
                if regulated:
                    owners[code+'.STAGE']['out_domain']='AC240'
                    if d.get('regulator_resource'):
                        from .panel_condition import regulator
                        card=regulator(d,model['resources'])
                        owners[code+'.STAGE'].update(candidate=card['article'],resource=card['id'],
                            rating=card['title'],idle_w=card['limits']['watts'])
                else:owners[code+'.STAGE']['out_domain']='AC220IT'
        elif kind=='emergency':
            xx=auto(d,src)
            sec=conv(d,'PS','acdc',d['title'],xx,'ENERGY.'+q,DC)
            owners[code+'.PS']['out_domain']='DC24'
            if d.get('source_option'):
                card=model['resources'][d['source_option']]
                owners[code+'.PS'].update(candidate=card['article'],resource=card['id'],
                        output_a=card['limits']['ampacity'],watts=card['limits']['watts'],confirmed=False)
            downstream=dict(d,domain='DC24')
            path(downstream,'OR','diode','Развязка',sec[:1],('BUFFER.+',),params={'directed':True})
            path(downstream,'RETURN','return','Общий полюс накопителя',sec[1:],('BUFFER.0',))
        elif kind in ('converter','transform','charger'):
            output=d['output']
            ensure(output in ZONES,'Неизвестный класс питания')
            if kind=='transform':
                if d.get('cutoff'):
                    line=auto(d,src)
                    y=push(d,'OUTPUT',line,poles(bar(output),LP),'Отсечка разделённой сети',True)
                elif output=='IND':
                    line=auto(d,src)
                    front=path(d,'INDICATORS','fuse','Защита индикации',line[:1],poles(bar(output),LP)[:1],control=code+'_FUSE',pos=True,params=dict(amps=1))
                    y=front+path(d,'REFERENCE','return','Второй рабочий проводник',line[1:],poles(bar(output),LP)[1:])
                else:y=auto(d,src,poles(bar(output),LP))
            else:
                preset=path(d,'INPROT','fuse','Входная защита передачи сигналов',src[:1],control=code+'_FUSE',pos=True,params=dict(amps=4))+src[1:]if output=='COMM' else src
                first=path(d,'LIMIT','limiter',tag,preset[:1],control=code+'_OK',pos=True,params=dict(ohm=100))
                path(d,'RUN','shunt','Шунт после пуска',preset[:1],first,control=code+'_BYPASS',pos=True)
                r=first+preset[1:]
                y=conv(d,'REG','acdc',d['title'],r,bar(output),DC)
            endpoint(d,bar(output),y,'secondary')
        else:raise ValueError('Не выбрано семейство '+kind)
    if groups['emergency']:
        d=sorted(groups['emergency'],key=lambda x:x['zone'])[0]
        ensure(len(groups['emergency'])==2 and {x['zone']for x in groups['emergency']}=={'A','B'},'Обе секции должны питать резерв')
        # The source rating belongs to the upstream rectifier only.
        d=dict(d,domain='DC24',rating='')
        cfg=capacity_choice.get('capacity') if capacity_choice else d.get('capacity')
        cc=equipment(d,'STORE','storage','Резерв энергии',capacity=cfg,selection=capacity_choice)
        action(d,'source',cc,'BUFFER','Питание при отказе обоих каналов',output=list(poles('BUFFER',DC)))
        y=conv(d,'REG','regulated','Регулятор накопителя',poles('BUFFER',DC),'REGULATED',DC)
        output=owners[d['id']+'.REG']
        output['out_domain']='DC24'
        target=(capacity_choice or {}).get('output')
        matches=[q for q in model.get('resources',{}).values() if q.get('category')=='reserve_regulator'
                 and (not target or q.get('article')==target)]
        if target:ensure(len(matches)==1,'Проверьте карточку регулятора накопителя')
        if len(matches)==1:
            reg=matches[0]
            limits=reg['limits']
            output.update(candidate=reg.get('article'),resource=reg['id'],confirmed=False,
                          output_a=limits['ampacity'],watts=limits.get('watts'),
                          rating=f"{limits['nominal']:g} В DC, {limits['ampacity']:g} А")
        path(d,'FINAL','fuse','Защита оперативной цепи',y[:1],poles(bar('EPO'),DC)[:1],control='BUFFER_FUSE',pos=True)
        path(d,'ZERO','return','Обратный полюс',y[1:],poles(bar('EPO'),DC)[1:])
    for d in duties.values():
        if not d.get('rcd') or d['rcd']=='NONE':continue
        k=d['id']+'.RCD' if d['id']+'.RCD'in owners else d['id']+'.CB'
        ensure(k in owners,'Не назначена местная дифференциальная защита '+d['id'])
        sensor=equipment(d,'DIFF','rcd_sensor','Контроль суммы рабочих токов',source=k,rcd=d['rcd'],integrated=k.endswith('.CB'),poles=d['poles'])
        action(d,'monitor',sensor,k,'Местное отключение '+str(d['rcd']))
    from .panel_inputgroups import auxiliaries
    auxiliaries(model,owners)
    from .panel_functional import check_emission
    return check_emission(dict(devices=devices,arcs=arcs,actions=actions,ports=ports,choices=choices,
                               default=default,gatechecks=[],banks=banks))
def live_network(b,command=None,forced=None):
    state={**b['default'],**(command or {})}
    forced=forced or {}
    g=nx.MultiDiGraph()
    for a in b['arcs']:
        x,y=a['left'],a['right']
        g.add_nodes_from((x,y))
        if forced.get(a['id'],a['gate'] is None or state[a['gate']]==a['when']):
            g.add_edge(x,y,key=a['id'])
            if a['kind']!='diode':g.add_edge(y,x,key=a['id'])
    return g
def linked(g,a,b):return a in g and b in g and nx.has_path(g,a,b)
def check_buses(model,b):
    if not b['devices']:return []
    code=next((q['id']for q in model['duties'].values()if q['class']=='tie'),None)
    if code is None:
        entries=sorted((q for q in model['duties'].values()if q['class']=='entry'),key=lambda x:x['zone'])
        rows=[]
        # The absence of a section link is an electrical requirement, including N.
        from .panel_mechanisms import source_states
        for bits in ([(True,)*len(entries)] if model.get('operating_scope') else source_states(len(entries))):
            state={x['id']+'_CB':bit for bit,x in zip(bits,entries)}
            g=live_network(b,state)
            for item,closed in zip(entries,bits):
                z=item['zone'];pins=domain(item)
                src=poles('GRID.'+z,pins);dst=poles(bar(z),pins)
                got=[linked(g,s,t)for s,t in zip(src,dst)]
                pe=linked(g,'PE','GRID.'+z+'.PE') and not any(linked(g,'PE',s)for s in src+dst)
                foreign=[t for other in entries if other!=item for t in poles(bar(other['zone']),domain(other))]
                mixed=any(linked(g,p,t) for p in dst for t in [*foreign,*dst] if p!=t)
                rows.append(dict(entry=item['id'],state=state,expected=closed,actual=got,PE=pe,
                                 cross=mixed,passed=got==[closed]*len(pins)and pe and not mixed))
        return rows
    cb=[a for a in b['arcs']if a['service']==code and a['kind']=='breaker']
    km=[a for a in b['arcs']if a['service']==code and a['kind']=='contactor']
    ensure(len(cb)==len(km)==4,'Проверка фактического количества полюсов')
    rows=[]
    def pair(g):
        return sum(1<<j for j,t in enumerate(AC) if linked(g,bar('A')+'.'+t,bar('B')+'.'+t))
    baseline=live_network(b)
    cross=[(a,b1)for a in AC for b1 in AC if a!=b1 and linked(baseline,bar('A')+'.'+a,bar('A')+'.'+b1)]
    ensure(not cross,'Замыкание разных фаз')
    if model.get('operating_scope'):
        # No forced poles. Both feeders run, and the tie stays open.
        def conducting(row):
            return sum(1<<i for i,a in enumerate(row)
                       if a['gate'] is None or b['default'][a['gate']]==a['when'])
        left,right=conducting(cb),conducting(km)
        actual=pair(baseline)
        pe_ok=all(linked(baseline,'PE','GRID.'+q+'.PE') and not any(
            linked(baseline,'PE',bar(q)+'.'+v) for v in AC) for q in ('A','B'))
        crossed=any(linked(baseline,bar('A')+'.'+a,bar('B')+'.'+b1)for a in AC for b1 in AC)
        return [dict(breaker=left,contactor=right,closed=actual,expected=0,neutral=bool(actual&8),
                     PE=pe_ok,parallel_risk=bool(actual&7),mismatch=left not in (0,15) or right not in (0,15),
                     passed=not crossed and pe_ok and not(left & right) and left in (0,15) and right in (0,15))]
    for left,right in product(range(16),repeat=2):
        overrides={a['id']:bool(m&(1<<i))for row,m in ((cb,left),(km,right))for i,a in enumerate(row)}
        graph=live_network(b,forced=overrides)
        actual=pair(graph)
        cross_phase=any(linked(graph,bar('A')+'.'+a,bar('B')+'.'+b1)for a in AC for b1 in AC if a!=b1)
        pe_ok=all(linked(graph,'PE','GRID.'+q+'.PE') and not any(linked(graph,'PE',bar(q)+'.'+v)for v in AC)for q in ('A','B'))
        rows.append(dict(breaker=left,contactor=right,closed=actual,expected=left&right,neutral=bool(actual&8),PE=pe_ok,
            parallel_risk=bool(actual&7),mismatch=left not in (0,15)or right not in (0,15),passed=actual==(left&right)and pe_ok and not cross_phase))
    return rows
