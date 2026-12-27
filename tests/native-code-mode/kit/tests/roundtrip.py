"""Read-only, stock App Server E2E. Real tools. No externally generated messages."""
from pathlib import Path
import json,time,sys,hashlib
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha
def cell(specs):
    return '''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const specs='''+pack(specs)+''';
const out=await Promise.allSettled(specs.map(async x=>{
 const started=Date.now();
 let r=await tools.mcp__native_js__js(x);
 const first=r.structuredContent?.state, initial=r.structuredContent?.job_id;
 let count=0;
 while(r.structuredContent?.state==="running" && ++count<=6) {
    r=await tools.mcp__native_js__js({title:"Дождаться · "+x.title,job_id:r.structuredContent.job_id,wait_ms:12000,output_format:'raw'});
 }
 const z=r.structuredContent, blocks=r.content??[], s=z?.stdout?.text??blocks.filter(x=>x.type==='text').map(x=>x.text).join('\\n');
 return {lang:x.language??'node',start:started,done:Date.now(),first,id:initial,waits:count,state:z?.state,exit:z?.exit_code,err:r.isError===true,value:s.trim(),stderr:z?.stderr?.text?.trim(),types:blocks.map(b=>b.type)};
}));
text(JSON.stringify(out.map(r=>r.status==='fulfilled'?r.value:{err:true,reason:String(r.reason)})));'''
def define(tag):
    return [
     {'title':'Запомнить значение в Node.js','code':f'const label = "{tag}"; const format = x => label + x; nodeRepl.write(format(1));','output_format':'raw'},
     {'title':'Запомнить значение в Python','code':f'label = "{tag}"\ndef format_value(i):\n    return label + str(i)\nprint(format_value(1))','language':'python','output_format':'raw','yield_after_ms':0},
     {'title':'Запомнить значение в PowerShell','code':f'$label = "{tag}"\nfunction Format-NativeValue($i) {{ return "$label$i" }}\nWrite-Output (Format-NativeValue 1)','language':'powershell','output_format':'raw','yield_after_ms':0},
     {'title':'Запомнить значение в TypeScript','code':f'const label: string = "{tag}"; const format = (i: number) => label + i; console.log(format(1));','language':'bun','source_type':'typescript','output_format':'raw','yield_after_ms':0}]
def reference():
    codes=['nodeRepl.write(format(2))','print(format_value(2))','Write-Output (Format-NativeValue 2)','console.log(format(2))']
    return [dict(title=x['title'].replace('Запомнить','Проверить').replace('TypeScript','Bun JS'),code=code,output_format='raw',**({'language':x['language'],'yield_after_ms':12000} if 'language' in x else {})) for x,code in zip(define('X'),codes)]
def result(resp):
    blocks=resp[-1]
    chunks=[x['text'] for x in blocks if x['type']=='input_text'] if isinstance(blocks,list) else [blocks]
    try:return json.loads(chunks[-1].split('Output:\n')[-1])
    except ValueError:raise RuntimeError((' '.join(chunks))[:700])
def exercise(cli,profile,dest,marketplace='native-local'):
    assert marketplace in ('native-local','efnatii-ai-agent-marketplace')
    dest.mkdir(parents=True,exist_ok=False)
    work=profile.parent/'Задания'
    evidence={'test':'fresh, second, resumed, read-only','transport':'local scripted HTTP fixture','inference':False,'route':'standard','cli':sha(cli.read_bytes()),'steps':[],'controls':[]}
    def save():
        (dest/'sessions.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False),'utf-8')
    with local_host(cli,profile,work,dest/'stderr.log') as (rpc,fixture):
        def start(previous=None):
            h=rpc.start(previous)
            tid=h['thread']['id']
            if previous:assert tid==previous
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            native=[r for r in rpc.catalog(tid) if r['name']=='native_js']
            build=json.loads((Path(__file__).resolve().parents[1]/'plugins/native-code-mode/plugin.json').read_bytes())['version']
            automatic=({'auto'} if build in {f'1.0.30-rc.{i}' for i in range(1,5)} else {'auto','typescript','ts'}) if tuple(map(int,build.split('-')[0].split('.'))) >= (1,0,30) else set()
            assert len(native)==1 and set(native[0]['tools']['js']['inputSchema']['properties']['language']['enum'])=={'node','js','javascript','python','powershell','bun','sql','csharp','c','cpp','rust','julia','r','matlab','octave','lua','wasm'}|automatic
            skills=rpc.rpc('skills/list',dict(cwds=[str(work)],forceReload=True))['data']
            loaded=[z for d in skills for z in d['skills'] if z['name'].split(':')[-1]=='native-execution' and z.get('enabled')]
            assert len(loaded)==1 and loaded[0]['name']=='native-code-mode:native-execution'
            registered=Path(loaded[0]['path']).resolve(strict=True)
            assert registered.is_relative_to(profile/'plugins/cache'/marketplace/'native-code-mode')
            assert sha(registered.read_bytes())==sha((Path(__file__).resolve().parents[1]/'plugins/native-code-mode/skills/native-execution/SKILL.md').read_bytes())
            evidence['controls'].append(dict(thread=tid,tools=sorted(native[0]['tools']),languages=sorted(native[0]['tools']['js']['inputSchema']['properties']['language']['enum']),skillCount=len(loaded),skillPlugin=[z.get('path','').endswith('SKILL.md') and 'native-code-mode' in z['path'] for z in loaded],sandbox=h['sandbox']['type'],source=h['thread']['source']))
            return tid
        def step(tid,tag,kind):
            ops=define(tag) if kind=='new' else reference()
            answers,items=rpc.turn(tid,[cell(ops)],name=('Запомнить' if kind=='new' else 'Проверить')+' значение '+tag+' в четырёх средах')
            rows=result(answers)
            calls=[x for x in items if x['type']=='mcpToolCall']
            expected=tag+('1' if kind=='new' else '2')
            ok=len(rows)==4 and all(not row.get('err') and row.get('value')==expected and row.get('exit',0)==0 for row in rows)
            evidence['steps'].append(dict(thread=tid,expected=expected,kind=kind,ok=ok,rows=rows,calls=[dict(id=q['id'],status=q['status'],name=q['tool'],server=q['server'],ms=q.get('durationMs')) for q in calls]))
            print(kind,expected,ok,len(calls),[(r.get('lang'),r.get('state'),r.get('value',r.get('reason',''))[:92]) for r in rows])
            save()
        A=start();step(A,'A','new');step(A,'A','in-place')
        B=start();step(B,'B','new')
        assert A!=B
        step(start(A),'A','resumed')
        step(start(B),'B','resumed')
        evidence['wire']=fixture.requests
        evidence['ok']=all(r['ok'] for r in evidence['steps']) and all(c['skillCount']==1 and c['skillPlugin']==[True] for c in evidence['controls'])
        save()
    assert evidence['ok']
if __name__=='__main__':exercise(*(Path(x).resolve() for x in sys.argv[1:]))
