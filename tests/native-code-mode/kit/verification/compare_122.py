"""Recompute paired results from the public 1.0.22 receipts, including the identical-program control."""
import hashlib,sys,json
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_121 import tables, need
ROOT=Path(__file__).resolve().parents[1]
def read(q):return json.loads(q.read_bytes())
def sha(q):return hashlib.sha256(q.read_bytes()).hexdigest()
def validate(record):
    need(record['inventory']=='7db2f0ce62a9d734494f34905b12188342c7595d53bff924586f920dcb3e76f3','Опись')
    # Rebuild the tree digest in Windows path order as recorded by the instrument.
    evidence=ROOT/'evidence'
    base=read(evidence/'compare-121.json')['release_route']['protocol']
    old=base['plugins']['before']
    inventory=read(ROOT/'inventory.json')
    need(sha(ROOT/'inventory.json')==record['inventory'],'Контрольная сумма состава')
    protocol=record['release_route']['protocol']
    for k in ('app_server','rg','driver','policy','build','tokenizer','tok','inputs','prior'):
        need(base[k]==protocol[k],k)
    need(protocol['plugins']['before']==old and protocol['plugins']['after']['version']=='1.0.22','Сборки')
    from pathlib import PureWindowsPath
    prefix='plugins/native-code-mode/'
    names=sorted([p for p in inventory if p.startswith(prefix)],key=PureWindowsPath)
    payload={p[len(prefix):]:inventory[p] for p in names}
    need(len(names)==173,'Число файлов')
    joined=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode()
    need(hashlib.sha256(joined).hexdigest()==protocol['plugins']['after']['tree'],'Хеш плагина')
    for group in ('release_route','identical_route'):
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
        need(seen=={(case,i,stage)for case in ('kns','pages','book','small')for i in range(10)for stage in ('cold','warm')},'Пары')
        need(series['protocol']['rounds']==10 and series['protocol']['arms']==['before','after'],'Чередование')
        for k in ('app_server','inputs','plugins','driver','policy','build','rg','tok','tokenizer','prior','script','host'):
            need(series['protocol'][k]==protocol[k],k)
    for a,b in zip(record['release_route']['observations'],record['identical_route']['observations']):
        need((a['case'],a['i'],a['stage'])==(b['case'],b['i'],b['stage']),'Несовместимые серии')
        for side in ('before','after'):
            need(a[side]['expected_hash']==b[side]['expected_hash'] and a[side]['task']==b[side]['task'],'Вход и эталон')
    return True
if __name__=='__main__':
    validate(read(ROOT/'evidence/compare-122.json'))
    print('Проверено 320 завершённых вызовов App Server в двух отдельных сериях, без запросов к модели.')
