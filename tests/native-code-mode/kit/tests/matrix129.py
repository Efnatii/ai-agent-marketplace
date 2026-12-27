"""Reproducible, bounded multi-runtime workflows for an installed Native release."""
import hashlib,sys,contextlib,json,time,re
from harness129 import Audit,check,root,digest,make,pack,load
from libraries129 import details
from pathlib import Path
JS=r"""// @exec: {"yield_time_ms": 60000}
const N=tools.mcp__native_js__js;
const first=async a=>N({output_format:'raw',...a});
const raw=async p=>{
 let r=await first(p),s=r.structuredContent;
 for(let n=0;s?.state==='running'&&n<6;n++){
   r=await first({title:'Дождаться · '+p.title,job_id:s.job_id,wait_ms:12000});
   s=r.structuredContent;
 }
 if (r.isError||s?.exit_code||s?.state==='running')throw Error('Operation failed '+p.title+' '+(s?.stderr?.text||r.content[0]?.text||'').slice(-155));
 return r;
};
const payload=async a=>(await raw(a)).structuredContent;
const output=r=>String(r.structuredContent?.stdout?.text??r.content?.find(x=>x.type==='text')?.text??'').trim();
const emit=x=>text(JSON.stringify(x));
"""
def invoke(a,caption,src,expect=0):
    return a.execute(caption,JS+src,expect)[0]
def transfer(a):
    with a.open(write=True)as tid:
        vals=invoke(a,'Передать ссылку на две строки из Python в три среды',r"""
        const p=await payload({title:"Сохранить данные позиций",values:"put",inputs:{orders:{items:[12,5,25,3],tax:0}}});
        const ver=p.versions.orders;
        const t=await payload({title:"Посчитать вторую и третью позиции",language:"python",
          code:'native_send(sum(native_values["rows"]))',save_as:'subtotal',load_parts:{rows:{name:'orders',version:ver,path:['items'],start:1,count:2}}});
        const ref=t.transfer.saved.version;
        const three=await Promise.allSettled([
          raw({title:"Сверить итог с позиций в Node.js",code:"nodeRepl.write(String(nativeValues.subtotal))",load_versions:{subtotal:ref}}),
          raw({title:"Проверить сумму в TypeScript",language:"bun",source_type:"typescript",code:"console.log(nativeValues.subtotal as number)",load_versions:{subtotal:ref}}),
          raw({title:"Прочитать итог в PowerShell",language:"powershell",code:"[Console]::WriteLine($NativeValues['subtotal'])",load_versions:{subtotal:ref}})
        ]);
        if(three.some(r=>r.status!=='fulfilled'))throw Error('Cross-language failure: '+three.filter(x=>x.status==='rejected').map(x=>String(x.reason)).join(';'));
        const value=await payload({title:'Проверить сохранённую сумму',values:'read',load_versions:{subtotal:ref}});
        store('version129',ref);
        emit([three.map(x=>output(x.value)),value.values.subtotal,Number.isInteger(ref)]);
        """)
        a.expect('four-language-versioned-slice',[['30']*3,30,True],vals)
        cas=invoke(a,'Отклонить устаревшую перезапись и сверить сохранённый итог','const storage='+pack(str(a.work/'checkpoint129'))+';\n'+r"""
        const v=load('version129');
        const next=await payload({title:'Заменить сумму по её версии',values:'put',inputs:{subtotal:72},if_version:v});
        const old=await first({title:'Проверить конфликт записи',values:'put',inputs:{subtotal:13},if_version:v});
        const latest=await payload({title:'Сверить победившее значение',values:'read',load_versions:{subtotal:next.versions.subtotal}});
        const checkpoint=await payload({title:'Сохранить версию суммы для повторного подключения',op:'checkpoint.put',inputs:{storage,id:'demo',version:'129',value:{sum:latest.values.subtotal}}});
        emit([next.versions.subtotal>v,!!old.isError,latest.values.subtotal,JSON.parse(checkpoint.stdout.text).saved]);
        """,1)
        a.expect('compare-and-set',[True,True,72,True],cas)
    with a.open(write=True,resume=tid):
        resumed=invoke(a,'Восстановить сохранённый результат после завершения соединения','const storage='+pack(str(a.work/'checkpoint129'))+';\n'+r"""
        const q=await first({title:'Проверить срок жизни ссылки прошлого подключения',code:'nodeRepl.write("wrong")',load_values:['subtotal']});
        const point=await payload({title:'Восстановить результат по версии',op:'checkpoint.get',inputs:{storage,id:'demo',version:'129'}});
        const data=JSON.parse(point.stdout.text);
        const z=await raw({title:'Использовать восстановленный итог',code:'nodeRepl.write(String(nativeValues.subtotal))',inputs:{subtotal:data.value.sum}});
        emit([!!q.isError,data.hit,output(z)]);
        """,1)
        a.expect('reopen-saved-value',[True,True,'72'],resumed)
    with a.open():
        check(a.tid!=tid,'A new chat must have its own id')
        foreign=invoke(a,'Проверить изоляцию имён между чатами',r"""
        const q=await first({title:'Проверить отсутствие суммы соседнего чата',code:'nodeRepl.write("wrong")',load_values:['subtotal']});
        emit([!!q.isError,!output(q).includes('wrong')]);
        """,1)
        a.expect('thread-isolation',[True,True],foreign)
