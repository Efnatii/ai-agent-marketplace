"""Hardware cards, roles and finite realization rules. No executable recipes in files."""
from copy import deepcopy
from urllib.parse import urlparse
import re

from .common import ROOT, allowed, ensure, fields, integer, loads, number, pick, sequence, string, symbol

ROLES=('alarm','control','interlock')
FAMILIES=('interface','guided','auxiliary','pcb')
DEFAULT_PASSES=('direct','factor','expand','guard','duplicate','feedback','balance','cascade','substitute','synchronize','quiet')
PASSES=(*DEFAULT_PASSES,'opposite')
RECIPES=[
    dict(id='OPPOSITE',formal='X ⊻ Y = 1 ⇒ X & X = X & ¬Y',method='Один из пары НО подтверждается НЗ другого положения',requires='явная пара положений. Повторить проверку включения, смен режимов, тока и отказов'),
    dict(id='QUIET',formal='MAN ⇒ ¬AUTO',method='Проверка противоположного положения и парных НЗ групп',requires='эквивалентность в разрешённых режимах и проверка всех смен'),
    dict(id='CASCADE',formal='Y = F, Z = Y & G',method='Ответвление питания Z после Y',requires='общий источник, проверить всю нагрузку Y'),
    dict(id='SUBSTITUTE',formal='Y = F, Z = Y & G',method='Повторить F в независимой цепи Z',requires='нет обязательной группы Y. Повторно проверить отказы'),
    dict(id='SYNCHRONIZE',formal='A & B, A | B',method='Подбор фронтов групп в каждом узле дерева',requires='учесть обе стороны переключения, подтвердить перебором'),
    dict(id='FEEDBACK',formal='Y = F, Z = Y & G',method='Проверить Y и исходное условие F в цепи Z',requires='сохранить группу Y, проверить ресурсы и время'),
    dict(id='BALANCE',formal='A & B',method='Сравнить задержки включения и отпускания',requires='только разрешённые исполнения, без изменения уставок'),
    dict(id='AND',formal='A & B',method='Два последовательных контакта',requires='две разные группы'),
    dict(id='OR',formal='A | B',method='Параллельные ветви',requires='общие вход и выход'),
    dict(id='INV',formal='~A',method='Размыкающий контакт',requires='доступен НЗ'),
    dict(id='FACTOR',formal='(A & B) | (A & C)',method='A & (B | C)',requires='эквивалентность и повторный анализ отказа'),
    dict(id='GUARD',formal='Y ⇒ A',method='Добавочная группа A в общей линии Y',requires='обязательная проверка залипания'),
    dict(id='SPLIT',formal='A в двух ветвях',method='Распределить группы A по разным катушкам',requires='общий вход A сохраняется'),
    dict(id='OUTPUT',formal='Y → Z',method='Катушка от Y и группа в цепи Z',requires='учесть ток катушки и задержку'),
]
DEFAULTS=loads((ROOT/'catalog.json').read_text(encoding='utf-8'))['parts']


def check_card(x):
    keys=('code','designation','article','mm','umin','umax','ma_typ','operate_typ_ms','release_typ_ms',
          'lower_ma','upper_ma','contact','groups','coil','link','page','restriction','family','functions','basis')
    fields(x,keys,('price','on_ms','off_ms','min_signal_mv','time_basis'))
    if 'time_basis' in x:
        pick(x['time_basis'],('point','upper'))
        if x['time_basis']=='upper':
            ensure('on_ms' not in x and 'off_ms' not in x,'Для верхнего предела укажите только расчётную точку')
    if 'min_signal_mv' in x:
        integer(x['min_signal_mv'],1,24000)
    symbol(x['code'])
    for k in ('designation','article','contact','coil','link','page','restriction','basis'):
        string(x[k],1200)
    url=urlparse(x['link'])
    ensure(url.scheme=='https' and url.hostname and not url.username and not url.password,
           'В карточке нужна ссылка https на данные поставщика')
    pick(x['family'],FAMILIES)
    allowed(x['functions'],ROLES)
    number(x['mm'],.1,1000)
    ensure(abs(round(10*x['mm'])-10*x['mm'])<1e-7,'Ширина задаётся с шагом 0,1 мм')
    number(x['umin'],0,1000)
    number(x['umax'],x['umin'],1000)
    number(x['ma_typ'],.001,10000)
    number(x['lower_ma'],0,100000)
    number(x['upper_ma'],x['lower_ma'],100000)
    if 'price' in x:
        integer(x['price'],0,10**8)
    for k,ref in [('on_ms','operate_typ_ms'),('off_ms','release_typ_ms')]:
        number(x[ref],.001,60000)
        if k in x:
            pair=sequence(x[k],2)
            ensure(len(pair)==2,'Нужны обе границы задержки')
            number(pair[0],.001,x[ref])
            number(pair[1],x[ref],60000)
    pins=set()
    for g in sequence(x['groups'],16):
        ensure(type(g) is list and len(g)==3 and g[0] and (g[1] or g[2]),
               'Каждая группа содержит общий вывод, НЗ и НО. Пустой вывод обозначается null.')
        for p in g:
            if p is None:
                continue
            ensure(re.fullmatch('[A-Za-z0-9_-]{1,10}',string(p,10)) and p not in pins
                   and p.upper() not in ('A1','A2'),'Ошибка или повтор вывода')
            pins.add(p)
    return x


def index(cards):
    lib={}
    for c in sequence(cards,64):
        check_card(c)
        ensure(c['code'] not in lib,'Повтор кода карточки '+c['code'])
        lib[c['code']]=c
    return lib


def delay(card,closed):
    k,ref=('on_ms','operate_typ_ms') if closed else ('off_ms','release_typ_ms')
    nominal=card[ref]
    return list(card.get(k,[nominal,nominal]))


def describe():
    return dict(cards=deepcopy(DEFAULTS),roles=ROLES,families=FAMILIES,
                passes=PASSES,recipes=RECIPES,
                bounds='24 В DC. Указанные точечные задержки не задают паспортный диапазон.')
