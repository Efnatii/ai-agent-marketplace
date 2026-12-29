"""Exercise task guidance and verify the selected action in a real local Code Mode cell.
The model endpoint is a loopback fixture. No answer text or shell command is evaluated."""
from pathlib import Path
import sys,json,hashlib
sys.dont_write_bytecode=True
from local_host import local_host,pack,MODEL
from roundtrip import result
root=Path(__file__).resolve().parents[1]
release=json.loads((root/'plugins/native-code-mode/plugin.json').read_bytes())['version']
assert release.startswith('1.0.') and release[4:].isdecimal()
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
plan={"expected":["table.diff","document.read","engineering.check","recipe.search","values","stream","doctor","language","language","document.diff","edit","job_ids","script_path"],"alsoValid":[[],[],["table.check"],["recipe.resume","recipe.plan"],["save_as","load_values"],["job_id","offset"],[],[],[],[],[],[],["language"]],"prompts":["сравнить две таблицы Excel изменения по ключу артикул","прочитать страницы pdf извлечь текст документа","проверить полноту ведомости сверить позиции и единицы","найти проверенный рецепт продолжить расчёт","сохранить данные передать из Python в Node.js","дочитать вывод фонового запуска","проверить установленные интерпретаторы","PowerShell Get-Content","выполнить TypeScript в Bun","сравнить изменения двух редакций документа","изменить строки кода ячейки","фоновая задача ожидание нескольких запусков","интерпретатор Python запустить скрипт","native_js js language python powershell bun code script_path"]}
header="""if(typeof tools.tool_search==='function'){
  await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
}
const raw=async params=>{
  let r=await tools.mcp__native_js__js({...params,output_format:'raw'});
  if(r.isError||!r.structuredContent)throw Error('Некорректный ответ');
  let s=r.structuredContent;
  for(let i=0;i<4&&s.state==='running';i++){
    if(!s.job_id)throw Error('Нет job_id');
    r=await tools.mcp__native_js__js({title:'Проверить ответ фонового запуска',output_format:'raw',job_id:s.job_id,wait_ms:15000});
    if(r.isError||!r.structuredContent)throw Error('Ошибка ожидания');
    s=r.structuredContent;
  }
  if(s.state==='running'||s.exit_code||s.state==='failed')throw Error('Неуспешное действие');
  return s;
};
const help=async query=>raw({title:('Подобрать действие · '+query).slice(0,80),op:'help',inputs:{query}});
"""
def exercise(c,tid,skill):
 assert __debug__ and sha(skill)==sha(root/'plugins/native-code-mode/skills/native-execution/SKILL.md')
 out={'inventory':sha(root/'inventory.json'),'test':sha(Path(__file__)),'model':MODEL,'speed':'standard','inference':False,
      'probes':[],'prompts':plan['prompts'][:-1],'ranks':[],'choices':[]}
 def turn(caption,src,n):
  reply,events=c.turn(tid,[src],name=caption)
  assert not any(x['type']=='commandExecution'for x in events)
  steps=[x for x in events if x['type']=='mcpToolCall']
  assert len(steps)>=n and all(x['server']=='native_js'and x['tool']=='js'and x['status']=='completed'for x in steps)
  calls=[o['arguments']for o in steps]
  assert all(0<len(a.get('title','').strip())<=80 for a in calls)
  out['probes'].append(dict(calls=[x.get('op')or('wait' if 'job_id'in x else 'edit' if 'edit'in x else x.get('language','node')) for x in calls],status=[x['status']for x in steps]))
  return result(reply),calls
 info,_=turn('Проверить список Native без пробных запусков',"""const name='mcp__native_js__js';
const found=ALL_TOOLS.filter(t=>t.name===name);
let viaSearch=null;
if(typeof tools.tool_search==='function'){
 const reply=await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
 viaSearch=reply.tools[0]?.name===name;
}
text(JSON.stringify({count:ALL_TOOLS.length,entry:found.length,available:typeof tools[name]==='function',viaSearch}));""",0)
 assert info['available']and(info['entry']==1 or info['viaSearch'])
 out['discovery']=info
 for idx in range(0,len(out['prompts']),4):
  queries=out['prompts'][idx:idx+4]
  res,calls=turn('Подобрать способ решения по описанию',header+'const questions='+pack(queries)+""";
 const replies=await Promise.allSettled(questions.map(help));
 text(JSON.stringify(replies.map(row=>{
   if(row.status!=='fulfilled')return {error:true};
   const value=row.value;
   return {v:value.version,field:value.field?.name??null,actions:Object.keys(value.operations??{})};
 })));""",len(queries))
  assert len(calls)==len(queries)and sorted(queries)==sorted(x['inputs']['query'] for x in calls)
  assert all(v.get('v')==release for v in res)and len(res)==len(queries)
  out['choices'].extend(res)
 for ix,v in enumerate(out['choices']):
  names=([v['field']]if v['field']else[])+v['actions']
  out['ranks'].append(next((i+1 for i,n in enumerate(names)if n in [plan['expected'][ix]]+plan['alsoValid'][ix]),0))
 assert out['ranks']==[1]*13,out['ranks']
 # Keep the previous 13 tasks comparable. Run new distinctions separately.
 boundary=[["script_path","Запусти готовый файл app.ps1 без переписывания"],["job_ids","Дождись первой из четырёх фоновых задач"],["load_parts","Срез массива сохранённой переменной"],["table.page","Получить 20 строк таблицы по ссылке со строки 800"],["service_mcp","Запроси сведения о детали через MCP сервиса"],["code_mode","Запроси параллельно два сервиса и передай результат в третий MCP"],["save_as","Запомни итог вычисления Python для следующей ячейки Bun"],["object.page","Дочитай 25 байт сохранённого объекта"],["language","Вычисли медиану через библиотеку Python"],["apply_patch","Исправь скрипт app.ps1 без запуска"]]
 out['boundary']=[]
 for i in range(0,len(boundary),5):
  subset=boundary[i:i+5]
  questions=[x[1]for x in subset]
  result25,requests=turn('Проверить границы между похожими действиями',header+'const questions='+pack(questions)+"""
  ;const items=await Promise.allSettled(questions.map(help));
  text(JSON.stringify(items.map(x=>{
    if(x.status!=='fulfilled')throw Error('Пропущена ветвь');
    let v=x.value;
    return {version:v.version,choice:v.route||v.hostTool||v.field?.name||Object.keys(v.operations)[0]};
  })));""",len(questions))
  assert sorted(questions)==sorted(x['inputs']['query'] for x in requests)
  assert [x['choice']for x in result25]==[x[0]for x in subset]and all(x['version']==release for x in result25),result25
  out['boundary'].extend(result25)
 # Same inputs as the observed failures. Selection alone must never execute a suggestion.
 disputed=[["document.read","Прочитай из текущей папки документ sample.xlsx, извлеки его содержимое для анализа."],["table.diff","Сравни два списка по ключу item и найди изменения количества. До [{\"item\":\"QF1\",\"qty\":0},{\"item\":\"KM2\",\"qty\":3}]. После [{\"item\":\"KM2\",\"qty\":3},{\"item\":\"QF1\",\"qty\":4}]."],["recipe.search","Найди сохранённый рецепт по фразе «сумму ведомости». Ничего не запускай."],["table.check","Проверь как таблицу [{\"item\":\"QF1\",\"qty\":0},{\"item\":\"KM2\",\"qty\":0}]. Нужно две строки, уникальные item и контрольная сумма qty равна нулю. Ноль допустим."],["catalog","Поищи среди установленных библиотек по запросу «OCR». Пока ничего не устанавливай."],["profile","Покажи статистику времени и расхода вызовов нынешнего подключения."]]
 out['workbench']=[]
 for offset in (0,3):
  subset=disputed[offset:offset+3]
  inputs=[o[1]for o in subset]
  actual,requests=turn('Проверить подсказки по книге, рецепту, каталогу и времени',header+'const inputs='+pack(inputs)+"""
  ;const answers=await Promise.allSettled(inputs.map(help));
  text(JSON.stringify(answers.map(item=>{
    if(item.status!=='fulfilled')throw Error('Нет результата для вопроса');
    const v=item.value;
    return {v:v.version,first:v.route||v.hostTool||v.field?.name||Object.keys(v.operations??{})[0]};
  })));""",len(inputs))
  assert len(requests)==len(inputs)and all(u.get('op')=='help' for u in requests)
  assert sorted(inputs)==sorted(u['inputs']['query']for u in requests)
  assert all(u['v']==release for u in actual)and [u['first']for u in actual]==[u[0]for u in subset],actual
  out['workbench'].extend(actual)
 # Use known inputs with a fixed allowlist. The helper only selects the route.
 ps="Get-Content -Encoding UTF8 -LiteralPath '"+str(skill).replace("'","''")+"' -TotalCount 2"
 actions=header+'const command='+pack(ps)+r""";
 const answers=await Promise.allSettled(['PowerShell Get-Content','изменить строки кода ячейки','Измени строку 7 текстового файла проекта'].map(help));
 if(!answers.every(v=>v.status==='fulfilled'))throw Error('Нет одной из подсказок');
 const [read,edit,file]=answers.map(v=>v.value);
 if(read.field?.name!=='language'||!read.field.hint.includes('powershell')||edit.field?.name!=='edit'||
    file.hostTool!=='apply_patch'||file.field||Object.keys(file.operations).length)throw Error('Смешение маршрутов');
 const run=async args=>{
   const v=await raw({...args,yield_after_ms:14000});
   return v.stdout.text.replace(/\r/g,'').trim();
 };
 const res=await Promise.allSettled([
   run({title:'Прочитать название установленного навыка',code:command,[read.field.name]:'powershell'}),
   run({title:'Сохранить расчёт с двумя строками',language:'python',code_ref:'probe130',code:'n = 21\nprint(n * 2)'})
 ]);
 if(!res.every(v=>v.status==='fulfilled'))throw Error('Не удалось прочитать навык или получить результат Python');
 const revised=await run({title:'Изменить вторую строку расчёта',code_ref:'probe130new',[edit.field.name]:{ref:'probe130',changes:[{start:2,end:2,text:'print(n * 3)'}]}});
 const prior=await run({title:'Сверить старую версию после правки',edit:{ref:'probe130',action:'rerun'}});
 text(JSON.stringify({file:file.hostTool,read:res[0].value,ref:[res[1].value,revised,prior],powershell:read.field.name,cell:edit.field.name}));"""
 observed,calls=turn('Прочитать навык и проверить вторую строку расчёта',actions,7)
 assert observed==dict(file='apply_patch',read='---\nname: native-execution',ref=['42','63','42'],powershell='language',cell='edit'),str(observed)[:171]
 assert sum(1 for v in calls if v.get('language')=='powershell' and v.get('code')==ps)==1 and sum('edit'in v for v in calls)==2
 out.update(actions=observed,calls=sum(len(x['calls'])for x in out['probes']),verified=True)
 return out
def main(label):
 import installed_server
 assert label in {part+'1'+release[4:] for part in ('local','remote','field','clean','ship','ready','accept','stable')}
 temp=root/'work'/('mp-'+label)
 home=temp/'codex'
 assert not(home/'auth.json').exists()
 skill=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/release/'skills/native-execution/SKILL.md'
 cli=installed_server.install.prepare.resolve_tools()/'codex.exe'
 output=root/'evidence'/('routes-'+label+'.json')
 assert not output.exists()
 before=sha(home/'config.toml')
 with local_host(cli,home,temp/'Задания',temp/'route-test.log')as(c,fx):
  t=c.start()
  assert t['model']==MODEL and t['sandbox']['type']=='readOnly'and t['approvalPolicy']=='never'
  tid=t['thread']['id']
  assert any(t['name']=='native_js'for t in c.catalog(tid))
  data=exercise(c,tid,skill)
  assert not fx.failures
 assert before==sha(home/'config.toml')
 data['cli']=sha(cli)
 with output.open('x',encoding='utf8',newline='\n')as f:f.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 print('OK',data['discovery'],data['actions'],len(data['ranks']),data['calls'])
if __name__=='__main__':main(sys.argv[1])
