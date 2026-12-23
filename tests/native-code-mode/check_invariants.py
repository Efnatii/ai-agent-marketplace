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

current=installed.get(home/'installation-1.0.12.json')
installed.verify_112(current)
changes={
    'Запущен старый движок':lambda d:d.update(engineLoaded=d['engineBefore']),
    'Потерян метод после продолжения':lambda d:d['roles'][2].update(visible=d['roles'][2]['visible']-1),
    'Подменены права':lambda d:d.update(policyUnchanged=False),
    'Не загружен навык':lambda d:d.update(visibleSkill=False),
    'Не сохранён откат':lambda d:d['installed'].update(backedUp=0),
    'Дублирование при подтверждении':lambda d:d.update(runtimeCalls=25),
    'Чужой исходник':lambda d:d['languageTransfer'][2]['value'].update(origin='role = "ROOT"'),
    'Взята версия соседнего чата':lambda d:d['languageTransfer'][2]['value']['versions'].update(owner=d['languageTransfer'][0]['value']['version']),
    'Перепутаны данные Code Mode':lambda d:d['languageTransfer'][3]['value']['codeMode'].update(owner='CHILD1'),
    'Значение потеряно при продолжении':lambda d:d['marketplace']['steps'][3]['values'].__setitem__(2,'B1'),
}
for label,mutate in changes.items():
    damaged=deepcopy(current)
    mutate(damaged)
    if damaged==current:raise RuntimeError(label)
    try:installed.verify_112(damaged)
    except AssertionError:continue
    raise RuntimeError(label)
print('Для 1.0.12 отклонено',len(changes),'подмен данных приёмки.')

spec = spec_from_file_location("verify_runtime", home / "verify_runtime.py")
runtime = module_from_spec(spec)
spec.loader.exec_module(runtime)
runtime.verify()
results = json.loads(runtime.RECEIPT.read_bytes())["results"]
probes = [
    ("Все потоки названы первым", runtime.verify_threads, "thread40",
     lambda d: d["other"][0].update(thread=d["thread"])),
    ("Правку исполнил чужой процесс", runtime.verify_threads, "thread40",
     lambda d: d["edit"].__setitem__(0, d["initial"] + 1)),
    ("Занятый процесс закрыт", runtime.verify_lifetime, "idle",
     lambda d: d["events"][3].update(active="cancelled")),
    ("Работа повторена другим процессом", runtime.verify_lifetime, "idle",
     lambda d: d["events"][-1].update(samePid=False)),
    ("Неверное время пересечения", runtime.verify_parallel, "parallel",
     lambda d: d["cases"][0]["rows"][0].update(end=0)),
    ("Тот же PID объявлен восстановленным", runtime.verify_recovery, "resilience",
     lambda d: d["checks"][0].update(new=d["checks"][0]["old"])),
    ("Пропущен получатель", lambda d: runtime.verify_values(results["exchange"], d), "allpairs",
     lambda d: d["cases"][21].update(results=str([[True] * 4] * 3 + [[True] * 3]))),
    ("Два победителя", lambda d: runtime.verify_values(results["exchange"], d), "allpairs",
     lambda d: d["cases"][22].update(winners=[0, 1])),
]
for label, validate, key, mutate in probes:
    damaged = deepcopy(results[key])
    mutate(damaged)
    if damaged == results[key]:
        raise RuntimeError(label)
    try:
        validate(damaged)
    except AssertionError:
        continue
    raise RuntimeError(label)
print("Для сеансов и обмена отклонено", len(probes), "подмен.")

def reject_corruption(original, validator, mutations):
    validator(original)
    for case,mutate in mutations.items():
        damaged=deepcopy(original)
        mutate(damaged)
        if damaged==original:raise RuntimeError(case)
        try:validator(damaged)
        except AssertionError:continue
        raise RuntimeError(case)
    return len(mutations)

active=installed.get(home/'installation-1.0.13.json')
services=installed.get(home/'evidence/services-113-installed.json')
extra=reject_corruption(active,installed.verify_113,{
    **changes,
    'Смешаны две галереи':lambda d:d['gallery'].update(screens=433),
    'Обновление взято от другого архива':lambda d:d.update(archive='0'*64),
})
extra+=reject_corruption(services,lambda d:installed.verify_services(active,d),{
    'Установленный движок подменён':lambda d:d.update(engine=active['engineBefore']),
    'Остался предыдущий коммит':lambda d:d['previousAttempt'].update(correctedRef=d['previousAttempt']['pinnedRef']),
    'Вызов не вернул результата':lambda d:d['current']['child']['calls'][0].update(result=False),
    'Статус выдан за полный ответ':lambda d:d.update(checkedPayloads=36),
    'Пропал дочерний вызов':lambda d:d['actualChild'].pop(),
})
fresh=json.loads(runtime.CURRENT.read_bytes())
extra+=reject_corruption(fresh,lambda d:runtime.verify_capture(d,'1.0.13',113),{
    **{name:(lambda d,field=key,patch=mutate:patch(d['results'][field])) for name,_,key,mutate in probes},
    'Пропал тест независимости':lambda d:d['sources'].pop('parallel'),
    'Подменён запущенный CLI':lambda d:d['results']['thread40'].update(cli='0'*64),
    'Заявлен другой пакет':lambda d:d.update(inventory='0'*64),
})
print('Для установленной 1.0.13 независимо отклонено',extra,'искажений.')
