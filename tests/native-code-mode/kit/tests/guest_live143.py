"""Same examples as the user-facing agent trial. Real MCP in a stock, separate App Server."""
import hashlib,time,json,re
from pathlib import Path
from local_host import pack
from roundtrip import result
cases=json.loads(Path(__file__).with_name('examples-142.json').read_bytes())
script="""// @exec: {"yield_time_ms":60000}
const call=async a=>{
  let m=await tools.mcp__native_js__js({...a,output_format:a.output_format??"raw"}),v=m.structuredContent;
  const id=v?.job_id;let waits=0;
  while(v?.state==="running" && v.job_id && waits++<15) {
    if(v.job_id!==id)throw Error("job changed");
    m=await tools.mcp__native_js__js({title:a.title,job_id:id,wait_ms:15000,output_format:"raw"});v=m.structuredContent;
  }
  const lines=(m.content??[]).filter(x=>x.type==="text").map(x=>x.text).join("\\n");
  const traces=v?.transfer?.supplied?.map(x=>x.name)??[];
  let out=v?.stdout?.text??lines;
  if(a.op==="doctor"&&!m.isError){
    const z=JSON.parse(out);
    out=JSON.stringify(Object.fromEntries(Object.entries(z.languages).map(([k,d])=>[k,d.state])));
  }
  return {exit:v?.exit_code,state:v?.state,failed:m.isError===true,waits,session:v?.session_id??null,
    supplied:traces,privateKey:lines.includes("nativeLabControl")||traces.includes("nativeLabControl"),
    out:out.trim().slice(0,1000),err:(v?.stderr?.text??"").trim().slice(-290)};
};
const jobs=await Promise.allSettled(specs.map(call));
text(JSON.stringify(jobs.map(x=>x.status==="fulfilled"?x.value:{failed:true,reason:String(x.reason)})));
"""
def run(turn,version,inventory,cli,existing,save):
    tag={'version':version,'inventory':inventory,'source':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cli':cli}
    rows={};errors={}
    def invoke(name,items):
        opts=[{'title':'Проверить '+name,**item}for item in items]
        src='// @exec: {"yield_time_ms":60000}\nconst specs='+pack(opts)+';\n'+script.split('\n',1)[1]
        r,steps,ms=turn('Проверить '+name,src)
        v=result(r)
        assert len(v)==len(items) and len(steps)>=len(items) and all(i.get('server')=='native_js' and i.get('tool')=='js' for i in steps)
        assert not any('reason'in d for d in v)
        return v,{'calls':len(steps),'elapsed':round(ms,2),'waits':sum(x['waits']for x in v),'wire':hashlib.sha256(pack(opts).encode()).hexdigest()}
    def expect(a,want=None):
        assert a.get('exit')==0 and not a['failed'] and a.get('state')=='completed' and not a['privateKey'],str(a)[-400:]
        if want is not None: assert a['out']==want,(want,str(a)[-400:])
    def runcheck(name,cb):
        try:
            if name in existing:
                cached=existing[name]
                assert all(cached[k]==v for k,v in tag.items())
                rows[name]=cached['row'];return
            row=cb()
            assert row and row['calls']>0
            save(name,{**tag,'row':row})
            rows[name]=row
            print(name,'ok',row['calls'],flush=True)
        except Exception as x:
            errors[name]=repr(x)[:350]
            print(name,'FAIL',errors[name],flush=True)
    def discover():
        all_names=['node','bun','python','powershell',*cases]
        vals,row=invoke('пятнадцать сред',[dict(op='doctor',inputs={'languages':all_names})])
        v,=vals;expect(v)
        states=json.loads(v['out']);assert states==dict.fromkeys(all_names,'found'),states
        return dict(row,states=states)
    runcheck('all',discover)
    def specific():
        names=['sql','wasm','lua']
        vs,row=invoke('три конкретные среды',[dict(op='doctor',language=k)for k in names])
        for v,k in zip(vs,names):
            expect(v)
            assert json.loads(v['out'])=={k:'found'}
        return dict(row,matched=names)
    runcheck('filter',specific)
    for key,example in cases.items():
        def example_once():
            opts=dict(language=key,mode='isolated',title=example['title'],code=example['code'],timeout_ms=210000 if key=='matlab'else 95000,yield_after_ms=1750)
            if example.get('inputs'):opts['inputs']=example['inputs']
            if key=='wasm':opts['inputs']=dict(args=[181],export='main')
            vals,row=invoke(key,[opts]);a,=vals
            expect(a);assert a['session'] is None
            answer=a['out']
            if key=='sql':
                t=json.loads(answer)
                assert t['total']==t['count']==2 and t['next']is None and t['inputs'][0]['rows']==3
                answer=', '.join(v['panel']+' = '+str(v['load_w'])for v in t['rows'])
            assert answer==example['expected'],(answer[:270],example['expected'])
            return dict(row,output=answer,isolated=True,exit=a['exit'],public=a['supplied'])
        runcheck('isolated-'+key,example_once)
    def roslyn():
        values=[];calls=0
        for mode,code in [('session','int livePanel=37; Console.WriteLine(livePanel);'),('isolated','int livePanel=89; Console.WriteLine(livePanel);'),('session','Console.WriteLine(livePanel+5);')]:
            vs,row=invoke('жизненный цикл C#',[dict(language='csharp',code=code,mode=mode)])
            v,=vs;expect(v);calls+=row['calls'];values.append(int(v['out']))
            assert (v['session']is None)==(mode=='isolated')
        assert values==[37,89,42],values
        return dict(calls=calls,observed=values)
    runcheck('roslyn',roslyn)
    def parallel():
        # Process identifiers are compared locally and are not recorded in the kit.
        vs,row=invoke('независимые диспетчеры',[dict(language='r',mode='isolated',code='Sys.sleep(0.15); cat(Sys.getpid())')for i in range(3)])
        for v in vs:expect(v);assert v['session']is None
        assert len({int(v['out'])for v in vs})==3
        return dict(row,distinct=3)
    runcheck('parallel',parallel)
    def keys():
        vals,row=invoke('одноимённый параметр Python',[dict(language='python',code="print(native_values['nativeLabControl'])",inputs={'nativeLabControl':42})])
        v,=vals
        assert v['out']=='42' and v['exit']==0 and v['privateKey'] and v['supplied']==['nativeLabControl'],v
        return dict(row,preserved=True)
    runcheck('user-name',keys)
    def bad():
        opts=[dict(op='doctor',language='r',code='cat(42)'),dict(op='doctor',inputs={'languages':['unknown']}),
              dict(language='c',mode='detached',code='int main(){}'),
              dict(language='r',mode='isolated',code='cat(17)',session_id='bad'),
              dict(language='lua',mode='isolated',code="print(17)",save_as='bad')]
        vs,row=invoke('границы режима',opts)
        for v in vs:assert v['failed'] and not v.get('state') and v.get('exit')is None,v
        return dict(row,rejected=len(opts))
    runcheck('reject',bad)
    def report():
        vals,row=invoke('подпись отчёта',[dict(language='r',code='cat(42)',output_format='report',yield_after_ms=15000)])
        v,=vals;assert not v['failed'] and not v['privateKey'] and 'cat(42)'in v['out'] and v['out'].count('42')>=2,v
        return dict(row,internalShown=False)
    runcheck('report',report)
    def wat():
        code='(module (func (export "main") (param i64) (result i64) local.get 0))'
        vs,row=invoke('точное большое целое',[dict(language='wasm',code=code,inputs={'args':['9007199254740993n']})])
        expect(vs[0],'9007199254740993');return dict(row,exact=True)
    runcheck('i64',wat)
    assert not errors,errors
    return dict(**tag,examples=len(cases),checks=rows)
