"""Recompute paired statistics from receipts or measure a fresh 50,000-row calculation locally."""
from __future__ import annotations
import argparse, statistics, math, hashlib, json, tempfile, sys, random, time, os
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
def need(ok,why):
    if not ok:raise ValueError(why)
def p90(a):return sorted(a)[math.ceil(.9*len(a))-1]
def median(v):return statistics.median(v)
def rounded(v):return round(v,4)
def summarize(pairs):
    """One bootstrap unit is a pair of connections, keeping its cold/warm observations together."""
    x={};u=[];v=[]
    for ref in pairs:
        i=ref['i'];a=ref['before'];b=ref['after']
        need(math.isfinite(a)and math.isfinite(b)and a>0 and b>0,'Нет положительного времени')
        u.append(a);v.append(b);x.setdefault(i,[]).append((a,b))
    batch=list(x.values())
    ratio=lambda a,b:100*(1-median(b)/median(a))
    gain=ratio(u,v)
    rng=random.Random(121)
    samples=[]
    for _ in range(8000):
        data=[s for unit in rng.choices(batch,k=len(batch))for s in unit]
        a,b=zip(*data)
        samples.append(ratio(a,b))
    samples.sort()
    lower=samples[199];upper=samples[7799]
    tail=p90(v)/p90(u)
    valid=all(rec.get('ok',True) for rec in pairs)
    return dict(n=len(u),clusters=len(x),before=rounded(median(u)),after=rounded(median(v)),p90_before=rounded(p90(u)),
        p90_after=rounded(p90(v)),p90_change=rounded(100*(tail-1)),gain=rounded(gain),interval=[rounded(lower),rounded(upper)],
        paired_ms=rounded(median([a-b for a,b in zip(u,v)])),wins=sum(b<a for a,b in zip(u,v)),valid=valid,
        threshold=bool(valid and len(u)>=20 and gain>=15 and lower>0 and tail<=1.1))
def tables(rows):
    result={}
    for name in ('kns','pages','small','book'):
        result[name]={}
        for group in ('all','cold','warm'):
            selected=[r for r in rows if r['case']==name and group in ('all',r['stage'])]
            need(len(selected)==(20 if group=='all'else 10),name)
            stats=summarize([dict(i=v['i'],before=v['before']['end_to_end'],after=v['after']['end_to_end'],ok=v['before']['ok']and v['after']['ok'])for v in selected])
            for key in ('tokens_in','tokens_out','schema_tokens','tx','rx','http_body','rounds','model_requests','turn_ms','cold_ms','gap_ms','overlap_ms','kit_count','tool_calls','repl_spawn_ms'):
                if all(r[arm].get(key)is not None for r in selected for arm in ('before','after')):
                    stats[key]=[rounded(median([r[arm][key]for r in selected]))for arm in ('before','after')]
            result[name][group]=stats
    return result
def calculate():
    """One shared process. Warm, in-memory Decimal baseline. Include cold initialization separately."""
    plugin=Path(os.getenv('NATIVE_TEST_PLUGIN')or ROOT/'plugins/native-code-mode')
    lib,=(plugin/'native-releases').iterdir()
    sys.path.insert(0,str(lib))
    from native_lab import execute
    def watch(fn):
        a=time.perf_counter_ns()
        value=fn()
        return value,rounded((time.perf_counter_ns()-a)/1e6)
    n=50000
    rows=[dict(n=i,price=10+i%107,qty=i%23)for i in range(n)]
    multiplier=Decimal('1.2')
    def full():
        base=total=fixed=Decimal(0)
        for r in rows:
            price=Decimal(r['price'])
            subtotal=price*Decimal(r['qty'])
            base+=subtotal;total+=subtotal*multiplier;fixed+=2*price
        return {'base':base,'total':total,'fixed':fixed}
    pairs=[]
    with tempfile.TemporaryDirectory(prefix='native-calc-121-')as area:
        ctx=dict(root=area,chat='bench',session='t',call='t',kernel='k',policy='local')
        spec=dict(name='order',key='n',formulas={'base':'qty * price','total':'base * 1.2','fixed':'price * 2'},limit=3)
        def update(**opts):return execute({**ctx,'op':'calc.update'},{**spec,**opts})
        def check(row,expected,m):
            need(row['count']==n and row['calculated_rows']==m and row['changed']==m,'Расхождение количества строк')
            need({k:Decimal(v)for k,v in row['totals'].items()}==expected,'Несовпадение сумм')
        old0,a0=watch(full)
        init,b0=watch(lambda:update(source=rows))
        check(init,old0,n)
        ver=init['version']
        for i in range(20):
            keys=[i,25000+i,49999-i]
            patch=[dict(n=k,qty=rows[k]['qty']+1)for k in keys]
            for r in patch:rows[r['n']].update(r)
            if i%2:
                new,b=watch(lambda:update(changes=patch,if_version=ver));old,a=watch(full)
            else:
                old,a=watch(full);new,b=watch(lambda:update(changes=patch,if_version=ver))
            ver=new['version'];check(new,old,3)
            need(new['calculated_cells']==6 and new['reused_rows']==n-3,'Пересчитаны лишние ячейки')
            pairs.append(dict(i=i,before=a,after=b,ok=True,cells=new['calculated_cells'],version=ver,amount=str(old['total'])))
        seen=set()
        for start in range(0,n,5000):
            block=execute({**ctx,'op':'calc.page'},dict(name='order',version=ver,start=start,limit=5000))
            for r in block['rows']:
                k=r['n'];v=rows[k]
                need(k not in seen and all(r[f]==v[f]for f in v),'Повтор или подмена данных')
                base=v['price']*v['qty']
                need(Decimal(r['base'])==base and Decimal(r['total'])==base*multiplier and Decimal(r['fixed'])==2*v['price'],'Неверная строка')
                seen.add(k)
        need(len(seen)==n,'Пропуск строк')
        storage=sum(p.stat().st_size for p in Path(area).rglob('*') if p.is_file())
    stats=summarize(pairs)
    # No extrapolation to Desktop, transport or a different workload.
    saved=stats['before']-stats['after']
    return dict(method='Python, Decimal, same process, generated data, excluding shared input creation',n=n,cold=[a0,b0],
        pairs=pairs,stats=stats,verified=len(seen),bytes=storage,
        amortization=math.ceil(max(b0-a0,0)/saved)if saved>0 else None)
