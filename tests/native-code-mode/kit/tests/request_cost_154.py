"""Measure an already running MCP, including serialization. No generated model responses."""
from contextlib import ExitStack
import hashlib,sys,json,tempfile,time,random,statistics,math
from pathlib import Path
sys.dont_write_bytecode=True
T=Path(__file__).resolve().parent
sys.path.insert(0,str(T))
from session_client import Client,pack,digest
TASKS=['U01','U07','U08','V06','V10']
EXPECT=['python','file.bun.ts','answer','file.powershell','document.diff']
def route(x):
    obj=x.get('selection') or {}
    if obj.get('kind')=='operation':
        assert obj['launch']['op']==obj['op']
        return obj['op']
    if obj.get('kind')=='runtime':
        if not obj.get('check'):assert obj['launch']['language']==obj['language']
        return ('file.' if obj.get('file')else '')+obj['language']+('.ts'if obj.get('source_type')=='typescript'else'')
    return x.get('route') or obj.get('name') or (x.get('field')or{}).get('name')
def stats(pairs):
    assert len(pairs)==20
    med=statistics.median
    columns=list(zip(*pairs))
    p90=[sorted(row)[math.ceil(len(row)*.9)-1] for row in columns]
    m=list(map(med,columns))
    deltas=[100*(1-b/a)for a,b in pairs]
    rnd=random.Random(154)
    boots=sorted(med(rnd.choices(deltas,k=len(deltas)))for _ in range(4000))
    return dict(median_us=m,p90_us=p90,median_pair_percent=round(med(deltas),2),
        ci95=[round(boots[i],2)for i in (99,3899)],wins=sum(v>0 for v in deltas))
def summarize(rows):
    def pair(a,b):return stats([(r['us'][a],r['us'][b])for r in rows])
    return dict(beforeAfterSingle=pair('0s','1s'),beforeAfterBatch=pair('0b','1b'),
        separateVsBatch=pair('1s','1b'),bytes={k:statistics.median(r['bytes'][k]for r in rows)for k in ['0s','0b','1s','1b']})
def main():
    assert __debug__
    old,home,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
    root=T.parent
    assert not out.exists() and not (home/'auth.json').exists()
    versions=['1.0.53','1.0.54']
    inventory=[digest(old/'inventory.json'),digest(root/'inventory.json')]
    assert inventory==['edd6f3e3ac1b4429eb6144cf6648078b7d464a31a9e967ef2f35f675b114bf8e','ca23384226ecbb8d1ffbada3c76d08fdb78cf1d925d8c31534a99340a3e41ede']
    for folder in (old,root):
        for k,h in json.loads((folder/'inventory.json').read_bytes()).items():
            assert (folder/k).resolve()==folder/k and digest(folder/k)==h
    prompts={s.split(' ',1)[0]:s.split(' ',4)[-1] for s in (T/'cases-154.txt').read_text('utf8').splitlines()}
    q=[prompts[k]for k in TASKS]
    batch=[dict(queries=q)]
    single=[dict(query=x)for x in q]
    def measure(client,requests,arm):
        before=time.perf_counter_ns()
        answers=[client.run(title='Выбрать способ выполнения',op='help',inputs=k)for k in requests]
        us=round((time.perf_counter_ns()-before)/1000)
        assert all(not r.get('isError')for r in answers)
        items=[a['structuredContent']for a in answers]
        assert all(row['version']==versions[arm] for row in items)
        picks=[route(e)for e in (items if len(items)>1 else items[0]['results'])]
        assert picks==EXPECT,picks
        objects=[dict(title='Выбрать способ выполнения',output_format='raw',op='help',inputs=k)for k in requests]
        # Count compact MCP arguments and result objects without JSON-RPC/stdio framing.
        return us,sum(len(pack(e).encode())for e in objects+answers),picks
    rows=[]
    with tempfile.TemporaryDirectory(prefix='selection-',dir=out.parent)as wd,ExitStack()as stack:
        clients=[stack.enter_context(Client(home,Path(wd),p/'plugins/native-code-mode/agent.mjs'))for p in (old,root)]
        for i,c in enumerate(clients):
            for group in (single,batch):measure(c,group,i)
        with out.with_suffix('.jsonl').open('x',encoding='utf-8')as f:
            for i in range(20):
                row=dict(order=[],us={},bytes={},answers={})
                for a in [i%2,1-i%2]:
                    k=(i//2+a)%2
                    for group in [k,1-k]:
                        tag=str(a)+'sb'[group]
                        u,b,r=measure(clients[a],(single,batch)[group],a)
                        row['order'].append(tag)
                        row['us'][tag]=u
                        row['bytes'][tag]=b
                        row['answers'][tag]=r
                rows.append(row)
                print(pack(row),file=f,flush=True)
    data=dict(source=digest(Path(__file__)),inputs=digest(T/'cases-154.txt'),inventory=inventory,
        model=False,firstExcluded=True,tasks=TASKS,rows=rows,summary=summarize(rows))
    with out.open('x',encoding='utf-8')as f:json.dump(data,f,ensure_ascii=False,indent=2)
    print(pack(data['summary']))
if __name__=='__main__':main()