def edits(a):
    with a.open():
        versions=invoke(a,'Исправить сбой, сравнить версии и вернуться к исходному расчёту',r"""
        const broken=await first({title:'Зафиксировать сбой деления',language:'python',code_ref:'bad',code:'n=0\nprint(42//n)',yield_after_ms:15000});
        const fixed=await raw({title:'Заменить строку делителя',code_ref:'fixed',edit:{ref:'bad',changes:[{start:1,end:1,text:'n=2'}]}});
        const version=await raw({title:'Сохранить ответвление',code_ref:'exp',edit:{action:'fork',ref:'fixed',changes:[{start:1,text:'n=3'}]}});
        const replay=await raw({title:'Запустить вариант деления',edit:{action:'rerun',ref:'exp'}});
        const history=await payload({title:'Прочитать историю расчёта',edit:{action:'history'}});
        const diff=await raw({title:'Сравнить строки двух версий',edit:{action:'diff',ref:'exp'}});
        const rollback=await raw({title:'Вернуть версию с делителем 2',code_ref:'restored',edit:{action:'rollback',ref:'exp',to:'fixed'}});
        const last=await raw({title:'Проверить восстановленный расчёт',edit:{action:'rerun',ref:'restored'}});
        emit([!!broken.isError,output(fixed),output(replay),history.items.length>=3,!!diff.structuredContent,output(last)]);
        """,1)
        a.expect('failed-source-edit-fork-diff-rollback',[True,'21','14',True,True,'21'],versions)
def outputs(a):
    with a.open():
        pairs=invoke(a,'Сопоставить команду и результат в Report и RAW View',r"""
        const args={language:'python',code:'print("Позиция 42")',result_language:'text',yield_after_ms:15000};
        const results=[];
        for(const format of ['report','raw_view','raw']){
          const obj=await raw({title:'Проверить формат '+format,...args,output_format:format});
          const blocks=obj.content.filter(x=>x.type==='text').map(x=>x.text);
          const data=blocks.join('\n');
          const value=format==='raw'?obj.structuredContent?.stdout?.text?.trim():data;
          results.push([format,data.includes(args.code),format==='raw'?value==='Позиция 42':value.includes('Позиция 42'),blocks.length,obj.isError===true]);
        }
        emit(results);
        """)
        a.expect('report-and-raw-contract',[['report',True,True,1,False],['raw_view',True,True,2,False],['raw',False,True,1,False]],pairs)
        failures=invoke(a,'Проверить пустой ответ, stderr и частичный отказ',r"""
        const rows=await Promise.allSettled([
          first({title:'Установить значение без вывода',language:'python',code:'empty_flag=4',yield_after_ms:15000}),
          first({title:'Получить только предупреждение',language:'bun',code:'console.error("warn-129")',yield_after_ms:15000}),
          first({title:'Получить ошибку PowerShell',language:'powershell',code:'throw "failure-129"',yield_after_ms:15000}),
          first({title:'Завершить соседнее вычисление',code:'nodeRepl.write("unaffected")'})]);
        if(rows.some(r=>r.status!=='fulfilled'))throw Error('Failed to access one branch');
        const [empty,warn,err,ok]=rows.map(x=>x.value);
        const recover=await raw({title:'Сверить переменную пустого вызова',code:'print(empty_flag+1)',language:'python'});
        emit([empty.structuredContent.exit_code,!!empty.isError,warn.structuredContent.stderr?.text?.trim(),!!err.isError,
          err.structuredContent.stderr?.text?.includes('failure-129'),output(ok),output(recover)]);
        """,1)
        a.expect('empty-stderr-partial-failure',[0,False,'warn-129',True,True,'unaffected','5'],failures)
        img=invoke(a,'Получить две иллюстрации без фиктивного текстового ответа',r"""
        const png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
        const media=await raw({title:'Передать два PNG',code:'for(let n=0;n<2;n++)await nodeRepl.emitImage({bytes:Buffer.from("'+png+'","base64"),mimeType:"image/png"})'});
        const pics=media.content.filter(b=>b.type==='image');
        emit([pics.length,pics.every(x=>x.mimeType==='image/png'&&x.data===png)]);
        """)
        a.expect('two-images-without-text',[2,True],img)
