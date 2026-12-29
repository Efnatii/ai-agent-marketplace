"""Replay one file with a different argument, then edit and import it. Count effects in the actual filesystem."""
from pathlib import Path
from guest_live143 import script,pack,result
import hashlib,os,re,json
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
JS="""import {appendFileSync} from 'node:fs';
const token = [process.pid,'MARK',process.argv[2]].join('/');
appendFileSync('EFFECT',token+'\\n');
console.log('DONE/'+token);
"""
CASES={
 'node-esm':('node','mjs',JS),
 'node-cjs':('node','cjs',JS.replace("import {appendFileSync} from 'node:fs';","const {appendFileSync}=require('node:fs');")),
 'bun-ts':('bun','ts',JS.replace('const token =','const token: string =')),
 'bun-js':('bun','js',JS),
 'bun-tsx':('bun','tsx',JS.replace('const token =','const token: string =')),
 'python':('python','py',"""import os,sys
token='/'.join([str(os.getpid()),'MARK',sys.argv[1]])
with open('EFFECT','a',encoding='utf8') as f:
    f.write(token+'\\n')
print('DONE/'+token)
"""),
 'powershell':('powershell','ps1',"""$token=(@($PID, 'MARK', $args[0]) -join '/')
[IO.File]::AppendAllText([IO.Path]::Combine($PSScriptRoot,'EFFECT'), ($token+[Environment]::NewLine))
[Console]::WriteLine(('DONE/' + $token))
""")}
def invoke(turn,spec):
    js='// @exec: {"yield_time_ms":60000}\nconst specs='+pack([spec])+';\n'+script.split('\n',1)[1]
    r,calls,elapsed=turn(spec['title'],js)
    reply,=result(r)
    assert calls and all(v['server']=='native_js' and v['tool']=='js' for v in calls)
    return reply,len(calls),round(elapsed,3)
def test(turn,folder,names=None):
    totals={}
    assert folder.resolve()==folder and folder.is_dir()
    for k in names or CASES:
        language,ext,source=CASES[k]
        main=folder/('case '+k+' 01.'+ext)
        log=folder/(k+'.txt')
        assert not main.exists() and not log.exists()
        src=source.replace('EFFECT',log.name)
        with main.open('xb')as f:f.write(src.replace('MARK','v1').encode())
        rounds=[]
        for n in range(5):
            if n==2:
                assert main.read_bytes()==src.replace('MARK','v1').encode()
                main.write_bytes(src.replace('MARK','v2').encode())
            spec=dict(title='Проверить файл '+k+' · '+str(n+1),language=language,script_path=str(main),args=['arg'+str(n)],cwd=str(folder))
            if n==3:spec['mode']='isolated'
            before=log.read_bytes() if log.is_file() else b''
            r,count,ms=invoke(turn,spec)
            after=log.read_bytes() if log.is_file() else b''
            assert after.startswith(before)and main.resolve()==main
            trace=after[len(before):].decode('utf-8-sig').strip()
            matched=re.fullmatch(r'(\d+)/(v[12])/arg(\d+)',trace)
            label='v1'if n<2 else 'v2'
            good=bool(matched and matched[2]==label and matched[3]==str(n)and 'DONE/'+trace in r['out']and r.get('exit') in (None,0)and not r.get('failed'))
            row=dict(seq=n,mode=spec.get('mode','default'),argument=spec['args'][0],wanted=label,
               confirmed=good,added=trace,exit=r.get('exit'),failed=r.get('failed'),stdout=r.get('out','')[:105],err=r.get('err','')[:105],
               calls=count,ms=ms,source=sha(main))
            rounds.append(row)
        pids=[v['added'].split('/')[0]for v in rounds]
        totals[k]=dict(runs=rounds,confirmed=sum(x['confirmed']for x in rounds),retained=len({pids[i]for i in [0,1,2,4]})==1 and pids[3]!=pids[0])
        print(k,totals[k]['confirmed'],totals[k]['retained'],[(v['seq'],v['stdout'][:43],v['err'][:50])for v in rounds if not v['confirmed']][:2],flush=True)
    return totals
