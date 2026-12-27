"""A separate paired study of the path from spawning App Server to MCP readiness."""
from pathlib import Path
import json,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent))
from matched_123 import block,check
def stats(items):
    check(len(items)==40 and all(i['ok']for i in items),'Нужны 20 завершённых пар')
    a,b=[[i for i in items if i['version']==v]for v in ('22','23')]
    check([x['index']for x in a]==[x['index']for x in b]==list(range(20)),'Нарушены пары')
    check([x['version'] for x in items]==['22','23','23','22']*10,'Нарушено чередование')
    check(all(len({x[k]for x in items})==1 for k in ('cli','source','driver')),'Разные условия')
    check(len({t['build']for t in a})==len({t['build']for t in b})==1 and a[0]['build']!=b[0]['build'],'Смешаны версии')
    for t in items:
        check(abs(t['ready']-t['initialize']-t['thread']-t['services'])<.01,'Неверное разбиение времени')
        check(t['opened']>=t['ready']and t['first']>0,'Неверные часы')
    return {k:block(*([row.get(k,row['runtime'].get(k))for row in group]for group in (a,b)))for k in
      ('initialize','thread','services','ready','opened','connected_ms','first')}
if __name__=='__main__':
    data=json.loads((Path(__file__).resolve().parents[1]/'evidence/connect-123.json').read_bytes())
    out=stats(data['pairs'])
    check(out==data['summary'],'Сводка изменилась')
    print(json.dumps(out,indent=1))