def lifecycle(a):
    with a.open():
        jobs=invoke(a,'Запустить две фоновые задачи и прочитать их по идентификаторам',r"""
        const tasks=await Promise.allSettled([
          first({title:'Задержать вывод количества',language:'python',code:'import time\ntime.sleep(1)\nprint(7)',yield_after_ms:1}),
          first({title:'Проверить второй расчёт',language:'bun',code:'await Bun.sleep(900);console.log(6)',yield_after_ms:1})]);
        if(tasks.some(x=>x.status!=='fulfilled'))throw Error('Start failed');
        const initial=tasks.map(r=>r.value.structuredContent);
        const ids=initial.map(s=>s.job_id);
        const joined=await payload({title:'Дождаться пакета расчётов',job_ids:ids,wait_for:'all',wait_ms:15000});
        const values=[];for(const [i,id]of ids.entries()){
          const q=await raw({title:'Прочитать расчёт '+(i+1),job_id:id,wait_ms:1000});
          values.push([q.structuredContent.job_id===id,output(q)]);
        }
        emit([initial.map(x=>x.state),new Set(ids).size,joined.jobs.map(x=>x.state),values]);
        """)
        a.expect('background-group-join',[['running','running'],2,['completed','completed'],[[True,'7'],[True,'6']]],jobs)
        cancel=invoke(a,'Остановить отдельный процесс и проверить его статус',r"""
        const v=await first({title:'Начать фоновый пробный запуск',language:'python',mode:'isolated',code:'import time\ntime.sleep(2)\nprint("late")',yield_after_ms:1});
        const job_id=v.structuredContent.job_id;
        const t=await tools.mcp__native_js__exec_job({title:'Отменить именно пробный запуск',job_id,action:'cancel',output_format:'raw'});
        const done=await first({title:'Дождаться завершения после отказа в отмене',job_id,wait_ms:15000});
        emit([v.structuredContent.state,!!t.isError,done.structuredContent?.state,!!done.isError,output(done)]);
        """,1)
        a.expect('cancel-denied-no-retry',['running',True,'completed',False,'late'],cancel)
def pages(a):
    with a.open():
        engine,=(a.installed/'native-releases').iterdir()
        factory='(function createFlow('+(engine/'native-flow.mjs').read_text('utf8').split('export function createFlow(',1)[1].strip()+')'
        hashed=hashlib.sha256(factory.encode()).hexdigest()
        check(hashed==(engine/'flow.sha256').read_text('utf8').strip(),'Untrusted module')
        version=invoke(a,'Загрузить проверенный клиент Code Mode и перечитать поток целиком','const expected='+pack(hashed)+';\n'+r"""
        const kit=await payload({title:'Получить клиент Code Mode',op:'kit'});
        if(kit.sha256!==expected||kit.version!=='1.0.29')throw Error('Client hash mismatch');
        const create=eval(kit.script);store('flow129',kit.script);
        const f=create(tools,{catalog:()=>ALL_TOOLS});
        const result=await f.native({language:'python',code:'import sys\nsys.stdout.buffer.write(("Я🛠\\n"*11510+"FINAL-CHECK").encode("utf-8"))',yield_after_ms:15000});
        const archived=await f.stream(result.structuredContent.job_id,'stdout');
        emit([archived.bytes,archived.pages,archived.sha256,String.fromCharCode(...archived.data.slice(-11))]);
        """)
        expected=('Я🛠\n'*11510+'FINAL-CHECK').encode()
        check(version[1]>=3,'Expected multiple pages')
        a.expect('paged-bytes',[len(expected),hashlib.sha256(expected).hexdigest(),'FINAL-CHECK'],[version[i]for i in [0,2,3]])
        a.log['pages']=version[1]
        follow=invoke(a,'Проверить вывод последней страницы, ошибку и пропуск повтора',r"""
        const m=load('flow129');if(!m)throw Error('No stored module');
        const f=eval(m)(tools,{catalog:()=>ALL_TOOLS});
        const page=async (cursor,i)=>{
          const r=await f.native({code:'nodeRepl.write(JSON.stringify({n:'+i+',sku:"QF'+i+'"}))',title:'Прочитать раздел '+(i+1)});
          return {rows:[JSON.parse(output(r))],next_cursor:i<2?i+1:null}
        };
        const items=await f.pages(page,{expected:3,key:x=>x.sku});
        const exact=await f.native({language:'powershell',title:'Проверить итоговый артикул',inputs:{sku:items.rows.at(-1).sku},code:"[Console]::WriteLine($NativeValues['sku'])"});
        let aborted=false;try{ await f.pages(async()=>({rows:[{sku:'QF'}],next_cursor:null}),{expected:2}) }catch{aborted=true}
        const before=f.profile().counts.tools;
        const get=()=>f.call('mcp__native_js__js',{op:'help',inputs:{query:'прочитать PDF'},output_format:'raw'},{readOnly:true,version:'v1'});
        const joined=await Promise.allSettled([get(),get()]);
        if(joined.some(r=>r.status!=='fulfilled'))throw Error('Duplicate read failed');
        await get();
        emit([items.complete,items.count,output(exact),aborted,f.profile().counts.tools-before]);
        """)
        a.expect('last-page-dependent-read',[True,3,'QF2',True,1],follow)
