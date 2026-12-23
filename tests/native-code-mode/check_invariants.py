"""Результат пересчёта нельзя подтвердить с пропусками, дубликатами или другой версией."""
from pathlib import Path
from copy import deepcopy
import json
from importlib.util import spec_from_file_location, module_from_spec
home=Path(__file__).resolve().parent
spec=spec_from_file_location("verify_measurements",home/'verify_measurements.py')
v=module_from_spec(spec)
spec.loader.exec_module(v)
data=json.loads((home/'measurements-1.0.7.json').read_bytes())
v.load_data(data)
def bad(case,mutate):
    q=deepcopy(data)
    mutate(q,q['groups']['desktop-e7']['arms']['reduced'],q['groups']['cli-kns']['arms']['direct'])
    if q==data:raise RuntimeError('В тесте нет изменения. '+case)
    try:v.load_data(q)
    except ValueError as error:print(case, str(error).replace('Не пройдена проверка ',''))
    else:raise RuntimeError('Ошибка не распознана. '+case)
bad('release',lambda q,r,c:q.update(inventory='0'*64))
bad('paid',lambda q,r,c:q.update(inference=True))
bad('timeout',lambda q,r,c:c[2].update(ok=False))
bad('lost',lambda q,r,c:r.pop())
bad('result',lambda q,r,c:r[1].update(verified='0'*64))
bad('tab',lambda q,r,c:r[4].update(widget=False))
bad('height',lambda q,r,c:r[6].update(changes=2))
bad('trace',lambda q,r,c:r[8].update(trace=r[2]['trace']))
bad('pair',lambda q,r,c:r[1].update(temp='cold'))
bad('order',lambda q,r,c:c[0].update(position=c[0]['position']%5+1))
bad('count',lambda q,r,c:c[12].update(calls=1))
bad('ms',lambda q,r,c:c[5].update(ms=0))
bad('repeat',lambda q,r,c:c[2].update(receipt=c[0]['receipt']))
print('Проверены корректная запись и 13 целенаправленных искажений.')

# Проверяем семантику отдельно от отпечатка файла. Иначе любое изменение
# могло бы остановить тест на контрольной сумме до анализа самих полей.
if not __debug__:
    raise SystemExit('Проверки условий требуют запуска без -O.')
spec=spec_from_file_location('installation',home/'verify_installation.py')
installed=module_from_spec(spec)
spec.loader.exec_module(installed)
record=installed.get(home/'installation-1.0.11.json')
release=installed.get(home/'kit/evidence/release-111.json')
installed.verify_receiver(record,release)
alterations={
    'Потерян сеанс после установки': lambda r:r['marketplace']['steps'].pop(),
    'Изменена политика': lambda r:r['installed'].update(policyPreserved=False),
    'Загружена прежняя версия': lambda r:r['installed'].update(freshConnection='1.0.10'),
    'Изменена другая схема': lambda r:r['installed'].update(otherSchemasPreserved=False),
    'Изменение содержит весь исходник': lambda r:r['edits']['checks'][6].update(full=True),
    'Принята устаревшая версия': lambda r:r['edits']['checks'][13].update(error=False),
    'Откат вернул неверное число': lambda r:r['edits']['checks'][-1].update(value='540.00'),
    'Модель вытеснила бесплатный маршрут': lambda r:r['free']['usage'].update(cost=1),
    'Детали прочитаны до завершения поиска': lambda r:next(e for e in r['kns']['events'] if e['name']=='detail').update(start=0),
    'PowerShell пропустил параллельное исполнение': lambda r:r['exchange']['overlapMs'].__setitem__(1,0),
    'Смешаны ветви': lambda r:r['exchange']['flow'][1].update(edited='CHILD3'),
    'Потерян SDK у субагента': lambda r:r['roles']['nativeAndSdk'][1].__setitem__(1,False),
    'Время чтения выдано за полный интерфейс': lambda r:r['history'].update(component='gui'),
}
for label,mutate in alterations.items():
    damaged=deepcopy(record)
    mutate(damaged)
    if damaged==record:raise RuntimeError('Не сработала подмена. '+label)
    try:installed.verify_receiver(damaged,release)
    except AssertionError:continue
    raise RuntimeError('Проверка пропустила искажение. '+label)
print('Для рабочего подключения 1.0.11 отклонено',len(alterations),'подмен. Исходная запись прошла проверку.')