def validate(record):
    need(record['connection']['stats']==summarize(record['connection']['pairs']),'Подключение')
    need(record['calculation']['stats']==summarize(record['calculation']['pairs']),'Пересчёт')
    need(record['calculation']['verified']==50000,'Полнота пересчёта')
    for group in ('pilot_route','before_explicit','release_route','identical_route'):
        series=record[group]
        need(series['stats']==tables(series['observations']),group)
        seen=set()
        for v in series['observations']:
            key=(v['case'],v['i'],v['stage'])
            need(0<=v['i']<10 and key not in seen and v['stage']in ('cold','warm'),key)
            seen.add(key)
            a,b=v['before'],v['after']
            need(a['ok'] and b['ok'] and a['proof']==b['proof'] and a['expected_hash']==b['expected_hash'],key)
            if group=='identical_route':
                need(a['cell_hash']==b['cell_hash'] and len(a['cell_hash'])==64,'Программа в контроле изменилась')
            for item in [a,b]:
                need(item['model_requests']==0 and abs(item['turn_ms']+item['cold_ms']-item['end_to_end'])<.002,key)
                need(item['tool_calls']==len(item['events'])>=1 and item['tokens_out']>0,key)
                need(all(e['end']>=e['start'] and e['status']=='completed' and not e['failed'] for e in item['events']),key)
                need(item['answer_hash']==item['expected_hash'],'Ответ отличается от ожидаемого')
                need((item['cold_ms']>0)==(v['stage']=='cold'),'Порядок запусков')
            if v['case']=='kns':
                need(a['proof']['lines']==208 and b['proof']['parts']==6 and b['concurrent']>0,'КОМПАС')
            if v['case']=='pages':need(len(b['proof']['parts'])==11,'Неполное чтение Э7')
        need(len(seen)==80,'Неполная серия')
    same=record['identical_route']['protocol'];final=record['release_route']['protocol']
    for group in ('pilot_route','before_explicit','identical_route'):
        earlier=record[group]['protocol']
        for key in ('app_server','inputs','driver','policy','build','rg','tok','tokenizer'):
            need(earlier[key]==final[key],key)
        need(earlier['plugins']['before']==final['plugins']['before'],'Контрольная версия')
    for name in ('app_server','inputs','plugins','driver','policy','build','rg','tok','tokenizer','prior'):
        need(same[name]==final[name],name)
    need(same['plugins']['before']['version']=='1.0.20' and same['plugins']['after']['version']=='1.0.21','Версии')
    need(len(record['connection']['pairs'])==20 and len(record['calculation']['pairs'])==20,'Число пар')
    return True
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure',type=Path)
    parser.add_argument('--results',type=Path,default=ROOT/'evidence/compare-121.json')
    args=parser.parse_args()
    if args.measure:
        report=calculate()
        with args.measure.open('x',encoding='utf8')as f:json.dump(report,f,ensure_ascii=False,indent=2)
        print(json.dumps({k:v for k,v in report.items()if k!='pairs'},ensure_ascii=False))
    else:
        validate(json.loads(args.results.read_bytes()))
        print('Пересчёт парных интервалов и сверка исходов прошли.')
