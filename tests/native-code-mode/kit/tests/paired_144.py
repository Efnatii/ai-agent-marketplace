"""Two pinned Native agents, same SDK and workspace. No generated answers or inference."""
from pathlib import Path
from session_client import Client,pack,digest,content
from contextlib import ExitStack
from statistics import median
from math import ceil
import hashlib,json,sys,time,random,tempfile
NAME='native-cross-project-test'
PLAIN=['PowerShell Get-Content','выполнить TypeScript в Bun','Измени строку 7 текстового файла проекта','Параллельно прочитать данные из двух MCP']
ASK='Выбрать средства двух проектов'
def run(client,seq,expect):
    # Exactly the same project request and checked outputs in each arm.
    t=time.perf_counter_ns()
    ids=[client.invoke(p) for p in seq]
    outputs=[client.wait(i)for i in ids]
    elapsed=time.perf_counter_ns()-t
    names=[]
    for r in outputs:
        assert not r.get('isError'),str(content(r))[:245]
        data=r.get('structuredContent')or{}
        for item in data.get('results',[]):
            s=item.get('selection') or {}
            if s.get('name')==NAME:names.append(s['language']+'/'+s['version'])
            else:names.append(item.get('hostTool')or item.get('route')or s.get('language')or item.get('field',{}).get('name'))
        if 'results' not in data:
            if data.get('exit_code',0) not in (0,None) or data.get('state') in ('failed','running'):
                raise AssertionError((data.get('state'),data.get('exit_code'),data.get('signal'),str(data.get('stderr'))[-270:],str(content(r))[:176]))
            out=str((data.get('stdout')or {}).get('text')or content(r)).strip()
            if seq[0].get('op')=='table.check':
                obj=json.loads(out)
                assert len(obj['issues'])==1 and obj['issues'][0]['rows']==[23,126]
                if 'duplicate_columns' in seq[0]['inputs']:
                    assert obj['duplicate_rows']=={'23':{'qty':23},'126':{'qty':6}}
                    records=[obj['duplicate_rows'][str(k)]for k in (23,126)]
                else:
                    assert 'duplicate_rows'not in obj
                    records=[seq[0]['inputs']['source'][k-1]for k in obj['issues'][0]['rows']]
                out=','.join(str(row['qty'])for row in records)
            if seq[0].get('op')=='table.diff':
                obj=json.loads(out)
                assert obj['unchanged']==124 and not obj['added'] and not obj['removed']
                change,=obj['changed']
                f=change['fields']['qty']
                out=f"{change['key'][0]}:{f['before']}→{f['after']}"
            names.append(out)
    assert names==expect,(names[:5],expect[:5])
    return [round(elapsed/1e6,3),len(seq),sum(len(pack(p).encode())for p in seq),sum(len(pack(o).encode())for o in outputs)]
def request(values):
    return dict(op='help',title=ASK,inputs=values,output_format='raw')
def init(client):
    value=client.run(op='help',inputs={'query':'PowerShell Get-Content'})
    return value['structuredContent']['version']
def tasks(d):
    mixed=[]
    for index,version in enumerate(('2.0.1','7.0.3')):
        project=d/('Работа '+str(index))
        mod=project/'node_modules'/NAME
        mod.mkdir(parents=True)
        (mod/'package.json').write_text(pack(dict(name=NAME,version=version,main='index.js')),'utf8')
        (mod/'index.js').write_text('throw Error("Do not run a package during lookup");','utf8')
        (project/'package.json').write_text(pack(dict(dependencies={NAME:version})),'utf8')
        prompts=[dict(query=NAME,language=l)for l in ['node','typescript']]
        mixed.extend(dict(p,project=str(project))for p in prompts)
    plain=[request(dict(queries=PLAIN))]
    names=[l+'/'+v for v in ('2.0.1','7.0.3')for l in ('node','bun')]
    cases={'projects':([request({'queries':mixed})],[request({'queries':mixed})],names),
           'common':(plain,plain,['powershell','bun','apply_patch','code_mode'])}
    for name,code in [('python','print(sum([15, 27]))'),('node','nodeRepl.write(String([15,27].reduce((a,b)=>a+b,0)))'),
                      ('powershell','[Console]::WriteLine([int](15 + 27))'),('bun','{const n: number[]=[15,27];console.log(n[0]+n[1])}')]:
        p=dict(language=name,title='Сложить два значения',output_format='raw',code=code)
        if name!='node':p['yield_after_ms']=15000
        if name=='bun':p['source_type']='typescript'
        cases[name]=([p],[p],['42'])
    rows=[{'key':str(i),'qty':i+1}for i in range(125)]
    changed=[dict(r)for r in rows[::-1]]
    changed[53]['qty']=1700
    old=dict(op='table.check',title='Найти повторяющийся код',output_format='raw',
             inputs=dict(source=rows+[{**rows[22],'qty':6}],key='key'))
    new={**old,'inputs':{**old['inputs'],'duplicate_columns':['qty']}}
    cases['duplicates']=([new],[new],['23,6'])
    diff=dict(op='table.diff',title='Сверить строку после перестановки',output_format='raw',
              inputs=dict(before=rows,after=changed,key='key'))
    cases['diff']=([diff],[diff],['71:72→1700'])
    return cases
