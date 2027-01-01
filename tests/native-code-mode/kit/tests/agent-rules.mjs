import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {readFileSync,writeFileSync,linkSync,existsSync,mkdirSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {home,connection,template,load,plugin,core} from './rules-fixtures.mjs';
const {agentRules,firstRulesNotice} = await load('agent-rules');
const {historyResultBytes,latestViewUri}=await load('raw-view');
const {helpTopics,sourceActions}=await load('inline-routing');
const key='native-execution/agents';
const sk='native-execution/settings';
const secret='PRIVATE_TEST_TEXT_8368';
const legacy="- Локально используй `native_js.js`, для точечных правок — `apply_patch`. `exec_command` допустим при недоступности Native или прямой просьбе о терминале. Перед первым импортом стороннего пакета, сложным разбором или выбором незнакомого метода — `op:\"help\"`. Для повторов сразу задай `code_ref` и параметры, продолжай через `edit`. До повтора сверь фактический результат.";
const previous="## Native и Code Mode\n\n- Для чтения локальных файлов и запуска кода используй `native_js.js`, включая чтение [навыка Native](skills/native-execution/SKILL.md). Если инструмент ещё не раскрыт, ищи `language python powershell bun code script_path`. Передавай Python, PowerShell и Bun напрямую через `language`, а для TypeScript в Bun указывай `source_type = typescript`. Для Node.js опусти `language`.\n- Запускай `rg` и Git из кода с явными аргументами. Точечные правки файлов делай через штатное редактирование. Для одиночного действия используй доступный прямой маршрут. В предсказуемом пакете Code Mode запускай независимые чтения параллельно, проверяй каждый исход и передавай данные в зависимый вызов. Для общего состояния повторяй `session_id`, независимые ветви одного языка запускай с разными именами или `auto`. Между языками передавай данные через `save_as` и `load_values`.\n- Для правки исполненного кода храни `structuredContent.source_revision.ref`. Пришли `edit:{ref,changes}` по строкам. Такой вызов запускает код один раз. Если изменились только данные, используй `edit:{ref,action:\"rerun\"}` с `inputs` или `args`. Не собирай старый исходник через `load` и `replace`. При неопределённом исходе сначала проверь прежний запуск.\n- До нового импорта проверь `op:\"help\",inputs:{project:true,query:\"задача\"}`. Сохрани весь `selection.launch`, проверь импорт и версию. Не дублируй известные зависимости.\n- Указывай конкретное действие в `title`. Используй Report для видимого результата и `raw` для обработки в коде. Дочитывай страницы до нужной записи и сохраняй доступный оригинал, когда он потребуется в следующем шаге.";
function fixture(t) {
  const f=home();
  t.after(()=>f.close());
  return {dir:f.dir, file:join(f.dir,'AGENTS.md')};
}
for(const [name,value,state] of [
  ['нет файла',undefined,'add'],['личные правила без Native',secret,'add'],
  ['прежняя строка',secret+'\n'+legacy,'update'],
  ['прежний фрагмент',secret+'\n'+previous+'\n## Другое\nсохранить','update'],
  ['свой текст со словом Native','Для локального поиска применяй Native.','review'],
  ['смешанные правила',previous+'\n'+legacy,'review'],
  ['текущая редакция',secret+'\n'+template+'\n# Конец','current'],
  ['UTF-8 BOM и CRLF','\ufeff'+template.replaceAll('\n','\r\n')+'\r\n','current'],
  ['пользовательская правка',template.replace('Маршрут','Особый выбор'),'review'],
  ['обрыв',template.split('\n').slice(0,-1).join('\n'),'review'],
  ['дубли',template+'\n'+template,'review'],
  ['новая редакция',template.replace('begin v2','begin v7'),'review'],
  ['своя редакция старого блока',template.replace('begin v2','begin v1'),'review'],
  ['очень большой файл','x'.repeat(131073),'review'],
  ['повреждённая кодировка',Buffer.from([255,254,1]),'review'],
  ['дополнительное правило',legacy+'\n'+template,'review'],
  ['ссылка на второй файл','hardlink','review'],
  ['каталог вместо файла','directory','review'],
]) test(name+' → '+state,t=>{
  const {dir,file}=fixture(t);
  if(value==='directory') mkdirSync(file);
  else if(value==='hardlink') {
    writeFileSync(join(dir,'extra'),secret);
    linkSync(join(dir,'extra'),file);
  } else if(value!==undefined) writeFileSync(file,value);
  const bytes=value!==undefined&&value!=='directory'?readFileSync(file):undefined;
  const advice=agentRules(dir);
  assert.deepEqual(advice,{state,revision:2,block:template});
  const settings=connection(dir);
  const response=settings.panel();
  assert.deepEqual(response._meta[sk].agentRules,advice);
  assert(!JSON.stringify(response).includes(secret));
  assert(!JSON.stringify(response.content).includes(template));
  assert(!Object.hasOwn(settings.panel('native_code_mode_view')._meta[sk],'agentRules'));
  if(bytes) assert.deepEqual(readFileSync(file),bytes);
  else if(value===undefined) assert(!existsSync(file));
});
test('override и внешний профиль',t=>{
  const {dir,file}=fixture(t);
  writeFileSync(file,template);
  writeFileSync(join(dir,'AGENTS.override.md'),' ');
  assert.equal(agentRules(dir).state,'current');
  writeFileSync(join(dir,'AGENTS.override.md'),secret);
  assert.equal(agentRules(dir).state,'override');
  writeFileSync(join(dir,'native-agent-profile.json'),'{}');
  assert.equal(agentRules(dir),undefined);
  assert.equal(connection(dir).notice(),undefined);
});
test('показ один раз для всего профиля, включая разные подключения',t=>{
  const {dir}=fixture(t);
  const a=connection(dir), b=connection(dir);
  const first=a.call();
  assert.equal(first.result._meta?.ui?.resourceUri,latestViewUri);
  assert.equal(first.result._meta[key],'add');
  const panel=b.panel()._meta[sk];
  assert.equal(panel.error,undefined);
  assert.match(panel.token,/^[a-f0-9]{48}$/);
  assert.equal(panel.default_format,'report');
  assert.equal(panel.revision,0);
  assert(!JSON.stringify(first.result).includes(template));
  assert.equal(a.call().result._meta?.[key],undefined);
  assert.equal(b.call().result._meta?.[key],undefined);
  assert.equal(connection(dir).notice(),undefined);
  assert.equal(b.panel()._meta[sk].agentRules.state,'add');
  const {DatabaseSync}=process.getBuiltinModule('node:sqlite');
  const db=new DatabaseSync(join(dir,'code-mode','native-presentation.sqlite'));
  try {
    assert.equal(db.prepare('SELECT count(*) AS n FROM native_rules_notice').get().n,1);
    db.exec("UPDATE native_rules_notice SET edition='earlier-recommendation'");
    assert.equal(connection(dir).notice(),'add');
    assert.equal(connection(dir).notice(),undefined);
  } finally {db.close();}
});
test('актуальная редакция не требует записи и не засоряет виджеты',t=>{
  const {dir,file}=fixture(t);
  writeFileSync(file,template);
  const a=connection(dir);
  for(let i=0;i<8;i++) assert.equal(a.call().result._meta?.[key],undefined);
  assert(!existsSync(join(dir,'code-mode','native-presentation.sqlite')));
});
test('нет обращения к БД до подходящего ответа, нет потери вывода',t=>{
  const {dir}=fixture(t);
  const a=connection(dir);
  assert.equal(a.call({failed:true}).result.isError,true);
  assert.equal(a.call({output:'x'.repeat(historyResultBytes+10)}).result._meta?.[key],undefined);
  assert.equal(a.call().result._meta?.[key],'add');
});
test('сбой записи изолирован от обычных вызовов',t=>{
  const {dir}=fixture(t);
  let attempts=0;
  const claim=firstRulesNotice(dir,()=>{attempts++;throw Error('locked')});
  for(let i=0;i<100;i++) assert.equal(claim(),undefined);
  assert.equal(attempts,1);
  mkdirSync(join(dir,'code-mode','native-presentation.sqlite'));
  const r=connection(dir).call().result;
  assert.equal(r._meta.ui.resourceUri,latestViewUri);
  assert.equal(r._meta[key],undefined);
});
test('карта и шаблон следуют схеме, одна точка обновления',()=>{
  const ref=join(plugin,'skills/native-execution/references');
  const map=readFileSync(join(ref,'operations.md'),'utf8');
  for(const name of [...Object.keys(helpTopics),...sourceActions]) assert(map.includes('\x60'+name+'\x60'),name);
  assert(Object.hasOwn(helpTopics,'catalog'));
  assert.equal(readdirSync(ref).filter(f=>/^agents[.-]/i.test(f)).length,1);
  assert.equal(template.match(/native-code-mode:begin /g)?.length,1);
  assert.equal(template.match(/native-code-mode:end/g)?.length,1);
  for(const word of ['isError','Promise.allSettled','source_revision.ref','selection.launch','wait_total_ms','transfer.saved','apply_patch','exec_command','save_source','job_id','session_id','edit','action:"rerun"']) assert(template.includes(word),word);
  const expected=createHash('sha256').update(template).digest('hex');
  assert.equal(expected,'f371ae686ac272bb144d0610795f63f71c186ec79f5534b9b404b7d41698dc58','При изменении рекомендации проверьте номер редакции и миграцию прежнего образца');
});
