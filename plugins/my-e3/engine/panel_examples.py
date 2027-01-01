"""Ordinary JSON input documents for reproducible examples. No equipment is certified here."""
from hashlib import sha256
from pathlib import Path
from .common import ensure,loads

CASES=('staircase','reverser','pumps','ventilation','ats_three','dc_switchboard','heating')


def read(case):
    ensure(case in CASES,'Неизвестный пример')
    raw=(Path(__file__).parent.parent/'resources'/'examples'/(case+'.json')).read_bytes()
    example=loads(raw.decode('utf-8'))
    src=dict(file=case+'.json',sha256=sha256(raw).hexdigest(),
             edition='demo-1',sheet='requirements',date='2026-12-31')
    records=[dict(row=i+1,id=x['id'],text=x['text'],rest='',area=example['title'],lead='',
                  mode='input',source=src['file'],locator='requirements['+str(i)+']',scope='direct',
                  groups=['FUNCTION'],reason='Условие учебной модели')
             for i,x in enumerate(example['requirements'])]
    return dict(title=example['title'],register=dict(source=src,records=records,criteria=[]),
                compose=example['compose'],scope='Учебная модель. Все параметры заданы для проверки алгоритма.')