def arguments(a):
    with a.open(desktop=True):
        literals=['путь с пробелами','a&b','--test','0031']
        programs={'js':'console.log(JSON.stringify(process.argv.slice(2)))','py':'import sys,json\nprint(json.dumps(sys.argv[1:]))',
                  'ts':'const data:string[]=Bun.argv.slice(2);console.log(JSON.stringify(data))',
                  'ps1':'[Console]::WriteLine((ConvertTo-Json -Compress -InputObject @($args)))'}
        batch=[]
        for ext,code in programs.items():
            f=a.work/('Разбор входов '+a.attempt.name+'.'+ext)
            with f.open('xb')as fp:fp.write((('\ufeff'if ext=='ps1'else'')+code).encode())
            batch.append(dict(title='Проверить аргументы файла .'+ext,script_path=str(f),args=literals,mode='isolated',yield_after_ms=15000))
        from roundtrip import cell
        import base64,ctypes
        src=cell([{**b,'output_format':'raw'}for b in batch])
        check(src.count('value:s.trim()')==1,'Output decoder')
        src=src.replace('value:s.trim()','value:s.trim(),bytes:z?.stdout?.base64,sha:z?.streams?.stdout?.sha256')
        rows,calls=a.execute('Проверить передачу аргументов четырём файлам',src)
        check(len(rows)==4 and all(not row['err'] and row['exit']==0 for row in rows),'File exits')
        for key,row in zip(programs,rows):
            value=row['value']
            if row.get('bytes'):
                check(key=='ps1','Unexpected binary response')
                b=base64.b64decode(row['bytes'],validate=True)
                check(hashlib.sha256(b).hexdigest()==row['sha'],'Original bytes changed')
                a.log['oem']=ctypes.windll.kernel32.GetOEMCP()
                value=b.decode('cp'+str(a.log['oem']))
            a.expect('literal-arguments-'+key,literals,json.loads(value))
def names(a):
    with a.open():
        specs=[('python','slot=42\nprint(slot)','print(slot+1)'),('bun','const slot:number=42;console.log(slot)','console.log(slot+1)'),
               ('powershell','$slot=42;[Console]::WriteLine($slot)','[Console]::WriteLine(($slot+1))'),('node','const slot=42;nodeRepl.write(String(slot))','nodeRepl.write(String(slot+1))')]
        for i in [1,2]:
            group=[dict(details(s[0],s[i],('Сохранить' if i==1 else'Прочитать')+' переменную '+s[0]),session_id='common') for s in specs]
            out=a.run('Проверить одноимённые переменные в четырёх средах',group)
            a.expect('same-name-'+str(i),[str(41+i)]*4,[r['value']for r in out])
        pairs=[dict(details('bun',f'const x={n};await Bun.sleep(300);console.log(x)','Вычислить в сеансе '+key),session_id=key)for n,key in [(13,'first'),(29,'second')]]
        rows=a.run('Проверить одновременные вычисления в Bun',pairs)
        a.expect('parallel-session-results',['13','29'],[r['value']for r in rows])
        a.expect('parallel-in-flight',True,max(r['start']for r in rows)<min(r['done']for r in rows))
        rows=a.run('Проверить независимость имён', [dict(details('bun','console.log(x*2)','Прочитать x из '+key),session_id=key)for key in ['first','second']])
        a.expect('parallel-session-reuse',['26','58'],[r['value']for r in rows])
groups={f.__name__:f for f in [transfer,edits,outputs,lifecycle,pages,arguments,names]}
if __name__=='__main__':
    label,run,*selected=sys.argv[1:]
    failures=[]
    for group in selected or groups:
        a=Audit(label,run+'-'+group)
        a.log.update(test=digest(__file__),dep=digest(Path(__file__).with_name('libraries129.py')),group=group)
        try:
            groups[group](a);a.finish()
        except Exception as exc:
            failures.append(group)
            print(group,type(exc).__name__,str(exc)[:605],flush=True)
            make(a.attempt/'failure.json',dict(error=str(exc),kind=type(exc).__name__))
    if failures:raise SystemExit('Failed '+', '.join(failures))
