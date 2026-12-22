"""Persist one print result, exhaust in-memory results and read the first job after a new turn."""
from pathlib import Path
import sys,json,time,hashlib
sys.dont_write_bytecode=True
from local_host import local_host,sha,pack
from roundtrip import cell,result
base=Path(__file__).resolve().parents[1]
def main(cli,profile,label):
    assert __debug__ and profile==base/'work/Чистая установка/Профиль' and label.isalnum()
    assert not (profile/'auth.json').exists()
    work=profile.parent/'Задания'/('Файлы с пробелами '+label)
    work.mkdir(exist_ok=False)
    fp=base/'evidence'/('retention-'+label+'.json')
    assert not fp.exists()
    scripts={'read.py':'import sys\nprint("py " + " ".join(sys.argv[1:]))\n',
      'read.ps1':'[Console]::WriteLine("ps1 " + ($args -join " "))\n',
      'read.mjs':'console.log("mjs "+process.argv.slice(2).join(" "));\n',
      'read.ts':'const xs: string[] = process.argv.slice(2); console.log("ts "+xs.join(" "));\n'}
    params=['17','тест 42','a+b&c']
    batch=[]
    for f,source in scripts.items():
        name='Пример '+f
        (work/name).write_text(source,'utf8')
        batch.append(dict(title='Проверить аргументы '+f,script_path=name,args=params,yield_after_ms=15000,output_format='raw'))
    inv=sha((base/'inventory.json').read_bytes())
    marker=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    assert marker['sourceHash']==inv
    ev=dict(test=sha(Path(__file__).read_bytes()),cli=sha(cli.read_bytes()),inventory=inv,version=marker['version'],engine=marker['engine'],
        realModel=False,control={},retained={},scripts=[],execution=[],issues=[],ok=False)
    def save():fp.write_text(json.dumps(ev,indent=2,ensure_ascii=False),'utf8')
    data=('A'*32767+'💧'+'b'*33510+' · Конец').encode('utf8')
    longjob=r'''// @exec: {"yield_time_ms": 60000}
const first=await tools.mcp__native_js__js({title:'Сохранить контрольный поток',language:'python',mode:'isolated',code:'import sys\nsys.stdout.buffer.write(("A"*32767+"💧"+"b"*33510+" · Конец").encode("utf-8"))',yield_after_ms:15000,output_format:'raw'});
const j=first.structuredContent;
if(first.isError||j?.exit_code!==0)throw Error(first.content[0]?.text||"No first job");
store("saved",j.job_id);
text(JSON.stringify({id:j.job_id,bytes:j.stdout?.bytes??j.streams?.stdout?.bytes,state:j.state}));'''
    cap=r'''// @exec: {"yield_time_ms": 60000}
const records=[];
for(let i=0;i<36;i++){
 const r=await tools.mcp__native_js__js({title:"Проверить выдачу по записи "+(i+1),language:"python",code:"slot = "+(i+1)+"\nprint(slot)",output_format:"raw",yield_after_ms:15000});
 const j=r.structuredContent;
 const ok=!r.isError && j?.exit_code===0 && j.stdout?.text?.trim()===String(i+1);
 if(!ok){records.push({n:i+1,error:r.content[0]?.text?.slice(0,170),state:j?.state});break;}
 records.push({n:i+1,id:j.job_id});
}
text(JSON.stringify(records));'''
    read=r'''// @exec: {"yield_time_ms": 60000}
const id=load("saved");
if(!id)throw Error("No saved value");
const status=await tools.mcp__native_js__js({title:"Проверить сохранённое завершение",job_id:id,wait_ms:0,output_format:"raw"});
if(status.isError)throw Error(status.content[0]?.text);
const decode=b=>decodeURIComponent(b.toHex().replace(/../g,"%$&"));
const out=[];
let offset=0,bytes=0,digest,total;
do{
 const res=await tools.mcp__native_js__js({title:"Дочитать сохранённый поток · часть "+(out.length+1),job_id:id,stream:"stdout",offset,output_format:"raw"});
 if(res.isError)throw Error(res.content[0]?.text||"Unreachable page");
 const resource=res.content.find(v=>v.type==="resource_link"&&v.name==="stdout");
 const q=JSON.parse(decode(Uint8Array.fromBase64(resource.uri.split(",")[1])));
 digest??=q.sha256;total??=q.bytes;
 const b=Uint8Array.fromBase64(q.base64);
 if(q.offset!==bytes||q.sha256!==digest||q.bytes!==total||b.length===0)throw Error("Changed page");
 out.push(b);bytes+=b.length;
 if(q.next_offset!==null&&q.next_offset!==bytes||out.length>5)throw Error("Nonlinear stream");
 offset=q.next_offset;
}while(offset!==null);
const full=new Uint8Array(bytes);
let start=0;for(const b of out){full.set(b,start);start+=b.length}
text(JSON.stringify({id,state:status.structuredContent?.state,lengths:out.map(b=>b.length),bytes,total,digest,
 contents:decode(full)==="A".repeat(32767)+"💧"+"b".repeat(33510)+" · Конец",marker:decode(full).endsWith("Конец")}));'''
    try:
        with local_host(cli,profile,work,base/'work'/('retention-'+label+'.log'))as (host,fixture):
            created=host.start()
            tid=created['thread']['id'];assert created['sandbox']['type']=='readOnly'
            ev['thread']=sha(tid);save()
            def ask(name,src):
                out,ops=host.turn(tid,[src],name=name,timeout=160)
                calls=[i for i in ops if i['type']=='mcpToolCall']
                ev['execution'].append(dict(name=name,source=sha(src),calls=len(calls),
                    failures=sum(q['status']!='completed' for q in calls),servers=sorted(set(q['server'] for q in calls))))
                save()
                return result(out)
            scriptsRes=ask('Передать четыре готовых файла и аргументы с пробелами',cell(batch))
            for filename,out in zip(scripts,scriptsRes,strict=True):
                expected=filename.split('.')[-1]+' '+' '.join(params)
                ev['scripts'].append(dict(file=filename,ok=not out.get('err')and out.get('exit')==0 and out.get('value')==expected,
                    text=out.get('value','')[:170],stderr=out.get('stderr','')[:175],exit=out.get('exit')))
            save()
            receipt=ask('Сохранить начало многостраничной выдачи',longjob)
            ev['control']=dict(state=receipt.get('state'),bytes=len(data),sha=hashlib.sha256(data).hexdigest(),id=sha(receipt['id']))
            save()
            records=ask('Проверить вытеснение завершённых запусков',cap)
            keys={v.get('id')for v in records if v.get('id')}
            ev['capacity']=dict(requested=36,finished=len(keys),different=receipt['id']not in keys,
                errors=[q for q in records if 'id'not in q])
            save()
            stream=ask('Прочитать начало после вытеснения',read)
            stream['id']=sha(stream['id'])
            ev['retained']=stream
            ev['ok']=bool(all(q['ok']for q in ev['scripts']) and len(keys)==36 and ev['capacity']['different']and
                 stream['state']=='completed' and stream['id']==ev['control']['id'] and stream['contents'] and
                 stream['marker'] and stream['bytes']==stream['total']==sum(stream['lengths'])==len(data)and
                 stream['digest']==ev['control']['sha']and not any(x['failures'] for x in ev['execution']))
            ev['requests']=len(fixture.requests)
    except Exception as exc:
        ev['issues'].append([type(exc).__name__,str(exc)[:390]])
        raise
    finally:
        save()
        print(label,ev['ok'],[(s['file'],s['ok'])for s in ev['scripts']],ev.get('capacity'),ev.get('retained',{}).get('lengths'),ev['issues'][:1])
    assert ev['ok']
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3])
