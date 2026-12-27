"""Isolated Windows desktop cases. Save real turns for visual inspection by stock Codex."""
from harness129 import Audit,check,make,digest,pack,load
from local_host import local_host,MODEL
from matrix129 import JS
from roundtrip import cell,result
from pathlib import Path
import sys,time
def route(lang,title,src,**more):
    fields={'title':title,'code':src,'language':lang,**more}
    if lang not in ('node','js','javascript'):fields['yield_after_ms']=12500
    return fields
batch=[
    route('powershell','Определить редакцию ведомости',"""$issue = ConvertFrom-Json '{"revision":"Э7"}'
[Console]::WriteLine($issue.revision)"""),
    route('node','Прочитать позиции из CSV',r'''const {default: CSV}=await import("papaparse")
const rows=CSV.parse("item,n\nQF1,3\nQF2,8",{header:true})
nodeRepl.write(rows.data.map(x=>x.item).join(", "))'''),
    route('python','Получить адрес столбца Excel',"""from openpyxl.utils import get_column_letter
print(get_column_letter(28))"""),
    route('bun','Проверить количество в TypeScript',"""const qty: number[] = [3, 8]
console.log(qty.reduce((sum,n)=>sum+n,0))""",source_type='typescript')]
def group(specs):
    return cell(specs).replace('native_js js language python powershell bun code script_path','native_js js script_path')
def cases():
    simple=route('node','Прочитать сведения о товаре','nodeRepl.write(JSON.stringify({item:"QF1",qty:3}))')
    history=[JS+"""const j="""+str(j*6)+""";
    for(let i=1;i<=6;i++){
      const n=j+i;
      const r=await raw({title:"Прочитать позицию № "+n,language:"node",code:"nodeRepl.write(String("+n+"))"});
      if(output(r)!==String(n))throw Error("Lost "+n);
    }
    emit({ok:true})""" for j in range(6)]
    wait=JS+r"""
    let task=await first({language:"powershell",title:"Собрать перечень оборудования",code:"Start-Sleep -Milliseconds 560\n1..85 | ForEach-Object { [Console]::WriteLine(('QF{0}' -f $_)) }",yield_after_ms:1});
    const {state,job_id}=task.structuredContent;
    if(state!=="running")throw Error("Expected background");
    const ended=await payload({title:"Дождаться списка обозначений",job_id,wait_ms:15000});
    if(ended.state!=="completed"||ended.exit_code)throw Error("Expected completed job");
    const part=await raw({title:"Дочитать последние обозначения",job_id,stream:"stdout",tail_bytes:64});
    const block=part.content.find(b=>b.type==="resource_link"&&b.name==="stdout");
    const v=s=>Uint8Array.fromBase64(s),body=JSON.parse(String.fromCharCode(...v(block.uri.split(',')[1]))),chunk=v(body.base64);
    emit({ok:chunk.length===64&&String.fromCharCode(...chunk).trimEnd().endsWith('QF85')})"""
    table=JS+r"""
    const data=Array.from({length:16},(_,i)=>({Позиция:"QF"+(i+1),Поле:"Секция № "+(i%4+1),Количество:i+1}))
    const r=await raw({title:"Сверить строки ведомости",op:"view",inputs:{kind:"table",title:"Ведомость аппаратов",data},yield_after_ms:13000});
    const out=r.structuredContent?.stdout?.text;
    emit({ok:(out?JSON.parse(out):r.structuredContent)?.kind==="table"})"""
    raw=[dict(s,output_format='raw')for s in batch]
    group3=[route('powershell','Сопоставить типы аппаратов','[Console]::WriteLine("QF")'),
            route('python','Сверить поля спецификации','print("Э7")'),
            route('bun','Найти аналоги в ведомости','console.log(3 + 8)')]
    return [
       ('history','История 36 действий',history,36,0),
       ('legacy','Без описания в аргументах',[group([{k:v for k,v in simple.items() if k!='title'}])],1,0),
       ('batch','Четыре языка',[group(batch)],4,0),
       ('timeout','Фон и дочитывание',[wait],3,0),
       ('problem','Ошибка в PowerShell',[group([route('powershell','Проверить номер аппарата','throw "Нет позиции QF5"')])],1,1),
       ('empty','Переменная без печати',[group([route('bun','Запомнить номер шкафа','const board: string="ШУ-3"',source_type="typescript")])],1,0),
       ('table','Сверка таблицы',[table],1,0),
       ('raw','Пакет с исходными данными',[group(raw)],4,0),
       ('title','Три описания в одной ячейке',[group(group3),group([simple])],4,0)]
def seed(a):
    d=a.folder
    f=d/'targets.json'
    ret=load(f)if f.exists()else{}
    with local_host(a.cli,a.home,a.work,d/(a.attempt.name+'.log'))as(c,fixture):
        for k,caption,commands,n,failed in cases():
            if k in ret and ret[k].get('ok'):continue
            t=c.rpc('thread/start',dict(model=MODEL,modelProvider='fixture',serviceTier='default',
                  allowProviderModelFallback=False,cwd=str(a.work),ephemeral=False))
            check(t['model']==MODEL and t['modelProvider']=='fixture'and t['sandbox']['type']=='readOnly','Profile')
            tid=t['thread']['id'];name='Native · '+caption
            native,=[e for e in c.catalog(tid)if e.get('name')=='native_js']
            check(native['tools']['js']['inputSchema']['required']==['title'],'Missing schema')
            answers,items=c.turn(tid,commands,name='Проверить карточку «'+caption+'»',timeout=200)
            ns=[e for e in items if e.get('type')=='mcpToolCall']
            errors=sum(v['status']=='failed'for v in ns)
            titles=[v['arguments'].get('title') for v in ns]
            check(not any(e['type']=='commandExecution' for e in items) and all(e['server']=='native_js' for e in ns),'Unexpected route')
            check(all(titles) if k!='legacy' else titles==[None],'Unexpected argument titles')
            ok=len(ns)==n and errors==failed
            if k in ('history','timeout','table'):
                ok=ok and all(result([v]).get('ok')is True for v in answers)
            c.rpc('thread/name/set',dict(threadId=tid,name=name))
            presented=c.rpc('thread/read',dict(threadId=tid,includeTurns=True))['thread']
            prior=[item for turn in presented['turns']for item in turn['items'] if item['type']=='mcpToolCall']
            check(Path(presented['path']).is_relative_to(a.home/'sessions')and presented['id']==tid and len(prior)==len(ns),'History mismatch')
            ret[k]=dict(tid=tid,name=name,titles=titles,calls=len(ns),failed=errors,ok=ok,inventory=a.log['inventory'],script=digest(__file__))
            print(k,len(ns),errors,ok,flush=True)
            if not ok:print(str(answers)[-380:])
            tmp=d/'targets-new.json';make(tmp,ret);tmp.replace(f)
        check(not fixture.failures and len(ret)==len(cases()) and all(r['ok']for r in ret.values()),'Review desktop seed')
    a.validate()
if __name__=='__main__':seed(Audit(*sys.argv[1:]))
