import tempfile,sys,subprocess,os,hashlib,json,shutil
from pathlib import Path
sys.dont_write_bytecode=True
T=Path(__file__).resolve().parent
engine,=(T.parent/'plugins/native-code-mode/native-releases').glob('native-*')
sys.path.insert(0,str(engine))
from native_lab import execute
from native_lab.tables import load
pack=Path(sys.argv[1]).resolve(strict=True)
runtime=Path(sys.argv[2]).resolve(strict=True)if len(sys.argv)>2 else pack
cfg=json.loads((runtime/'runtimes.json').read_bytes())
executables=[Path(cfg['node']),runtime/'toolchains/bun'/cfg['bunVersion']/'bun.exe']
with tempfile.TemporaryDirectory()as folder:
    d=Path(folder).resolve()
    ctx={'root':str(d/'vault'),'policy':'p','chat':'t','session':'q','op':'table.write'}
    rows=[{'i':i,'title':'E7 · линия '+str(i),'price':i+0.125 if i!=10000 else None}for i in range(10003)]
    refs=[execute(ctx,dict(source=rows,save=kind,format=kind))['object'] for kind in ('arrow','parquet')]
    f=d/'refs.json';f.write_text(json.dumps(refs),'utf8')
    for exe in executables:
        ret=d/(exe.stem+'.arrow')
        p=subprocess.run([str(exe),str(T/'data-bridge.mjs'),str(f),str(pack),str(ret)],capture_output=True,timeout=60,
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:raise RuntimeError((p.stdout+p.stderr).decode('utf8','replace')[-1350:])
        obj=json.loads(p.stdout)
        table,info=load(str(ret))
        assert hashlib.sha256(ret.read_bytes()).hexdigest()==obj['written']['hash']
        assert table.to_pylist()==[{'codes':0,'text':'минимум'},{'codes':4,'text':'Проверка'},{'codes':18,'text':None}]
        print(obj['engine'],obj['read'],table.num_rows,info['sha256'])
