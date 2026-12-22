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
