"""Reference verification of dispatch by filename inside the stock App Server.
All project inputs are generated from this file or the public language examples.
No network, credentials, model, changes to user projects or custom client are required."""
from pathlib import Path
import json,hashlib,time,re
from local_host import pack
from roundtrip import result
ROOT=Path(__file__).resolve().parents[1]
RUNTIMES={'c':'decode.c','cpp':'panel.cpp','csharp':'cost.csx','rust':'measure.rs','r':'script.R','julia':'spectrum.jl','octave':'op_solve.m','lua':'alarms.lua','wasm':'signals.wat','matlab':'signal.m','sql':'totals.sql'}
cases=json.loads((ROOT/'tests/examples-142.json').read_bytes())
ENGINE={'c':('cl.exe','clang.exe','gcc.exe'),'cpp':('cl.exe','clang++.exe','g++.exe'),'csharp':('csi.exe',),'rust':('rustc.exe',),'r':('rscript.exe',),'julia':('julia.exe',),'matlab':('matlab.exe',),'octave':('octave.exe','octave-cli.exe'),'lua':('node.exe','lua.exe'),'wasm':('node.exe',),'sql':('python.exe',)}
CELL=r"""
async function invoke(spec) {
    const run = a=>tools.mcp__native_js__js({output_format:'raw',...a});
    const first=await run(spec);
    let m=first, v=m.structuredContent??{};
    const id=v.job_id;
    const script=v.script;
    const states=[];
    while(v.state==='running' && id && states.length<20){
        if(v.job_id!==id)throw Error('id');
        states.push(v.state);
        m=await run({title:'Дождаться расчёта',job_id:id,wait_ms:15000});
        v=m.structuredContent??{};
    }
    const contents=(m.content??[]).filter(x=>x.type==='text').map(x=>x.text);
    const display=contents.join('\n');
    const bytes=v.streams?.stdout?.bytes;
    let out=v.stdout?.text??(bytes===0?'':display);
    const diagnostic=v.stderr?.text??'';
    if(!m.isError&&spec.op==='doctor'){
        const found=JSON.parse(out);
        out=JSON.stringify(Object.fromEntries(Object.entries(found.languages).map(([k,x])=>[k,[x.state,x.adapter??'']])));
    }
    const runtime=v.runtime;
    const scriptSummary=x=> x?{sha:x.sha256,language:x.language,bytes:x.bytes,samePath:x.path===spec.script_path}:undefined;
    const ref=v.source_revision?.ref;
    return {state:v.state,exit:v.exit_code,failed:!!m.isError,waits:states.length,ref,terminal:!!id && v.job_id===id,
        script:scriptSummary(script),finalScript:scriptSummary(v.script),
        temporary:runtime?.temporaryPreferences===true,language:runtime?.language,exe:runtime?.executable?.split(/[\\/]/).at(-1)?.toLowerCase(),adapter:runtime?.adapter,
        bytes,hasLuaError:diagnostic.includes("MARKER-ERROR"),hasSqlError:diagnostic.includes("missing_relation"),
        out:out.trim().slice(0,760),err:diagnostic.trim().slice(-180),denied:diagnostic.includes('write-probe.dat')&&/denied|отказано|permission|cannot open/i.test(diagnostic),
        loaderNoise:/processTicksAndRejections|native_lab[\\/]runtime.mjs|node:internal/i.test(diagnostic),
        private:display.includes('nativeLabControl')||display.includes('_native_workbench')||v.transfer?.supplied?.some(x=>x.name==='nativeLabControl')===true,
        blocks:contents.length,codeShown:display.includes('print("screen-"'),resultShown:display.includes("screen-42"),pathShown:display.includes("show.lua"),
        readSource:spec.script_path!==undefined&&!!script};
}
const results=await Promise.allSettled(tasks.map(invoke));
text(JSON.stringify(results.map(s=>s.status==='fulfilled'?s.value:{failed:true,reason:String(s.reason)})));
"""
def digest(b):return hashlib.sha256(b).hexdigest()
def compact(d):return json.dumps(d,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def fixed(folder,name,source):
    dst=folder/name
    assert dst.resolve()==dst and dst.is_relative_to(folder)
    dst.parent.mkdir(exist_ok=True,parents=True)
    b=source if type(source)is bytes else source.encode()
    if dst.exists():assert dst.read_bytes()==b
    else:
        with dst.open('xb')as f:f.write(b)
    return dst
def snapshot(d):return {n.relative_to(d).as_posix():digest(n.read_bytes())for n in d.rglob('*')if n.is_file()}
def install(folder):
    assert set(cases)==set(RUNTIMES)
    for k,path in RUNTIMES.items():fixed(folder,path,cases[k]['code']+'\n')
    for name,src in AUX.items():fixed(folder,name,src)
    fixed(folder,'empty.lua',' \t\n')
    fixed(folder,'bad.lua',b'\xff\x90')
    fixed(folder,'zero.lua',b'print(99)\0')
    fixed(folder,'large.lua',b'-'*(1024*1024+1))
    fixed(folder,'bom.lua',b'\xef\xbb\xbfprint(2 * 11)\r\n')
    return snapshot(folder)
AUX={
  'контакты/price.txt':'23',
  'контакты/count.h':'#define COUNT 39\n',
  'контакты/таблица.c':'#include "count.h"\n#include <stdio.h>\nint main(void){printf("rows=%d\\n",COUNT);return 0;}\n',
  'контакты/number.rs':'pub const INPUT: i32 = 230;\n',
  'контакты/сборка 1.rs':'mod number;\nfn main(){println!("v={}",number::INPUT);}\n',
  'контакты/load.jl':'println(parse(Int,read(joinpath(@__DIR__, "price.txt"),String))*2)\n',
  'контакты/side.lua':'return 23\n',
  'контакты/relative.lua':'local n=dofile("side.lua")\nprint(n+4)\n',
  'args.lua':'print(arg[1] .. "|" .. arg[2])\n',
  'args.R':'cat(paste(commandArgs(TRUE),collapse="|"))\n',
  'show.lua':'print("screen-" .. tostring(6*7))\n',
  'edit.lua':'local v = 21\nprint(v * 2)\n',
  'fail.lua':'error("MARKER-ERROR")\n',
  'bad.sql':'SELECT * FROM missing_relation\n',
  'bind.sql':'SELECT CAST(? AS INTEGER) + 2 AS result\n',
  'hold.R':'Sys.sleep(0.6)\ncat("ready")\n',
  'no.out.lua':'local v = 30\n',
  'writable.R':'writeLines("WRITE","write-probe.dat")\ncat("written")\n',
  'power.cc':'#include <iostream>\nint main(){std::cout << 29;}\n',
  'power.cxx':'#include <iostream>\nint main(){std::cout << 31;}\n',
}
def process(turn,folder,cache,keep,groups):
    identities=install(folder)
    def invoke(key,input):
        specs=[{'title':'Проверить '+key,**item}for item in input]
        src='// @exec: {"yield_time_ms":60000}\nconst tasks='+pack(specs)+';\n'+CELL
        fingerprint=digest(src.encode())
        if key in cache:
            existing=cache[key]
            assert existing['request']==fingerprint
            return existing['values'],existing
        msg,ops,dt=turn('Проверить '+key,src)
        values=result(msg)
        assert len(specs)==len(values) and all(v['server']=='native_js'and v['tool']=='js'for v in ops)
        return values,dict(request=fingerprint,ms=round(dt,3),calls=len(ops))
    def accept(name,entry,rows):
        if name not in cache:
            entry['values']=rows
            entry['unchanged']=identities==snapshot(folder)
            assert entry['unchanged'],name
            keep(name,entry)
            cache[name]=entry
    def success(v,lng=None):
        assert not v['failed']and v['exit']==0 and v['state']=='completed' and v['terminal']and not v['private'],v
        if lng:
            assert v.get('language')==lng and v.get('exe')in ENGINE[lng],v
            if lng=='lua'and v['exe']=='node.exe':assert v['adapter']=='Fengari'
            if lng=='wasm':assert v['adapter']=='WABT + WebAssembly'
            if lng=='sql':assert v['adapter']=='DuckDB'
    def checkfile(v,lng,name):
        success(v,lng)
        assert v['script']==v['finalScript']==dict(sha=identities[name],language=lng,bytes=(folder/name).stat().st_size,samePath=True),v
    if any(x in groups for x in ('all','matlab','sql')):
        rows,trace=invoke('discovery',[dict(op='doctor',inputs={'languages':list(RUNTIMES)})])
        d=rows[0];success(d)
        x=json.loads(d['out'])
        assert set(x)==set(RUNTIMES) and all(x[k][0]=='found'for k in x) and x['sql'][1]=='DuckDB'and x['wasm'][1]=='WABT + WebAssembly'
        accept('discovery',trace,rows)
        for k,name in RUNTIMES.items():
            if 'all' not in groups and k not in groups:continue
            sample=cases[k]
            spec=dict(script_path=name)
            if k in ('octave','matlab'):spec.update(language=k)
            if sample['inputs']:spec['inputs']=sample['inputs']
            if k in ('rust','wasm','sql'):spec['language']='auto'
            key='run-'+k
            rows,trace=invoke(key,[spec])
            r=rows[0]
            checkfile(r,k,name)
            answer=r['out']
            if k=='sql':
                data=json.loads(answer)
                assert data['total']==data['count']==2 and data['next']is None
                answer=', '.join(f"{n['panel']} = {n['load_w']}"for n in data['rows'])
            assert answer==sample['expected'],(key,answer,sample['expected'])
            accept(key,trace,rows)
    if 'links' in groups:
        tests=[
         ('c-local','c','контакты/таблица.c',{},'rows=39'),
         ('cc-local','cpp','power.cc',{},'29'),
         ('cxx-local','cpp','power.cxx',{},'31'),
         ('rust-local','rust','контакты/сборка 1.rs',{},'v=230'),
         ('jl-local','julia','контакты/load.jl',{},'46'),
         ('r-args','r','args.R',dict(args=['one two','x=5']), 'one two|x=5'),
         ('lua-args','lua','args.lua',dict(args=['два слова','A&B "C"'],mode='isolated'),'два слова|A&B "C"'),
         ('lua-bom','lua','bom.lua',{'project':True},'22'),
         ('empty-output','lua','no.out.lua',{},''),
         ('wait','r','hold.R',dict(yield_after_ms=10),'ready'),
         ('bind','sql','bind.sql',dict(inputs={'bind':[40]}),'42'),
        ]
        for key,lang,name,extra,expected in tests:
            parts,entry=invoke(key,[dict(script_path=name,**extra)])
            out=parts[0]
            checkfile(out,lang,name)
            value=out['out']
            if key=='wait':assert out['waits']>=1
            if key=='empty-output':assert out['bytes']==0
            if key=='bind':value=str(json.loads(value)['rows'][0]['result'])
            assert value==expected,(key,value,expected)
            accept(key,entry,parts)
        for paper in ['project','cwd']:
            key='relative-'+paper
            parts,entry=invoke(key,[{'script_path':'relative.lua',paper:str(folder/'контакты')}])
            v=parts[0];success(v,'lua')
            assert v['script']['sha']==identities['контакты/relative.lua'] and v['script']['samePath'] and v['out']=='27'
            accept(key,entry,parts)
    if 'edits' in groups:
        if 'editing' not in cache:
            actions=[dict(script_path='edit.lua',code_ref='prices'),dict(edit={'ref':'prices','changes':[dict(start=1,text='local v = 25')]},code_ref='prices_2'),dict(edit={'ref':'prices_2','action':'rerun'}),dict(script_path='edit.lua')]
            captured=[]
            for i,(payload,want) in enumerate(zip(actions,['42','50','50','42'])):
                parts,trace=invoke('edit-'+str(i),[payload]);value=parts[0]
                success(value,'lua')
                assert value['out']==want,value
                if i in [0,3]:checkfile(value,'lua','edit.lua')
                else:assert not value.get('script')
                captured.append(dict(request=trace['request'],calls=trace['calls'],ms=trace['ms'],response=value))
            accept('editing',dict(calls=sum(s['calls']for s in captured),ms=sum(s['ms']for s in captured)),captured)
        for mode in ('raw_view','report'):
            key='display-'+mode
            parts,trace=invoke(key,[dict(script_path='show.lua',output_format=mode,yield_after_ms=15000)])
            out=parts[0]
            assert not out['failed'] and out['codeShown'] and out['resultShown']and not out['private'],(key,out)
            if mode=='report':assert out['pathShown'],out
            if mode=='raw_view':assert out['blocks']>=2,out
            # Do not put absolute paths in release evidence.
            out.pop('out',None);out.pop('err',None)
            accept(key,trace,parts)
    if 'reject' in groups:
        invalid=[
           dict(script_path='show.lua',language='rust'),dict(script_path='signal.m'),dict(script_path='signal.m',language='auto'),
           dict(script_path='feed.lua'),dict(script_path='show.lua',code='print(0)'),dict(script_path='show.lua',edit={'ref':'missing'}),
           dict(script_path='show.lua',save_source=True),dict(script_path='show.lua',args=['a'],inputs={'args':['b']}),
           dict(script_path='show.lua',mode='detached'),dict(script_path='show.lua',inputs={'nativeLabControl':{}}),
           dict(script_path='empty.lua'),dict(script_path='bad.lua'),dict(script_path='zero.lua'),dict(script_path='large.lua'),
           dict(script_path='totals.sql',args=['1']),dict(script_path='cost.csx',args=['1']),dict(script_path='signal.m',language='matlab',args=['1']),
           dict(script_path='show.lua',args=['\x00']),dict(script_path='show.lua',cwd='.'),dict(script_path='show.lua',inputs=[]),
           dict(script_path='show.lua',op='doctor'),dict(script_path='show.lua',language='node'),
           dict(script_path='bad.sql',inputs={'sql':'select 42'}),dict(script_path='zero.lua',language='csharp'),
           dict(script_path='cost.csx',inputs={'args':['1']}),dict(script_path='signal.m',language='matlab',inputs={'args':['1']}),
           dict(script_path='show.lua',inputs={'args':['x']*129}),dict(script_path='show.lua',inputs={'args':[None]}),
           dict(script_path='show.lua',inputs={'args':['\x00']}),dict(script_path='show.lua',inputs={'args':{}})]
        for start in range(0,len(invalid),6):
            key='reject-'+str(start)
            parts,trace=invoke(key,invalid[start:start+6])
            assert all(v.get('failed')and not v.get('terminal',True)and not v.get('readSource')and v.get('out','').strip()for v in parts),parts
            accept(key,trace,parts)
        for name in ['fail.lua','bad.sql']:
            key='failure-'+name.replace('.','-')
            parts,entry=invoke(key,[dict(script_path=name)])
            v=parts[0]
            if 'error' in v and not 'terminal' in v:
                assert v['error'] and v['sha']==identities[name]and v['exit']!=0
                continue
            assert v.get('failed') and v['exit']!=0 and v['terminal']and v['script']['sha']==identities[name],v
            assert v['hasLuaError'if name=='fail.lua'else 'hasSqlError'] and not v['loaderNoise'],v
            accept(key,entry,[dict(failed=True,sha=identities[name],error=True,exit=v['exit'])])
    if 'policy' in groups or 'allow' in groups:
        allow='allow' in groups
        key='allowed-write' if allow else 'denied-write'
        probe=folder/'write-probe.dat'
        assert not probe.exists() and not probe.is_symlink()
        if key not in cache:
            values,entry=invoke(key,[dict(script_path='writable.R')])
            v=values[0]
            assert v['script']==v['finalScript'] and v['script']['sha']==identities['writable.R']
            if allow:
                checkfile(v,'r','writable.R')
                assert v['out']=='written' and probe.is_file() and probe.resolve()==probe and probe.read_bytes() in (b'WRITE\n',b'WRITE\r\n')
                probe.unlink()
            else:
                assert v.get('failed')and v.get('exit') not in (None,0) and v['terminal'] and not probe.exists(),v
                assert 'write-probe.dat' in v.get('err','') or v.get('denied'),v
            accept(key,entry,[dict(failed=v['failed'],exit=v['exit'],absent=not allow,sha=identities['writable.R'])])
    assert snapshot(folder)==identities