def percentile(x,p):
    return sorted(x)[max(0,ceil(len(x)*p)-1)]
def stats(rows):
    data={}
    for key in rows[0]['measurements']:
        a,b=([[r['measurements'][key][i][0]for r in rows]for i in (0,1)])
        assert min(a+b)>0
        rng=random.Random(4039)
        def delta(ids):
            before=median(a[i]for i in ids)
            after=median(b[i]for i in ids)
            return round(100*(before-after)/before,2)
        ci=[delta(rng.choices(range(len(a)),k=len(a)))for _ in range(3500)]
        data[key]=dict(median=[round(median(x),3)for x in [a,b]],p90=[percentile(x,.90)for x in [a,b]],
                       improvement=delta(range(len(a))),paired95=[percentile(ci,.025),percentile(ci,.975)],
                       calls=rows[0]['measurements'][key][0][1:2]+rows[0]['measurements'][key][1][1:2],
                       requestBytes=[int(median([r['measurements'][key][i][2] for r in rows])) for i in [0,1]],
                       responseBytes=[int(median([r['measurements'][key][i][3] for r in rows])) for i in [0,1]])
    return data
def bench(home,workspace,old,new,path,count):
    assert __debug__ and count in (2,20,40) and not (home/'auth.json').exists() and not path.exists()
    versions=['1.0.43','1.0.44']
    engines=[next((p/'native-releases').iterdir()).name for p in [old,new]]
    rows=[]
    with tempfile.TemporaryDirectory(dir=workspace,prefix='bench-') as folder:
        w=Path(folder)
        cases=tasks(w)
        def one(i,order,warm):
            measurements={name:[None,None]for name in (['open'] if not warm else cases)}
            for arm in order:
                if not warm:
                    t=time.perf_counter_ns()
                    with Client(home,w,[old,new][arm]/'agent.mjs')as c:
                        outcome=init(c)
                        elapsed=time.perf_counter_ns()-t
                        assert outcome==versions[arm]
                        measurements['open'][arm]=[round(elapsed/1e6,3),1,0,0]
                else:
                    c=warm[arm]
                    for key,(before,after,expect) in cases.items():
                        try:measurements[key][arm]=run(c,[before,after][arm],expect)
                        except Exception as exc:
                            trace=dict(pair=i,arm=arm,key=key,error=str(exc)[-700:],complete=rows[:max(i,0)],earlierInPair=measurements)
                            with path.with_suffix('.failure-'+str(time.time_ns())+'.json').open('x',encoding='utf8')as f:json.dump(trace,f)
                            raise RuntimeError((i,key,versions[arm],str(exc)[-450:])) from exc
            return measurements
        # Initialization is measured in fresh processes, with OS caches left intact.
        # Persistent workers get a single discarded warm-up for each task.
        for i in range(count):
            order=[i%2,1-i%2]
            rows.append(dict(order=order,measurements=one(i,order,None)))
        with ExitStack()as stack:
            warm=[stack.enter_context(Client(home,w,p/'agent.mjs'))for p in [old,new]]
            assert [init(c) for c in warm]==versions
            one(-1,[1,0],warm)
            for i,r in enumerate(rows):
                r['measurements'].update(one(i,r['order'],warm))
                print(i+1,flush=True)
    values=stats(rows)
    receipt=dict(driver=digest(__file__),engines=engines,versions=versions,model=False,profile='workspace-read-v1',units=['ms','calls','request_bytes','response_bytes'],pairs=count,rows=rows,statistics=values)
    with path.open('x',encoding='utf8')as fp:json.dump(receipt,fp,separators=(',',':'))
    print({k:v['median']for k,v in values.items()})
if __name__=='__main__':bench(*(Path(x).resolve()for x in sys.argv[1:6]),int(sys.argv[6]))
