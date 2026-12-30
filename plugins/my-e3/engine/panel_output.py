"""Joint catalog choice for a pair of normally-open disconnects and their DC bus.

No wires, contact addresses or test verdicts are accepted. All quantities
are inferred from the service roles. The power envelope is deliberately
conservative: both coils at their pull-in rating, with no diversity.
"""
from .common import ensure, fields, integer, number, symbol, string


def check(duty, pair, supply):
    for card,kind in ((pair,'output_pair'), (supply,'source_option')):
        ensure(card and card['category']==kind and card.get('article') and
               card.get('url','').startswith('https://') and card.get('source') and
               set(card['refs']) & set(duty['refs']), 'Нет паспорта или основания выбора '+kind)
    v=pair['limits']
    r=pair['require']
    fields(r,('duty','groups','dc','coil_v'))
    fields(v,('watts','pull_va','make_ms','open_ms','low_v','high_v','rated_amps','poles','coil_v','dc'))
    ensure(duty['class']=='ups_out' and r['duty']==duty['id'] and r['groups']==2
           and v['poles']>=duty['poles'] and v['rated_amps']>=duty['amps']
           and r['dc'] is True and v['dc'] is True and v['coil_v']==r['coil_v']==24,
           'Сверьте ток, число полюсов и катушки выходных аппаратов')
    for key in ('watts','pull_va','low_v','high_v'):number(v[key],.001,1e6)
    for key in ('make_ms','open_ms'):integer(v[key],1,10**6)
    ensure(v['pull_va']>=v['watts'] and v['low_v']<=24<=v['high_v'],'Противоречие в данных катушек')
    z=supply['limits']
    fields(z,('model','nominal','range','ampacity','watts','low_v','high_v','frequency'))
    for key in ('ampacity','watts','range','high_v','low_v'):number(z[key],.01,1e6)
    ensure(supply['require'].get('dc') is True and z['nominal']==24 and z['range']>=24
           and z['frequency']==50 and z['low_v']<=240<=z['high_v'], 'Питание источника или тип выхода')


def assign(mods, resources, duty, plan):
    fields(plan,('pair','supply','previous_w','previous_a','bank','count','source','url'))
    for key in ('pair','supply','bank'):symbol(plan[key])
    pair,ps,bank=[resources.get(plan[k]) for k in ('pair','supply','bank')]
    ensure(duty and 'pair_resource' not in duty,'Назначение или повтор подбора выходной пары')
    check(duty,pair,ps)
    measures={a['id']:a['values'] for m in mods for a in m.get('measures',[])}
    buf=measures.get('BUFFER',{})
    inputs=[a for m in mods for a in m.get('duties',[]) if a['class']=='emergency']
    ensure(buf and len(inputs)==2 and {d['zone'] for d in inputs}=={'A','B'}
           and all('source_option' not in d and set(d['refs']) & set(ps['refs']) for d in inputs)
           and plan['previous_w']==buf['KM_W'] and buf['V']==24 and
           plan['previous_a']==buf['PS_CHARGE'],'Проверьте прежнюю нагрузку и источники обеих секций')
    n=plan['count']
    integer(n,2,8)
    string(plan['source'],360)
    string(plan['url'],520)
    ensure(bank and bank['category']=='buffer_bank' and n>bank.get('parallel',{}).get('count',1)
           and not bank.get('verified'),'Сверьте тип накопителя и предыдущий состав')
    installed=ps['limits']
    for d in inputs:
        # Leave the input branch breaker and the AC phase untouched.
        d.update(source_option=ps['id'],rating=f"24 В DC, {installed['ampacity']:g} А")
    v=pair['limits']
    duration={}
    for card in resources.values():
        if card['category']!='switch_response' or card['require'].get('duty')!=duty['id']:continue
        k=card['require']['kind']
        if k not in ('main','reserve'):continue
        ensure(k not in duration and not card.get('verified') and not card.get('article')
               and card['limits']['dc'] is True and card['limits']['coil_v']==24,
               'Проверьте исходную модель срабатывания и напряжение')
        duration[k]=card['id']
        # Keep any slower design assumptions in the closed-loop test.
        for ms in ('make_ms','open_ms'):
            card['limits'][ms]=max(card['limits'][ms],v[ms])
        card.update(article=pair['article'],url=pair['url'],
                    source='Верхняя оценка от выдачи команды. Учтены время аппарата и прежняя оценка цепи, '
                           'взят больший интервал. Проверить суммарную задержку на изделии.')
    ensure(set(duration)=={'main','reserve'},'Должны быть две разные команды и два аппарата')
    duty.update(pair_resource=pair['id'], rating=f"2 × {pair['article']} · AC-1 {v['rated_amps']:g} А")
    ensure(2*v['pull_va']>=buf['KM_W'],'Снижать прежнюю оценку нельзя')
    buf.update(I_RATED=installed['ampacity'],KM_W=2*v['pull_va'])
    from .panel_reserve import parallel
    bank.pop('parallel',None)
    parallel(mods,bank,dict(count=n,previous_a=plan['previous_a'],
             charging_a=round(n*bank['limits']['current'],8),source=plan['source'],url=plan['url']))


def configured(m):
    duties=list(m['duties'].values())
    outputs=[x for x in duties if x.get('pair_resource')]
    sources=[x for x in duties if x.get('source_option')]
    if not outputs and not sources:return None
    ensure(len(outputs)==1 and len(sources)==2 and {q['zone'] for q in sources}=={'A','B'}
        and all(q['class']=='emergency' for q in sources) and len({q['source_option'] for q in sources})==1,
        'Нужны два источника одного исполнения и одна выходная пара')
    duty=outputs[0]
    cards=m['resources']
    pair,ps=cards.get(duty['pair_resource']),cards.get(sources[0]['source_option'])
    check(duty,pair,ps)
    load=m['measures']['BUFFER']['values']
    ensure(load['KM_W']>=2*pair['limits']['pull_va'] and load['I_RATED']==ps['limits']['ampacity'],
           'Нагрузка пары или предел источника расходятся с расчётом')
    seen=set()
    for name,row in m['inputs'].items():
        role=row.get('observe')
        if role not in ('main_open','reserve_open') or row.get('sensing')!=duty['id']:continue
        card=cards.get(row.get('contact_resource'))
        if not card:continue
        ensure(row['kind']=='feedback' and role not in seen and card.get('article')==pair['article']
               and card['require'].get('duty')==duty['id'] and card['require'].get('kind')==role
               and len(card.get('contact_sets',[]))==1 and set(card['contact_sets'][0])=={'common','nc'},
               'Нужна собственная НЗ группа отключённого аппарата '+name)
        seen.add(role)
    return pair,ps
