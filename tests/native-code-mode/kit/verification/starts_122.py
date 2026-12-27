"""Independent, predeclared replication to estimate cold and warm effects separately.
The original 20-pair mixed estimates remain intact in compare-122.json."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_122 import validate as verify, read, ROOT, need
from compare_121 import summarize, median, rounded
ROUTES=('release_route','identical_route')
TASKS=('kns','pages','book','small')
PHASES=('cold','warm')
KEYS=('tokens_in','tokens_out','schema_tokens','tx','rx','http_body','rounds','model_requests','turn_ms','cold_ms','gap_ms','overlap_ms','kit_count','tool_calls','repl_spawn_ms')
def values(one,two,group,task,phase):
    def pairs(o):
        return [r for r in o[group]['observations']if r['case']==task and r['stage']==phase]
    first=pairs(one)
    second=pairs(two)
    need(len(first)==len(second)==10,task)
    for a,b in zip(first,second):
        need(a['i']==b['i']and a['stage']==b['stage'],task)
        for side in ('before','after'):
            for attr in ('answer_hash','task','proof','cell_hash'):
                need(a[side].get(attr)==b[side].get(attr),task+' · '+attr)
    return first+second
def compute(one,two):
    result={}
    for route in ROUTES:
        need(one[route]['protocol']==two[route]['protocol'],'Другой измеритель или состав')
        need(one[route]['observations']!=two[route]['observations'],'Повтор того же журнала')
        for task in TASKS:
            for phase in PHASES:
                rows=values(one,two,route,task,phase)
                key=route+'.'+task+'.'+phase
                stats=summarize([dict(i=i,before=r['before']['end_to_end'],after=r['after']['end_to_end'],
                        ok=r['before']['ok']and r['after']['ok']) for i,r in enumerate(rows)])
                need(stats['clusters']==20 and stats['n']==20 and stats['valid'],key)
                for k in KEYS:
                    if all(r[a].get(k)is not None for r in rows for a in ('before','after')):
                        stats[k]=[rounded(median([r[a][k]for r in rows]))for a in ('before','after')]
                stats['blocks']=[x[route]['stats'][task][phase]['gain'] for x in (one,two)]
                # Avoid treating opposite effects in the two runs as strong evidence.
                stats['consistent']=all(x>0 for x in stats['blocks'])
                result[key]=stats
    return result
def validate(primary,repeat):
    verify(primary)
    verify(repeat)
    need(repeat['by_start']==compute(primary,repeat),'Пересчёт по режимам')
if __name__=='__main__':
    validate(read(ROOT/'evidence/compare-122.json'),read(ROOT/'evidence/replication-122.json'))
    print('Проверено 640 запусков. Два маршрута, по четыре задачи, два режима запуска и 20 пар в каждом разрезе.')
