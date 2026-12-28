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
    # The old release gets its fastest compatible layout: each project sent
    # immediately without waiting on the other. The new one accepts mixed roots.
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
            assert data.get('exit_code',0) in (0,None) and data.get('state') not in ('failed','running')
            names.append(str((data.get('stdout')or {}).get('text')or content(r)).strip())
    assert names==expect,(names[:5],expect[:5])
    return [round(elapsed/1e6,3),len(seq),sum(len(pack(p).encode())for p in seq),sum(len(pack(o).encode())for o in outputs)]
def request(values):
    return dict(op='help',title=ASK,inputs=values,output_format='raw')
def init(client):
    value=client.run(op='help',inputs={'query':'PowerShell Get-Content'})
    return value['structuredContent']['version']
def tasks(d):
    grouped=[]
    mixed=[]
    for index,version in enumerate(('2.0.1','7.0.3')):
        project=d/('Работа '+str(index))
        mod=project/'node_modules'/NAME
        mod.mkdir(parents=True)
        (mod/'package.json').write_text(pack(dict(name=NAME,version=version,main='index.js')),'utf8')
        (mod/'index.js').write_text('throw Error("Do not run a package during lookup");','utf8')
        (project/'package.json').write_text(pack(dict(dependencies={NAME:version})),'utf8')
        prompts=[dict(query=NAME,language=l)for l in ['node','typescript']]
        grouped.append(request(dict(project=str(project),queries=prompts)))
        mixed.extend(dict(p,project=str(project))for p in prompts)
    plain=[request(dict(queries=PLAIN))]
    names=[l+'/'+v for v in ('2.0.1','7.0.3')for l in ('node','bun')]
    cases={'projects':(grouped,[request({'queries':mixed})],names),
           'common':(plain,plain,['powershell','bun','apply_patch','code_mode'])}
    for name,code in [('python','print(sum([15, 27]))'),('node','nodeRepl.write(String([15,27].reduce((a,b)=>a+b,0)))'),
                      ('powershell','[Console]::WriteLine([int](15 + 27))'),('bun','{const n: number[]=[15,27];console.log(n[0]+n[1])}')]:
        p=dict(language=name,title='Сложить два значения',output_format='raw',code=code)
        if name!='node':p['yield_after_ms']=15000
        if name=='bun':p['source_type']='typescript'
        cases[name]=([p],[p],['42'])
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
    versions=['1.0.39','1.0.40']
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
                        measurements[key][arm]=run(c,[before,after][arm],expect)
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

