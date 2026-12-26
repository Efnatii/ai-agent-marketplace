"""Run the shipped skill example, pinned parts and post-restart capture in stock Codex.
The local fixture schedules actual Code Mode calls with no inference or credentials.
"""
from pathlib import Path
import sys, json, hashlib, re, time
sys.dont_write_bytecode=True
from local_host import sha, local_host, pack
from roundtrip import result,cell

prefix='''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
'''
begin=prefix+'''
const native=async args=>await tools.mcp__native_js__js({output_format:"raw",...args});
const call=async args=>{
  const a=await native(args);
  if(a.isError)throw Error(a.content.map(x=>x.text).join(" ").slice(0,320));
  return a.structuredContent;
};
'''
def check_profile(profile):
    root=Path(__file__).resolve().parents[1]
    plugin=root/'plugins/native-code-mode'
    state=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    inv=(root/'inventory.json').read_bytes()
    assert state['version']=='1.0.18' and state['sourceHash']==sha(inv)
    assert state['active'] and state['registered']==1
    for name,digest in json.loads(inv).items():
        if not name.startswith('plugins/native-code-mode/'):continue
        assert sha((Path(state['installed'])/name.split('/',2)[2]).read_bytes())==digest,name
    return state,plugin
def run(cli,profile,work,path):
    assert __debug__ and not path.exists() and not (profile/'auth.json').exists()
    assert work.is_dir() and work.resolve()!=Path.home() and work.resolve().is_relative_to(profile.parent)
    state,plugin=check_profile(profile)
    instructions=(plugin/'skills/native-execution/references/parameters.md').read_text('utf8')
    sample,=[s for s in re.findall(r'\x60{3}javascript\n(.+?)\x60{3}',instructions,re.S)if 'answer.values.subtotal'in s]
    item=dict(engine=state['engine'],inventory=state['sourceHash'],cli=sha(cli.read_bytes()),test=sha(Path(__file__).read_bytes()),sample=sha(sample.encode()),
        endpoint='loopback',inference=False,route='default',ok=False,steps=[])
    def step(rpc,tid,title,source,mincalls):
        responses,events=rpc.turn(tid,[source],name=title)
        ops=[e for e in events if e['type']=='mcpToolCall']
        record=dict(title=title,code=sha(source.encode()),calls=len(ops),operations=[(o.get('arguments')or{}).get('title') for o in ops],status=[o.get('status') for o in ops])
        item['steps'].append(record)
        answer=result(responses)
        assert len(ops)>=mincalls and all(o['server']=='native_js' and o['tool']=='js'for o in ops),record
        assert all(record['operations'])
        return answer
    def session(rpc,tid=None):
        h=rpc.start(tid)
        if tid:assert h['thread']['id']==tid
        assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
        tid=h['thread']['id']
        entry,=[x for x in rpc.catalog(tid)if x['name']=='native_js']
        schema=entry['tools']['js']['inputSchema']['properties']
        assert set(schema['values']['enum'])=={'capture','list','read','put','drop'}
        assert schema['load_parts']['additionalProperties']['required']==['name','version']
        return tid
    payloads=[131073,40481]
    checks=[sha((bytes(range(256))*(n//256+1))[:n])for n in payloads]
    try:
        with local_host(cli,profile,work,path.with_suffix('.live.log'))as(rpc,_):
            a=session(rpc)
            item['exampleResult']=step(rpc,a,'Выполнить пример из навыка',prefix+sample,3)
            assert item['exampleResult']==30
            v=step(rpc,a,'Сохранить два значения одной операцией',begin+'''
const p=await call({title:"Сохранить значения в одном снимке",values:"put",inputs:{sheet:{price:[9,26,41]},flag:true}});
text(JSON.stringify(p.versions));''',1)
            assert sorted(v)==['flag','sheet'] and all(isinstance(n,int)and n>0 for n in v.values())
            rows=[('Node.js',{},'nodeRepl.write(String(nativeValues.n+1))'),
                  ('Python',{'language':'python'},'print(native_values["n"]+1)'),
                  ('PowerShell',{'language':'powershell'},"[Console]::WriteLine(([int]$NativeValues['n'])+1)"),
                  ('TypeScript',{'language':'bun','source_type':'typescript'},'console.log((Number(nativeValues.n) as number)+1)'),
                  ('Bun JS',{'language':'bun'},'console.log(Number(nativeValues.n)+1)')]
            tasks=[dict(title='Взять цену через '+name,code=src,output_format='raw',
                        load_parts={'n':dict(name='sheet',version=v['sheet'],path=['price',2])},**kw)for name,kw,src in rows]
            answers=step(rpc,a,'Распределить одну цену между пятью вариантами кода',cell(tasks),5)
            assert len(answers)==5 and all(not q.get('err')and q.get('value')=='42'for q in answers),str(answers)[:560]
            item['runtimes']=[{'name':n,'value':r['value']}for (n,_,_),r in zip(rows,answers)]
            output='import sys\nfor n,s in zip(native_values["sizes"],[sys.stdout,sys.stderr]):\n    s.buffer.write((bytes(range(256))*(n//256+1))[:n])'
            job=step(rpc,a,'Сохранить два независимых потока',begin+'const code='+pack(output)+',sizes='+pack(payloads)+''';
let r=await call({title:"Подготовить двоичные данные",language:"python",code,inputs:{sizes},yield_after_ms:15000});
while(r.state==="running")r=await call({job_id:r.job_id,wait_ms:15000,title:"Дождаться исходных данных"});
text(JSON.stringify([r.state,r.job_id,r.streams.stdout.sha256,r.streams.stderr.sha256]));''',1)
            assert job[0]=='completed'and job[2:]==checks
            b=session(rpc)
            assert a!=b
            denial=begin+'const id='+pack(job[1])+',previous='+pack(v)+''';
const failures=[];
for(const op of [{title:"Проверить изоляцию задачи",values:"capture",job_id:id,stream:"stdout",save_as:"copy"},
    {title:"Проверить изоляцию значений",values:"read",load_versions:previous}]){
  const r=await native(op);
  failures.push([!!r.isError,!!r.structuredContent?.values,!!r.structuredContent?.saved]);
}
text(JSON.stringify(failures));'''
            negative=step(rpc,b,'Отклонить доступ из другого чата',denial,2)
            assert negative==[[True,False,False]]*2,negative
            item['isolated']=True
        with local_host(cli,profile,work,path.with_suffix('.reopen.log'))as(rpc,_):
            session(rpc,a)
            verify='import hashlib,json\nprint(json.dumps([[len(native_values[k]),hashlib.sha256(native_values[k]).hexdigest()] for k in ("out","err")]))'
            read=begin+'const id='+pack(job[1])+',code='+pack(verify)+',prior='+pack(v)+''';
const outputs={},proof=[];
for(const [stream,save_as] of [["stdout","out"],["stderr","err"]]){
  const r=await call({title:"Восстановить "+stream+" после переподключения",values:"capture",job_id:id,stream,save_as});
  outputs[save_as]=r.versions[save_as];
  proof.push([r.source.bytes,r.source.sha256]);
}
let calc=await call({title:"Сверить оба потока целиком",language:"python",code,load_versions:outputs,yield_after_ms:15000});
while(calc.state==="running")calc=await call({title:"Дождаться проверки",job_id:calc.job_id,wait_ms:15000});
const prev=await native({title:"Убедиться в сбросе памяти при смене подключения",values:"read",load_versions:prior});
text(JSON.stringify({proof,values:JSON.parse(calc.stdout.text),expired:!!prev.isError}));'''
            restored=step(rpc,a,'Проверить архив и границы жизни памяти',read,4)
            assert restored['values']==restored['proof']==[list(v) for v in zip(payloads,checks)] and restored['expired']
            item['restored']=restored
        item['ok']=True
    finally:
        path.write_text(json.dumps(item,ensure_ascii=False,indent=2)+'\n','utf8')
        print(item['ok'],len(item['steps']),sum(x['calls'] for x in item['steps']),item.get('exampleResult'))
if __name__=='__main__':run(*(Path(x).resolve()for x in sys.argv[1:]))
