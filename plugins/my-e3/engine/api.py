"""Curated tool surface. Only intents, immutable revisions and build requests are writable."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import sys

import setup_engine
from . import VERSION,FORMAT,examples,library,equipment,atlas
from .common import ensure,fields,integer,number,string,projects as listing,home,ROOT

NAME=dict(type='string',minLength=1,maxLength=78,description='Имя проекта без каталога, можно с .my_e3.')
STR=dict(type='string',minLength=1,maxLength=1500)
INT=dict(type='integer',minimum=1)
INDEX=dict(type='integer',minimum=0)
BOOL=dict(type='boolean')
MAP=dict(type='object')
LIST=dict(type='array',items=MAP,minItems=1)
NAMES=dict(type='array',items=STR,minItems=1)
BASE={'name':NAME}
RUN={**BASE,'build_id':INT}
READ={**RUN,'token':STR}
CIRCUIT={**READ,'variant':STR}
PAGE={'offset':INDEX,'limit':INT}
EXTRA={**BASE,'parent':INT,'note':STR}
EXAMPLES=('system','two','module','consumer','library','margin','selector','apparatus','devices')
def enum(*v):
    return dict(type='string',enum=list(v))
def obj(attrs,need=()):
    return dict(type='object',properties=attrs,additionalProperties=False,required=list(need))
PARENTS=dict(type='array',items=obj({'name':NAME,'revision':INT,'fingerprint':STR},('name','revision')),maxItems=16)
SETTINGS=obj(dict(seed=INDEX,budget=INT,workers=INT,rounds=INT,transition_limit=INT,objectives=NAMES,
    catalog=NAMES,products=MAP,families=MAP,passes=NAMES,max_per_signal=INT,focus=dict(type='array',items=STR),
    explore=NAMES,separate=dict(type='array',items=STR),width_mm=dict(type='number'),bands=MAP,timer=MAP))
SPEC=obj(dict(requirements=LIST,logic=MAP,settings=SETTINGS,cards=LIST))
TOOLS={}
def add(name,description,arguments=None,required=(),writes=False):
    name='my_e3_'+name
    TOOLS[name]=dict(name=name,description=description,inputSchema=obj(arguments or {},required),
        annotations=dict(readOnlyHint=not writes,destructiveHint=False,idempotentHint=not writes,openWorldHint=False))

add('doctor','Проверить версию MY E3, расчётные библиотеки и папку проектов. Установщик не запускается.')
add('list','Найти локальные проекты в MY_E3_HOME.')
add('example','Пример P0, логики, параметров и поправки. Для форматирования новых данных.',{'case':enum(*EXAMPLES)})
add('catalog','Модели питания, входов, нагрузок, датчиков, функций времени и карточки реле. С проектом доступны его назначения.',
    {**BASE,'revision':INT})
add('reference','УГО, оборудование и конфигурации. Фильтр category по классу или семейству. key раскрывает карточку или геометрию. Локальные позиции доступны при local=true.',
    {**PAGE,'section':enum(*atlas.MATRIX,'profiles'),'query':STR,'category':STR,'key':STR,'profile':STR,'local':BOOL})
add('select','Сопоставить числовые характеристики аппаратов в точных единицах или независимые контактные группы. Не изменяет схему.',
    {**PAGE,'category':STR,'local':BOOL,'contacts':obj(dict(NO=INDEX,NC=INDEX,CO=INDEX)),
     'criteria':dict(type='array',minItems=1,maxItems=18,items=obj(dict(property=STR,unit=STR,
        op=enum(*atlas.OPS,'contains'),value=dict(type='number')),('property','unit','op','value')))},['category'])
add('create','Создать новый проект. Передайте spec с исходными требованиями или case. parents закрепляет другие проекты.',
    {**BASE,'case':enum(*EXAMPLES),'spec':SPEC,'parents':PARENTS,'example':BOOL},['name'],True)
add('migrate','Перенести проект формата 1 в новый файл формата 2. Нужна проверка новой модели.',
    {**BASE,'destination':NAME,'revision':INT},['name','destination'],True)
add('inspect','Проверить актуальность, реестр, изменения, унаследованные связи и историю. Для зависимостей выберите impact.',
    {**BASE,'rev':INT,**PAGE,'section':enum('overview','history','logic','impact','builds','requirements','audit','library')},['name'])
add('propose','Создать редакцию. logic задаёт функции с expr, title и refs. changes предлагает P1/P2 без принятия. '
    'settings меняет политику поиска. Для изменения источника укажите parents.',{**EXTRA,'changes':LIST,
    'logic':MAP,'settings':SETTINGS,'drop_logic':NAMES,'parents':PARENTS,'branch':BOOL},['name','parent','note'],True)
add('compile','Рассчитать проект и сохранить воспроизводимую сборку. Для длинных задач используйте start.',
    {**BASE,'revision':INT},['name'],True)
add('start','Запустить расчёт и сразу получить token для status, tree и промежуточного report.',
    {**BASE,'revision':INT},['name'],True)
add('status','Показать состояние запуска и уже испытанные варианты.',{**BASE,'token':STR},['name'])
add('optimize','Создать дочернюю редакцию с другим поиском и собрать. Для локального прохода задайте settings.focus.',
    {**EXTRA,'settings':SETTINGS},['name','parent','note','settings'],True)
add('network','Показать схему, источник, органы управления, датчики, нагрузки, реле, функции времени и выводы. Только чтение.',CIRCUIT,['name'])
add('tree','Варианты, оценки и причины отказа. Для дерева уставок укажите output.',{**READ,**PAGE,
    'scope':enum('all','selected','pass','fail','in_scope','skipped','open'),'output':STR},['name'])
add('evidence','Проследить одно основание до решения, выхода, схемы и результата. Учитывает замену и отмену.',
    {**CIRCUIT,'req_id':STR},['name','req_id'])
add('timing','Раскрыть настройку таймера и режим, расчётные интервалы и события. key из дерева уставок.',
    {**READ,'output':STR,'key':STR,'mode':enum('normal','gap','stop','tie')},['name'])
add('system','Открыть общие матрицы, таблицу истинности, момент пуска, отказы или параметры питания. '
    'Для dc без index выдать границы, c index измерения строки. Индексы с нуля.',{**CIRCUIT,**PAGE,
    'index':INDEX,'mode':enum('normal','gap','transfer','dc','starts','faults','truth','diagnosis','analog',
                              'separation','witness','probes','switching','limits')},['name'])
add('progress','Достижимость, подтверждённые функции, межфункциональные связи, повторы и потерянные подтверждения.',
    {**CIRCUIT,**PAGE,'section':enum('overview','feasibility','functions','links','retries','stops','delta','unit'),
     'output':STR},['name'])
add('experiment','Проверить гипотезу без изменения схемы. В adjust задайте для каждого реле [отпускание, включение] '
    'как поправки к паспортным или модельным значениям в мкс. В skews задайте задержки входов в мкс. '
    'Результат служит диагностике, не засчитывается как приёмка.',
    {**CIRCUIT,'start':INDEX,'end':INDEX,'hypothesis':STR,'adjust':MAP,'skews':MAP},['name','start','end','hypothesis'])
add('transition','Повторить точный переход между двумя строками truth и проверить события фактического варианта.',
    {**CIRCUIT,'start':INDEX,'end':INDEX,'corner':INDEX},['name','start','end'])
add('compare','Разница между двумя сборками. Для двух вариантов одной сборки укажите left=right, first и second.',
    {**BASE,'left':INT,'right':INT,'first':STR,'second':STR},['name','left','right'])
add('verify','Холодное открытие и повтор без кэша. Различает воспроизведение, актуальность и выполнение требований.',RUN,['name'])
add('report','Сохранить автономный HTML. revision открывает также исходные данные до расчёта. '
    'Вместо revision можно указать build_id или token, для выбранной ветви передайте variant. references=local включает частную библиотеку только по запросу.',
    {**CIRCUIT,'revision':INT,'references':enum('common','local','off')},['name'],True)


# P0 / modules / aggregate. There is intentionally no tool accepting a netlist.
PIN=obj({'name':NAME,'revision':INT,'fingerprint':STR},('name','revision','fingerprint'))
add('panel_register','Зарегистрировать неизменяемые основания P0 по одному листу. Без электрических соединений.',
    dict(**BASE,source=MAP,records=LIST,criteria=dict(type='array',items=MAP,minItems=0)),('name','source','records','criteria'),True)
add('panel_module','Сохранить функциональные условия модуля и формулы со ссылками на P0. Входы проверяются по белому списку.',
    dict(**BASE,register=PIN,module=MAP),('name','register','module'),True)
add('panel_assemble','Зафиксировать версии функциональных модулей и их общее основание. Выходная сеть здесь не передаётся.',
    dict(**BASE,parents=dict(type='array',items=PIN,minItems=1,maxItems=128),settings=MAP),('name','parents','settings'),True)
add('panel_propose','Новая редакция формул или политики поиска. Требуется указать предыдущее основание и подтверждение области.',
    dict(**EXTRA,logic=MAP,settings=MAP,parents=dict(type='array',items=PIN,minItems=1,maxItems=128),impact=STR),('name','parent','note','impact'),True)
add('panel_read','Результат сохранённой сборки с подписью и проверкой целостности по стадии.',
    dict(**RUN,section=STR,**PAGE),('name','section'))
add('panel_test','Изолированное моделирование последовательности внешних событий без изменения схемы.',
    dict(**RUN,scenario=MAP),('name','scenario'))
def validate(obj,s,depth=0):
    ensure(depth<=20,'Слишком много вложений')
    kind=s['type']
    if kind=='object':
        ensure(type(obj)is dict,'Требуется объект')
        if 'properties' in s:
            fields(obj,s.get('required',[]),s['properties'])
            for k,v in obj.items():
                validate(v,s['properties'][k],depth+1)
    elif kind=='array':
        ensure(type(obj)is list and s.get('minItems',0)<=len(obj)<=s.get('maxItems',2000),'Неверное количество строк')
        for v in obj:
            validate(v,s['items'],depth+1)
    elif kind=='boolean':
        ensure(type(obj)is bool,'Укажите true или false')
    elif kind=='integer':
        integer(obj,s['minimum'])
    elif kind=='number':
        number(obj,-10**10,10**10)
    elif kind=='string':
        string(obj,s.get('maxLength',1500))
        ensure('enum' not in s or obj in s['enum'],'Проверьте значение '+obj[:50])
    else:
        raise ValueError('Неизвестный формат аргумента')


def diagnose():
    return dict(version=VERSION,references=atlas.catalog(),format=FORMAT,ready=setup_engine.ready(),runtime=str(setup_engine.target()),
                packages=setup_engine.versions(),required=setup_engine.EXPECTED,python=sys.version.split()[0],
                setup=str(ROOT/'setup_engine.py'),directory=str(home()),platform='Windows x64 · Python 3.12',
                limits='Компактная модель 24 В DC до 8 входов. Многомодульный проект panel использует отдельный профиль. '
                       'Исследовательские расчёты, без допуска в производство.')


def new(name,spec=None,case=None,example=False,parents=None):
    from . import projects
    ensure(sum([spec is not None,case is not None,bool(example)])<=1,'Выберите один источник')
    spec=examples.example(case or 'system')['spec'] if case or example else spec
    return projects.new(name,spec or {},parents)


def optimize(name,parent,note,settings):
    from . import projects,build
    ensure(settings,'Укажите изменение поиска')
    r=projects.propose(name,parent,note,settings=settings)
    if r['issues']:
        return dict(revision=r,postponed=True)
    return dict(revision=r,run=build.compile_project(name,r['revision']))


_busy=Lock()
_active_task=None


def _acquire():
    if _busy.acquire(blocking=False):
        return True
    task=_active_task
    if task is None:
        return _busy.acquire(blocking=False)
    from . import storage as st
    name,token=task
    with st.opened(name) as db:
        done=st.status(db,token)['state']!='running'
    # The final transaction can be visible while the worker is shutting
    # down. Accept a follow-up immediately after completion, never overlap.
    return _busy.acquire(timeout=8) if done else False


_queue=ThreadPoolExecutor(max_workers=1,thread_name_prefix='my-e3')
def _launch(**params):
    global _active_task
    # Keep stdin and the native extension loader of the calculation isolated
    # from the MCP reader. On Windows a blocking read can delay DLL loading
    # and the creation of the next process until another request arrives.
    import subprocess
    from . import build,storage as st
    from .common import canonical
    ticket=build.incoming(**{('rev' if k=='revision' else k):v for k,v in params.items()})

    def fail(reason):
        with st.opened(ticket['name'],True) as db:
            old=st.status(db,ticket['token'])
            if old['state']=='running':
                st.update(db,ticket['token'],dict(old['progress'],phase='error',error=reason),'error')

    def wait_for_result(child):
        global _active_task
        try:
            code=child.wait()
            if code:
                fail('Расчётный процесс завершился с кодом '+str(code))
        finally:
            _active_task=None
            _busy.release()

    try:
        child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(ROOT/'server.py'),'--inside','--background'],
                              cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              env=setup_engine.child_env(),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        # Only an existing ticket is transferred. No user code, solver choices
        # or serialized graph are accepted by the private worker.
        with child.stdin:
            child.stdin.write(canonical({k:ticket[k] for k in ('name','token','fingerprint')}).encode('utf8'))
        _active_task=(ticket['name'],ticket['token'])
        _queue.submit(wait_for_result,child)
    except Exception as exc:
        _active_task=None
        fail('Ошибка запуска расчёта. '+str(exc)[:240])
        raise
    return dict(ticket,phase='queued')


def interface_catalog():
    """Describe the existing model and its scope, independently of the drawings."""
    return dict(inputs=list(equipment.INPUTS),receivers=list(equipment.LOADS),
                rules=dict(supply='24 В DC, сопротивление линии и общий предел тока',
                           selector='Ровно одно активное положение в установившемся режиме',
                           analog='Гистерезис, шум, погрешность и заданные пределы',
                           pulse='Требование к длительности сигнала без назначения аппаратного таймера'),
                equipment=['catalog','dc_source','drive_window'],
                limits='Идеальные входные контакты и резистивные нагрузки. Синтез релейных групп. Для прочих изделий проверяются явно заданные свойства, запас источника и длительность команды привода.')


def call(tool,args):
    ensure(isinstance(tool,str) and tool in TOOLS,'Нет такого инструмента MY E3')
    validate(args,TOOLS[tool]['inputSchema'])
    key=tool[6:]
    if key=='doctor':
        return diagnose()
    if key=='list':
        return listing()
    if key=='example':
        return examples.example(**args)
    if key=='reference':
        return atlas.lookup(**args)
    if key=='select':
        return atlas.select(**args)
    if key=='catalog' and not args:
        return dict(library.describe(),references=atlas.catalog(),interfaces=interface_catalog())
    ensure(setup_engine.ready(),'Нужна среда MY E3. Для установки выполните py -3.12 -I "'+
           str(ROOT/'setup_engine.py')+'" --install, затем вызовите doctor.')
    from . import access,build,projects,legacy,panel
    if key.startswith('panel_') or ('name' in args and key not in ('create','migrate') and panel.handles(args['name'])):
        return panel.route(key,args)
    if key=='report':
        from .report import render
        return render(**args)
    actions=dict(create=new,inspect=projects.preview,propose=projects.propose,migrate=legacy.migrate,
                 compile=build.compile_project,verify=build.verify,optimize=optimize,start=_launch)
    if key=='catalog':
        return dict(access.catalog(**args),references=atlas.catalog(),interfaces=interface_catalog())
    if key in ('status','network','tree','system','evidence','timing','transition','compare','progress','experiment'):
        return getattr(access,key)(**args)
    if key in ('start','compile','optimize','verify'):
        ensure(_acquire(),'Процесс занят расчётом. Запросите status или откройте рассчитанную ветвь.')
        try:
            result=actions[key](**args)
        except BaseException:
            _busy.release()
            raise
        if key!='start':
            _busy.release()
        return result
    return actions[key](**args)
