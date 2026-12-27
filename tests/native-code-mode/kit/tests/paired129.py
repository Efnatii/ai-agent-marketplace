"""Paired CLI App Server timings. Only clean local test profiles. Each pair uses a new server and its second turn."""
import sys,json,time,statistics,random,math,tomllib,hashlib,os
from pathlib import Path
from harness129 import check,digest,make,pack,load,root
from installed_server import install
from local_host import local_host
from roundtrip import cell,result
from collections import Counter
A='1.0.28'
B='1.0.29'
BASES={A:'a5d2800ca2f2e221f112ce96e0a0cdc92d0c24eb49dcd4b6780368eb05ba5fef',
       B:'467cb8652d72b2ef7947bb33efa9a6387c6836197d47d62f095a7871bc0d825f'}
def examples(reuse):
    codes=(
       ('node','const count129 = n => 3 + n; nodeRepl.write(String(count129(8)));','nodeRepl.write(String(count129(9)));'),
       ('bun','const count129 = (n:number):number => 3+n; console.log(count129(8))','console.log(count129(9))'),
       ('powershell','function Get-Count129([int]$n){3+$n}; Write-Output (Get-Count129 8)','Write-Output (Get-Count129 9)'),
       ('python','def count129(n):\n    return 3+n\nprint(count129(8))','print(count129(9))'))
    out=[]
    for lang,first,next_call in codes:
        row=dict(code=next_call if reuse else first,title=('Пересчитать'if reuse else 'Посчитать')+' позиции · '+lang,output_format='raw')
        if lang!='node':row.update(language=lang,yield_after_ms=13500)
        if lang=='bun':row.update(source_type='typescript')
        out.append(row)
    return cell(out)
def profile(path,ver):
    p=path.resolve(strict=True)
    check(p.name in ('mp-local128','mp-bench129') and p.parent.name=='work'and p==path,'Only unpacked, clean test installations')
    sub=p/'codex'
    for d in [sub,p/'Задания',sub/'config.toml',sub/'packages/native']:
        check(d.resolve(strict=True)==d,'Unexpected junction')
    check(not (sub/'auth.json').exists(),'No user credentials')
    cfg=tomllib.loads((sub/'config.toml').read_text('utf-8-sig'))
    check(set(cfg)=={'marketplaces','plugins'}and list(cfg['plugins'])==['native-code-mode@efnatii-ai-agent-marketplace'],'Profile changed')
    plugin=sub/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/ver
    inv=root/('evidence/inventory-128.json' if ver==A else 'inventory.json')
    check(digest(inv)==BASES[ver],'Inventory')
    entries={k.removeprefix('plugins/native-code-mode/'):v for k,v in load(inv).items()if k.startswith('plugins/')}
    check(entries=={f.relative_to(plugin).as_posix():digest(f) for f in plugin.rglob('*')if f.is_file()},ver)
    packs=sub/'packages/native'
    paths=['node/node_modules','bun/node_modules','powershell/Modules','python/Lib/site-packages']
    # Compare package versions and executables, excluding unrelated Python bytecode.
    env={k:sorted(x.name for x in (packs/k).iterdir()if not x.name.startswith('.')and x.name!='__pycache__')for k in paths}
    meta=load(packs/'runtimes.json')
    binaries=[Path(meta['node']),Path(meta['powershell']),packs/'python/Scripts/python.exe',packs/'toolchains/bun'/meta['bunVersion']/'bun.exe']
    env['binaries']=[digest(x)for x in binaries]
    env['version']=meta['bunVersion']
    return env
