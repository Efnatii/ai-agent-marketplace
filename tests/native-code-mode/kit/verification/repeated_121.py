"""Verify the document trial including independent manual caching, using observed results."""
from pathlib import Path
import math,sys,hashlib,json
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from compare_121 import need,summarize,median
from changed_121 import DIFF, filename, A, B,pack
def sha(data):return hashlib.sha256(data).hexdigest()
def compare(r):
    protocol=r['protocol']
    meta=json.loads((HERE.parent/'evidence/compare-121.json').read_bytes())['release_route']['protocol']
    need(protocol['n']==20 and not protocol['model_calls'],'Число серий')
    need(protocol['roles']=={'full':'1.0.20','manual':'1.0.20','index':'1.0.21'},'Состав')
    need(protocol['app']==meta['app_server']and protocol['trees']==[meta['plugins'][k]['tree']for k in ('before','after')],'Сборка')
    need(protocol['programs']['changed_121.py']==sha((HERE/'changed_121.py').read_bytes()),'Изменён опыт')
    h0,h1=r['inputs']
    need(set(h0)==set(h1)=={filename(i)for i in range(1,301)},'Пропуски PDF')
    need(sha(pack(r['inputs']).encode())==protocol['input_hash'],'Изменились входы')
    need({k for k in h0 if h0[k]!=h1[k]}=={filename(i)for i in DIFF},'Не те изменения')
    observed={(x['i'],x['arm'],x['stage']):x for x in r['rows']}
    need(len(observed)==len(r['rows'])==120,'Неполные данные')
    for i in range(20):
        for stage,targets,hashes in [('first',A,h0),('changed',B,h1)]:
            answer=[[filename(k),2,hashes[filename(k)]]for k in sorted(targets)]
            first=stage=='first'
            order=[]
            for arm in ['full','manual','index']:
                x=observed[i,arm,stage]
                need(x['answer']==answer and x['scans']==(300 if first or arm=='full'else 3),'Неверные фрагменты')
                need(x['model_calls']==0 and x['tokens']>0 and x['calls']>0,'Неверный тип вызова')
                need(abs(x['cold_ms']+x['turn_ms']-x['total_ms'])<0.001 and (x['cold_ms']>0)==first,'Граница замера')
                order.append(x['order'])
            need(sorted(order)==[0,1,2],'Порядок')
            if first:prev=order
            else:need(prev==order,'Этапы переставлены')
    summaries={}
    for arm in ['full','manual']:
        summaries[arm]={}
        for stage in ['first','changed']:
            a=[observed[i,arm,stage] for i in range(20)]
            b=[observed[i,'index',stage] for i in range(20)]
            need(sum(x['order']<y['order'] for x,y in zip(a,b))==10,'Нарушена балансировка')
            stats=summarize([dict(i=i,before=x['total_ms'],after=y['total_ms'])for i,(x,y) in enumerate(zip(a,b))])
            for key in ('tokens','calls','scans'):
                stats[key]=[median([p[key] for p in v])for v in [a,b]]
            summaries[arm][stage]=stats
        first=summaries[arm]['first'];changed=summaries[arm]['changed']
        diff=changed['before']-changed['after']
        summaries[arm]['estimated_repeats_to_break_even']=max(0,math.ceil((first['after']-first['before'])/diff)) if diff>0 else None
    return summaries
def validate(record):
    need(record['stats']==compare(record),'Статистика использования индекса')
if __name__=='__main__':
    validate(json.loads((HERE.parent/'evidence/repeated-121.json').read_bytes()))
    print('Проверено 300 PDF, 600 страниц, 20 троек прогонов, включая ручной кэш Python.')
