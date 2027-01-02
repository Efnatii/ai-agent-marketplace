"""Curated tool surface. Only intents, immutable revisions and build requests are writable."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import sys

import setup_engine
from . import VERSION,PLUGIN_VERSION,FORMAT,examples,library,equipment,atlas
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
from .panel_examples import CASES as PANEL_EXAMPLES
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
add('list','Показать рабочую папку. details=true проверяет совпадения паспортов во всей папке. Возвращает редакцию, сборку, ограничения и признак архивного движка.',
    dict(details=BOOL,**PAGE))
add('cursor','Сравнить номер редакции и ключи этапов с прошлой сборкой без чтения расчётов. '
    'Это указатель изменений. Для записи требуется inspect, для выдачи — verify.',
    {**BASE,'since_build':INT,'known_fingerprint':STR},['name'])
add('activity','Время операций текущего сеанса и причины отказов. Данные проектов и ответы не сохраняются.',
    {**PAGE,'scope':enum('all','errors')})
add('example','Пример входных данных. case=panel возвращает P0, модули, проверки и варианты одного щита.',
    {'case':enum(*EXAMPLES,'panel',*PANEL_EXAMPLES)})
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
    {**BASE,'rev':INT,**PAGE,'section':enum('overview','history','logic','impact','builds','requirements','audit','library','decisions','reviews','modules','contracts')},['name'])
add('propose','Создать редакцию. logic задаёт функции с expr, title и refs. changes предлагает P1/P2 без принятия. '
    'settings меняет политику поиска. Для изменения источника укажите parents.',{**EXTRA,'changes':LIST,
    'logic':MAP,'settings':SETTINGS,'drop_logic':NAMES,'parents':PARENTS,'branch':BOOL},['name','parent','note'],True)
add('compile','Рассчитать проект и сохранить воспроизводимую сборку. Для длинных задач используйте start.',
    {**BASE,'revision':INT},['name'],True)
add('start','Начать расчёт и получить token для status. Для фонового воспроизведения щита '
    'задайте verify_build вместо revision. Оно не создаёт новую сборку.',
    {**BASE,'revision':INT,'verify_build':INT},['name'],True)
add('status','Показать состояние запуска. При busy повторите status с тем же token. interrupted означает обрыв без итоговой записи. Проверьте сохранённую сборку.',{**BASE,'token':STR},['name'])
add('optimize','Создать дочернюю редакцию с другим поиском и собрать. Для локального прохода задайте settings.focus.',
    {**EXTRA,'settings':MAP,'impact':STR,'target':STR,'preview':BOOL},['name','parent','note','settings'],True)
add('network','Показать схему. Для панели output возвращает цепь и доказательства одной функции.',{**CIRCUIT,'output':STR},['name'])
add('tree','Варианты, оценки и причины отказа. Для дерева уставок укажите output.',{**CIRCUIT,**PAGE,
    'scope':enum('all','selected','pass','fail','in_scope','skipped','open'),'output':STR},['name'])
add('evidence','Проследить одно основание до решения, выхода, схемы и результата. Учитывает замену и отмену.',
    {**CIRCUIT,**PAGE,'req_id':STR},['name','req_id'])
add('timing','Уставки и интервалы. В щите starts — пуск и пауза, triggers — наблюдения, ports — риски интерфейса, sets — подбор, memory — цепи памяти, episodes — события катушек. candidates — исполнения, ownership — порядок выдачи, replies — команды и ответы, deviations — расхождения по допускам, restore — готовность, lifecycle — память, motion — срабатывание и удержание катушек, decisions — применение поправок, strokes — длительность команды и ход привода, missed — соседи пропущенной контрольной точки. key фильтрует сценарий либо ID.',
    {**CIRCUIT,**PAGE,'output':STR,'key':STR,'mode':enum('normal','gap','stop','tie','fit','guards','edges','starts','ports','sets','triggers','bounds','memory','episodes','candidates','ownership','replies','deviations','restore','lifecycle','motion','decisions','strokes','missed')},['name'])
add('system','Открыть общие матрицы, таблицу истинности, момент пуска, отказы или параметры питания. '
    'electrical_observations связывает одну строку расчёта с её проверками. '
    'outages — напряжение после отключения, held — последствия отказа, deferred — непроверенные механизмы, losses — потерянные условия, unassigned — контакты без номеров. '
    'ports — граница, fields — величины и протокол, terminals — вход и действие, channels — пары, replies — отклик, collisions — повторы адресов. '
    'peaks — одновременные нагрузки, contributions — состав, reserves — запас энергии, survival — общие разрывы, continuity — повторное отключение. '
    'coordination — аппараты и пути защиты, thermal — сечение и интеграл, meters — цепи ТТ, bonds — PE, voltages — режимы, field_data — внешние показания. '
    'relief — эффект ограничения заряда по линиям, families — отдельные составы, exchange — квитанция получателя. '
    'mount — доступная длина по рядам и основаниям, ref задаёт расчёт. '
    'comparisons — проверка допущений по цитатам, source_ports — связи строк со смежными системами. Можно отобрать по ref. '
    'requests — команда и нагрузка. В view выберите working, failed или missing для рабочего состава. '
    'Для dc без index выдать границы, c index измерения строки. Индексы с нуля.',{**CIRCUIT,**PAGE,
    'index':INDEX,'ref':STR,'view':enum('all','working','failed','missing'),
    'mode':enum('normal','gap','transfer','dc','starts','faults','truth','diagnosis','analog',
                              'separation','witness','probes','switching','limits','intervention','memory','boundary',
                              'withdrawal','withdrawal_cases','inline','feed_options',
                              'supply','outage','independence','feed_path','inrush','burden','components','sensors','necessity','history',
                              'motion','feedback','actuators','adjacent','bands','ct','pair_limits','electrical_observations',
                              'contributions','peaks','reserves','survival','continuity',
                              'ports','fields','terminals','channels','replies','collisions',
                              'outages','held','deferred','losses','unassigned',
                              'coordination','thermal','meters','bonds','voltages','field_data',
                              'relief','families','exchange','requests','operators','operator_parts','groups','comparisons','source_ports',
                              'contrasts','state_columns','required_states','ac','ac_paths','phase_search',
                              'isolate','bonding','separate','inlets','mount')},['name'])
add('progress','Достижимость, подтверждённые функции, межфункциональные связи, повторы и потерянные подтверждения. '
    'Для section=effects укажите источник output и требуемый выход receiver.',
    {**CIRCUIT,**PAGE,'section':enum('overview','feasibility','functions','links','retries','stops','delta','unit','variants','economy','sources','relays','actuators','contact_loads','allocation','pin_gaps','paired_failures','criteria','register',
         'structure','routes','feedback','followup','contrast','transfer','effects'),
     'output':STR,'receiver':STR},['name'])
add('experiment','Проверить гипотезу без изменения схемы. В adjust задайте для каждого реле [отпускание, включение] '
    'как поправки к паспортным или модельным значениям в мкс. В skews задайте задержки входов в мкс. '
    'Результат служит диагностике, не засчитывается как приёмка.',
    {**CIRCUIT,'start':INDEX,'end':INDEX,'hypothesis':STR,'adjust':MAP,'skews':MAP},['name','start','end','hypothesis'])
add('transition','Повторить точный переход между двумя строками truth и проверить события фактического варианта.',
    {**CIRCUIT,'start':INDEX,'end':INDEX,'corner':INDEX},['name','start','end'])
add('compare','Разница между двумя сборками. Для двух вариантов одной сборки укажите left=right, first и second.',
    {**BASE,'left':INT,'right':INT,'first':STR,'second':STR},['name','left','right'])
add('verify','Холодное открытие и повтор без кэша. Различает воспроизведение, актуальность и выполнение требований.',RUN,['name'])
VIEW_RULES=obj(dict(power_order=dict(type='array',items=enum('main','part','all'),minItems=3,maxItems=3),
                    power_start=enum('main','part','all'),sort=enum('tag','module','zone'),
                    first=dict(type='array',items=STR,maxItems=32),duty=STR,
                    control=enum('ALL','BUS','NETS'),signal=STR,
                    compare_builds=dict(type='array',items=INT,maxItems=8)))
VIEW_RULES['description']='Щит. Порядок видов main, part, all, назначения, ветвь, функция и вид схемы. В compare_builds можно явно выбрать другие сборки этого проекта для таблицы сравнения.'
add('view','Открыть приватную локальную страницу без записи HTML. Вернуть ссылку, session и идентичность сборки.',
    {**CIRCUIT,'revision':INT,'references':enum('common','local','off'),'idle_minutes':INT,'view_rules':VIEW_RULES},['name'],True)
add('close_view','Закрыть сеанс локального просмотра по его квитанции.',dict(session=STR),['session'],True)
add('snapshot','Отдельный снимок проекта в Snapshots. Сохраняет историю и расчёты, пропускает только промежуточный кэш. Внешние файлы остаются по своим адресам.',
    dict(name=STR,revision=INT,build_id=INT),['name','revision','build_id'],True)
add('report','Сохранить автономный HTML. revision открывает также исходные данные до расчёта. '
    'Вместо revision можно указать build_id или token, для выбранной ветви передайте variant. references=local включает частную библиотеку только по запросу.',
    {**CIRCUIT,'revision':INT,'references':enum('common','local','off'),'view_rules':VIEW_RULES},['name'],True)


# P0 / modules / aggregate. There is intentionally no tool accepting a netlist.
PIN=obj({'name':NAME,'revision':INT,'fingerprint':STR},('name','revision','fingerprint'))
add('panel_reconcile','Сопоставить строки независимой таблицы токов TSV и модели по режиму, семейству, сети, '
    'профилю и току одного устройства. Обязательны SHA-256 и явное сопоставление колонок в A.',
    {**RUN,'file':STR,'sha256':STR,'mapping':MAP,'limit':INT,'base_build':INT},('name','file','sha256','mapping'))
add('panel_authority','Проверить изменение оснований, формул, обязательных испытаний и поиска по редакциям. Подтверждение владельца здесь недоступно.',
    {**BASE,'revision':INT,'base_revision':INT},('name',))
add('panel_scope','Проверить все строки книги, включая не попавшие в выборку. plan проводит отбор без записи, '
    'verify повторно читает исходники. ref включает дочерние пункты ведущего основания.',
    {**BASE,'revision':INT,'scope':enum('all','selected','outside','transfer','check','omit','screen','mapped','unread'),
     'plan':MAP,'query':STR,'ref':STR,'owner':STR,'verify':BOOL,**PAGE},['name'])
add('panel_screen','Задать маршруты и роли требований, проверить приложение и привязать цитаты. '
    'plan содержит extra, routing, policies и comparisons. Перед записью просмотрите влияние через preview.',
    {**EXTRA,'plan':MAP,'preview':BOOL,'impact':STR},('name','parent','impact','note','plan'),True)
add('panel_qualification','Разделить проверку функции, цепочки, состояния оснований и исполнения. '
    'verify_sources заново сверяет отпечатки отдельных протоколов владельца.',
    {**BASE,'build_id':INT,'signal':STR,'verify_sources':BOOL,**PAGE},['name'])
from .panel_checkpoint import SECTIONS as CHECKPOINT_SECTIONS
add('panel_checkpoint','Решение о выпуске, потерянные функции и опыты, режимы, изоляция дефектов и резерв в секундах. '
    'Укажите since_build для сравнения, target для точного отбора. review_s задаёт время осмотра HTML отдельно от генерации.',
    dict(**RUN,section=enum(*CHECKPOINT_SECTIONS),since_build=INT,remaining_s=INDEX,review_s=INT,target=STR,**PAGE),('name',))
add('panel_changes','Показать суммарные отличия от редакции до первого открытого пересмотра. '
    'ref выбирает основание, node — точный путь до потребителя. timeline показывает фактические правки по родительским редакциям. Подтверждение выполняет владелец отдельно.',
    {**BASE,'revision':INT,'base_revision':INT,'ref':STR,'node':STR,
     'view':enum('history','owner','paths','sources','fields','requests','timeline'),**PAGE},['name'])
add('panel_register','Зарегистрировать неизменяемые основания P0. Для .xlsx обязательна сверка листа в sources по layout (header, columns, titles).',
    dict(**BASE,source=MAP,records=LIST,criteria=dict(type='array',items=MAP,minItems=0),layout=MAP),('name','source','records','criteria'),True)
PANEL_EDIT=dict(**EXTRA,impact=STR)
add('panel_space','Добавить геометрию опыта из источника с SHA-256 по mount_span. Только поверхности, исходные габариты, короба и допущения. Расстановку определяет компилятор.',
    dict(**PANEL_EDIT,study=MAP),(*PANEL_EDIT,'study'),True)
add('panel_explore','Спланировать серию в одной редакции, затем вызвать start. В options задайте id, title и logic, sensors или settings. '
    'logic.<функция>.stages задаёт дополнительные внутренние условия этой ветви. recompute.<состояние> с expr и refs отдельно проверяет вариант без удержания. '
    'dedicated_release=true сравнивает раздельные защиты измерителя и расцепителя. Сохранены исходные стимулы. '
    'isolated_outputs=true сравнивает исполнение явно заданных сухих контактов. Можно сочетать с dedicated_release. '
    'permit_pairs=true в таком опыте дополнительно проверяет разрешения service_load без назначенной среды. '
    'Только проба местной стороны. Согласованные интерфейсы, протоколы и численные уставки остаются отдельно. '
    'Для опыта питания памяти передайте только id, title, retention с отпечатком hypothesis из panel_read retention_study. '
    'hold_permits принимает ID правил запрета допуска по команде отключения того же аппарата. Только для проверки. '
    'open_priority принимает обозначения приводных аппаратов. В опыте проверяет снятие допуска до команды открытия и возврат после её снятия. '
    'position_group проверяет дополнительную контактную группу положения на питании привода из совместимого комплекта. Укажите обозначения аппаратов. '
    'add_passes добавляет к подбору способы из synthesis.technology с сохранением действующих. '
    'grid перебирает параметры поиска. target берётся из progress.retries. preview исключает запись.',
    dict(**PANEL_EDIT,options=LIST,grid=MAP,max_trials=INT,target=STR,preview=BOOL),tuple(PANEL_EDIT),True)
add('panel_adopt','Перенести условия выбранной ветви в следующую редакцию для проверки. identity берётся из progress выбранного варианта. '
    'Ветка с отказом требует явного diagnostic=true. Схема и подтверждения не переносятся.',
    dict(**PANEL_EDIT,build_id=INT,variant=STR,identity=STR,diagnostic=BOOL),(*PANEL_EDIT,'build_id','variant','identity'),True)
add('panel_source','Сверить SHA-256, заголовки, номера, ID и буквальные поля выбранного листа. При criteria=verbatim сверить цитаты с файлами автора.',
    dict(**BASE,revision=INT,layout=MAP),('name',))
add('panel_attest','Проверить и закрепить происхождение P0 в редакции единого проекта. Строки и логику не меняет.',
    dict(**PANEL_EDIT,layout=MAP),(*PANEL_EDIT,'layout'),True)
add('panel_compose','Собрать модули в самом файле P0. Для поэтапного ввода задайте draft=true, для завершения черновика — modules=[] и draft=false.',
    dict(**PANEL_EDIT,modules=dict(type='array',items=MAP,minItems=0,maxItems=512),settings=MAP,draft=BOOL),
    (*PANEL_EDIT,'modules'),True)
add('panel_pack','Закрепить уже встроенные модули и P0 связанной сборки в новой автономной редакции того же файла. Требуется отпечаток сборки.',
    dict(**PANEL_EDIT,fingerprint=STR),(*PANEL_EDIT,'fingerprint'),True)
add('panel_decide','Предложить P1/P2 с точным основанием, областью действия и источником. Утверждение выполняет владелец отдельно.',
    dict(**PANEL_EDIT,changes=LIST),(*PANEL_EDIT,'changes'),True)
add('panel_bind','Закрепить новые независимые критерии с точным ID и дословной цитатой. Для привязки отрицательного опыта укажите objectives по новому ID с risk, build и prior_test. Существующие критерии сохраняются.',
    dict(**PANEL_EDIT,contracts=LIST,objectives=MAP),(*PANEL_EDIT,'contracts'),True)
add('panel_module','Сохранить функциональные условия модуля и формулы со ссылками на P0. Входы проверяются по белому списку.',
    dict(**BASE,register=PIN,module=MAP),('name','register','module'),True)
add('panel_assemble','Зафиксировать версии функциональных модулей и их общее основание. Выходная сеть здесь не передаётся.',
    dict(**BASE,parents=dict(type='array',items=PIN,minItems=1,maxItems=128),settings=MAP),('name','parents','settings'),True)
add('panel_propose','Редакция формул, порогов или функций датчика sensors (device_function, synchronism с function и двумя entries, selector с position normal/turned и other (второй сигнал или null для единственной группы) либо instrument с quantity=insulation, monitored, health и точными refs), условий исполнения design или настроек поиска. target задаёт проверяемый отказ. admit ограничивает приём, сохраняя исходные условия и фронт. preview=true проверяет влияние без записи. Сети и результаты не принимаются.',
    dict(**EXTRA,logic=MAP,sensors=MAP,settings=MAP,design=MAP,preview=BOOL,target=STR,parents=dict(type='array',items=PIN,minItems=1,maxItems=128),impact=STR),('name','parent','note','impact'),True)
from .panel_nominal import AREAS as OPERATING_AREAS
add('panel_nominal','Прочитать расчёт нормальной работы. Сначала overview с составом и ID периодов. '
    'functions и dependencies принимают signal и period. Для токов и пиков используйте supply. '
    'ratings сопоставляет одновременную нагрузку с номиналом выхода преобразователя. Доступен фильтр supply. '
    'actuators разделяет команду расцепителя и положение автомата. indication сравнивает показания при подаче питания. '
    'domain показывает условия передачи, register связывает источник с расчётом, review показывает ожидающие сверки основания. '
    'transformers показывает нагрузку вторичных цепей ТТ и расчётные токи по фазам. '
    'readings связывает отсчёты приборов с питанием и уровнями. alarms показывает сигналы до и после этих входов. '
    'ports отделяет внешние направления, штатные уровни и непроверенные адреса. Фильтры signal и period. '
    'implications сопоставляет условия со временем коммутации, overlaps показывает интервалы расхождений. '
    'response показывает номинальные задержки по группам, команды на приводе и подтверждение положения. '
    'samples возвращает пропущенные отметки с адресом и следующим совпадением до смены входа. '
    'Для samples и overlaps можно указать signal и period. opposed показывает одновременно требуемые уровни 0 и 1. '
    'coil_supply и coil_mismatch сравнивают питание катушек с замкнутыми путями в моменты событий. '
    'release_windows сравнивает команду питания расцепителя и выход отключения привода.',
    dict(**CIRCUIT,section=enum(*OPERATING_AREAS),signal=STR,period=STR,supply=STR,**PAGE),('name',))
add('panel_read','Результат сохранённой сборки с подписью и проверкой целостности по стадии.',
    dict(**RUN,variant=STR,section=STR,field=STR,paged=BOOL,**PAGE),('name','section'))
add('panel_function','Показать одну функцию от формулы до физических групп, оснований и различающих ожиданий.',
    dict(**RUN,variant=STR,output=STR),('name','output'))
add('panel_preflight','Проверить ожидания, по запросу также подбор аппаратов и начальное состояние в 0 мс. Только базовый вариант. Динамика и приёмка отдельно.',
    dict(**BASE,revision=INT,scope=enum('expectations','hardware','initial','all')),('name',))
add('panel_test','Изолированное моделирование последовательности внешних событий без изменения схемы.',
    dict(**RUN,variant=STR,scenario=MAP),('name','scenario'))
add('panel_shift','Сдвинуть одно внешнее событие в пределах сценария. Сравнить независимое влияние на функцию без изменения проекта.',
    dict(**RUN,variant=STR,case=STR,input=STR,at_ms=INDEX,delay_ms=INT,output=STR,include_trace=BOOL),
    ('name','case','input','at_ms','delay_ms','output'))
add('panel_fault','На исходной трассе сравнить отказ одного аппарата со всеми группами или одной группы. '
    'Для device укажите ID корпуса, для group — плечо группы, для input — сигнал первичного механизма. Сборка не меняется.',
    dict(**RUN,variant=STR,case=STR,at_ms=INDEX,part=STR,scope=enum('device','group','input'),
         fault=enum('hold','active','inactive'),signals=NAMES,**PAGE),
    ('name','case','at_ms','part','scope'))
class RequestError(ValueError):
    def __init__(self,path,reason):
        self.path=path
        # The activity history contains field paths and classes, never supplied values.
        hint=str(reason)
        self.reason=next((k for k in ('Обязательные поля','Недопустимые поля','Требуется объект',
            'Укажите true или false','Неверное количество строк','Слишком много вложений','Нет такого инструмента',
            'Проверьте значение','Нужен текст','Целое число','Число') if hint.startswith(k)),'Проверьте тип или границы')
        super().__init__(path+' · '+hint)


def validate(obj,s,depth=0,path='$'):
    try:
        _validate(obj,s,depth,path)
    except RequestError:
        raise
    except (ValueError,TypeError) as exc:
        raise RequestError(path,exc) from exc


def _validate(obj,s,depth,path):
    ensure(depth<=20,'Слишком много вложений')
    kind=s['type']
    if kind=='object':
        ensure(type(obj)is dict,'Требуется объект')
        if 'properties' in s:
            invalid=set(obj)-set(s['properties'])
            missing=set(s.get('required',()))-set(obj)
            if invalid or missing:
                key=sorted(invalid or missing)[0]
                raise RequestError(path+'.'+str(key)[:90],('Недопустимые поля ' if invalid else 'Обязательные поля ')+
                                   ', '.join(sorted(invalid or missing))[:180])
            for k,v in obj.items():
                validate(v,s['properties'][k],depth+1,path+'.'+k)
    elif kind=='array':
        ensure(type(obj)is list and s.get('minItems',0)<=len(obj)<=s.get('maxItems',2000),'Неверное количество строк')
        for i,v in enumerate(obj):
            validate(v,s['items'],depth+1,path+'['+str(i)+']')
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
    return dict(version=PLUGIN_VERSION,engine_version=VERSION,references=atlas.catalog(),format=FORMAT,ready=setup_engine.ready(),runtime=str(setup_engine.target()),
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
def _launch(_panel=False,**params):
    global _active_task
    # Keep stdin and the native extension loader of the calculation isolated
    # from the MCP reader. On Windows a blocking read can delay DLL loading
    # and the creation of the next process until another request arrives.
    import subprocess
    from . import build,storage as st
    from .common import canonical
    if _panel:
        from . import panel_jobs as build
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
    from .panel_rules import VOLTAGES,DUTIES,KINDS,STYLES,PASSES,ROLES
    from .panel_contracts import SHAPES
    panel=dict(profile='mixed-panel/1',example='panel',domains=VOLTAGES,services=sorted(DUTIES),
               sensors=sorted(KINDS),roles=sorted(ROLES),behaviours=sorted(STYLES),passes=PASSES,
               observations={q:dict(required=a,optional=b)for q,(a,b)in SHAPES.items()},
               tools=['panel_register','panel_compose','panel_bind','panel_preflight','panel_explore',
                      'start','status','view','progress','verify'],
               scope='Силовое распределение и логика управления. Входы и выходы смежных устройств задаются на границе. '
                     'Успешная симуляция охватывает только заданные данные и сценарии.')
    return dict(inputs=list(equipment.INPUTS),receivers=list(equipment.LOADS),
                panel=panel,profile='compact',
                rules=dict(supply='24 В DC, сопротивление линии и общий предел тока',
                           selector='Ровно одно активное положение в установившемся режиме',
                           analog='Гистерезис, шум, погрешность и заданные пределы',
                           pulse='Требование к длительности сигнала без назначения аппаратного таймера'),
                equipment=['catalog','dc_source','drive_window'],
                limits='Идеальные входные контакты и резистивные нагрузки. Синтез релейных групп. Для прочих изделий проверяются явно заданные свойства, запас источника и длительность команды привода.')


def call(tool,args):
    from .activity import track, overview, cursor
    with track(tool if isinstance(tool,str) and tool in TOOLS else 'unknown',RequestError,args):
        if not isinstance(tool,str) or tool not in TOOLS:raise RequestError('name','Нет такого инструмента MY E3')
        validate(args,TOOLS[tool]['inputSchema'])
        key=tool[6:]
        if key=='activity':return overview(**args)
        if key=='cursor':return cursor(**args)
        if ('name' in args and (TOOLS[tool]['annotations']['readOnlyHint'] or key=='report')
            and key not in ('status','verify')):
            from .storage import snapshot
            with snapshot(args['name']):
                return _call(tool,args)
        return _call(tool,args)


def _call(tool,args):
    key=tool[6:]
    if key=='doctor':
        return diagnose()
    if key=='list':
        if args.get('details'):
            from .activity import directory
            return directory(listing(),args.get('offset',0),args.get('limit',20))
        return listing()
    if key=='status':
        # This is a small read of the attempt row even when an assembly
        # contains several hundred MB of sources and calculated data.
        from .access import status
        return status(**args)
    if key=='example':
        if args.get('case') in PANEL_EXAMPLES:
            from .panel_examples import read
            return read(args['case'])
        if args.get('case')=='panel':
            from .demo_panel import panel as panel_example
            return panel_example()
        return examples.example(**args)
    if key=='reference':
        return atlas.lookup(**args)
    if key=='select':
        return atlas.select(**args)
    if key=='close_view':
        from .viewer import close
        return close(**args)
    if key=='catalog' and not args:
        return dict(library.describe(),references=atlas.catalog(),interfaces=interface_catalog())
    ensure(setup_engine.ready(),'Нужна среда MY E3. Для установки выполните py -3.12 -I "'+
           str(ROOT/'setup_engine.py')+'" --install, затем вызовите doctor.')
    from . import access,build,projects,legacy,panel
    if key in ('view','report') and 'view_rules' in args:
        ensure(panel.handles(args['name']),'Правила вида применяются к многомодульному щиту')
    if key=='snapshot':
        from .portable import export
        return export(**args)
    if key=='view':
        from .viewer import view
        return view(**args)
    if key.startswith('panel_') or ('name' in args and key not in ('create','migrate') and panel.handles(args['name'])):
        if key=='optimize':ensure(args.get('impact'),'Приложите impact из inspect(section=impact)')
        if key not in ('start','compile','verify','optimize'):
            return panel.route(key,args)
        ensure(_acquire(),'Процесс занят расчётом. Запросите status.')
        dispatched=False
        try:
            if key=='start':
                ticket=_launch(_panel=True,**args)
                dispatched=True
                return ticket
            return panel.route(key,args)
        finally:
            if not dispatched:
                _busy.release()
    if key=='optimize':
        ensure(not set(args).intersection({'target','impact','preview'}),'Это настройки профиля щита')
        validate(args['settings'],SETTINGS)
    if key=='start':ensure('verify_build' not in args,'Фоновая проверка доступна для щита. Используйте verify')
    if key=='system':ensure('view'not in args and 'ref'not in args and args.get('mode')not in
                           ('pair_limits','electrical_observations','comparisons','source_ports','requests','relief','families','exchange','coordination','thermal','meters','bonds','voltages','field_data','contributions','peaks','reserves','survival','continuity',
                            'ports','fields','terminals','channels','replies','collisions','outages','held','deferred','losses','unassigned'),'Этот режим требует профиль щита')
    if key=='network':ensure('output' not in args,'Выбор цепи по output доступен для панели')
    if key=='evidence':
        ensure('limit' not in args and 'offset' not in args,'Страницы доступны для профиля panel')
    if key=='report':
        from .report import render
        return render(**args)
    actions=dict(create=new,inspect=projects.preview,propose=projects.propose,migrate=legacy.migrate,
                 compile=build.compile_project,verify=build.verify,optimize=optimize,start=_launch)
    if key=='catalog':
        return dict(access.catalog(**args),references=atlas.catalog(),interfaces=interface_catalog())
    if key in ('status','network','tree','system','evidence','timing','transition','compare','progress','experiment'):
        if key in ('tree','timing'):ensure('variant' not in args,'Параметр variant требует профиля щита')
        if key=='timing':ensure(not {'offset','limit'}&args.keys() and args.get('mode')not in ('fit','guards','edges','starts','ports','sets','triggers','bounds','memory','episodes','candidates','ownership','replies','deviations','restore','lifecycle','motion','decisions','strokes','missed'),'Этот режим требует профиль щита')
        if key=='system':ensure(args.get('mode')not in ('operators','operator_parts','groups','contrasts','state_columns','required_states','ac','ac_paths','phase_search','isolate','bonding','separate','inlets','mount'),'Этот режим требует профиль щита')
        if key=='progress':ensure(args.get('section')not in ('criteria','register'),'Этот режим требует профиль щита')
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
