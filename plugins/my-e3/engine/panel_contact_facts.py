"""Switch roles, provenance and selectable catalogue profiles. No generated wiring here."""
from .common import fields,string,number,ensure,integer

FINDER='https://cdn.findernet.com/app/uploads/S55EN.pdf'
EDITION='Finder 55 · IX-2026 · с. 4, 7, 14, 16'
MIRROR={'no':'nc','nc':'no','co':'co'}
DEFAULT_FAMILIES=('finder55','finder39','finder48','finder7s')


def contact_catalog(families):
    """Selectable product data. A catalogue never asserts installation or approval."""
    import json
    from pathlib import Path
    if 'finder55' in families:
        yield from finder55()
    if not set(families)-{'finder55'}:
        return
    path=Path(__file__).resolve().parents[1]/'resources'/'catalogues'/'contact-families.json'
    lib=json.loads(path.read_text(encoding='utf-8'))
    ensure(lib['format']=='relay-admission/1','Редакция библиотеки реле')
    seen=set()
    for c in lib['cards']:
        ident=c['code']
        if c['family'] not in families:continue
        ensure(c['family'] in DEFAULT_FAMILIES and ident not in seen and c['article'] not in seen,'Дубль карточки '+ident)
        seen.update((ident,c['article']))
        pins=c['coil']+[p for group in c['groups'] for p in group if p]
        ensure(len(set(pins))==len(pins) and all(len(g)==3 and g[0] and any(g[1:]) for g in c['groups']),
               'Повтор или пропуск вывода '+ident)
        ensure(c['minimum']<=c['voltage']<=c['maximum'] and c['voltage']>0 and
               all(0<c[k] for k in ('ma','mm','make','release','winding_va')),'Параметры реле '+ident)
        yield dict(c,verified=False,basis=c['source_version']+' · '+c['url'],assumed_nominal=True,device_mm=c['mm'])



def finder55():
    # 55.32 deliberately uses the outer pairs (11 and 41).
    # All are proposed combinations. Standard operation times are not bounds.
    for count,banks,foot,mm,delay in [
            (2,(1,4),'94.82',23,10),(3,(1,2,3),'94.73',30,9),(4,(1,2,3,4),'94.84.2',27,9)]:
        sku='55.3'+str(count)+'.8.240.0000'
        positions=[[str(10*x+j) for j in (1,2,4)] for x in banks]
        yield dict(code='F55_'+str(count)+'AC',article=sku,voltage=240,groups=positions,coil=['A1','A2'],
            mm=mm,device_mm=20.7,socket=foot,ma=5.3,make=delay,release=5,minimum=192,maximum=264,
            basis=EDITION+' · '+FINDER,verified=False,family='finder55',url=FINDER,assumed_nominal=True,
            winding_va=1.5,contact_min_mw=300,contact_min_v=5,contact_min_ma=5,
            rating_230vac_ac15_va=350 if count==4 else 500,source_version=EDITION,
            limits_scope='50 Гц. Ток при номинальном напряжении. Ширина с указанным основанием. Время срабатывания типовое.')


def enrich(stock,options):
    # 55.34.8.012 and 55.34.8.240 fit the same socket. This shares only
    # the mounting pitch, never the winding, operating limits or timing.
    if 'finder55' in options.get('relay_series',()):
        for item in stock.values():
            if (item.get('article')=='55.34.8.012.0000' and item.get('voltage')==12
                and item.get('groups')==[[str(10*i+j) for j in (1,2,4)] for i in range(1,5)]
                and item.get('socket') in (None,'94.84.2')):
                item.update(socket='94.84.2',device_mm=item.get('device_mm',item.get('mm')),
                            mm=max(27,item.get('mm') or 0),
                            catalogue_basis='Finder 55.34 · 94.84.2 · 27 мм · '+FINDER+'#page=14')
    for extra in contact_catalog(options.get('relay_series',[])):
        existing=next((k for k,c in stock.items() if c['article']==extra['article']),None)
        if existing:
            # One SKU, one policy key. Never replace user limits or narrower bounds.
            current=stock[existing]
            ensure(current['groups']==extra['groups'] and current['voltage']==extra['voltage'],
                   'Для того же артикула задано другое назначение групп или катушки')
            stock[existing]={**extra,**current,'socket':extra['socket'],'mm':max(extra['mm'],current.get('mm') or 0),
                             'catalogue_basis':extra['basis']}
        else:
            ensure(extra['code'] not in stock,'Конфликт имён карточек')
            stock[extra['code']]=extra


def capacity(form):
    return {(MIRROR[k] if form['sense']=='released' else k):n for k,n in form['counts'].items()}


def validate(form,signal):
    fields(form,('sense','counts','source'),('article','card','blocks','url'))
    fields(form['counts'],(),('no','nc','co'))
    ensure(form['counts'] and form['sense'] in ('actuated','released'),'Физическое исполнение и полярность')
    string(form['source'],500)
    for k in ('article','card'):
        if k in form:string(form[k],120)
    for v in form['counts'].values():integer(v,1,128)
    if 'blocks' in form:
        from collections import Counter
        ensure(form.get('article') and form.get('url') and string(form['url'],600).startswith('https://'),
               'Для групп нужен источник и артикул')
        rows=form['blocks']
        ensure(type(rows)is list and 0<len(rows)<=128,'Нужен список исполнений групп')
        observed=Counter()
        taken=set()
        for row in rows:
            fields(row,('common',),('no','nc','section'))
            ensure('no' in row or 'nc' in row,'Укажите группу')
            kind='co' if 'no' in row and 'nc' in row else 'nc' if 'nc'in row else 'no'
            observed[kind]+=1
            if 'section'in row:string(row['section'],32)
            for k,v in row.items():
                if k=='section':continue
                string(v,40)
                token=pin_label(row,k)
                ensure(v.strip()==v and token not in taken,'Неоднозначный вывод')
                taken.add(token)
        ensure(dict(observed)==form['counts'],'Описание выводов не совпадает с физическими группами')
    ensure(capacity(form)==signal.get('contact_capacity') and not signal.get('contact_resource'),
           'Физический состав меняет заявленное число групп или их полярность')


