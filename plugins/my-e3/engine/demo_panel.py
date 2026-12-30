"""Self-contained teaching inputs for the same public P0 → compose → bind → explore tools."""
from hashlib import sha256


def panel():
    terms={
        'SUPPLY':'Две секции по 415 В. Рабочее освещение питается от секции A после своего ввода. В норме и при передаче всех нагрузок на ввод A оставить на нём не менее 4 А запаса из 16 А.',
        'DC':'Управление 24 В сохраняется при потере любой одной секции.',
        'TEMP':'Выдать сигнал через 20 мс непрерывного перегрева выше 60 °C. Снять при снижении до 55 °C.',
        'LAMP':'Нажатие кнопки проверки включает сигнальную лампу. Потеря питания снимает команду.'}
    source=dict(file='teaching.txt',edition='EX1',sheet='Example',date='2026-01-01',
                sha256=sha256(('\n'.join(terms.values())).encode('utf8')).hexdigest())
    records=[dict(row=i,id=k,text=terms[k],area='Модель',rest='',lead='',mode='input',
                  source=source['file'],locator=str(i),scope='direct',groups=['PANEL'],reason='Учебный пример')
             for i,k in enumerate(('SUPPLY','DC'),2)]
    criteria=[dict(id=k,text=terms[k],source=source['file'],sha256=sha256(terms[k].encode()).hexdigest())
              for k in ('TEMP','LAMP')]
    grid=['SUPPLY']
    power=[{'class':'entry','id':'IN_'+s,'zone':s,'phase':'3L','domain':'AC415','poles':4,
            'title':'Ввод '+s,'tag':'CB_'+s,'amps':63,'trip':40,'curve':'C','refs':grid} for s in 'AB']
    power.extend([
        {'class':'tie','id':'LINK','zone':'A','phase':'3L','domain':'AC415','poles':4,
         'fast':True,'separate':True,'title':'Связь секций','tag':'CB_LINK','amps':63,'trip':32,'curve':'C','refs':grid},
        {'class':'feeder','id':'LIGHT','zone':'A','phase':'L1','domain':'AC240','poles':2,
         'title':'Освещение','tag':'CB_L','amps':16,'curve':'C','rcd':'NONE','refs':grid,'kw':2.4,'factor':1.}])
    for i,allowed in enumerate((['L1','L2'],['L1','L2','L3']),1):
        power.append(dict(power[-1],id='HEAT'+str(i),title='Нагреватель '+str(i),tag='CB_H'+str(i),
                          zone='B',phase='AUTO',allowed_phases=allowed))
    modes=[dict(id=k,title=label,category='ac_case',refs=grid,
                values=dict(grid=g,v_ln=240,v_ll=415,source_a=16,source_b=16))
           for k,g,label in [('BOTH','split','Оба ввода'),('LEFT','only_A','Ввод A'),('RIGHT','only_B','Ввод B')]]
    r=['DC']
    bank={'class':'dc_bank','id':'CTRL','zone':'CONTROL','phase':'DC','domain':'DC24','title':'Оперативное питание',
          'refs':r,'va':60,'factor':1.,'continuity':dict(states=['A','B'],steady_ma=300,peak_ma=1200,peak_ms=50,
                                      low_v=22,high_v=26,ready_ms=40)}
    card=dict(refs=r,require={},source='Учебные данные. Для подбора изделий неприменимы.')
    supply=dict(card,id='UNIT',title='Преобразователь',category='dc_source',
                limits=dict(rated=24,input_v=240,current=1,peak_a=2,peak_ms=50,low_v=23.7,high_v=24.5,make_ms=25))
    block=dict(card,id='BLOCK',category='dc_block',title='Развязка',
               limits=dict(rated=24,current=1,peak_a=1.5,peak_ms=50,loss_v=.4,blocking=True))
    dc=dict(id='AUX',title='Питание управления',applies=r,resources=[supply,block],duties=[bank],
            inputs={'LIVE':dict(kind='supply',source='CONTROL',domain='DC24',title='Готовность питания',refs=r)})
    r=['TEMP']
    timer=dict(card,id='TEST_TIME',title='Учебный таймер',article='TEST_TIME',category='time_unit',refs=r,
               behaviors=['ton'],limits=dict(model='TEST',dc=True,low_v=20,high_v=28,min_ms=2,release_ms=2,
                                            ms=1,tolerance=0,open_ms=1))
    sensor=dict(kind='analog',title='Перегрев',refs=r,unit='°C',direction='above',threshold=60,
                hysteresis=5,on_invalid=True)
    alarm=dict(title='Длительный перегрев',expr='HOT',behavior='ton',delay_ms=20,supply='LIVE',
               domain='DC24',role='alarm',refs=r)
    common=dict(applies=['TEMP','LAMP','DC'])
    command=dict(title='Индикация',expr='ALARM | TEST',supply='LIVE',domain='DC24',role='indicator',refs=['LAMP'])
    test=dict(kind='button',title='Проверка лампы',refs=['LAMP'],domain='DRY')
    def initial():
        return dict(t=0,set=dict(LIVE=True,HOT=dict(unit='°C',value=30),TEST=False))
    def at(t,formula):
        return dict(t=t,expr=formula)
    hot=dict(id='HEAT',title='Перегрев и охлаждение',refs=['TEMP','LAMP'],
             steps=[initial()]+[dict(t=t,set={'HOT':dict(unit='°C',value=v)})for t,v in ((5,62),(26,56),(40,55))],
             expect=[at(24,'~ALARM & ~SHOW'),at(25,'ALARM & SHOW'),at(26,'ALARM & SHOW'),at(40,'~ALARM & ~SHOW')])
    lost=dict(id='LOSS',title='Потеря питания',refs=['LAMP','DC'],
              steps=[initial(),dict(t=8,set=dict(TEST=True)),dict(t=14,set=dict(LIVE=False)),
                     dict(t=19,set=dict(TEST=False,LIVE=True))],
              expect=[at(0,'~SHOW'),at(8,'SHOW'),at(14,'~SHOW'),at(19,'~SHOW')])
    rules=[dict(id='DEADLINE',title='Время срабатывания',given='HOT & LIVE',must='ALARM',refs=['TEMP'],
                mode='transition',within_ms=20,response='rise'),
           dict(id='DARK',title='Снятие команды',given='~LIVE',must='~SHOW',refs=['LAMP'])]
    blocks=[dict(id='AC',title='Две секции и освещение',applies=grid,duties=power,modes=modes),dc,
            dict(id='MEASURE',title='Контроль температуры',applies=r,inputs={'HOT':sensor},logic={'ALARM':alarm},resources=[timer]),
            dict(common,id='PILOT',title='Сигнализация',inputs={'TEST':test},logic={'SHOW':command},
                 scenarios=[hot,lost],properties=rules)]
    def check(n,b,kind,title,**args):
        return dict(id=n,ref=b,quote=terms[b],kind=kind,title=title,use='condition',**args)
    checks=[check('ORIGIN','SUPPLY','feed_origin','Секция рабочего освещения',service='LIGHT',expected='A'),
            check('SPARE_A','SUPPLY','ac_reserve','Запас первого ввода',service='IN_A',profiles=['BOTH','LEFT'],min_reserve_a=4),
            check('HEATING','TEMP','scenario','Обязательная задержка',case='HEAT'),
            check('LOSS_TEST','LAMP','scenario','Проверка при пропадании питания',case='LOSS'),
            *[check('ON_'+s,'DC','supply_state','Работа от '+s,input='LIVE',profile='only_'+s,expected='on')for s in 'AB']]
    options=[dict(id='T'+str(ms),title='Выдержка '+str(ms)+' мс',
                  logic=dict(ALARM=dict(expr='HOT',delay_ms=ms,refs=['TEMP'])))for ms in (10,30)]
    return dict(profile='mixed-panel/1',source_text='\n'.join(terms.values()),
        register=dict(source=source,records=records,criteria=criteria),
        compose=dict(modules=blocks,settings=dict(controls=dict(TEST=dict(family='3SU1',service='ordinary',
                             action='pressed_high',color='black',refs=['LAMP'])))),
        bind=dict(contracts=checks),explore=dict(options=options),
        expected='В опыте HEAT при 10 мс сигнал включится рано, при 30 мс опоздает. При 20 мс команда SHOW следует за ALARM в момент 25 мс.',
        scope='Пример входных данных. Параметры приборов и нагрузки заданы для обучения. Приёмка изделия не выполняется.')
