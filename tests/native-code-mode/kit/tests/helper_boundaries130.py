"""Compare direct and prefixed launch of the same Windows supervisor, without user code."""
import os,sys,hashlib,subprocess,json,shutil,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
from harness130 import root,check,digest,install,make
def trial(binary):
    p=subprocess.run([str(binary)],capture_output=True,stdin=subprocess.DEVNULL,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    return [p.returncode,p.stderr.startswith(b'Usage: native-process-job')]
def run(label):
    assert __debug__ and os.name=='nt' and label.isalnum()
    prepare=install.prepare
    length=prepare.path_units
    script=prepare.RESOLVER.with_name('native-package-layout.mjs')
    src=script.with_name('native-process-job.exe')
    assert src.is_file() and trial(src)==[125,True]
    units=[246,247,248,249,250,251,252,253,254,255]
    # Only compiled executables already in the verified release. No child arguments.
    with tempfile.TemporaryDirectory(prefix='host-units-') as tmp:
        base=Path(tmp).resolve()
        assert base.name.startswith('host-units-')
        packs=base/'packages/native'
        packs.mkdir(parents=True)
        prepare.prepare_hosts(packs)
        target=next(f for o,f,h in prepare.host_files(packs) if o==src)
        assert digest(src)==digest(target)
        files=[]
        rows=[]
        for size in units:
            # Include a surrogate pair so code-point counting cannot accidentally pass.
            k=size-length(base/'я🧰'/'host.exe')
            assert 0<=k<230
            f=base/('я🧰'+'a'*k)/'host.exe'
            f.parent.mkdir();shutil.copyfile(src,f)
            assert length(f)==size and digest(f)==digest(src)
            files.append(str(f))
            rows.append(dict(length=size,expanded=prepare.host_units(f),direct=trial(f),prefixed=trial('\\\\?\\'+str(f))))
        link='''import {pathToFileURL} from "node:url";
const [layout,root,...paths]=process.argv.slice(1);
const {hostUnits,nativeHelper}=await import(pathToFileURL(layout));
console.log(JSON.stringify(paths.map(f=>[hostUnits(f),nativeHelper(f,root)])))'''
        proc=subprocess.run(['node','--input-type=module','-e',link,str(script),str(packs),*files],
            creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=20)
        result=json.loads(proc.stdout)
        for f,row,(n,chosen)in zip(files,rows,result,strict=True):
            assert n==row['expanded']==row['length']+4
            assert chosen==(f if n<=252 else str(target))
            row['redirected']=chosen!=f
            row['after']=trial('\\\\?\\'+chosen)
            check(row['after']==[125,True],row)
        report=dict(supervisor=digest(src),layout=digest(script),test=digest(__file__),version=json.loads((root/'plugins/native-code-mode/plugin.json').read_bytes())['version'],rows=rows)
        make(root/'evidence'/('host-units-'+label+'.json'),report)
        print('units, direct, prefixed, after',[(r['length'],r['direct'][0],r['prefixed'][0],r['after'][0])for r in rows])
if __name__=='__main__':run(sys.argv[1])
