"""Recompute paired local timings. Keeps installation, first and warm actions separate."""
from pathlib import Path
from statistics import median
import json, math, random
def check(ok,info):
    if not ok:raise ValueError(info)
def quantile(a,q):
    return sorted(a)[math.ceil(len(a)*q)-1]
def block(before,after):
    check(len(before)==len(after)==20 and min(*before,*after)>0,'Количество и единицы пар')
    gain=lambda b,a:100*(1-median(a)/median(b))
    seed=random.Random(20261227)
    stats=[]
    for r in range(10000):
        ids=seed.choices(range(len(before)),k=len(before))
        stats.append(gain([before[i]for i in ids],[after[i]for i in ids]))
    ci=[quantile(stats,x)for x in (.025,.975)]
    b,a=quantile(before,.9),quantile(after,.9)
    return {'n':20,'median':[round(median(t),3)for t in (before,after)],
            'p90':[b,a],'gain':round(gain(before,after),3),'ci':[round(i,3)for i in ci],
            'accepted':gain(before,after)>=15 and ci[0]>0 and a<=b*1.1}
def stats(proof):
    rows=proof['pairs']
    check(len(rows)==40 and sum(len(t['outcomes'])for t in rows)==240,'Не хватает первичных результатов')
    check(all(len({json.dumps(t[key],sort_keys=True)for t in rows})==1 for key in ('client','scripts','driverHash')),'Разные входы')
    a,b=[],[]
    data={}
    for i in range(20):
        subset=[row for row in rows if row['index']==i]
        check(len(subset)==2 and all(row['order']==(['22','23']if i%2==0 else['23','22'])for row in subset),'Нарушен порядок')
        for j in (0,1):
            r,=[t for t in subset if t['version']=='1.0.2'+str(2+j)]
            check(r['complete'] and r['stage']=='data' and all(t['ok'] for t in r['outcomes']),'Ошибка или таймаут')
            check([v['case'] for v in r['outcomes']]==['table','short','parallel']*2,'Исчезла задача')
            check([v['mode']for v in r['outcomes'][::3]]==['fresh','warm'],'Разный режим')
            check(all(v['calls']==(3 if v['case']=='parallel' else 1)for v in r['outcomes']),'Разный маршрут')
            check(all(v['result']['before']==0 and v['result']['after']==3 for v in r['outcomes'][::3]),'Потеря нулевого количества')
            if j:check(r['query']['result']['first']=='table.diff' and r['query']['calls']==1,'Неверная подсказка')
            (b if j else a).append(r)
        check([v['result'] for v in a[-1]['outcomes']]==[v['result']for v in b[-1]['outcomes']],'Ответы разошлись')
    for key,fn in [('connection',lambda t:t['open_ms']),('first',lambda t:t['outcomes'][0]['end_to_end_ms']),
                   ('first_tool',lambda t:t['outcomes'][0]['ms']),('reuse',lambda t:t['outcomes'][3]['ms']),
                   ('lookup',lambda t:median(u['ms']for u in t['outcomes'][1::3])),
                   ('batch',lambda t:median(u['ms']for u in t['outcomes'][2::3]))]:
        data[key]=block(*([fn(x)for x in group]for group in(a,b)))
    data['query_ms']=round(median(t['query']['ms']for t in b),3)
    data['calls']=sum(x['calls']for t in rows for x in t['outcomes'])+len(b)
    data['cell_tokens']=[sum(x['cell']for t in group for x in t['outcomes'])for group in (a,b)]
    data['output_tokens']=[sum(x['output']for t in group for x in t['outcomes'])for group in (a,b)]
    return data
if __name__=='__main__':
    record=json.loads((Path(__file__).resolve().parents[1]/'evidence/matched-123.json').read_bytes())
    out=stats(record)
    check(out==record['summary'],'Сводка изменилась')
    print(json.dumps(out,ensure_ascii=False,indent=1))
