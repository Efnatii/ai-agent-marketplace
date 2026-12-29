"""Original hypothetical bench cases. They carry no project or customer data."""
from copy import deepcopy

from .timer import DEFAULT
from .library import DEFAULTS


def row(key,text,kind,**rule):
    return dict(id=key,text=text,source='Учебное задание MY E3',address='пункт '+key,
                edition='2',check=dict(kind=kind,**rule))


def rail():
    return row('DC.1','Питание 24 В. Шина до 200 мА, минимум на активной нагрузке 22 В. '
               'Общий провод питания и возврат вместе 0,5 Ом, замкнутая группа 0,1 Ом. '
               'Суммарная ширина корпусов до 160 мм. Это условия модели, не паспорт.',
               'supply',mv=24000,limit_ma=200,min_mv=22000,feed_mohm=500,contact_mohm=100,width_mm=160)


def pulse(out='RUN'):
    return row('T.1','От команды до допуска не более 220 мс, при паузе до 310 мс. '
               'После последнего возобновления ток строго дольше 150 мс. При совпадении событий STOP имеет приоритет. '
               'Приём тока 5…15 мс, положение ещё через 30…50 мс, запуск нагрузки после отключения через 10…30 мс. '
               'Пауза 60…90 мс от первого тока. Разброс ±5 мс.', 'pulse',
               output=out,limits=deepcopy(DEFAULT))


def sensor():
    return row('AN.1','Давление до 35 кПа снимает сигнал, от 65 кПа выдаёт. Шум ±3 кПа. '
               'Погрешность установки ±1 кПа. Между порогами сохраняется последнее состояние.',
               'analog',signal='LEVEL',units='кПа',off_at=35,on_at=65,noise=3,tolerance=1,
               low=[35,45],high=[51,65])


def function(key,title,signal,expr,role='control',ma=10):
    return row(key,title+f' Нагрузка {ma} мА.','function',output=signal,expr=expr,role=role,load_ma=ma)


def definition(key,title,expr):
    return dict(refs=[key],title=title,expr=expr)


def module():
    return dict(requirements=[
        row('I.1','Дискретные входы A, B и состояние порогового канала LEVEL.','inputs',signals=['A','B','LEVEL']),
        function('F.1','Готовность требует A и хотя бы один из B или LEVEL.','READY','A & (B | LEVEL)','interlock'),
        row('G.1','При A=0 готовность запрещена даже при залипании одного контакта.',
            'guard',input='A',output='READY',fault='contact'),
        sensor()
    ],logic={'READY':definition('F.1','Готовность','(A & B) | (A & LEVEL)')})


def services():
    return dict(requirements=[
        rail(),
        row('I.2','Режим AUTO или MAN, останов STOP и местный свет LOCAL.','inputs',
            signals=['AUTO','MAN','STOP','LOCAL']),
        row('S.1','На установившемся режиме выбрано ровно одно положение AUTO или MAN.',
            'selector',signals=['AUTO','MAN']),
        function('F.2','Пуск требует готовности, режима AUTO и отсутствия STOP.','RUN','READY & AUTO & ~STOP'),
        function('F.3','Показать ручной режим при наличии готовности.','HAND','READY & MAN','alarm'),
        function('F.4','Местное освещение включается от LOCAL.','LIGHT','LOCAL','alarm'),
        function('F.5','Сигнал отказа, когда отсутствует A или снят сигнал LEVEL.','WARN','~A | ~LEVEL','alarm'),
        row('X.1','Выходы RUN и HAND взаимно исключены в устойчивом состоянии.',
            'mutex',outputs=['RUN','HAND']),
        row('S.2','При подаче питания с устойчивым входом выдача RUN до 30 мс.',
            'settle',output='RUN',max_ms=30),
        pulse()
    ],logic={
        'RUN':definition('F.2','Команда пуска','(READY & AUTO) & ~STOP'),
        'HAND':definition('F.3','Местный режим','READY & MAN'),
        'LIGHT':definition('F.4','Освещение','LOCAL'),
        'WARN':definition('F.5','Сигнал отказа','~A | ~LEVEL')
    })


def demo():
    a=module()
    b=services()
    return dict(requirements=a['requirements']+b['requirements'],logic={**a['logic'],**b['logic']})


