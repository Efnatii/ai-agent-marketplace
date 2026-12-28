"""Proof of discovery and execution. Host supplies turn(title,source), fixture only."""
from pathlib import Path
import json,hashlib,time
from local_host import pack
from roundtrip import result
examples=Path(__file__).with_name('examples-142.json')
cases=json.loads(examples.read_bytes())
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
helper="""// @exec: {"yield_time_ms":60000}
const exec=async options=>{
  const fn=tools.mcp__native_js__js;
  let m=await fn({...options,output_format:"raw"}), v=m.structuredContent;
  for(let i=0;i<15&&v?.state==="running"&&v.job_id;i++) {
    m=await fn({title:options.title,job_id:v.job_id,wait_ms:15000,output_format:"raw"});
    v=m.structuredContent;
  }
  if (m.isError || !v || (v.exit_code??0)!==0 || v.state==="running") {
    throw Error(String(m.content?.[0]?.text||v?.state).slice(-410));
  }
  return v;
};
"""
def check(turn,version,inventory,fingerprint,cache,store):
    def invoke(opts,expression):
        data,steps,cost=turn(opts['title'],helper+'const v=await exec('+pack(opts)+');text(JSON.stringify('+expression+'));')
        row=result(data)
        assert all(x['arguments'].get('title')==opts['title'] and x['status']=='completed' for x in steps)
        assert all('job_id'in x['arguments'] for x in steps[1:])
        return row,round(cost,2),len(steps)
    verify,_,_=invoke(dict(title='Проверить версию и получение маршрутов',op='help',inputs={'query':'Калибровка из script.R'}),'v.version')
    assert verify==version
    paths,_,_=invoke(dict(title='Подтвердить доступность исполняемых файлов',op='doctor'),
        r'Object.fromEntries(Object.entries(JSON.parse(v.stdout.text).languages).map(([k,v])=>[k,{state:v.state,file:v.path?.split(/[\\/]/).at(-1)}]))')
    tag=dict(version=version,inventory=inventory,host=fingerprint,source=sha(__file__),examples=sha(examples))
    rows={}
    failures={}
    for key,case in cases.items():
        try:
            if key in cache:
                assert cache[key]['tag']==tag
                row=cache[key]['row']
            else:
                sel,t1,n1=invoke(dict(title='Подобрать средство для расчёта по имени файла',op='help',inputs={'query':case['fileProbe']}),'v.selection??null')
                which=sel.get('language') or sel.get('op')
                assert which==('query' if key=='sql' else key),str(sel)
                assert paths[key]['state']=='found',str(paths[key])
                lang='sql' if which=='query' else which
                opts=dict(language=lang,title=case['title'],code=case['code'],timeout_ms=198000 if key=='matlab' else 94000,yield_after_ms=4900)
                if case.get('inputs'):opts['inputs']=case['inputs']
                value,t2,n2=invoke(opts,'({output:v.stdout.text.trim(),exit:v.exit_code,ms:v.elapsed_ms})')
                assert value['exit']==0
                actual=value['output']
                if key=='sql':
                    d=json.loads(actual)
                    assert d['total']==d['count']==2 and d['next']is None and d['inputs'][0]['rows']==3
                    actual=', '.join(v['panel']+' = '+str(v['load_w'])for v in d['rows'])
                assert actual==case['expected'],repr(actual[:140])
                row=dict(route=which,language=lang,program=paths[key]['file'],output=actual,exit=value['exit'],runMs=value['ms'],hostMs=t2,hintMs=t1,calls=n1+n2)
                store(key,dict(tag=tag,row=row))
            assert row['output']==case['expected']and row['language']==key
            rows[key]=row
            print(key,row['program'],row['output'],flush=True)
        except Exception as e:
            failures[key]=str(e)[:360]
            print('FAIL',key,repr(e)[:245],flush=True)
    assert set(rows)==set(cases)and not failures,failures
    return dict(**tag,executed=rows,modelInference=False,sourceOfCommands='scripted loopback, real local App Server and language runtimes')
