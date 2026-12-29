"""Exercise real Native via a stock App Server. All input files are local fixtures."""
from __future__ import annotations
import json,hashlib,re
from pathlib import Path
from guest_live143 import script
from roundtrip import result
from local_host import pack
ORIGINAL=[["const fs = require('fs'); const path = require('path'); const p = process.cwd(); console.log('cwd',p); console.log('files',JSON.stringify(fs.readdirSync(p))); for (const f of ['AGENTS.md','wheelhouse/python312.json','pyvenv.cfg','.venv/pyvenv.cfg']) { if(fs.existsSync(f)) console.log('\\n'+f+'\\n'+fs.readFileSync(f,'utf8')); }","789c17559b2248d41ac47c0afd606c315c98eb05ccd758c78434729a64ee8eb7"],["const fs = require('node:fs'); const cp = require('node:child_process'); console.log('cwd', process.cwd()); console.log('files', JSON.stringify(fs.readdirSync('.'))); console.log('bun', JSON.stringify(cp.spawnSync('bun',['--version'],{encoding:'utf8',shell:false})));","d861c5209021c23fbe024060b8b03c10762da1ec9d1c131c3862ea64462ca344"]]
def text_hash(s):return hashlib.sha256(s.encode()).hexdigest()
def invoke(version, cwd:Path, turn, token):
    assert __debug__ and cwd.resolve()==cwd and not list(cwd.iterdir())
    for code,digest in ORIGINAL:assert text_hash(code)==digest
    records=[]
    def run(key, *, code=None, lang='node', file=None, args=None,mode='isolated', extra=None, expectedExit=0):
        q=dict(title='Проверить '+key,language=lang,mode=mode,cwd=str(cwd),timeout_ms=45000)
        if file is not None:q['script_path']=file
        if code is not None:q['code']=code
        if args is not None:q['args']=args
        q.update(extra or {})
        src='// @exec: {"yield_time_ms":60000}\nconst specs='+pack([q])+';\n'+script.split('\n',1)[1]
        response,events,duration=turn(q['title'],src)
        r,=result(response)
        assert len(events)==1+r.get('waits',0) and 'reason'not in r,(key,str(r)[:100])
        assert r.get('exit')==expectedExit and bool(r['failed'])==(expectedExit!=0),(key,str(r)[:400])
        assert not r.get('supplied') and not r.get('privateKey')
        raw=r['out'].strip().replace('\r','')
        out=re.sub(r'\x1b\[[\d;]*m','',raw)
        if code is not None:
            assert events[0]['arguments']['code']==code
        records.append(dict(id=key,calls=len(events),exit=r['exit'],error=bool(r['failed']),source=text_hash(code if code is not None else (cwd/file).read_text('utf-8')),
            elapsed=round(duration,3),sgr=raw!=out,raw=text_hash(raw),out=text_hash(out.replace(str(cwd),'<fixture>'))))
        return out
    for name,code in [('sample.cjs',"console.log('CJS-file',typeof require)"),('sample.mjs',"console.log('ESM-file',typeof require)")]:
        with (cwd/name).open('x',encoding='utf-8')as f:f.write(code)
    def local(name,text):
        p=cwd/name
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('x',encoding='utf8')as f:f.write(text)
    local('wheelhouse/python312.json','{"marker":"wheel-present"}')
    local('node_modules/apparatus-test/package.json','{"name":"apparatus-test","version":"1.2.3","main":"index.cjs"}')
    local('node_modules/apparatus-test/index.cjs','module.exports=(n)=>17*n')
    baseline=version=='1.0.46'
    for i,(program,digest)in enumerate(ORIGINAL):
        text=run('original-'+str(i+1),code=program,expectedExit=(1 if baseline else 0))
        if not baseline:
            assert 'files' in text and 'sample.mjs' in text
            assert ('wheel-present' in text if i==0 else 'bun' in text)
    if not baseline:
        assert run('project',code="const f = require('apparatus-test');console.log(f(7))")=='119'
        assert run('argv',code="const {basename}=require('node:path');console.log(JSON.stringify(process.argv.slice(1)))",args=['--version','ЩА 7','+'])=='["--version","ЩА 7","+"]'
        assert run('builtin',code="// first line\nconst {join}=require('node:path');console.log(join('КНС','7'))")==str(Path('КНС','7'))
        marker=cwd/'one.txt'
        code="const fs = require('node:fs');fs.appendFileSync('one.txt','1');throw new Error('stop after one write')"
        run('no-retry',code=code,expectedExit=1)
        assert marker.read_bytes()==b'1'
        bad="const fs = require('node:fs');fs.appendFileSync('one.txt','2');let broken = ;"
        run('parse-error',code=bad,expectedExit=1)
        assert marker.read_bytes()==b'1'
        assert run('detached-cjs',code="const p=require('node:path');console.log(p.extname('ЩУ.mjs'))",mode='detached')=='.mjs'
        assert run('read',code="const path = require('node:path'); console.log(path.extname('ЩУ.mjs'))",extra={'save_source':str(cwd/'single.cjs')})=='.mjs'
        assert (cwd/'single.cjs').read_text('utf8')=="const path = require('node:path'); console.log(path.extname('ЩУ.mjs'))"
    assert run('strict',code="console.log(this===undefined, typeof require)")=='true undefined'
    assert run('esm',code="import fs from 'node:fs'; console.log(typeof fs.stat)")=='function'
    assert run('top-await',code="const fs=await import('node:fs'); console.log(typeof fs.stat)")=='function'
    assert run('explicit',code="import {createRequire} from 'node:module';const require=createRequire(import.meta.url);console.log(require('node:path').extname('a.js'))")=='.js'
    assert run('text',code="const doc='const fs=require(1)';console.log(doc, typeof require)")=='const fs=require(1) undefined'
    assert run('ecma-file',file='sample.mjs')=='ESM-file undefined'
    assert run('common-file',file='sample.cjs')=='CJS-file function'
    return dict(version=version,token=token,records=records)