def margin():
    spec=demo()
    spec['requirements'].append(row('TS.1',
        'При смене устойчивых входов запас разделения на READY и RUN не менее 1000 мкс. '
        'Сдвиг входов до 500 мкс, дополнительное отклонение задержки каждого реле ±250 мкс. '
        'Учебный режим проверки, не паспортные допуски.',
        'separation',outputs=['READY','RUN'],skew_us=500,tolerance_us=250,minimum_us=1000))
    spec['settings']=dict(catalog=['P1','P2','P4','MR1','K24'],budget=24)
    return spec


def selector():
    from .library import PASSES
    spec=margin()
    spec['settings'].update(passes=list(PASSES),budget=32,
                            objectives=['warnings','housings','width','coil_ma'])
    rail=next(x for x in spec['requirements'] if x['id']=='DC.1')
    rail['text']+=' Для проверки предела тока учесть снижение сопротивления катушек и нагрузок до 10 %.'
    rail['check']['r_minus_pct']=10
    return spec


def two():
    return dict(requirements=[
        rail(),
        row('INPUT','Два изолированных выхода от двоичной команды A.','inputs',signals=['A']),
        function('ONE','Первый выход повторяет команду A.','OUT1','A'),
        function('TWO','Второй выход повторяет команду A.','OUT2','A','alarm')
    ],logic={'OUT1':definition('ONE','Выход I','A'),'OUT2':definition('TWO','Выход II','A')})


def change():
    return dict(id='DEC.1',text='Для готовности проверить отказ всего механизма одного реле A.',
        source='Учебная проверка',address='протокол 1',edition='3',level=1,target='G.1',action='replace',
        reason='У двух групп одной катушки общий механизм',
        check={'kind':'guard','input':'A','output':'READY','fault':'mechanism'})


def apparatus():
    """All operator signals are post-contact electrical levels. No safety claim."""
    x=selector()
    rows={r['id']:r for r in x['requirements']}
    for ref,operators,text in (
        ('I.1',dict(A='push_nc',B='push_no'),'A — размыкающая кнопка, B — замыкающая.'),
        ('I.2',dict(LOCAL='switch_no',STOP='push_no'),'LOCAL — выключатель. STOP — учебная замыкающая кнопка.')):
        rows[ref]['check']['operators']=operators
        rows[ref]['text']+=' '+text+' Единица означает замкнутый контакт.'
    for ref,receiver,label in [('F.2','receiver','Вход приёмника'),('F.3','indicator','Лампа режима'),
                               ('F.4','lighting','Светильник'),('F.5','indicator','Лампа отказа')]:
        rows[ref]['check']['receiver']=receiver
        rows[ref]['text']+=' '+label+'. Резистивная модель 24 В без пускового тока.'
    return x


def devices():
    """Exercise three independent predicates on a source, a drive and a contactor."""
    project=apparatus()
    project["requirements"].extend([
        row("DEV.DC","Для питания цепей 24 В DC обеспечить запас по току 25 % и вход 230 В AC.",
            "equipment",role="dc_source",category="SUPPLY",reserve_pct=25,
            articles=["6EP3333-7SB00-0AX0","WDR-240-24"],
            criteria=[dict(property="input_voltage_AC",unit="V AC",op="contains",value=230)]),
        row("DEV.S2","Сверить минимальную непрерывную длительность команды RUN с порогом S2 привода.",
            "equipment",role="drive_window",category="MOTOR",command="S2",output="RUN",articles=["357178"]),
        row("DEV.KM","Для RUN нужны не менее четырёх главных замыкающих полюсов и диапазон катушки с точкой 24 В DC.",
            "equipment",role="catalog",category="CONTACTOR",output="RUN",
            articles=["LC1G225BEEA","1SFL487102R1111"],
            criteria=[dict(property="main_poles_NO",unit="count",op="ge",value=4),
                      dict(property="coil_voltage",unit="V DC",op="contains",value=24)])
    ])
    return project


def example(case='system'):
    which={'system':demo,'devices':devices,'two':two,'module':module,'consumer':services,'margin':margin,'selector':selector,'apparatus':apparatus,
           'library':lambda:dict(requirements=[],logic={},cards=[dict(next(q for q in DEFAULTS if q['code']=='G6'),code='SAMPLE6',
                                      basis='Демонстрационная копия карточки. Сверить по паспорту.')])}
    if case not in which:
        raise ValueError('Выберите system, apparatus, devices, margin, selector, two, module, consumer или library')
    return dict(spec=which[case](),amendment=change(),
                note='Пара module и consumer предназначена для подключения с явной фиксацией версии.')
