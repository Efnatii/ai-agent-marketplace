"""Package unchanged pixels from actual desktop captures in a private, standalone viewer."""
from __future__ import annotations
import base64,collections,hashlib,json,re,struct,sys,html
from pathlib import Path
p=Path(__file__).resolve().parents[1]
desk=p/'work/desktop-plugin'
out=p/'artifacts'
def load(f):return json.loads(f.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(f):return sha(f.read_bytes())
def compact(x):return json.dumps(x,separators=(',',':'),ensure_ascii=False)
sceneNames={
 'four':('Среды','Четыре языка'),'presentation':('Результат','Report и RAW'),'mixed':('Результат','Смешанные строки'),
 'formats':('Результат','Синтаксис'),'images':('Изображения','Два изображения'),'image-text':('Изображения','Текст с изображением'),
 'no-output':('Среды','Без печати'),'long':('Результат','Длинные поля'),'follow':('Фон','Запуск, ожидание, чтение'),
 'pages':('Фон','Шесть страниц'),'groups':('Code Mode','Три пакета'),'dense':('Code Mode','84 операции'),
 'error':('Ошибки','Частичный отказ'),'exit':('Ошибки','Пустой stderr'),'retry':('Ошибки','Повтор'),
 'timeout':('Ошибки','Отдельный таймаут'),'timeout-group':('Ошибки','Таймаут в пакете'),
 'absent':('Ошибки','Отдельный неверный ID'),'absent-group':('Ошибки','Неверный ID в пакете'),
 'cancel':('Фон','Запрос отмены'),'prefs':('Настройки','Параметры Native'),'code-mode':('Code Mode','Панель ячейки'),
 'opening':('Code Mode','Четыре языка и фон'),'opening-error':('Ошибки','Ошибка Node.js и фон')}
def desc(op):
    spec=op.get('arguments')or{}
    value=op.get('result')or{}
    detail=value.get('structuredContent') or {}
    chunks=value.get('content') or []
    texts=[r['text']for r in chunks if r.get('type')=='text']
    fields=spec.keys() if isinstance(spec,dict)else []
    raw=spec.get('code')if isinstance(spec,dict) else None
    return dict(name=spec.get('title',op.get('tool')) if isinstance(spec,dict) else op['tool'],
       method=op['server']+'.'+op['tool'],status=op['status'],time=op.get('durationMs'),
       requested=spec.get('output_format','по умолчанию')if isinstance(spec,dict)else None,
       fields=list(fields),parts=[b.get('type') for b in chunks],textBytes=sum(len(s.encode())for s in texts),
       structured=list(detail) if isinstance(detail,dict) else [],
       sourceHash=sha(raw.encode()) if raw else '',ref=sha(op['id'].encode())[:10])
def extra(tag):
    special={'first':'Изображение 1','second':'Изображение 2','back':'Вернуться к выдаче','row-again':'Закрытая строка'}
    if tag in special:return special[tag]
    m=re.fullmatch(r'(section|middle|open|page|read)-(\d+)',tag)
    if not m:return
    return {'section':'Раздел','middle':'Середина поля','open':'Раскрытое поле','page':'Страница','read':'Дочитать'}[m[1]]+' '+str(int(m[2])+1)
def title_of(tab,default):
    active=next((k for k in tab.get('tabs',[]) if k['selected']),None)
    if active:return active['label'].replace('Код Code Mode · ','Ячейка · ')
    return default
def build(nums,tag,*,previous_release=False):
    assert __debug__ and tag.isalnum()
    out.mkdir(exist_ok=True)
    identity=digest(p/'inventory.json')
    origin=identity
    if previous_release:
        origin=digest(p/'evidence/inventory-107.json')
        assert origin=='918377d9299439cfc58fb42fa96910258e478557624fa3c545e97302b43ae599' and origin!=identity
    version=load(p/'plugins/native-code-mode/plugin.json')['version']
    pack=dict(version=version,inventory=identity,groups=[],proof=[],text={},photos={})
    catalogue=collections.OrderedDict()
    for c in sceneNames.values():catalogue[c[0]]=[]
    seen=set()
    for n in nums:
        folder=desk/f'frames-{n}'
        checker=desk/f'guard-{n}.json'
        receipt=load(checker)
        assert receipt['accepted'] and receipt['signed'] and receipt['loader'] and not receipt['testFocused']
        assert receipt['currentDesktopPreserved'] and receipt['desktopsMatch'] and receipt['returned'] and receipt['inventory']==identity
        renderer=folder/'renderer.json'
        frames=load(renderer)
        assert frames['pid']==receipt['app'] and not frames.get('error')
        actor=dict(case=n,width=receipt['width'],guard=digest(checker),dom=digest(renderer),app=frames['app'],id=frames['pid'],engine=frames['profile'])
        pack['proof'].append(actor)
        for sc in frames['scenes']:
            name=sc['name']
            if receipt['motion'] and (name!='dense' or name in seen):continue
            category,title=sceneNames[name]
            if sc.get('history'):
                category='История'
                catalogue.setdefault(category,[])
            seen.add(name)
            if receipt['width']<1150:title+=' · '+str(receipt['width'])+' px'
            assert receipt['historyCheck'][name]['intact']
            source=(desk/sc['source']).resolve(strict=True)
            assert source.is_relative_to(desk/'audit')
            data=load(source)
            assert data['archive']==origin and data['thread']==sc['thread']
            operations=[desc(o) for o in data['ops']if o['type']=='mcpToolCall']
            scenario=dict(name=name,title=title,run=n,stamp=digest(source),ops=operations,items=[])
            def shot(id,label,crop=None,tab=None,variant=None):
                path=folder/(id+'.png')
                buf=path.read_bytes()
                assert buf.startswith(b'\x89PNG\r\n\x1a\n')
                w,h=struct.unpack('>II',buf[16:24])
                clip=(crop or {}).get('clip')
                if clip:assert 0<=clip['x']<w and 0<=clip['y']<h and clip['width']+clip['x']<=w and clip['height']+clip['y']<=h
                key=sha(buf)
                pack['photos'].setdefault(key,base64.b64encode(buf).decode())
                item=dict(id=f'{n}/{id}',label=label,picture=key,clip=clip,screen=[w,h],variant=variant or 'Вкладка',
                    captions=[v['name'] for v in (tab or {}).get('fields',[])],actions=[])
                if variant:tab['actions'].append(item)
                else:scenario['items'].append(item)
                return item
            if name=='media-view107':
                review=sc['review']
                proof=load(p/'evidence/desktop-images-108.json')
                assert proof['after']['trace']==actor['dom'] and proof['after']['guard']==actor['guard']
                for e,ref,ch in zip(review['switches'],proof['opened'],'ба',strict=True):
                    assert e['clicked'] and e['location']['unobstructed']
                    assert e['selected']['name']==ref['name'] and ref['original'] in e['after']['hashes']
                    item=shot(sc['prefix']+'-thumbnail-'+ch,ref['name'])
                    item['variant']='В журнале'
                    opened=shot(sc['prefix']+'-source-'+ch,ref['name'],tab=item,variant='Открыто в Codex')
                    assert item['picture']==ref['png']['thumbnail'] and opened['picture']==ref['png']['source']
            elif sc.get('history'):
                history=sc['history']
                assert len(history['rows']['titles'])==len(operations)-1
                states=history['states']
                assert states
                base=sc['prefix']+'-history'
                head=shot(base,'Свёрнутые строки')
                head['variant']='Общий вид'
                for j in sorted({0,len(states)//2,len(states)-1}):
                    pair=states[j]
                    action=pair['label']
                    assert pair['clicked']==pair['closed']==action and pair['before']==pair['during']
                    assert pair['details']['frames']==pair['after']['frames']==1
                    assert pair['details']['bytes']>pair['after']['bytes']
                    item=shot(base+'-detail-'+str(j),action)
                    item['variant']='Открыт отчёт'
                    shot(base+'-return-'+str(j),action,tab=item,variant='Снова свёрнуто')
            elif sc.get('nonWidget'):
                for suffix,label in [('row','В ленте'),('expanded','Список вызовов'),('detail','Ответ клиента')]:
                    shot(sc['prefix']+'-'+suffix,label)
            elif not sc['tabs']:
                shot(sc['prefix']+'-window',title_of(sc['initial'],title),sc['crop'],sc['initial'])
            else:
                for tab in sc['tabs']:
                    nameOfTab=title_of(tab,'Карточка')
                    item=shot(tab['file'],nameOfTab,tab.get('crop'),tab)
                    actions=sorted(folder.glob(tab['file']+'-*.png'))
                    for f in actions:
                        label=extra(f.stem[len(tab['file'])+1:])
                        if label:shot(f.stem,nameOfTab,tab=item,variant=label)
                scenario['items'].sort(key=lambda row:row['label'].startswith('Ячейка · '))
            assert scenario['items']
            catalogue[category].append(scenario)
    assert seen==set(sceneNames),set(sceneNames)-seen
    pack['groups']=[dict(category=k,scenes=v) for k,v in catalogue.items()]
    skill=p/'plugins/native-code-mode/skills/native-execution'
    for title,filename in [('Inline запуск кода','SKILL.md'),('Языковые сеансы','references/runtimes.md'),
         ('Данные и библиотеки','references/outputs-and-packages.md'),('Части и страницы','references/pages.md'),
         ('Оформление','references/presentation.md'),('Правила для AGENTS.md','references/agents-fragment.md')]:
        pack['text'][title]=(skill/filename).read_text('utf-8-sig')
    script=compact(pack).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    template=(p/'tools/report-view.html').read_text('utf8')
    assert template.count('%%CAPTURES%%')==1
    htmlpath=out/'Native-Codex-App.html'
    if htmlpath.is_file():
        old=digest(htmlpath)
        backup=p/'work'/('gallery-'+old[:12]+'.html')
        if not backup.exists():backup.write_bytes(htmlpath.read_bytes())
        assert digest(backup)==old
    temp=htmlpath.with_suffix('.next')
    temp.write_text(template.replace('%%CAPTURES%%',script),'utf8',newline='\n')
    temp.replace(htmlpath)
    allrows=[sc for g in pack['groups']for sc in g['scenes']]
    tabs=[k for sc in allrows for k in sc['items']]
    shots=[v for t in tabs for v in [t,*t['actions']]]
    proof=dict(version=version,engine=pack['proof'][0]['engine'],inventory=identity,sourceInventory=origin,runs=pack['proof'],
        families=sorted(seen),screens=len(shots),tabs=len(tabs),distinct=len(pack['photos']),sections=len(pack['text']),
        file=digest(htmlpath),bytes=htmlpath.stat().st_size,
        links=[dict(case=z['id'],sha=z['picture'],title=z['label'],state=z['variant'])for z in shots])
    (p/'evidence'/('gallery-'+tag+'.json')).write_text(json.dumps(proof,indent=2,ensure_ascii=False),'utf8')
    print(len(seen),'вариантов',len(tabs),'вкладок',len(shots),'состояний',len(pack['photos']),'кадров',htmlpath.stat().st_size,'байт')
if __name__=='__main__':build(list(map(int,sys.argv[2:])),sys.argv[1])