def pin_label(block,k):
    if k not in block:return None
    return (block['section']+':' if block.get('section') else '')+block[k]


def slots(form):
    result=[]
    for i,block in enumerate(form['blocks'],1):
        a,b=pin_label(block,'nc'),pin_label(block,'no')
        if form['sense']=='released':a,b=b,a
        result.append(dict(number=i,kind='co' if a and b else 'nc' if a else 'no',
                           pins=[pin_label(block,'common'),a,b]))
    return result


def released(card):
    """Factory terminals are relative to the mechanism. OPEN can observe release."""
    r=card.get('require',{})
    return card.get('category')=='feedback' and (('mount' in r and r.get('kind')=='open') or
        (r.get('kind') in ('main_open','reserve_open') and r.get('model')==card.get('article') and 'model' in r))


def form_for(m,signal):
    q=m['inputs'].get(signal,{})
    declared=q.get('contact_form')
    if declared:return declared
    card=m.get('resources',{}).get(q.get('contact_resource'))
    if not card or not card.get('contact_sets'):return {}
    from collections import Counter
    types=Counter(('co' if a.get('no') and a.get('nc') else 'no' if a.get('no') else 'nc')
                  for a in card['contact_sets'])
    reverse=released(card)
    return dict(counts=dict(types),sense='released' if reverse else 'actuated',
                source=card['source'],article=card.get('article'),card=card['id'])


def primary_faces(model,mechanisms,wires,pickups):
    """Retain the factory throw on every emitted leg, independently of signal polarity.

    Slot pins are arranged for allocation in signal order. Never propagate the
    primary inversion through a repeater, whose coil already follows the signal.
    """
    primary={}
    for v in mechanisms:
        form=form_for(model,v['signal'])
        if not form:continue
        reverse=form['sense']=='released'
        primary[v['owner']]=reverse
        v['sense']=form['sense']
        v['factory_capacity']=v['available'] if v.get('extension') else form['counts']
        for slot in v['slots']:
            p=slot.get('pins')
            slot['factory_kind']=MIRROR[slot['kind']] if reverse else slot['kind']
            slot['factory_pins']=[p[0],p[2],p[1]] if p and reverse else p
    for leg in wires:
        if leg['owner'] in primary:
            reverse=primary[leg['owner']]
            leg['released_input']=reverse
            leg['mechanical']=MIRROR[leg['kind']] if reverse else leg['kind']
    for leg in pickups:
        if leg['id'] in primary:
            reverse=primary[leg['id']]
            leg['released_input']=reverse
            leg['mechanical']=MIRROR[leg['gate']] if reverse else leg['gate']


def duty(spec):
    """Limits are explicitly bound to a contact and one duty, not a coil rating."""
    fields(spec,('article','domain','category','min_v','max_v','continuous_ma','make_ma','break_ma','source'),
           ('min_ma','min_mw','url'))
    for k in ('article','category','source'):string(spec[k],560)
    if 'url'in spec:
        string(spec['url'],600)
        ensure(spec['url'].startswith('https://'),'Укажите ссылку изготовителя')
    from .panel_rules import VOLTAGES
    domain=spec['domain']
    ensure(domain in VOLTAGES and domain!='DRY','Нужен домен коммутируемой нагрузки')
    allowed=('DC13','DC14') if domain.startswith('DC') else ('AC14','AC15')
    ensure(spec['category'] in allowed,'Укажите категорию управления электромагнитной нагрузкой для данного рода тока')
    number(spec['min_v'],0,10**5)
    number(spec['max_v'],max(0.01,spec['min_v']),10**5)
    for k in ('continuous_ma','make_ma','break_ma','min_ma','min_mw'):
        if k in spec:number(spec[k],0 if k.startswith('min') else .000001,10**8)
    ensure(spec.get('min_ma',0)<=spec['continuous_ma'],'Минимальная нагрузка выше предела')


def add_form(modules,name,spec):
    found=[m['inputs'][name]for m in modules if name in m.get('inputs',{})]
    ensure(found,'Неизвестный вход '+name)
    for sig in found:
        ensure(not sig.get('contact_form') and sig.get('state')!='verified','Существующая полярность требует пересмотра основания')
        validate(spec,sig)
        sig['contact_form']=spec


def add_rating(resources,name,spec):
    src=resources.get(name)
    ensure(src and src.get('article') and not src.get('verified') and
           (src.get('contact_sets') or src['category']=='ac_contact'),'Нужна точная карточка группы')
    duty(spec)
    ensure(spec['article']==src['article'],'Расхождение артикулов исполнительного контакта')
    current=src.setdefault('contact_ratings',[])
    ensure(not any(x['domain']==spec['domain']for x in current),'Характеристика этого домена уже введена')
    current.append(spec)
