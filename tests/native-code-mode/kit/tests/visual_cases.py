"""The fixed cell inputs used in the installed client and the offline viewer."""
import binascii, struct, zlib, base64, json
from pathlib import Path
def png(a,b):
    # A two-colour PNG for checking the image protocol and frame order.
    def chunk(name,data):return struct.pack('>I',len(data))+name+data+struct.pack('>I',binascii.crc32(name+data))
    header=struct.pack('>IIBBBBB',144,88,8,2,0,0,0)
    pixels=b''.join(b'\x00'+b''.join(bytes(a if (x+y)//24%2 else b) for x in range(144)) for y in range(88))
    return base64.b64encode(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b'')).decode()
def js(title,code,**kw):return dict(title=title,code=code,**kw)
def inline(lang,title,code,**kw):
    return {'title':title,'code':code,'language':lang,'yield_after_ms':15000,**kw}
def py(title,code,**kw):return inline('python',title,code,**kw)
def ps(title,code,**kw):return inline('powershell',title,code,**kw)
def bun(title,code,**kw):return inline('bun',title,code,**kw)
def cell(*specs):
    return '''// @exec: {"yield_time_ms": 60000}
const inputs = [
    '''+',\n    '.join(json.dumps(s,ensure_ascii=False) for s in specs)+'''
];
const replies = await Promise.allSettled(inputs.map(s => tools.mcp__native_js__js(s)));
text(replies.map((r,i) => r.status==="rejected" ? {i,error:String(r.reason)} :
    {i,title:inputs[i].title,error:r.value.isError === true,types:r.value.content.map(b=>b.type)}));'''
def emit(seq):
    return 'const files = await import("node:fs/promises");\n'+'\n'.join('await nodeRepl.emitImage({bytes: await files.readFile("'+name+'"), mimeType: "image/png"});' for name in seq)
def scenes():
    # Overlap is proven by the times reported by the two payloads, not by the
    # apparent order of cards in Desktop. Keep raw data inside the Code Mode cell.
    def pair(label,lang,src):
        both=[dict(title='Сравнить '+label+' · '+tag,session_id=tag,code=src,output_format='raw',**({'language':lang,'yield_after_ms':12500} if lang else {})) for tag in ['left','right']]
        if lang=='bun':
            for item in both:item['source_type']='typescript'
        code=cell(*both).split('text(replies.map(')[0]+'''const times = replies.map(r => {
  if (r.status !== "fulfilled" || r.value.isError) throw Error("Сбой ветки");
  const stdout = r.value.structuredContent?.stdout?.text || r.value.content.map(x=>x.text).join("\\n");
  const pair = stdout.match(/\\b(\\d{13})[ ,]+(\\d{13})\\b/);
  if (!pair) throw Error("Нет времён ветки");
  return pair.slice(1).map(Number)
});
const overlap = Math.min(...times.map(t=>t[1]))-Math.max(...times.map(t=>t[0]));
text({times,overlap});'''
        return ('Измерить перекрытие двух вызовов '+label,[code])
    exchange='''const steps = [
  {title:"Сохранить набор",language:"python",code:"native_send([12, 17, 19])",save_as:"sizes"},
  {title:"Сложить значения",language:"bun",code:"nativeSend(nativeValues.sizes.reduce((a,b)=>a+b,0))",load_values:["sizes"],save_as:"total"},
  {title:"Прибавить резерв",language:"powershell",code:"Start-Sleep -Milliseconds 100; $NativeExport = $NativeValues['total'] + 2",load_values:["total"],save_as:"adjusted",yield_after_ms:0},
  {title:"Вывести итог",code:"nodeRepl.write(String(nativeValues.adjusted))",load_values:["adjusted"]}
];
const stages=[];
for (const step of steps) {
  let r=await tools.mcp__native_js__js({...step,output_format:"raw"});
  while(!r.isError && r.structuredContent?.state==="running"){
    r=await tools.mcp__native_js__js({title:"Дождаться расчёта · "+step.title, job_id:r.structuredContent.job_id, wait_ms:12000,output_format:"raw"});
  }
  if (r.isError) throw Error(r.content[0].text);
  if(step.save_as && r.structuredContent?.transfer?.saved?.name!==step.save_as)throw Error("Нет квитанции о сохранении");
  stages.push(r.structuredContent?.transfer?.saved?.name || r.content.map(x=>x.text).join("").trim())
}
text(stages);'''
    four=cell(
        js('Сосчитать строки ведомости','const rows = [12, 14, 16];\nnodeRepl.write(rows.reduce((a,b) => a+b, 0));'),
        py('Сверить общую стоимость','from decimal import Decimal\nprice = Decimal("10.50")\nprint(f"Сумма {price * 4} руб.")'),
        ps('Прочитать итог из файла',"$rows = Get-Content -LiteralPath 'контроль.txt' -Encoding UTF8\nWrite-Output $rows"),
        bun('Сверить число датчиков','const sensors: number = 18;\nconsole.log(JSON.stringify({sensors, available: true}));',source_type='typescript'))
    errors=cell(
        js('Проверить неполный объект','throw new Error("Не заполнено поле «Количество»")'),
        py('Проверить пустое значение','raise ValueError("Нет записи №31")'),
        ps('Проверить отсутствующий путь',"""$ErrorActionPreference = 'Stop'
Get-Item -LiteralPath 'нет-файла-8842.txt'"""),
        bun('Проверить итог в соседней ветке','console.log("Сумма подтверждена")'))
    blank=cell(
        py('Запомнить номер страницы','page_number = 42'),
        js('Сохранить список датчиков','const sensorTags = ["T1", "T2"];'),
        ps('Запомнить число строк','$lineCount = 12'),
        bun('Сохранить настройку в Bun','const selected = "aux";'))
    mixed=cell(
        py('Проверить код и подпись',"""import json
print(json.dumps({"status":"Valid","signed":True,"path":r"C:\\Каталог проекта\\app.exe"},ensure_ascii=False))
print("1.5.28")"""),
        js('Сверить состав перечня','nodeRepl.write(JSON.stringify({позиции:["Клемма","Датчик"], количество:2}));'),
        ps('Проверить аргументы команды',r"""Write-Output '& "C:\Tools\python.exe" -X utf8 -u проверка.py --name "насос №4"'"""),
        bun('Прочитать протокол с цветом',r'''console.log("\x1b[32m6 passed\x1b[0m, \x1b[33m18 deselected\x1b[0m");'''))
    display=cell(
        py('Сверить отчёт по строкам','print("Насос «А»\\nНасос «Б»")',output_format='report'),
        ps('Прочитать JSON в RAW View',"""@{status='ok'; order=42} | ConvertTo-Json -Compress""",output_format='raw_view'),
        bun('Получить XML в RAW View','console.log("<items><item>42</item></items>")',output_format='raw_view'),
        js('Передать код в обработку','nodeRepl.write(JSON.stringify({amount:42}))',output_format='raw'))
    images=cell(js('Сопоставить две схемы',emit(['контроль-а.png','контроль-б.png'])))
    image_text=cell(js('Показать схему и заключение','nodeRepl.write("Каналы A и B проверены");\n'+emit(['контроль-а.png'])))
    long=cell(py('Сопоставить вывод и предупреждения',"""import sys
for i in range(640):
    print(f"{i:04d} · Среда и исходные данные {'Датчик ' * 3}")
for i in range(300):
    print(f"{i:04d} · Примечание по точке {'Сигнал ' * 4}", file=sys.stderr)
print("КОНЕЦ ВЫВОДА")
print("КОНЕЦ ОШИБОК", file=sys.stderr)"""),js('Сверить длинную строку','nodeRepl.write("Сигнал-" + "АБВГ".repeat(2200) + "-КОНЕЦ");'))
    follow=r'''// @exec: {"yield_time_ms": 60000}
const native = tools.mcp__native_js__js;
const first = await native({title:"Начать сбор данных",language:"python",code:'import time\ntime.sleep(1.7)\nfor i in range(4200): print(f"{i:04d} · Э7 · Точка контроля")\nprint("КОНЕЦ-P42")',mode:"isolated",output_format:"raw",yield_after_ms:1});
const job_id=first.structuredContent.job_id;
const useful=await native({title:"Проверить заголовок во время сбора",code:'nodeRepl.write("Э7 · 4200 строк")'});
const ready=await native({title:"Дождаться протокола Э7",job_id,wait_ms:12000});
const page=await native({title:"Дочитать протокол Э7",job_id,stream:"stdout",offset:0});
text({state:first.structuredContent.state,completed:!ready.isError,read:!page.isError,types:page.content.map(b=>b.type)});'''
    pages=r'''// @exec: {"yield_time_ms": 60000}
const native=tools.mcp__native_js__js;
const run=await native({title:"Прочитать все строки Э7",language:"python",code:'for i in range(4200): print(f"{i:04d} · Э7 · Точка контроля")\nprint("КОНЕЦ-P42")',mode:"isolated",output_format:"raw",yield_after_ms:15000});
const info=run.structuredContent;
if(run.isError || info?.state!=="completed")throw Error("Нет завершённого запуска");
const key=info.job_id;
const decode=b=>decodeURIComponent(b.toHex().replace(/../g,"%$&"));
let next=0,pages=0,bytes=0,digest,total;
const chunks=[];
do {
  const offset=next;
  const r=await native({title:"Дочитать Э7 · часть "+(pages+1),job_id:key,stream:"stdout",offset,output_format:"raw"});
  if(r.isError)throw Error("Обрыв на позиции "+offset);
  const uri=r.content.find(v=>v.type==="resource_link"&&v.name==="stdout")?.uri;
  if(!uri?.startsWith("data:application/json;base64,"))throw Error("Не получены исходные байты");
  const page=JSON.parse(decode(Uint8Array.fromBase64(uri.split(",")[1])));
  const chunk=Uint8Array.fromBase64(page.base64);
  digest??=page.sha256; total??=page.bytes;
  if(!chunk.length||page.offset!==offset||page.sha256!==digest||page.bytes!==total)throw Error("Изменился исходник");
  chunks.push(chunk); bytes+=chunk.length;
  if(page.next_offset!==null&&page.next_offset!==bytes||bytes>total)throw Error("Пропуск в последовательности");
  next=page.next_offset;
  pages++;
} while(next!==null);
if(bytes!==total)throw Error("Не хватает данных");
const full=new Uint8Array(bytes);
let i=0;
for(const chunk of chunks){full.set(chunk,i);i+=chunk.length;}
const rows=decode(full).trimEnd().split(/\r?\n/);
if(rows.length!==4201||rows.at(-1)!=="КОНЕЦ-P42")throw Error("Нет последней записи");
store("checkedE7",rows.at(-1));
text({pages,bytes,digest,rows:rows.length,last:rows.at(-1)});'''
    verifyLast='text({value:load("checkedE7"),confirmed:load("checkedE7")==="КОНЕЦ-P42"});'
    cancelled=r'''// @exec: {"yield_time_ms": 60000}
const task=await tools.mcp__native_js__js({title:"Начать длительную проверку",language:"python",code:'import time\ntime.sleep(19)',mode:"isolated",output_format:"raw",yield_after_ms:1});
const job_id=task.structuredContent.job_id;
const cancel=await tools.mcp__native_js__exec_job({title:"Отменить длительную проверку",job_id,action:"cancel"});
const again=await tools.mcp__native_js__js({title:"Проверить состояние после запроса отмены",job_id,wait_ms:0,output_format:"raw"});
text([!cancel.isError,!again.isError,again.structuredContent?.state]);'''
    slow=cell(py('Прервать по сроку','import time\ntime.sleep(8)',mode='isolated',timeout_ms=1500))
    missing=r'''const r=await tools.mcp__native_js__js({title:"Проверить доступ к отсутствующему запуску",job_id:"11111111-2222-4333-8444-555555555555",wait_ms:0});text(r.isError===true);'''
    failure=cell(py('Проверить выход без сообщения','raise SystemExit(7)',mode='isolated'),py('Сравнить stdout и stderr','import sys\nprint("Проверено 8 строк")\nprint("Проверьте цену", file=sys.stderr)',mode='isolated'))
    codeview='const r=await tools.mcp__native_js__native_code_mode_view({});text({ok:!r.isError});'
    prefs='const r=await tools.mcp__native_js__native_settings({});text({ok:!r.isError});'
    opening=[(Path(__file__).parent/'tape'/f'cell-{j}.js').read_bytes().decode('utf-8') for j in (1,2)]
    errorOpening=opening[0].replace('nodeRepl.write(JSON.stringify(releaseCheck));', 'throw Error(123);')
    # PowerShell's Format-List pads its output with blank rows. In the 1.0.6
    # Chromium guest those rows could disappear from a clipped scrollHeight.
    padded=cell(ps('Проверить процесс панели',r'''
[pscustomobject]@{
    Pid=34424
    Process='pythonw'
    Path='C:\Tools\Python\pythonw.exe'
} | Format-List
'''))
    return {
     'padded':('Сохранить высоту списка PowerShell',[padded]),
     'opening':('Раскрыть четыре языка и фоновый ответ',opening),
     'opening-error':('Раскрыть контрольный отказ и фон',[errorOpening,opening[1]]),
     'dense':('Открыть 84 операции в двенадцати ячейках',[
       cell(*(js(f'Сверить позицию {n} в группе {k}',f'nodeRepl.write("Строка {n} · группа {k} · проверена");') for n in range(1,8)))
       for k in range(1,13)]),
     'four':('Сверить четыре среды',[four]),
     'mixed':('Проверить смешанные форматы',[mixed]),
     'error':('Проверить ошибки в пакете',[errors]),
     'no-output':('Запомнить значения без печати',[blank]),
     'presentation':('Сравнить три формата ответа',[display]),
     'images':('Сопоставить схемы без подписи',[images]),
     'image-text':('Показать подписанное изображение',[image_text]),
     'long':('Сверить длинные поля и конец строк',[long]),
     'follow':('Дождаться и дочитать протокол',[follow]),
     'pages':('Сверить последнюю точку на шестой странице',[pages,verifyLast]),
     'timeout-group':('Отличить превышение срока от отказа чтения',[cell(py('Соблюсти ограничение времени','import time\ntime.sleep(7)',mode='isolated',timeout_ms=1700),js('Сверить доступ к соседнему результату','nodeRepl.write("Вторая ветка работает")'))]),
     'absent-group':('Проверить ошибку поиска запуска на соседней вкладке',[cell(js('Сохранить успешную ветку','nodeRepl.write("Поиск 1")'),dict(title='Проверить недоступный запуск',job_id='11111111-2222-4333-8444-555555555555',wait_ms=0))]),
     'retry':('Исправить ошибку чтения и повторить',[cell(py('Прочитать отсутствующую запись','from pathlib import Path\nprint(Path("пропуск.txt").read_text("utf8"))'),js('Сохранить имя файла','const sourceName = "контроль.txt"; nodeRepl.write(sourceName);')),cell(py('Повторить чтение существующей записи','from pathlib import Path\nprint(Path("контроль.txt").read_text("utf8"))'))]),
     'formats':('Сопоставить типы исходного кода',[cell(js('Сверить изменения файла',r'nodeRepl.write("diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-до\n+после");'),py('Прочитать параметры среды',r'''print('[runtime]\ninput = "лист"\nready = true')''',result_language='toml'),ps('Проверить параметры Python',"Write-Output 'def total(rows):'\nWrite-Output '    return sum(rows)'",result_language='python'),bun('Прочитать Markdown',r'console.log("# Сборка\n\n- Протокол\n- Результат");',result_language='markdown'))]),
     'cancel':('Остановить фоновый расчёт',[cancelled]),
     'timeout':('Проверить ограничение времени',[slow]),
     'warm-timeout':('Восстановить отказ по сроку после успешной ячейки',[cell(js('Проверить первую ячейку','nodeRepl.write("Успешно")')),slow]),
     'warm-absent':('Восстановить ошибку ожидания из другой ячейки',[cell(py('Вычислить сумму','print(12 + 17)')),missing]),
     'first-failed':('Сохранить первую ошибку при открытии следующей вкладки',[missing,cell(py('Сверить очередь','print(29)'))]),
     'after-reset':('Восстановить процесс Python и вывести предупреждение',[cell(py('Запомнить номер','guard=17;print(guard)')),cell(py('Имитировать потерю только тестового Python','import os;os._exit(91)')),cell(py('Проверить новое ядро Python','print("Новый процесс", "guard" not in globals())'))]),
     'node-reset':('Восстановить Node после превышения срока',[cell(js('Запомнить число в Node','const savedNumber = 12;nodeRepl.write(savedNumber)')),cell(js('Проверить превышение срока Node','await new Promise(resolve=>setTimeout(resolve,9000))',timeout_ms=900)),cell(js('Проверить новое ядро Node','nodeRepl.write(typeof savedNumber)'))]),
     'bun-reset':('Восстановить Bun после завершения процесса',[cell(bun('Запомнить число в Bun','globalThis.remember = 27;console.log(remember)')),cell(bun('Завершить тестовый Bun','process.exit(92)')),cell(bun('Проверить новый Bun','console.log(typeof globalThis.remember)'))]),
     'ps-reset':('Восстановить PowerShell после превышения срока',[cell(ps('Запомнить число в PowerShell','$savedCount = 17; $savedCount')),cell(ps('Проверить превышение срока PowerShell','Start-Sleep -Seconds 9',timeout_ms=1400)),cell(ps('Проверить новый PowerShell','Write-Output ($null -eq $savedCount)'))]),
     'cold-view':('Показать первую ошибку по явному запросу панели',[missing,codeview]),
     'detached':('Показать отделённое задание и его итог',['''const start=await tools.mcp__native_js__js({title:'Запустить отдельный расчёт',language:'python',code:'import time;time.sleep(.75);print(6*7)',mode:'detached',output_format:'raw'});
const {job_id}=start.structuredContent;
const done=await tools.mcp__native_js__js({title:'Получить результат отдельного расчёта',job_id,wait_ms:12000});
text([start.structuredContent.state,Boolean(done.isError)]);''']),
     'pair-node':pair('Node.js',None,'{const a=Date.now();await new Promise(done=>setTimeout(done,1900));nodeRepl.write(a+" "+Date.now())}'),
     'pair-bun':pair('Bun','bun','{const a: number=Date.now();Bun.sleepSync(1900);console.log(a,Date.now())}'),
     'pair-ps':pair('PowerShell','powershell','$a=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(); Start-Sleep -Milliseconds 1900; $b=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(); [Console]::WriteLine("$a $b")'),
     'pair-py':pair('Python','python','import time\na=time.time_ns()//1000000\ntime.sleep(1.9)\nprint(a,time.time_ns()//1000000)'),
     'exchange':('Передать один набор данных через все языки',[exchange]),
     'absent':('Уточнить статус неизвестного запуска',[missing]),
     'exit':('Различить пустой stderr и ошибку',[failure]),
     'groups':('Сверить группы и переходы',[four,mixed,display]),
     'prefs':('Открыть настройки оформления',[prefs]),
     'code-mode':('Показать этапы Code Mode',[four,codeview])}