def execute(cli,path,tag,ver,dest):
    rec=dict(version=ver,order=tag,inventory=BASES[ver],cli=digest(cli),measures=[],ok=False)
    before=digest(path/'codex/config.toml')
    op='start'
    started=time.perf_counter()
    try:
        with local_host(cli,path/'codex',path/'Задания',dest/(tag+'.txt')) as (app,fixture):
            info=app.start()
            tid=info['thread']['id']
            check(info['sandbox']['type']=='readOnly' and info['approvalPolicy']=='never','Rights changed')
            server,=[m for m in app.catalog(tid) if m['name']=='native_js']
            check(('title' in server['tools']['js']['inputSchema'].get('required',[]))==(ver==B),'Unexpected schema')
            rec['ready']=round(1000*(time.perf_counter()-started),2)
            for op in ('cold','warm'):
                script=examples(op=='warm')
                start=time.perf_counter()
                blocks,items=app.turn(tid,[script],name='Вычислить количество четырьмя языками',timeout=115)
                ms=round(1000*(time.perf_counter()-start),2)
                rows=result(blocks)
                calls=[i for i in items if i['type']=='mcpToolCall']
                check(not any(i['type']=='commandExecution'for i in items) and len(rows)==len(calls)==4,'Four direct runtime invocations')
                check(all(x['server']=='native_js'and x['tool']=='js'and x['status']=='completed' and x['arguments'].get('title') for x in calls),'Caption or state')
                expected='12' if op=='warm' else '11'
                check(all(row['value']==expected and not row['err'] and not row.get('exit') for row in rows),'Unexpected calculation '+str(rows)[:450])
                check({r['lang']for r in rows}=={'node','bun','python','powershell'},'Routes')
                places={r['lang']:r['done']-r['start'] for r in rows}
                overlap=min(r['done']for r in rows)-max(r['start']for r in rows)
                rec['measures'].append(dict(mode=op,input=hashlib.sha256(script.encode()).hexdigest(),result=expected,
                                         ms=ms,duration=places,overlap=overlap,native=len(calls)))
            check(len(fixture.requests)==4 and not fixture.failures,'Fixture')
            rec['ok']=True
    except Exception as e:
        rec.update(stage=op,reason=type(e).__name__,failureMs=round(1000*(time.perf_counter()-started),2))
        (dest/(tag+'.error')).write_text(str(e)[:800],encoding='utf8')
    check(digest(path/'codex/config.toml')==before,'Profile changed')
    make(dest/(tag+'.json'),rec)
    return rec
def agg(rows):
    out={}
    for mode in ('cold','warm'):
        def section(pair,v):
            x=next(t for t in pair if t['version']==v)
            return next(m['ms']for m in x['measures']if m['mode']==mode)
        x=[section(p,A)for p in rows];y=[section(p,B)for p in rows]
        pct=lambda a:sorted(a)[math.ceil(len(a)*.90)-1]
        delta=[b-a for a,b in zip(x,y)]
        gen=random.Random(129)
        sample=sorted(statistics.median(gen.choices(delta,k=len(delta)))for _ in range(4096))
        out[mode]=dict(median=[round(statistics.median(k),2)for k in [x,y]],p90=[pct(x),pct(y)],pairedMs=round(statistics.median(delta),2),
                       interval=[round(sample[i],2)for i in [102,3993]])
    return out
def run(old,command):
    check(__debug__ and command in ('pilot','measure'),'Specify pilot or measure')
    locations={A:Path(old).absolute(),B:root/'work/mp-bench129'}
    sets=[profile(p,v)for v,p in locations.items()]
    check(sets[0]==sets[1],'Unmatched executables or installed packages')
    cli=install.prepare.resolve_tools()/'codex.exe'
    dest=root/'work/paired-129'
    dest.mkdir(exist_ok=True)
    check(dest.resolve()==dest,'Destination')
    meta=dict(test=digest(__file__),cli=digest(cli),inventories=BASES,env=sets[0],local=True,inference=False,timeout=115)
    make(dest/'setup.json',meta)
    rows=[]
    for i in (range(1) if command=='pilot' else range(11)):
        pair=[]
        for n,v in enumerate([A,B]if i%2 else [B,A]):
            key=str(i)+'-'+str(n)+'-'+v
            saved=dest/(key+'.json')
            if saved.exists():r=load(saved)
            else:
                check(i or command=='pilot','Finish pilot first')
                r=execute(cli,locations[v],key,v,dest)
            check(r['order']==key and r['cli']==meta['cli']and r['inventory']==BASES[v],'Run changed')
            print(key,r['ok'],[q['ms']for q in r['measures']],flush=True)
            pair.append(r)
        if not i:
            check(all(q['ok'] for q in pair),'Pilot failed, see private logs')
        else:rows.append(pair)
    if rows:
        meta.update(pairs=rows,failures=sum(not q['ok']for p in rows for q in p))
        if not meta['failures']:meta['stats']=agg(rows)
        make(dest/'series.json',meta)
        print(meta.get('stats',meta['failures']))
if __name__=='__main__':run(*sys.argv[1:])
