// Optional, local lookup. Imported only by op:help. Recommendations are inert data.
// Names and parameter summaries always come from the same table as the dispatcher.
import {needsBlenderModule,requestedTools,lookupNoise,moduleIntent,protocolBrowserTest} from './native-search-language.mjs';
import {inspectSource} from './native-source-inspection.mjs';
import {localTask} from './native-local-task.mjs';
const groups={
  table:'таблиц xls csv ведомост table spreadsheet parquet строк столбц',
  document:'документ редакци страниц pdf docx word текст скан извлечен ocr document page',
  calc:'смет расчёт расчет пересчит пересчёт сумм итог total calculat formula',
  object:'объект набор байт значен верси object bytes dataset',
  snapshot:'снимок снимк переменн snapshot variable',
  index:'индекс проект index project',
  recipe:'рецепт сценари макрос recipe workflow macro',
  checkpoint:'контрольн точк checkpoint',
};
const tags={
  help:'справк помощ help',
  api:'модули модул sdk api',
  kit:'граф оркестрац зависимост зависим вызов DAG toolkit',
  profile:'время времени задержк ресурс расход затрат токен длительн производит объём профил profile latency tokens',
  doctor:'сред интерпретатор компилятор диагностик установлен runtime interpreter doctor',
  query:'sql duckdb запрос группиров объедин join select query',
  'table.page':'продолжен следующ диапазон offset строк порци page rows',
  'table.check':'уникальн полнот дубли повторяющ единиц провер недостающ пропуск ключ required validate duplicate missing',
  'table.write':'записа запиши сохрани экспорт write save export',
  'table.diff':'сравн измен отличи разниц разност ключ diff compare',
  'calc.total':'разов однократ всего итог total sum',
  'calc.update':'измен затронут поправк пересчит пересчет обнов incremental update recalculate',
  'calc.page':'страниц строк page',
  'object.put':'сохран запис нов put save',
  'object.list':'список истори найти версии list history',
  'object.info':'хеш хэш провер путь hash info',
  'object.read':'значен прочит получить value read',
  'object.page':'байт дочит диапазон bytes range page',
  'object.fork':'ответв ветк ветв копи fork branch',
  'object.restore':'восстанов откат вернут rollback restore',
  'object.trace':'происхожд источн откуда lineage provenance trace',
  'snapshot.save':'сохран снимок save',
  'snapshot.load':'загруз восстанов чтение load restore',
  'snapshot.watch':'автомат отслеж следит watch',
  'snapshot.unwatch':'отключ прекрат останов unwatch',
  'document.read':'извлек извлечь прочт прочит разобра распозна распарс текст ocr read extract',
  'document.verify':'качеств провер проверь validate verify',
  'document.diff':'сравн редакци измен разниц отличи diff compare',
  'index.update':'обнов постро созда пополн update build',
  'index.search':'най найти поиск фраз содержим текст search content',
  'index.impact':'связ затронут тег влияни зависим impact affected tags',
  'index.source':'показ исходн первоисточник ячейк страниц source cell',
  'engineering.check':'ведомост требован спецификац доказатель позиции engineering bill evidence bom',
  'recipe.save':'сохран запис save',
  'recipe.search':'най поищ ищи список готов проверенн поиск search find',
  'recipe.impact':'завис влиян затронут impact',
  'recipe.test':'тест провер испыт test',
  'recipe.plan':'шаг план привязк безвыполнен раскрыть plan steps',
  'recipe.run':'запуст выполн run execute',
  'recipe.resume':'продолж возобнов resume',
  'recipe.export':'экспорт перенос подготов export',
  'recipe.import':'импорт пакет импортир установ import',
  'recipe.parameters':'параметр различа изменя поля parameters',
  'checkpoint.get':'загруз получ прочита восстанов get load',
  'checkpoint.put':'записа сохран сохранить put save',
  view:'виджет показ визуализац представл график view render',
};
// This module neither reads files nor issues calls. All inputs are bounded and
// compared as literal tokens (including op names), never as user-supplied regexes.
const clean=s=>s.toLowerCase().replaceAll('ё','е');
const tokens=s=>clean(s).match(/[\p{Letter}\p{Number}_]+/gu)??[];
const terms=list=>new Set(tokens(list));
// Only the fixed word lists below are shared. Never cache a query, its
// tokens, a user's file name, the list of topics or the returned actions.
const vocabulary=new Map();
function grammar(literal){
  let set=vocabulary.get(literal);
  if(!set){set=terms(literal);vocabulary.set(literal,set)}
  return set;
}
// Inflected nouns such as «значения» describe the data. The requested action
// («откуда», «возобновить», «загрузить») should win even when the data is saved.
const emphasis={
  'recipe.resume':'продолж возобнов resume',
  'recipe.search':'найди найти поищ ищи список search find',
  'object.trace':'происхожд откуда lineage provenance trace',
  'object.read':'прочит read',
  'snapshot.load':'загруз восстанов load restore',
  'snapshot.watch':'автомат следит watch',
  'snapshot.unwatch':'прекрат отключ останов unwatch',
  'recipe.plan':'шаг привязк plan steps',
  'document.verify':'качеств verify',
  'index.impact':'затронут влиян impact affected',
  'calc.update':'пересчит пересчет recalculate incremental',
};
const firstByGroup={
  table:'table.page',object:'object.list',snapshot:'snapshot.load',recipe:'recipe.search',
  index:'index.search',checkpoint:'checkpoint.get',calc:'calc.total',document:'document.read',
};
const emphatic=Object.fromEntries(Object.entries(emphasis).map(([k,v])=>[k,terms(v)]));
const groupTerms=Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,terms(v)]));
const opTerms=Object.fromEntries(Object.entries(tags).map(([k,v])=>[k,terms(v)]));
function matches(set,words){
  if(!set)return 0;
  let count=0;
  for(const word of words){
    for(const stem of set){
      if(word===stem||(stem.length>=3&&word.startsWith(stem))){count++;break}
    }
  }
  return count;
}
const directFields=[
  ['save_source','save_source','Передайте code, code_ref и save_source:true или путь. Для изменения edit:{ref,changes} и тот же путь. Для экспорта без запуска edit:{ref,action:"export"},save_source:"путь".'],
  ['catalog','библиотек пакет зависимост library package','catalog:{query:"формат"} или catalog.queries для нескольких задач, без op и inputs'],
  ['job_ids','нескольк параллельн jobs','job_ids с wait_for any или all и wait_ms до 15000 либо wait_total_ms до 300000'],
  ['load_parts','срез slice','load_parts с name, version, start, count для среза переменной. Для строк таблицы по ref используйте op table.page'],
  ['job_id','дочит дожда дождис подожд ожидат ожидани wait stderr stdout','job_id с wait_ms, для долгой задачи с wait_total_ms до 300000. Для чтения — stream и offset в байтах'],
  ['edit','исправ правк перепис замен rerun поправ подправ измени поменя переимен rename редактир отредактир replace rewrite modify fix update','edit.ref = code_ref или source_revision.ref. Номера исходных строк от 1. Повтор — edit.action="rerun", сравнение — "diff", ветка — "fork". Для сохранения добавьте save_source рядом с edit.'],
  ['script_path','скрипт script','script_path и args для существующего файла'],
  ['save_as','передат переда обмен переиспользоват transfer','save_as, затем load_values по имени в следующем вызове'],
].map(([field,list,hint])=>[field,terms(list),hint]);
const directHint=name=>({name,hint:directFields.find(([id])=>id===name)[2]});
// A cmdlet is a single verb-noun pair. Splitting it on the dash lets "get"
// and "content" outrank the interpreter. Do not treat indexed text as a command.
const shellRequest=/(?:^|[\s;|])(?:[\x60"'& ]*)(?:[\w.]+\\)?(?:get|set|write|read|where|select|measure|sort|group|test|resolve|import|export|convertfrom|convertto|join|split|new|invoke|start|stop|wait|find|foreach|format|out|compare)-[a-z][a-z0-9]*(?![\w-])/u;
const explicitShell=/(?:^|\s)(?:powershell|pwsh)(?:\.exe)?[\s:]+(?:\$[\w]+\s*=\s*)?[\x60"']?(?:[\w.]+\\)?[a-z]+-[a-z][a-z0-9]*(?![\w-])/u;
const maskScriptNames=(q,replacement=' ')=>q.includes('.')?q.replace(/[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)*\.(?:sql|r|jl|rs|lua|csx?|c(?:c|pp|xx)?|m|wat|pyw?|ps1|psm1|psd1|[cm]?[tj]s|[jt]sx)(?![\p{L}\p{N}_/\\-]|\.[\p{L}\p{N}_-]|[?#]\S)/gu,replacement):q;
const targetScript=q=>/(?:^|[\s,])(?:сделай|напиши(?:те)?|созда(?:й|ть)|сгенерируй|create|generate|write)\s+(?:(?:нов\p{L}*|файл|скрипт|утилиту|new|an?|the|file|script|python|powershell|typescript|javascript)\s+){0,4}\S*<script>/u.test(q);
const editWords=directFields.find(([k])=>k==='edit')[1];
// Ignore only negated edit verbs. A positive correction elsewhere still takes precedence.
const withoutEdit=/(^|[\s,;])(?:(?:без|не)\s+(?:правк|правок|замен|измен|исправ|перепис|поправ|редактир|отредактир)[а-я]*|(?:without|do not|don't)\s+(?:edit|rewrit|chang|modif|replac|fix|updat)\w*)/gu;
function editContext(words,text){
  let positive=maskScriptNames(text).replace(withoutEdit,'$1');
  // In "do not run a.py or edit it" both verbs are prohibited.
  if(/\b(?:do not|never|don't)\s+(?:run|compile|execute)\b/u.test(positive))
    positive=positive.replace(/\bor\s+(?:edit|rewrite|change|modify|replace)\b/gu,' ');
  if(positive!==text)words=terms(positive);
  const insertLine=/(?:^|\s)(?:добавь|удали|вставь|внеси|внести|добавить|удалить|вставить|insert|add|delete|remove)\s/u.test(positive)&&
    /строк|комментари|функци|обработчик|\b(?:lines?|comments?|functions?)\b/u.test(positive)&&
    !/(?:\b(?:do not|never|don't|without)|не|без)\s+(?:добав|удал|встав|внес|insert|add|delet|remov)/u.test(positive);
  if(!insertLine&&!matches(editWords,words)&&!words.has('edit')&&!words.has('change'))return null;
  const has=s=>matches(grammar(s),words)>0;
  const sheet=has('таблиц столбц лист excel csv xls spreadsheet workbook sheet table');
  const cell=has('ячейк cell')&&(!sheet||has('исходник выполненн запущенн native repl'));
  const file=(has('файл file')||/\.(?:[cm]?[tj]sx?|pyw?|ps1|md|json|toml|ya?ml|html?|txt|css|cs|csx|rs|go|java|c|cc|cpp|cxx|sql|jl|r|lua|wat|m|sh)(?=$|[\s\x60"'»”’),;:])/u.test(text))&&
    !has('pdf word docx pptx изображен картинк binary бинарн архив png jpg dll')&&!words.has('exe');
  if(cell)return 'cell';
  if(sheet)return null;
  if(file)return 'file';
  return has('исходник код code source repl')||has('строк')&&has('native')?'cell':null;
}
export function findHostAction(query){return fileHint(terms(query),clean(query))}
function fileHint(words,q){
  if(editContext(words,q)==='file'||maskScriptNames(q)!==q&&targetScript(maskScriptNames(q,'<script>')))return {name:'apply_patch',hint:'Для точечной правки текстового файла проекта используйте штатный apply_patch после чтения файла. Поле edit меняет сохранённую ячейку Native.'};
  return null;
}
function executionLanguage(has){
  if(has('typescript bun'))return {name:'language',hint:'language:"bun", code и source_type:"'+(has('typescript')?'typescript':'javascript')+'"'};
  if(has('python'))return {name:'language',hint:'language:"python" и code с исходником Python'};
  if(has('powershell'))return {name:'language',hint:'language:"powershell" и code с исходником PowerShell'};
  if(has('javascript node'))return {name:'code',hint:'code без language для Node REPL, вывод через nodeRepl.write'};
  return null;
}
// Count the jobs or calls, not seconds, rows, prices or dates mentioned elsewhere.
const several='(?:[2-9]|[1-9]\\d+|дв[ае]|двух|три|трех|четыре|четырех|пят[ьи]|шест[ьи]|сем[ьи]|восемь|восьми|девят[ьи]|десят[ьи]|two|three|four)';
const countBefore=(adjective,noun)=>new RegExp('(?:^|\\s)'+several+'\\s+(?:(?:'+adjective+')[а-яa-z]*\\s+){0,3}(?:'+noun+')','u');
const jobCount=countBefore('фонов|текущ|идущ|независим|разн|background','задач|задани|запуск|идентификатор|jobs?');
// Token prefixes also match adjectives ("исполняемый") and negated verbs.
// Use the requested action to decide whether a path is executable input.
const negativeRun=/(^|[^\p{L}\p{N}_])(?:(?:не(?: надо| нужно)?|без)\s+(?:(?:его|ее|ничего|повторного|нового)\s+)?(?:запус|выполн|испол|компил|перезапус)\p{L}*|(?:do not|don't|never|without|not|no)\s+(?:re-?)?(?:run(?:ning)?|execut\w*|compil\w*|start\w*))/gu;
function requestsRun(q){
  const positive=maskScriptNames(q).replace(negativeRun,'$1')
    .replace(/\b(?:previous|last|completed|earlier|failed|past)\s+run\b/gu,' ');
  return /(?:^|[^\p{L}\p{N}_])(?:(?:пере)?запус(?:к|ти(?:ть|те|м)?|ка(?:й|йте|ть|я))|(?:выполн|исполн)(?:и(?:ть|те|м)?|яй|ять|яем|яя|ение)|скомпилир(?:овать|уй|уйте)|компиляция|run|rerun|execute|compile|launch|start)(?=$|[^\p{L}\p{N}_])/u.test(positive);
}
const serviceCount=countBefore('параллельн|разн|сторонн|внешн|независим|подключен|parallel|различн','сервис|mcp|вызов|запрос|обращени|чтени|ветк|service|request|call');
export function findField(query){
  const q=clean(query.trim());
  return fieldHint(q,terms(q));
}
function fieldHint(q,words){
  // A name such as edit.rs or job_id.lua is one file, not a tool argument.
  // In "read QR using Node.js" the last word selects a runtime. Keep a
  // literal path like ./node.js or a quoted filename as a source instead.
  const subject=q.replace(/(?<![\p{L}\p{N}_])((?:на|в|через|для|при помощи|с помощью|using|with|via|in|on|for)\s+)node\.js(?=$|[,.:;!?\s])/gu,'$1nodejs');
  const prose=maskScriptNames(subject);
  if(prose!==subject)words=terms(prose);
  const has=list=>matches(grammar(list),words)>0;
  if(words.has('job_id')&&jobCount.test(prose)&&!/(?:^|\s)(?:по одному|по очереди|кажд\p{L}* отдельно)(?=$|[\s,;])/u.test(prose))return directHint('job_ids');
  // Resolve a field by its exact name first. «Пакет» can mean a batch or a library.
  for(const [name,,hint] of directFields)if(q===name||(name!=='edit'&&words.has(name)))return {name,hint};
  // An existing file, a requested deliverable, and an in-memory cell require
  // different actions. No path is inferred and no files are opened here.
  const cell=has('ячейк repl cell inline')&&has('код исходник выполненн запущенн native source code run executed')&&
    !has('таблиц excel xlsx sheet workbook');
  const noSave=/(?:^|[\s,;])(?:не (?:нужно )?(?:сохран|запис)|без (?:записи|сохранения)|(?:without|never|not|don't)\s+(?:sav|writ|creat|persist|export))/u.test(q);
  const runNew=requestsRun(q);
  const calculate=has('вычисли посчитай рассчита сгенериру compute calculate evaluate')||
    /(?:после|при)\s+(?:запуска|исполнения|выполнения)|\bafter\s+(?:running|execution)\b/u.test(prose);
  const create=has('напиш напис создай создать сделай сгенерир create generate write');
  const marked=prose===subject?subject:maskScriptNames(subject,'<script>');
  const isPath=prose!==subject&&!/(?:^|\s)node\.js(?=$|[,.!?\s])/u.test(subject);
  const existing=has('существующ имеющ готов сохраненн существу existing already saved');
  const resultCode=/(?:^|[\s,])код(?:а)?\s+(?:выхода|завершения|возврата|ошибки)|\b(?:exit|return|error)\s+code\b/u;
  const keep=!resultCode.test(prose)&&/(?:^|\s)(?:с сохранением|(?:сохрани(?:ть)?|остав(?:ь|ить)) (?:его |ее )?(?:исходник|код|файл|скрипт)|save (?:its )?(?:source|code)|keep (?:its )?source)(?:[\s,.]|$)/u.test(q);
  if(cell&&has('экспортир экспорт export')&&!noSave&&has('уже выполненн предыдущ executed previous'))
    return {name:'edit',hint:'Для готовой ревизии используйте edit:{ref,action:"export"} с save_source и новым путём. Код не запускается.'};
  const newScript=isPath&&targetScript(marked);
  // Saving calculated values, logs, or a modified project file is a different operation.
  if(!noSave&&(runNew||calculate)&&!existing&&!cell&&
     /(?:^|\s)(?:оставь|оставить|сохрани(?:ть|те)?|сохранением|save|keep|export)\s+(?:(?:его|ее|рабоч\p{L}*|сам|выполненн\p{L}*|исходн\p{L}*|полный|the|its|working|executable)\s+){0,3}(?:исходник\p{L}*|код(?:а)?|скрипт(?:а)?|source|code|script)(?=$|[\s,.!?:;])/u.test(prose)&&
     !resultCode.test(prose))return directHint('save_source');
  const saveTarget=isPath&&/(?:^|\s)(?:с сохранением|сохрани(?:ть)?|остав(?:ь|ить)|save|keep)\s+(?:(?:его|ее|этот|исходник\p{L}*|исходн\p{L}* код\p{L}*|код|скрипт|файл|its|the|source|code|script)\s+){0,4}(?:в |как |as |at |to )?\S*<script>/u.test(marked);
  const onlyCreate=newScript&&(!runNew||/(?:не (?:запуск|выполн)|без (?:запуска|выполнения)|without (?:executing|running)|do not (?:run|execute))/u.test(q));
  if(onlyCreate&&!noSave&&!existing)return null;
  if(!isPath&&runNew&&!existing&&has('переменн variable memory памяти')&&has('скрипт код code script')&&has('повтор перезапус again reuse rerun'))return directHint('edit');
  if(!noSave&&runNew&&!existing&&isPath&&create&&(newScript||saveTarget)&&
     !has('результат лог отчет вывод данн архив output data log report')&&
     !/(?:^|\s)(?:не (?:созда|пиши)|без (?:создания|копии)|(?:do not|don't) (?:write|create))/u.test(q))
    return directHint('save_source');
  if(!noSave&&keep&&runNew&&has('исходник код скрипт source script code')&&!has('результат лог отчет вывод данн архив output data log report'))return directHint('save_source');
  if(cell&&has('другим новы другими new different')&&has('парамет вход аргумент inputs param arguments')&&
     /еще раз|(?:^|\s)(?:повтор|перезапуст|rerun|again)/u.test(q))return directHint('edit');
  const edit=editContext(words,q);
  if(edit==='cell'||q.startsWith('edit.'))return directHint('edit');
  if(edit==='file')return null;
  // A request to inspect a script is never an execution hint. Do this
  // before the "script" field and before broad SQL and package matches.
  if(prose!==subject){
    const forbid=/(?:запуск|исполнение|выполнение) (?:исключен|запрещен|не допуска)|(?:^|[\s,;])(?:не (?:запус|выполн|испол|компил)|без (?:запуска|выполнения|исполнения|компиляции)|как текст)|\b(?:without (?:running|executing|compiling)|(?:never|not|don't) (?:run|execute|compile)|as text)\b/u.test(q)||
      /\bwithout\b[^;\n]{0,150}\bor (?:executing|running|compiling)\b/u.test(q);
    const read=has('чита чтени исходный прочт прочит просмотреть посмотри покажи вывести открой read inspect display show')&&!runNew&&
      (!has('вычисл результат вывод calculate output result')||has('содержим исходник текст contents source text'));
    if(forbid||read||question.test(prose)&&!runNew||has('комментари комментар слово comment literal')&&has('прочт прочит покажи read inspect show'))return {name:'code',sourceText:true,hint:'Для просмотра прочитайте файл как текст, например через fs.readFile. Оставьте script_path пустым.'};
    if(/[\p{L}\p{N}_-]\.m(?![\p{L}\p{N}_/\\])/u.test(q)&&!has('octave matlab')&&has('запуст запуск выполн исполн run execute'))
      return {name:'language',ambiguousScript:true,hint:'Расширение .m неоднозначно. Уточните среду проекта, затем передайте matlab либо octave вместе с script_path.'};
  }else if(has('запуст выполн исполн run execute')&&
           /\.(?:pyw?|ps1|[cm]?[tj]s|tsx|sql|r|jl|rs|lua|csx|c(?:c|pp|xx)?|m|wat)(?:[/\\]|\.[\p{L}\p{N}_-]|[?#]\S)/u.test(q))
    return {name:'language',pathRequired:true,hint:'Уточните путь к исходному файлу. Часть имени, папка или архив не определяют язык запуска.'};
  if(has('скрипт сценар script')&&has('подпис подписан сертификат доверен signature certificate trust')&&
     has('powershell pwsh ps1')&&!has('запусти выполн run execute'))return {name:'language',hint:'Проверьте подпись командлетом Get-AuthenticodeSignature без выполнения файла.'};
  if(!has('файл проект excel таблиц лист file workbook table')&&
     (has('исходник source')&&has('повтор перезапуст rerun')&&has('парамет вход аргумент запуск data input param')||
       has('строк line')&&has('последн предыдущ last previous')&&has('ран запуск run')&&has('правк исправ измен edit fix')))return directHint('edit');
  if(has('ячейк repl cell')&&!has('таблиц лист excel csv xlsx google sheet table workbook')&&
      has('код исходник запуск выполненн ревизи repl native source code executed run')&&
      (has('повтор перезапуст откат ветк rerun history rollback fork')||
       has('верси ревизи version revision')&&has('сравн отличи разниц diff compare'))&&
      !/(?:не |без |without |never )(?:повтор|перезапуск|сравн|rerun|diff)/u.test(q))return directHint('edit');
  // Distinguish a request to save source from a script processing records
  // («список записей») or reading an already saved script («сохранённый»).
  const writeSource=[...words].some(w=>/^(?:сохран(?:и(?:ть|те|м)?|я(?:ть|й(?:те)?)|ени(?:е|ем|я))|запи(?:сать|шем|ши(?:те)?|сыва(?:ть|й(?:те)?))|экспорт(?:ир(?:уй(?:те)?|овать))?|save|saving|export(?:ing)?|persist(?:ing)?)$/u.test(w))||
    /(?:^|\s)запись\s+(?:исходного\s+)?(?:кода|исходника|скрипта)(?:\s|$)/u.test(q);
  if(writeSource&&!resultCode.test(prose)&&has('код исходник скрипт source script')&&
     !has('форматир подсвет анализ style lint format parse итог результат лог журнал рецепт снимо таблиц архив output result log recipe snapshot table')&&
     !/(?:не |без |without |never |don.t )(?:нужно )?(?:сохран|запис|sav(?:e|ing)|export)/u.test(q))
    return directHint('save_source');
  if(q==='project'||has('проект project')&&!(isPath&&runNew)&&!has('индекс index')&&(has('окружен сред виртуальн venv environment node_modules интерпретатор')||
     has('python powershell node bun')&&has('установлен совместим existing installed')&&has('подбер подбир подби выбер выбир find choose select')))
    return {name:'project',hint:'Поиск — op:"help", inputs:{project:true,query:"задача"}. Для запуска передайте selection.launch и code. Для общей среды опустите project.'};
  const asksWait=has('дожда ожидан дождис подожд жди wait');
  if(asksWait&&has('задач задан запуск работ вызов job')){
    const many=has('пакет групп нескольк параллельн списо jobs any all')||['все','всех','любого','любой','любую'].some(w=>words.has(w))||
      jobCount.test(q);
    if(many)return directHint('job_ids');
  }
  if(has('переменн массив variable array')&&
     (has('срез диапазон slice')&&!has('таблиц table')||
      has('строк элемент row item element')&&has('переда возьми получ загруз прочит верни read load take fetch')&&
      /(?:^|[\s[])(?:(?:с|от|from)\s*)?\d+\s*(?:по|до|to|through|[-–—:])\s*\d+(?=$|[\s\].,])/u.test(q)&&
      !has('файл адрес байт объект индекс file byte ref object index')))return directHint('load_parts');
  if(has('сохрани запомни save')&&has('итог результат result')&&has('вызов ячейк имени cell call')&&
     !has('файл таблиц объект снимок file table object snapshot'))return directHint('save_as');
  if(has('инструмент tool')&&has('установлен подобра подбер найти available installed')&&!has('вызов профил')){
    return directHint('catalog');
  }
  const refer=(has('индекс рецепт index recipe')||/(?:^|\s)(?:пример[а-я]*|examples?)(?:\s|$)/u.test(q))&&
    !has('выполни запусти execute run');
  const command=shellRequest.test(q.replace(/\b(?:read|write)-only\b/gu,' '));
  if(!refer&&(has('командлет cmdlet')||command||explicitShell.test(q)))
    return {name:'language',hint:'language:"powershell" и code с командлетами'};
  // A bare Node.js is a runtime. Preserve quoted names, paths and every
  // explicit reference to a file, including a script literally named node.js.
  if(has('запуст выполн исполн run execute')&&/\.(?:pyw?|ps1|[cm]?[tj]s|tsx)(?![\p{L}\p{N}_/\\-]|[?#]\S|\.[\p{L}\p{N}_-])/u.test(
      has('файл скрипт путь file script path')?q:q.replace(/(^|\s)node\.js(?=\s|[,.!?)]?$)/gu,'$1node')))
    return {name:'script_path',hint:'script_path и args для файла. Для .js в Bun задайте language:"bun"'};
  if(has('библиотек пакет library package')&&has('вычисл посчита используй выполн исполн run execute compute calculate')&&
     !has('поиск подбер подобра доступн найд найти установи ищи catalog search install find available')){
    const language=executionLanguage(has);
    if(language)return language;
  }
  if(has('автомат снимок снимк отслеж загруз восстанов')&&has('переменн снимок снимк'))return null;
  if(has('сред интерпретатор runtime')&&has('доступн провер диагностик runtime check'))return null;
  for(const [field,set,hint] of directFields){
    if(!matches(set,words))continue;
    if(field==='job_ids'&&!matches(grammar('задач запуск работ фон дожда дождис job wait'),words))continue;
    if(field==='script_path'&&!isPath&&(create||has('генерир inline код new')||!existing&&
        (noSave||/без (?:временн|промежуточн)|without (?:an? )?(?:temporary|intermediate)/u.test(q))))continue;
    if(field==='edit'||field==='load_parts')continue;
    if(field==='save_as'&&has('mcp сервис service')&&!has('переменн языкам save_as'))continue;
    if(field==='save_as'&&has('размерност единиц units dimensional')&&!has('переменн между сеанс вызов ячейк variable session transfer'))continue;
    if(field==='save_as'&&!matches(grammar('язык вызов сеанс ячейк значен данн python node bun powershell'),words))continue;
    if(field==='catalog'&&has('рецепт проект индекс зависимы recipe граф вызов задач этап шаг параллел пакетн batch'))continue;
    if(field==='job_id'&&matches(grammar('таблиц объект строк запис document'),words))continue;
    return {name:field,hint};
  }
  if(!refer&&/(?:^|\s)com\b/u.test(q)&&/\b(?:excel|word|outlook|powerpoint|comobject)\b/u.test(q)&&
     !has('файл сервер порт python node bun библиотек пакет адрес module port domain'))
    return {name:'language',hint:'language:"powershell" для COM. Проверьте доступ к открытому экземпляру. Не закрывайте чужое приложение.'};
  if(has('rg ripgrep git')&&!has('индекс рецепт')){
    return {name:'code',hint:'Node.js, execFile с явными аргументами и shell:false. Для rg укажите каталог.'};
  }
  if(has('код выполн запуст исполн run execute inline')&&!has('рецепт индекс задач запуск перезапуск снимок')){
    return executionLanguage(has);
  }
  return null;
}
// A client route is guidance only. These are neither Native operations nor tool names.
export function findRoute(query){return routeHint(terms(query),clean(query))}
function routeHint(words,q){
  const has=list=>matches(grammar(list),words)>0;
  if(!has('mcp сервис service')||has('sql duckdb индекс рецепт скан pdf docx токен расход задержк профил index recipe profile'))return null;
  if(!has('запрос получ прочит чита чтени обращен вызов вызва вызыва узнай запросить соедини объедини fetch request call invoke read query'))return null;
  return serviceRoute(words,q);
}
function serviceRoute(words,q){
  const has=list=>matches(grammar(list),words)>0;
  const single=/(?:^|\s)(?:один|одну|единственн\p{L}*|single|one)\s+(?:ответ|запрос|вызов|запись|mcp|request|record|call)/u.test(q);
  const dependent=has('затем потом последовател зависим завис next sequential then dependent')||
    /(?:после|по) полученн|по ответу|на основании ответа|\busing (?:its|the) (?:result|response)\b/u.test(q);
  if(dependent)return {route:'code_mode',input:'В одной ячейке Code Mode объедините независимые чтения MCP через Promise.allSettled, если они есть. Зависимые шаги выполняйте по очереди после проверки ответа. При отказе пропустите зависимую ветку.'};
  if(!single&&(has('одновременн параллельн независим parallel concurrent')||serviceCount.test(q)||
     has('нескольк разных')&&has('сервисов mcp вызов запрос')||has('code')&&has('mode')))
    return {route:'code_mode',input:'В одной ячейке Code Mode запустите только независимые чтения MCP через Promise.allSettled. Проверьте каждую ветку. Зависимый запрос выполняйте по полученному ответу.'};
  return {route:'service_mcp',input:'Найдите MCP нужного сервиса, сверьте схему и вызовите его инструмент напрямую.'};
}
// A saved recipe is the input of a lookup, run or test. Do not interpret an
// adjective as another instruction to write it. Only filter action tokens
// for this group, never names or the caller's input.
const savedDescriptor=/^(?:сохраненн|сохранен$|записанн|записан$|saved$|recorded$)/u;
const recipeNegative=/(^|[^\p{Letter}])(?:(?:не|без)\s+(?:сохраня|сохрани|записыва|запиши|запуск|запуст|выполня|выполни)[а-я]*|(?:without|do not|don't)\s+(?:sav|run|writ|execut)[a-z]*)/gu;
const statsWords=terms('время времени длительн задержк статистик расход затрат профил токен latency stats profile tokens');
const callWords=terms('вызов подключен сеанс calls call connection');
const compareRows=terms('сравн сопостав разниц отличи различи сравнени compare diff');
const tableChecks=terms('уникальн повторяющ дубли пропуск недостающ полнот missing duplicate unique');
const rowReads=terms('строк диапазон порци rows offset range');
const sheetNames=terms('xlsx xlsm csv');
const docReads=terms('прочт прочит извлеч извлек разобра разбер read extract');
function parse(p){
  if(typeof p.query!=='string'||p.query.length>256||!p.query.trim())
    throw Error('Для поиска укажите непустую строку inputs.query длиной до 256 символов.');
  if(p.action!=null)throw Error('Для известной операции оставьте только inputs.action.');
  const q=clean(p.query.trim());
  return {q,words:terms(q)};
}
// Validate once before taking any shortcut. When a field, a file edit or a
// service route is decisive there is no need to rank all workbench operations.
// Resolve read-only questions about changes before interpreting "правка" as
// an instruction to edit a file. Never infer a reference, a path or a write.
function analysisTarget(topics,q,words){
  const has=s=>matches(grammar(s),words)>0;
  if(q.includes('.')){
    const named=new Set();
    for(const m of q.matchAll(/(?:^|[\s("'«=])([a-z]+\.[a-z]+)(?=$|[\s)"'»?!,;:.])/gu)){
      if(Object.hasOwn(topics,m[1])&&!/(?:без|кроме|не|вместо|no|not|without|avoid|except)\s*$/u.test(q.slice(0,m.index)))
        named.add(m[1]);
    }
    if(named.size===1&&(/^(?:[a-z]+\.[a-z]+)$/u.test(q)||/(?:^|\s)(?:через|с помощью|используй|вызови|операци\p{L}*|using|via|use|op)\s*[:=]?\s*["«]?[a-z]+\.[a-z]+/u.test(q)))
      return {intent:named.values().next().value,explicit:true};
  }
  if(has('исправь отредактируй замените запусти запустить установи переимену patch install execute')||
     /(?:^|\s)(?:измени(?:те|ть)?|замени(?:ть|те)?|отредактировать|править|edit|modify|rewrite|replace|run)(?=\s|$)/u.test(q))return;
  if(has('происхожд откуда первоисточник lineage provenance origin trace')||
     has('исходн первичн original source')&&has('получен посчитан вычислен взят рассчитан derived calculated')){
    if(has('результат значени числ сумм объект данн расчет ссылк строк итог value number result object dataset total ref')&&
       !has('индекс библиотек пакет модул файл верси ошибк index version package library file error'))
      return {intent:'object.trace'};
  }
  if(!has('файл документ проект индекс исходник чертеж file document project index source drawing'))return;
  if(has('индекс index')&&has('слово словосочетание фразу литерал термин literal word phrase')&&
      has('найт найд поищ ищи найти find search')&&Object.hasOwn(topics,'index.search'))
    return {intent:'index.search'};
  if(has('рецепт ячейк библиотек пакет модул recipe package library module cell')&&!has('индекс index'))return;
  const change=has('измен правк замен редакт обновл корректировк change edit revision modifi replac');
  const impact=has('влиян влияе последств затрон завис завися связан повлия downstream impact affect depend consequence');
  const revise=has('каки что which what')&&has('обнови проверить пересмотр актуализир update review revise');
  if((impact||revise)&&change||impact&&has('индекс index'))return {intent:'index.impact'};
}
// Require two sources or an identity column, not merely the number of columns.
// A key audit is local to each source. It does not merge arbitrary tables.
const tablePair=/(?:^|[^\p{L}\p{N}])(?:дв(?:а|е|ух|умя)|об(?:а|е|оих|еих)|2|both|two)\s+(?:[^\s,;]{1,25}\s+){0,2}(?:файл|таблиц|ведомост|прайс|расценк|редакци|спецификац|верс|набор|выгруз|лист|csv\b|xlsx?\b|excel\b|parquet\b|tsv\b|table|version|file|export|spreadsheet|workbook|dataset|sheet)/u;
const withinTable=/(?:^|[^\p{L}\p{N}])(?:(?:одн(?:ой|у|ом)|single|one)\s+(?:и той же\s+)?(?:таблиц|ведомост|файл|csv\b|excel\b|xlsx?\b|table|file|sheet)|(?:дв(?:а|е|ух)|2|two)\s+(?:столб|колон|пол[яе]|значени|строк|ячейк|column|field|value|row|cell))/u;
const ignoreComparison=/(?:^|\s)(?:(?:не|без)\s+(?:сравн|сопостав|сверк)|(?:without|do not|don't|no)\s+(?:compar|diff))/u;
const fuzzyTerms=/(?:^|[^\p{L}])(?:опечат|нечетк|похож|близост|fuzzy|similarity)/u;
function keyedComparison(q,words,keyed){
  if(withinTable.test(q)||ignoreComparison.test(q)||fuzzyTerms.test(q))return false;
  const both=tablePair.test(q)||/(?:нов|текущ|обновл).{0,45}(?:стар|прежн|исходн)/u.test(q)||/(?:стар|прежн|исходн).{0,45}(?:нов|текущ|обновл)|\bbefore\b.{0,25}\bafter\b|\bold\b.{0,25}\bnew\b/u.test(q)||
    (q.match(/\.(?:csv|xlsx?|parquet|tsv)\b/gu)??[]).length>1;
  const compare=matches(compareRows,words)||matches(grammar('сверить сверь сверка сверим свести расхожд изменени поменял разност отличие сопостав reconcile'),words);
  return Boolean(compare&&(both||keyed||words.has('id')||/по (?:номеру |коду )?позици/u.test(q)));
}
function auditRequested(q,words){
  if(/(?:проверк\p{L}*|поиск)\s+(?:дубл|повтор|уникаль)\p{L}*\s+(?:пропуст|не (?:нуж|дела|провод))|(?:без|не провер\p{L}*|without|skip)\s+(?:проверк\p{L}*\s+)?(?:дубл|повтор|уникаль|duplicate|uniqueness)/u.test(q))return false;
  return Boolean(matches(grammar('дубл повторяющ повторн повторы повторов уникальн duplicate distinct unique repeated'),words)||
    (matches(grammar('ключ key идентификатор id'),words)&&matches(grammar('пуст незаполнен пропуск ошибочн отсутству missing empty blank'),words)));
}
// Exclusions qualify their own action. A quoted word, an example or an already
// running script is not a request to execute it. A route is descriptive only
// and cannot be passed to flow.auto as a branch.
const noAction={route:'answer',input:'Ответьте по предоставленным данным. Пользователь исключил действие. Не запускайте инструмент.'};
const ambiguous={route:'clarify',input:'Уточните путь или разделите разные исходники по средам. Не запускайте код по предположению.'};
const onlyNegative=/^(?:(?:пожалуйста,\s*)?(?:ничего\s+)?не\s+(?:ищи|меня|восстан|запуск|запус|выполн|испол|откат|включ|отключ|созда|запис|прав|редакт|удал|замен|перезап|вызыв|обнов|став|сохран|устан|извлек|отправ|компил)|(?:do not|don't|never)\s+(?:run|compile|call|invoke|execute|install|edit|create|update|delete|write|save)\b)/u;
const laterAction=/(?:[,;.!?]|(?:^|\s)(?:а|но|только|лишь|лучше|вместо этого|зато|but|just|only|instead|then)\s)\s*(?:(?:а|но|только|лишь|лучше|просто|just|only)\s+)?(?:покаж|проч|най|провер|проверь|зап|сдел|исправ|созд|сохран|откро|выве|посмотр|использ|дай|объясн|подбер|проведи|проанализ|разбер|распознай|получ|рассчи|посчи|уточни|определи|измени|верни|сравн|выпол|предлож|свер|состав|analy[sz]e|run|read|print|show|check|inspect|edit|save|find|use|test)/u;
// Split the kind of answer requested from operations mentioned in the question.
// A later explicit command ("объясни, затем запусти") still needs a tool.
const question=/^(?:(?:please|пожалуйста),?\s+)?(?:(?:только|лишь|просто|just|only)\s+)?(?:объясни(?:те)?|поясни(?:те)?|расскажи(?:те)?|опиши(?:те)?|чем (?:отлич|различ)|как (?:запуст|выполн|установ|работа|устро|исправ)|зачем |почему |что (?:означает|такое)|нужна (?:только )?консультаци|explain\b|describe\b|what is\b|how (?:do|can|to|does)\b)/u;
const nextCommand=/(?:[,;.!?]|\s(?:и|а затем|затем|после этого|and|then))\s*(?:(?:и|сразу|потом|затем|еще|also|then)\s+){0,2}(?:проверь|запусти|выполни|прочитай|создай|исправь|измени|сверь|покажи (?:файл|данные)|сравни|execute|run|read|check|create|edit|compare)(?=$|[^\p{L}\p{N}_])/u;
// Select an existing resource *before* ranking unrelated nouns such as
// "version", "value", "table" or a path used only as the export target.
// Out-of-band actions stay manual. No guessed reference, process or path.
const cellRead={
  history:'edit:{action:"history",limit:10}. Ищите по названию и метаданным. Для текста укажите ref и action:"find".',
  find:'edit:{ref,action:"find",query:"фраза"}. Поиск в одной ревизии, регистр важен.',
  show:'edit:{ref,action:"show"}. Для среза укажите start и end по исходным строкам.',
  diff:'edit:{ref,action:"diff"}. Если есть next_start, передайте его как start.',
  fork:'edit:{ref,action:"fork",run:false}. Запомните ссылку новой ветки.',
  rollback:'edit:{ref,action:"rollback",to,run:false}. Укажите ссылку предка. Файлы и действия не откатываются.',
  export:'edit:{ref,action:"export"},save_source:"путь". Проверьте source_file.ok. Повторного запуска нет.',
};
function cellHint(action,run=false){
  const hint=cellRead[action]??(action==='rerun'
    ?'edit:{ref,action:"rerun"}. Проверьте предыдущие эффекты, передайте нужные args и входы повторно.'
    :'edit:{ref,changes:[{start:2,text:"…"}],run:'+run+'}. От 1 по исходнику. Уточните строку через edit.find. В Code Mode храните ref. Не собирайте программу через load и replace.');
  return {field:{name:'edit',action,run,hint:hint+(action==='history'?'':' Для ref возьмите code_ref или source_revision.ref этой ячейки.')}};
}
// Job references, saved payloads and revisions are different namespaces.
// Return manual actions only. A search must never start, cancel or reset work.
function lifecycle(q,words) {
  const has=s=>matches(grammar(s),words)>0;
  const field=(name,hint,action)=>({field:{name,hint,...(action&&{action})}});
  const host=(name,hint)=>({hostTool:{name,hint}});
  const requested=has('native job_id job_ids stdout stderr');
  const job=has('job_id job_ids stdout stderr')||has('фонов задачу задачи запуска запусков задан job')&&
    has('фонов запущенн завершенн задача задач задан job background');
  if(job&&requested){
    const status=has('статус состоян status state');
    const cancel=/(?:^|\s)(?:отмени(?:ть|те)?|останови(?:ть|те)?|cancel|stop)(?:\s|$)/u.test(q)&&
      !/(?:не|никогда не|без|not|never|don't)\s+(?:отмен|остан|cancel|stop)/u.test(q);
    if(cancel||status&&has('отмен cancel')){
      if(status&&has('после after')||!cancel)
        return host('exec_wait','Проверьте тот же job_id через native_js.exec_wait с wait_ms:0. Проверьте состояние и код завершения.');
      if(has('неизвест потерян неизвестен unknown missing')||has('нескольк все jobs job_ids')||jobCount.test(q))
        return {route:{route:'clarify',input:'Уточните конкретный job_id. Не отменяйте другие задания и не сбрасывайте сеанс.'}};
      return host('exec_job','Только для подтверждённого job_id вызовите native_js.exec_job с action:"cancel". Сверьте итог. Удаление данных не требуется.');
    }
    if(has('stdout stderr')&&has('переменн именованн variable')&&has('сохрани забери захвати перенеси запиши capture save store')&&
       !has('файл file')&&!/(?:без|не)\s+(?:запис|сохран)/u.test(q))
      return field('values','values:"capture", job_id, stream и save_as. Проверьте завершение и transfer.saved. Вывод передаётся байтами без копирования через чат.','capture');
    if(!has('запусти перезапуст исправи создай launch start restart rerun')&&
        has('статус состоян законч завершен получ финал дождис дождат покаж прочит дочит продолжи вывод поток верни жди wait status state output read tail')){
      const many=has('job_ids нескольк любая любо список списка всех jobs any')||jobCount.test(q);
      if(many)return {field:{...directHint('job_ids'),hint:'job_ids, wait_for:"any" либо "all". Это статусы. За нужным результатом обратитесь по одному job_id.'}};
      return {field:{...directHint('job_id'),hint:'Для результата job_id и wait_ms до 15000 либо wait_total_ms до 300000. Для чтения потока job_id, stream, offset в байтах или tail_bytes с конца. Не повторяйте запуск.'}};
    }
  }
  if(has('native session_id repl')&&!has('файл file пакет модул session_id_reset')){
    if(has('сеанс ядр session kernel repl')&&has('сбрось сбросит очисти reset перезапуст')&&
       !/(?:^|\s)(?:не|без|never|not)\s+(?:перезапус|restarts?)/u.test(q)&&
       /^(?:перезапуст|restart )/u.test(q)&&has('node javascript js')&&!has('python powershell bun запуск скрипт'))
      return host('js_reset','Сбросьте только текущий Node REPL через native_js.js_reset после проверки несохранённых данных.');
    if(has('процесс процессом process')&&!has('код завершен выход kill')&&
       !/(?:не|без|never|without)\s+(?:отвяз|отдельн|независим|изолир|чист|detach)/u.test(q)){
      if(has('отвяз независим закрыти detached detach survive')&&has('запуст работай оставь run start'))
        return field('mode','Для процесса с собственным временем жизни задайте mode:"detached". Сверьте разрешение, PID и способ штатной остановки.','detached');
      if(has('чист отдельн изолир isolated fresh clean')&&has('выполни запуст провер run execute'))
        return field('mode','Для чистого запуска используйте mode:"isolated" и args без session_id или обмена через inputs.','isolated');
    }
    if(has('сеанс session')&&has('продолж уже продолжи resume reuse continue')&&has('функци переменн функц данным прежн function variable')&&!has('снимок восстанов перенеси'))
      return field('session_id','Сохраните язык, chat, project и session_id. Проверьте, что состояние сохранилось после простоя или перезапуска.');
  }
  if(has('ячейк ячеек cell cells')&&has('независим изолир разн независимы independent separate')&&has('одноврем параллел concurrent parallel')&&!has('excel таблиц лист spreadsheet table mcp'))
    return field('session_id','Для независимых ячеек одного языка задайте разные session_id или auto. Для общей переменной сохраните порядок в одном сеансе.');
  if(has('переменн variable')&&has('native')&&!has('снимок snapshot ядр reset')){
    if(has('замени перезапиш обнови replace overwrite')&&has('верси version')&&has('совпад если match only')&&!has('код исходник'))
      return field('if_version','Передайте текущую if_version при перезаписи save_as. Ноль означает создание. При конфликте перечитайте версию.');
    if(has('сохраненн именованн подключен shared saved named')&&has('готов json данные data payload')&&has('запиши добавь сохрани store put')&&!has('файл file')&&
       !/(?:без|не|without|not)\s+(?:запис|сохран|writ|sav)/u.test(q))
      return field('values','values:"put" и inputs с именами и значениями, без code. Для замены одного имени укажите if_version.','put');
    if(has('следующ подключи подставь используй next reuse inject')&&!has('передай передать сохрани сохранит export save transfer')){
      if(has('диапазон срез элемент slice range'))return {field:directHint('load_parts')};
      if(has('верси version'))return field('load_versions','Передайте load_versions с точными именами и версиями. При несовпадении запуск не состоится.');
      if(has('сохраненн shared saved'))return field('load_values','В режиме session используйте load_values с уже сохранёнными именами. Прочитайте их в среде назначения.');
    }
  }
}
// A filename can identify an earlier job rather than a new program to run.
// Match verbs in the prose, never in names such as restart.rs or job_id.lua.
function existingFileJob(q){
  const priorTool=/\b(?:powershell|pwsh|python|node|bun|typescript|rust|julia|octave|lua|wasm)\b/u.test(q)&&
    /(?:предыдущ|прошл|завершенн|последн)\p{L}* (?:фонов\p{L}* )?(?:запуск|вызов|исполнени)|\b(?:previous|last|completed) (?:run|invocation|execution)\b/u.test(q);
  if(!priorTool&&!q.includes('.'))return;
  const prose=maskScriptNames(q);
  if(!priorTool&&prose===q||requestsRun(prose)||/исходник|исходн\p{L}* (?:текст|код)|код (?:файл|скрипт)|\b(?:source code|source text)\b/u.test(prose))return;
  const words=terms(prose),has=s=>matches(grammar(s),words)>0;
  if(has('job_id job_ids stdout stderr')){
    const state=lifecycle(prose,words);
    if(state)return state;
  }
  const wait=has('дожд подожд жди ожид wait')&&has('запуск завершен работ фонов результат job execution finish run');
  const read=has('покаж прочит верни дочит откр получ проверь проверить найди покажи выведи show read get fetch open check inspect tail')||
    /продолж\p{L}* чтени|\bcontinue reading\b/u.test(prose);
  const earlier=has('прошл предыдущ завершенн последн существующ старый existing previous last completed failed prior')||
    /(?:без (?:повторн|перезапуск)|не (?:запускай заново|перезапуск)|\bwithout (?:running|rerunning)\b)/u.test(prose);
  // "Show syntax errors without running" describes the input, not a job.
  // A negated verb must not supply the missing evidence of a previous run.
  const affirmative=prose.replace(negativeRun,'$1');
  const event=/(?:^|[^\p{L}\p{N}_])(?:(?:пере)?запуск(?:а|е|у|ом|и|ов|ах)?|вызов(?:а|е|у|ом|ы|ов|ах)?|(?:испо|выпо)лнени[яеюий]|выполненн\p{L}*|задани\p{L}+|фонов\p{L}*|jobs?|invocations?|executions?|runs?)(?=$|[^\p{L}\p{N}_])/u.test(affirmative);
  const output=has('вывод stderr stdout лог журнал результат статус ошибк причину завершен output log result status error');
  const report=has('отчет report')&&event&&!/\.(?:md|txt|csv|log|pdf|xlsx|docx|html?)\b/u.test(prose);
  const concretePast=event||has('прошл предыдущ завершенн последн старый previous last completed failed prior');
  if(!wait&&!(read&&(has('stderr stdout job_id job_ids')||report||
     output&&(concretePast||earlier&&!has('ошибк error')))))return;
  const multiple=words.has('job_ids')||jobCount.test(prose);
  const field=directHint(multiple?'job_ids':'job_id');
  return {field:{...field,hint:'Найдите идентификатор исходного запуска в этом чате. Если его нет, уточните запуск. Не выполняйте файл повторно. '+field.hint}};
}
function controlHint(q,words){
  // Cheap scope check. A file named "session.py" is not a session.
  if(/\b(?:native|repl)\b|фонов|job_ids?|stdout|stderr|session_id|ячейк|ячеек/iu.test(q)&&maskScriptNames(q)===q){
    const state=lifecycle(q,words);
    if(state)return state;
  }
  if(!/ячей|ячеек|переменн|значени|сеанс|ядр|истори|подключен|настройк|настроек|панел|карточк|виджет|готов\p{L}* результат|полученн\p{L}* ответ|код прошл|имена|именами|\b(?:cell|cells|repl|session|variables?|native|kernel|saved value|connection|settings|code_ref|source_revision)\b/u.test(q))return;
  const prose=maskScriptNames(q);
  if(prose!==q)words=terms(prose);
  const has=s=>matches(grammar(s),words)>0;
  const op=intent=>({intent});
  const host=(name,hint)=>({hostTool:{name,hint}});
  const refuses=/\b(?:do not|don't|never|without|no)\s+(?:re-?)?(?:rerun|run|execut|restart)|(?:^|[\s,])(?:не\s+(?:нужно\s+)?(?:запус|испол|выполн|перезапус|повторя)|без\s+(?:повторн\p{L}*\s+)?(?:запуск|исполн|выполн|перезапуск))|выполнение не требуется/u.test(prose);
  const run=requestsRun(prose);
  if(has('полученн готов имеющ provided received existing')&&has('результат ответ output result response')&&
     /без (?:новых|повторных) запросов|не повторяй|не вызывай|без обращен|without (?:new|further) (?:calls|requests)/u.test(prose)&&!run)
    return {route:{route:'answer',input:'Используйте уже полученные ответы. Не повторяйте запросы. Если не хватает данных, укажите, каких именно.'}};
  if(has('native')&&has('верс сборк version release')&&has('активн подключен загружен чат текущ работа active loaded connection chat running')&&
     !has('пакет модул объект библиотек рецепт пакетн file package module object library recipe')&&!run)
    return {intent:'profile',versionOnly:!has('время расход токен статистик задержк вызов time usage tokens stats latency calls')};
  const target=has('native')||/\bcode mode\b/u.test(prose);
  if(target&&has('панел настройк настроек settings panel')&&has('откр покаж просмо open show view')&&!run&&!has('файл file turn')&&(!has('конфиг config')||/без изменени|without chang/u.test(q))){
    return /\bcode mode\b/u.test(prose)
      ?host('native_code_mode_view','Откройте native_js.native_code_mode_view({}).')
      :host('native_settings','Откройте native_js.native_settings({}). Настройки меняются только по просьбе пользователя.');
  }
  if(has('сеанс ядр session kernel repl')&&has('сбрось сбросит очисти reset')&&!/(?:не|без)\s+(?:сброс|сбрас|очист)|\b(?:never|not|without) reset/u.test(prose)&&!has('снимок снимк snapshot')){
    const focus=prose.split(/[,;]|\s(?:но|кроме|except|but)\s/u,1)[0];
    const kinds=[/\b(?:node(?:\.js)?|js|javascript)\b/u,/\bpython\b/u,/\b(?:powershell|pwsh)\b/u,/\bbun\b/u].map(r=>r.test(focus));
    if(kinds.filter(Boolean).length!==1)return {route:{route:'clarify',input:'Назовите конкретное ядро и при необходимости session_id. До этого сохраните все сеансы.'}};
    return kinds[0]?host('js_reset','Вызовите native_js.js_reset({}) только для текущего Node REPL. Переменные исчезнут.')
      :host('exec_session_reset','Укажите title, language и session_id нужного ядра в native_js.exec_session_reset. Остальные сеансы оставьте открытыми.');
  }
  if(has('python')&&has('проект папк project')&&has('имен имя именами naming names')&&
     has('перекр конфлик совпад несовместим затен shadow conflict collision')&&!run)return {intent:'doctor',shadow:true};
  if(has('карточк виджет widget')&&has('покаж построй отобраз вывед display present visualize show')&&
      has('таблиц изображен галере график результат table image chart result')&&!has('свер проверь вычисл обнови правк compare check calculate change edit'))return op('view');
  if(has('stdout stderr job_id job_ids')&&!has('перезапусти исправь rerun fix'))return;
  const priorSource=has('код исходник скрипт code program source')&&
    has('прошл предыдущ проверенн сохраненн выполненн ранее earlier previous executed saved last')&&
    (target||has('запуск вызов run call'))&&!has('файл file');
  const codeVariable=target&&has('переменн variable')&&has('исходник код source code')&&
    (/\bcode mode\b|\b(?:store|load|replace)\b/u.test(prose))&&!has('значение значени данн текст text data value');
  const cell=(has('ячейк ячеек cell repl code_ref source_revision')||priorSource||codeVariable)&&
    !has('excel таблиц столбц лист книг индекс sheet workbook table spreadsheet index csv xlsx');
  if(cell&&has('код исходник верси ревизи истор прошл прежн предыдущ выполненн проверенн сохраненн native repl code_ref source_revision source version revision previous last executed saved approved verified history earlier current')){
    const source=has('исходник код source code code_ref source_revision');
    const put=has('сохрани запиши выгрузи экспортиру')||/\b(?:export|save|write)\b/u.test(prose);
    const existing=priorSource||codeVariable||has('прошл прежн предыдущ проверенн сохраненн выполненн истор earlier previous last executed saved approved verified code_ref source_revision');
    if(prose!==q&&!put)return;
    const codeLines=existing&&has('строк line lines')&&!has('ошибк результат вывод output result');
    if(existing&&has('перечисл список list')&&has('назван запуск title run'))return cellHint('history');
    if(codeLines&&has('найди найт найд find search')&&!run&&!put)return cellHint('find');
    if(codeLines&&has('покаж прочит откр show read')&&!run&&!put)return cellHint('show');
    if(existing&&has('независим отдельн independent separate')&&has('копи copy clone')&&!run)return cellHint('fork');
    if(source&&has('отмени undo')&&has('правк изменен change edit')&&!run)return cellHint('rollback');
    const modify=/(?:^|[\s,;])(?:замени(?:ть)?|измени(?:ть)?|исправ(?:ь|ить)|отредактир(?:уй|овать)|встав(?:ь|ить)|внеси|поправ(?:ь|ить)|удали(?:ть)? строку|edit|replace|change|fix)(?=$|[\s,;])/u.test(prose.replace(withoutEdit,'$1'));
    if(modify&&source&&existing&&put){
      const x=cellHint('apply',!refuses);
      x.field.hint+=' Для сохранения исправленной версии укажите save_source рядом с edit. Если нужна проверка до сохранения, используйте отдельный экспорт.';
      return x;
    }
    if(existing&&(source||prose!==q)&&put&&!run&&!modify&&
       !has('результат итог вывод данн переменн output result variable log')&&
       !/(?:не|без)\s+(?:сохран|запис|экспорт)|\b(?:without|not|never) (?:sav|writ|export)/u.test(prose))return cellHint('export');
    if(has('ответвл развил ветк ветв fork branch')&&!run)return cellHint('fork');
    if(source&&has('откат верни восстанов rollback restore revert')&&has('верс ревизи revision version rollback')&&!run)return cellHint('rollback');
    if(source&&has('разниц различи отличи сравни поменял изменил diff compare difference changed')&&has('ревизи верси revision version')&&!run)return cellHint('diff');
    if((has('истори history')||has('верс ревизи revision version')&&has('список перечисл list'))&&!run&&has('найди ищи поищ покаж найт список перечисл search list show find'))return cellHint('history');
    if(source&&has('найди ищи поиск найт search find')&&!run&&!modify)return cellHint('find');
    if(source&&has('покаж прочит откр посмотри show display inspect read')&&!has('результат ответ вывод ошибк output result error')&&!run)return cellHint('show');
    if(modify&&(source||existing||has('строк lines line'))&&!has('вывод результат ярлык подпись output result title')){
      const x=cellHint('apply',!refuses&&(run||/перезапуст|повтори|выполни|исполни|\b(?:rerun|run again|execute)\b/u.test(prose)));
      if(codeVariable)x.field.hint+=' Если этот код ещё не выполнялся, задайте code_ref при первом запуске.';
      return x;
    }
    if(!modify&&existing&&put&&!run&&!has('вывод результат ответ данн output result data')&&
      !/(?:не|без)\s+(?:сохран|запис|экспорт)|\b(?:without|not|never) (?:sav|writ|export)/u.test(prose))return cellHint('export');
    if(!refuses&&existing&&(/\b(?:rerun|run again|re-run)\b|еще раз|перезапуст|повтори(?:ть)?\s/u.test(prose))&&
       !has('замени исправ поправ edit replace fix')&&!has('вывод output')&&!modify)return cellHint('rerun',true);
  }
  if(!has('переменн значени variable value')||has('снимок снимк объект набор таблиц рецепт индекс временн окружен environment table snapshot object recipe index dataset'))return;
  const saved=has('сохраненн именованн подключен saved stored named connection');
  const control=(action,hint)=>({field:{name:'values',action,hint}});
  if(saved&&has('срез диапазон slice')&&!run)return {field:directHint('load_parts')};
  const names=has('перечисл список списо list')||has('покаж вывед дай show get')&&has('назван имена names');
  if(saved&&names&&has('переменн variable')&&!run&&!has('удали запрос delete drop'))
    return control('list','values:"list" покажет имена и версии в этом подключении. Содержимое не требуется.');
  if(saved&&has('верс version')&&!has('строк диапазон срез част элемент slice range parts')&&!run){
    if(has('удали удалить drop remove delete')&&!/(?:не|без)\s+удал|\b(?:not|never|without) (?:remov|delet|drop)/u.test(prose))
      return control('drop','Сверьте имя и текущую версию. Для удаления используйте values:"drop",save_as:name,if_version:version.');
    if(has('прочит получ верни выгрузи покаж read load retrieve fetch'))return control('read','values:"read",load_versions:{name:version}. При несовпадении версии остановитесь.');
  }
  if(has('переменн variable')&&has('переда сохрани запомни transfer save remember')&&has('следующ вызов языкам next call')&&
     !has('строк диапазон срез элемент slice range parts'))
    return {field:{name:'save_as',hint:'В исходной ячейке задайте save_as. Отправьте значение через nativeSend, native_send или $NativeExport. Проверьте transfer.saved, затем используйте load_versions.'}};
}
function restriction(q,words){
  if(/(?:^|[.?!,]\s*)(?:только (?:объясни|расскажи|поясни|опиши)|(?:just|only) explain)[.!?,\s]*$/u.test(q))return noAction;
  if(!nextCommand.test(q)&&(
    /^(?:(?:кратко|коротко|только|просто|вкратце|briefly|just|only)\s+)+(?:опиши|поясни|расскажи|объясни|подскажи|explain|describe)(?=$|[\s,.!?])/u.test(q)||
    /(?:^|[\s,.])(?:посчита\p{L}*|вычисл\p{L}*)\s+[\d()., *+×:/−–-]+\s+устно(?:$|[,.!?\s])|(?:^|\s)(?:только (?:подсказку|словами)|ничего не выполняй)(?=$|[\s,.!?])/u.test(q)&&
      !/\b(?:source|file)\b|исходник|файл|прочти|прочитай/u.test(q)))return noAction;
  if(question.test(q)&&!nextCommand.test(q)&&
     !(/^what is (?:the )?(?:installed )?version of\b/u.test(q)&&words.has('project')&&projectPackageQuery(q,words))&&
     // Analysis of an unprovided file needs a read, never an implicit launch.
     !(maskScriptNames(q)!==q&&/что дела|почему (?:пада|не работа)|как устро|what does|source code/u.test(q)&&
       !/фрагмент|по тексту|без (?:вызов|чтени|инструмент)|по расширению|только (?:поясни|объясни)|ничего не /u.test(q)))return noAction;
  if(/(?:без программирования|без написания кода|\bwithout (?:writing code|programming)\b)/u.test(q)&&
     /минимум|максимум|реши\p{L}* (?:уравнен|неравен)|\b(?:solve|minimum|maximum)\b/u.test(q)&&
     !/\b(?:excel|calc|gui|solver|wolfram|matlab)\b|таблиц|интерфейс|надстройк|готов\p{L}* (?:средств|инструмент)/u.test(q))return noAction;
  if(/\b(?:do not|don't|never) (?:install or )?(?:use|invoke|call) (?:any )?tools\b/u.test(q)||
     /никаких (?:вызовов|запусков|инструментов)|ничего не (?:вызывай|делай)|без (?:инструментов|вызовов(?! (?:базы|субд|бд|sql\b))|вызова инструментов)|\b(?:no tool calls|without (?:any )?tools)\b/u.test(q)||
     /^(?:только\s+)?(?:опиши|объясни|поясни|расскажи)(?=[\s,.:!?]|$)/u.test(q)&&/(?:только|словами|на словах|без (?:вызова|запуска|выполнения|создания))/u.test(q)||
     onlyNegative.test(q)&&/(?:[,;.]\s*|\s+а\s+)(?:просто |лишь |только )?(?:опиши|объясни|поясни|расскажи)(?=[\s,.:!?]|$)/u.test(q)&&
       !laterAction.test(q.replace(/(?:опиши|объясни|поясни|расскажи)/gu,'пояснение'))||
     /(?:^|[\s,])(?:только (?:инструкци[юия]|объяснение|описание|текст ответа)|(?:just |only )?explain\b.+\bwithout (?:running|executing|any tool)|instructions only\b)/u.test(q)||
     onlyNegative.test(q)&&(!laterAction.test(q)||/(?:объясн|опиши|расскаж)\p{L}*\s+(?:только\s+)?словами|\bjust explain\b/u.test(q)))return noAction;
  if(!requestsRun(q))return;
  if(/(?:путь|имя файла).{0,14}(?:неизвест|не указан|не задан)|(?:unknown|missing) (?:file|path)/u.test(q))return ambiguous;
  if(/(?:^|\s)(?:или|либо|or)\s/u.test(q)&&new Set(maskScriptNames(q).match(/(?<![\p{L}\p{N}_./\\])(?:python|node|bun|typescript|powershell|matlab|octave|julia|rust|lua|c\+\+|c#|c|r|sql|wasm|webassembly)(?![\p{L}\p{N}_:/\\])/gu)).size>1)return ambiguous;
  if(q.includes('.')&&q.split(/(?:\s+(?:и|или|and|or)\s+|,\s*)/u).filter(s=>maskScriptNames(s)!==s).length>1)return ambiguous;
}
function priority(q,words){
  const has=s=>matches(grammar(s),words)>0;
  // The requested data shape matters more than a noun such as "сохранённый".
  // Use these decisions only when both the resource and action are explicit.
  const op=intent=>({intent,explicit:true});
  if(has('html разметк markup')&&has('прочит прочт покаж исходник read source')&&
      /без (?:запуска )?браузер|только исход|исходн\p{L}* (?:размет|текст)|(?:only|raw) (?:html|source)|without (?:a )?browser/u.test(q)&&
      !has('измени исправь сравни извлеч статью convert change extract'))
    return {field:{name:'code',sourceText:true,hint:'Прочитайте HTML как текст. Не запускайте страницу или её сценарии.'}};
  if(has('mcp')&&has('независим одноврем параллел parallel independent')&&has('затем сведи сопостав объедини combine merge then')&&
     !/без (?:mcp|вызов)|without mcp/u.test(q))return {route:serviceRoute(words,q)};
  if(has('снимок снимк snapshot')&&has('переменн ключ значени версии верси библиотек value variable key library')&&!has('экран страниц html изображен browser screen')){
    const auto=has('автоматич отслеж наблюд следи track watch automatic');
    if(auto&&has('отключи прекрати заверши перестань останови unwatch stop disable')&&!/(?:не|not) (?:отключ|останов|прекра|stop|disable)/u.test(q))return op('snapshot.unwatch');
    if(auto&&has('python')&&has('измен отслеж следи change track watch')&&!has('прекрати отключи останови stop unwatch'))return op('snapshot.watch');
    if(has('восстанов загрузи разверни restore load')&&!has('сохрани запиши save'))return op('snapshot.load');
    if(has('сохрани запиши создай save create')&&!has('восстанов загруз load restore'))return op('snapshot.save');
  }
  if(has('объект object')&&has('сохраненн верси ссылк saved version ref')&&!has('класса документ график jsonschema')){
    if(has('хеш хэш размер контрольн sha256 hash size')&&!has('сравни измени запиши compare update'))return op('object.info');
    if(has('верни восстанов откати restore revert')&&has('предыдущ верси previous version')&&!has('происхожден'))return op('object.restore');
  }
  if(has('строк ряд rows')&&has('дай покаж извлеки открой прочит show get fetch read')&&!has('обнови измен сравни пересчитай update compare recalculate')){
    if(has('таблиц table')&&has('ссылк ref')&&!has('дубли провер проверь'))return op('table.page');
    if(has('расчет смет calculation')&&has('готов сохраненн выполненн имеющ без existing saved previously'))return op('calc.page');
  }
  if(has('рецепт recipe')&&has('проверь тестир test verify')&&has('тест тестами tests')&&!has('создай запиши сохраня create save'))
    return op('recipe.test');
  if(has('контрольн checkpoint')&&(has('точк')||words.has('checkpoint'))&&has('зафиксиру запиши сохрани save record put'))return op('checkpoint.put');
  if(has('индекс index')&&has('обнови освежи переиндексируй refresh reindex update')&&has('изменен документ файл путь files changed paths documents')&&!has('влияни зависим затрон impact dependent'))return op('index.update');
  // A filename that identifies the previous run is not a second request to run it.
  if(has('вывод stderr stdout лог результат output log result')&&has('прошл предыдущ завершенн последн existing previous last completed')&&
      has('запуск задан job run')&&has('покаж прочит верни дочит получ show read get fetch')&&!requestsRun(q))
    return {field:directHint(words.has('job_ids')||jobCount.test(q)?'job_ids':'job_id')};
  if(has('индекс index')&&has('найд найди найти поис ищи поищ search find')&&!has('последств зависим влияни impact'))return {intent:'index.search'};
  if(has('индекс index')&&has('первоисточник исходн id идентификатор source')&&has('откро покаж получ show fetch open'))return {intent:'index.source'};
  if(has('вызов запуск подключен calls call')&&has('время времени задерж расход токен длительн latency timing tokens')&&
     !has('дожд подожд жди wait отчитай timeout'))return {intent:'profile'};
  if(has('api')&&has('таблиц межъязыков table interop')&&has('переда обмен языкам transfer interop'))return {intent:'api'};
  if(has('объект набор object dataset')&&has('байт bytes')&&has('диапазон range срез дочит read'))
    return {intent:'object.page'};
  if(has('запуск задач задан работ job')&&has('дожд подожд жди ожид wait')||
     has('stdout stderr')&&has('дочит прочит получ вывод офсет байт read output offset')){
    if(!has('перезапуст запусти выполн edit recipe рецепт script_path индекс index')){
      const f=fieldHint(q,words);
      return {field:f?.name==='job_ids'?f:directHint('job_id')};
    }
  }
  if(has('точк checkpoint')&&has('контрольн checkpoint')){
    if(has('запиш записа сохрани put save')&&!/(?:без|не|without)\s+(?:запис|сохран|sav)/u.test(q))return {intent:'checkpoint.put'};
    if(has('получи откро прочи загруз get load read'))return {intent:'checkpoint.get'};
  }
  if(has('снимок снимк snapshot')&&has('прекрат отключ останов unwatch'))return {intent:'snapshot.unwatch'};
  if(has('смет расчет calculation estimate')&&has('разов однократ однократно oneoff')&&has('сумм итог total sum'))return {intent:'calc.total'};
  if(has('документ pdf docx pptx word document')&&(has('сравн отличи разниц сопостав compare diff')||
     has('изменил поменял правк изменения changed changes')&&tablePair.test(q))&&
     has('редакци верси документ documents versions revisions')&&!has('таблиц формул изображен картинк визуальн координат pixels images layout sql'))return {intent:'document.diff'};
  if(has('галере gallery')&&has('картин изображен фото снимк png jpeg jpg picture photo image')&&
     has('откро покаж просмо собери просмотр view show open')&&!has('редактиру создай сайту сайт html website edit generate'))return {intent:'view',explicit:true};
  if(has('таблиц table')&&has('parquet csv')&&has('экспортир выгрузи export')&&!has('стил формул sql formula style'))
    return {intent:'table.write'};
  // A live document requires the connected service. An optional Python
  // module in another process cannot see an unsaved scene or assembly.
  const live=/\b(?:active|running|open|live|current)\s+(?:blender |kompas )?(?:scene|assembly|drawing|document)\b|(?:открыт|активн|текущ)\p{L}*\s+(?:(?:сейчас|в данный момент|в (?:компас|блендер|blender|kompas))\s+)?(?:сцен|сборк|чертеж|документ)/u.test(q);
  if(!has('индекс рецепт вызовов токен задержк статистик latency usage calls')&&!words.has('профиль')&&!words.has('профиля')&&
     !/(?:без|не использ\p{L}*|без использования|without|avoid|do not use)\s+(?:[\p{L}\p{N}._-]+\s+){0,2}mcp\b/u.test(q)&&
     !/\b(?:bpy|offline|background)\b|автономн|фонов\p{L}* режим/u.test(q)&&(
     live&&/(?:компас|kompas|blender|блендер)/u.test(q)&&
       !/(?:из фай[л]|по файлу|(?:^|\s)без доступа|\b(?:from (?:a |the )?file|file only|without access)\b)/u.test(q)||
     /\bblender\b|блендер/u.test(q)&&/сцен|материал|объект|\b(?:scene|objects?|materials?)\b/u.test(q)&&
     /открыт\p{L}*(?: окн\p{L}*)? (?:blender|блендер)|(?:уже )?запущен\p{L}* (?:blender|блендер)|\b(?:running|live|active|open)\s+blender\b/u.test(q)||
     /(?:компас|kompas|blender|блендер)/u.test(q)&&words.has('mcp')&&
     has('сборк чертеж сцен состав модел материал спецификац сборочн model assembly scene drawing')&&
     has('получ прочит свер извле проверь проверит вызов открой read get fetch open inspect')))
    return {route:serviceRoute(words,q)};
  if(has('сервис service mcp')&&(serviceCount.test(q)||has('нескольк параллельн parallel'))&&
     has('запрос получ прочит чита чтени обращен вызов вызва вызыва соедини объедини fetch request call invoke read query')&&
     !has('индекс рецепт sql duckdb index recipe profile'))return {route:serviceRoute(words,q)};
}
// Whitelist only a complete, unambiguous syntax. Paths, options, negations,
// package names, questions and conflicting language filters use full planning.
const directRun=/^(?:(?:выполни(?:ть)?|запуст(?:и|ить)|исполни(?:ть)?|run|execute)\s+)?(python|bun|typescript|javascript|node(?:\.js)?|powershell|pwsh)(?:\s+(?:в|in|через|using)\s+(bun|node(?:\.js)?))?$/u;
const psCommand=/^(?:(?:выполни(?:ть)?|запуст(?:и|ить)|run|execute)\s+)?(?:powershell|pwsh)[\s:]+(?:get|set|write|read|select|measure|sort|group|test|resolve|join|split|convertfrom|convertto|format|out|compare)-[a-z][a-z0-9]*$/u;
function simpleRuntime(q,words){
  if(psCommand.test(q)&&!/(?:read|write)-only$/u.test(q))
    return {language:'powershell',field:{name:'language',hint:'language:"powershell" и code с командлетами'}};
  const exact=directRun.exec(q);
  if(!exact)return;
  const [,name,inRuntime]=exact;
  if(inRuntime&&name!=='javascript'&&!(name==='typescript'&&inRuntime==='bun'))return;
  const ts=name==='typescript';
  const language=name==='python'?'python':/^(?:powershell|pwsh)$/u.test(name)?'powershell':
    ts||name==='bun'||inRuntime==='bun'?'bun':'node';
  const field=q===name?undefined:executionLanguage(k=>matches(grammar(k),words)>0);
  return {language,...(ts&&{source_type:'typescript'}),field};
}
function projectPackageQuery(q,words){
  if(!matches(grammar('установлен доступен доступна доступно найти найди проверь выясни верси installed available check find version locate'),words))return false;
  // Look for a name adjacent to the request, not an arbitrary English word.
  // A name can precede the word "package". Versions and installed-state
  // queries often omit the noun. The catalog still has to confirm the hit.
  const names=/(?:^|[^\p{L}\p{N}_./-])(@?[a-z][a-z0-9_-]*(?:[./][a-z0-9_-]+)*)(?![\p{L}\p{N}_+/-])/gu;
  for(const m of q.matchAll(names)){
    const n=m[1];
    if(lookupNoise.has(n)||/^(?:is|are|in|of|on|for|or|the|and|a|an|by|not|all|any|what|which|installed|version|available|environment|project|interpreter|venv|runtime|bun|node\.?js|py|js|ts|r|sql|pwsh|mcp|packages|modules|libraries|dependency|dependencies|node_modules)$/u.test(n))continue;
    const left=q.slice(0,m.index+m[0].length-n.length),right=q.slice(m.index+m[0].length);
    if(/(?:^|[^\p{L}\p{N}_])(?:пакет\p{L}*|модул\p{L}*|библиотек\p{L}*|зависимост\p{L}*|верси\p{L}*|(?:установлен\p{L}*|доступен|доступна|доступно)(?: ли)?|package|module|library|dependency|version(?: of)?|installed)\s+["'«“\x60]?$/u.test(left)||
       /^["'»”\x60]?\s+(?:(?:is )?(?:installed|available)|package|module|library|dependency|version|установлен\p{L}*|доступен|доступна)(?![\p{L}\p{N}_])/u.test(right))return true;
  }
  return false;
}
// An operation requires its own object. A third-party snapshot, profiler
// or test runner must not select a Native control solely by a verb.
function domainHint(q,p) {
  if(/\b(?:native|code_ref|source_revision|job_id|session_id|recipe\.[a-z]+|snapshot\.[a-z]+)\b|(?:без|не использ\p{L}*|without|avoid|never)\s+(?:(?:модуля|пакета|библиотеки|using|the)\s+)?(?:scipy|h5py|restic|cprofile|pstats|exceljs|playwright|puppeteer)\b/u.test(q))return;
  const lang=({javascript:'node',js:'node',ts:'bun',typescript:'bun'})[p.language]??p.language;
  const target=(language,name,advice)=>{
    if(lang&&lang!==language)return {field:{name:'catalog',hint:'Проверьте совместимость указанной среды и инструмента.'},control:true,operations:{}};
    const field={name:name?'catalog':'language',hint:advice};
    return {domain:{language,name,advice},field,operations:{}};
  };
  if(/\b(?:cprofile|pstats|profile\.run|pyinstrument|py-spy)\b/u.test(q)&&
     /\b(?:python|cprofile|pstats)\b/u.test(q)&&!/\b[\w-]+\.py\b/u.test(q))
    return target('python',undefined,'Для профилирования Python используйте cProfile и pstats в том же окружении.');
  if(/\b(?:restic|borgbackup|borgmatic|kopia)\b/u.test(q)&&/snapshot|restore|backup|резервн|снимк|архив/u.test(q)){
    const advice='Проверьте доступность утилиты резервного копирования и репозитория. Для чтения используйте список, не запускайте восстановление по подсказке.';
    if(lang==='powershell'||!lang&&/\b(?:powershell|pwsh|windows)\b/u.test(q))return target('powershell',undefined,advice);
    return {field:{name:'catalog',hint:advice},control:true,operations:{}};
  }
  const files=/\b(?:whosmat|loadmat|savemat)\b|\bmat(?:-файл|\s+v?[457]\b|[ -]files?\b)|(?:файл|формат)\p{L}*\s+\.?mat\b|\.mat(?![a-z0-9_.\\/])/u;
  const matRead=/прочит|прочт|считат|извле|переменн|размерност|метаданн|структур|покаж|список|\b(?:read|list|extract|inspect|metadata|fields|dimensions|variables)\b/u;
  if(files.test(q)&&!/(?:без|кроме|не использ\p{L}*|without|avoid)\s+(?:python|scipy|h5py)\b/u.test(q)&&
     (/\b(?:scipy|python|whosmat|loadmat|savemat|h5py)\b/u.test(q)||lang==='python'||
      !lang&&matRead.test(q)&&!/(?:через|в|на|using|in|via|with)\s+(?:matlab|octave)\b|\b(?:mat73|hdf5storage|pymatreader)\b/u.test(q))){
    if(/\b(?:v?7\.3|hdf5|h5py)\b/u.test(q))return target('python','h5py','Для MAT 7.3 проверьте HDF5 и совместимость типов. Для списка используйте имена и shape без чтения массивов.');
    return target('python','scipy','Для классического MAT используйте scipy.io.whosmat и читайте выбранные переменные через loadmat. Для HDF5 (7.3) проверьте h5py.');
  }
  if(/\bexceljs\b/u.test(q)&&/\b(?:xlsx|excel|streaming|workbook|writer)\b|запис|выгруз|таблиц/u.test(q))
    return target(lang==='bun'?'bun':'node','exceljs','Сверьте установленную версию ExcelJS и режим потоковой записи.');
  const browser=moduleIntent(q);
  if((protocolBrowserTest(q)||/\b(?:msedge|edge)\b/u.test(q))&&['playwright','puppeteer'].includes(browser)&&
      !/открыт\p{L}* вкладк|подключенн\p{L}* окн/u.test(q))
    return target(lang==='python'?'python':'node',browser,'Для проверки страницы найдите библиотеку браузера и проверьте доступность выбранного движка.');
}
export function recommend(topics,p){
  const input=parse(p);
  if(p.topic==null){
    const {q,words}=input;
    const simple=p.language===undefined&&simpleRuntime(q,words);
    if(simple){
      const {field,...target}=simple;
      return {runtime:{kind:'runtime',...target},...(field&&{field}),operations:{}};
    }
    const guard=restriction(q,words);
    if(guard)return {route:guard,operations:{}};
    if(/^(?:как (?:можно )?проверить|how (?:do i|can i|to) (?:check|validate))\s/u.test(q)&&
        /синтакс|\bsyntax\b/u.test(q)&&!nextCommand.test(q))
      return {route:{route:'answer',input:'Объясните способ статической проверки. Для вопроса о способе запуск не требуется.'},operations:{}};
    const observed=existingFileJob(q);
    if(observed)return {...observed,control:true,operations:{}};
    if(/сохраненн\p{L}*\s+(?:верси|ревизи)|\bsaved (?:version|revision)\b/u.test(q)&&
       /строк|\blines?\b/u.test(q)&&/замен|исправ|правк|\b(?:replace|edit)\b/u.test(q)&&
       /запус|выполни|перезапус|\b(?:run|rerun|execute)\b/u.test(q)&&
       !/таблиц|файл|документ|текст|ячейк\p{L}* excel|\b(?:sheet|table|document|file|csv|xlsx|docx|json)\b/u.test(q))
      return {...cellHint('apply',!/(?:не|без)\s+(?:запус|выполн|перезапус)|\b(?:without|never|do not) (?:run|rerun|execute)/u.test(q)),control:true,operations:{}};
    const domain=domainHint(q,p);
    if(domain)return domain;
    const local=localTask(q,p,topics);
    if(local)return local;
    const control=controlHint(q,words);
    if(control&&(!control.intent||Object.hasOwn(topics,control.intent)))
      return {...control,control:true,operations:control.intent?{[control.intent]:topics[control.intent]}:{}};
    const inspection=inspectSource(q,p,{run:requestsRun(q),editing:()=>editContext(words,q)||targetScript(maskScriptNames(q,'<script>'))});
    if(inspection)return inspection;
    // Two distinct explicit tools are a plan, not a popularity contest.
    if(requestedTools(q).size>1)
      return {route:{route:'code_mode',input:'Разделите задачи по явно заданным инструментам. Сверьте их за один help с inputs.queries, затем передайте результат зависимому шагу. Не заменяйте обе операции одним пакетом.'},operations:{}};
    if(Object.hasOwn(topics,'catalog')&&(q==='catalog'||/^(?:показать|покажи|открой|справка по) каталог(?:у)?(?: |$)/u.test(q)&&
       matches(grammar('установлен библиотек программ пакет модул'),words)))return {operations:{catalog:topics.catalog}};
    const mod=moduleIntent(q);
    if(mod&&!/\bmcp\b|подключенн\p{L}* окн|открыт\p{L}* вкладк/u.test(q)&&!requestedTools(q).size)
      return {field:{name:'catalog',hint:'Проверьте наличие '+mod+' в выбранной среде, версию и режим. Запрос поиска не разрешает установку.'},operations:{}};
    const analysis=analysisTarget(topics,q,words);
    if(analysis&&Object.hasOwn(topics,analysis.intent))
      return {...analysis,operations:{[analysis.intent]:topics[analysis.intent]}};
    const preferred=priority(q,words);
    if(preferred&&(!preferred.intent||Object.hasOwn(topics,preferred.intent)))
      return {...preferred,operations:preferred.intent?{[preferred.intent]:topics[preferred.intent]}:{}};
    const field=fieldHint(q,words);
    // A question about an installed package can also ask for the project's
    // interpreter. Keep looking up the package. The catalog, not the wording,
    // decides whether a matching package and interpreter actually exist.
    if(field?.name==='project'&&projectPackageQuery(q,words))
      return {field:{...field,packageLookup:true},operations:{}};
    if(field&&field.name!=='catalog')return {field,operations:{}};
    const hostTool=fileHint(words,q);
    if(hostTool)return {hostTool,operations:{}};
    const route=routeHint(words,q);
    if(route)return {route,operations:{}};
    if(needsBlenderModule(q,p.language))return {field:{name:'catalog',
      hint:'Проверьте bpy в Python проекта через inputs.project. Перед установкой сверьте совместимость Python и разрешение.'},operations:{}};
    const intent=workflowIntent(words,q);
    if(intent&&Object.hasOwn(topics,intent))return {intent,...(intent==='table.diff'&&auditRequested(q,words)&&{audit:true}),operations:{[intent]:topics[intent]},...(field&&{field})};
    if(field)return {field,operations:{}};
  }
  return {operations:rank(topics,p,input)};
}
// Match both the artifact and the requested operation. A mere mention of
// columns, a project, an index, or a version is not an instruction to use one.
// This table never runs an action or fetches the contents of a file.
function workflowIntent(words,q){
  const has=s=>matches(grammar(s),words)>0;
  if(has('интерпретатор сред runtime interpreter')&&has('доступн диагностик установлен available installed diagnose')&&
     !has('проект project библиотек пакет package library'))return 'doctor';
  if(words.has('code')&&words.has('mode')&&has('граф зависим оркестр пакет graph dag kit toolkit'))return 'kit';
  if(words.has('api')&&has('таблиц межъязыков передач table interop transfer'))return 'api';
  if(has('график диаграмм визуализац chart diagram graph')&&has('интерактивн виджет просмотр render widget interactive'))return 'view';
  if(has('рецепт recipe')){
    const positive=terms(q.replace(recipeNegative,'$1'));
    if(matches(emphatic['recipe.resume'],positive))return 'recipe.resume';
    if(matches(grammar('протестир тестир испыта test verify'),positive)&&!has('сохранить записат создат save create'))return 'recipe.test';
    if(has('завис затрону affected dependent')&&!has('сохранить записат создат save create'))return 'recipe.impact';
    return;
  }
  if(has('индекс index')){
    if(has('первоисточник идентификатор id source record')&&has('покаж открыт открыть исходн получить show fetch open get'))return 'index.source';
    if(has('затрон влия affect impact')||has('завис depend связан downstream')&&has('измен замен последств пересмотр change replac'))
      return 'index.impact';
    return;
  }
  if(has('объект набор object dataset')&&has('ветк ветв fork branch'))return 'object.fork';
  if(has('смет расчет калькуляц calculation')&&has('страниц листа page')&&
     !has('документ pdf docx document'))return 'calc.page';
  // A list by itself could describe files, messages or running jobs. Require
  // row-level vocabulary before treating a register or list as a table.
  const keyed=has('ключ артикул код идентификатор номер key sku');
  const register=has('перечн перечень реестр register')||words.has('list')||words.has('lists');
  const table=has('таблиц ведомост спецификац spreadsheet table spec workbook xlsx csv tsv parquet excel')||
    has('прайс расценк')&&keyed||
    register&&(keyed||has('столб позици строк column row'));
  const document=has('документ страниц скан docx pptx pdf word document');
  if(table&&has('источник требовани обоснован source evidence requirement')&&
     has('количеств цен итог сумм позици quantity total amount price item')&&has('свер сопостав провер compare verify check'))return 'engineering.check';
  if(document&&has('извлеч распозна разбор extract ocr')&&has('провер верифи качеств verify quality validate'))return 'document.verify';
  if(table&&has('строк запис row record')&&has('ref следующ диапазон порци смещен range next offset page')||
     table&&has('страниц page')&&has('ref идентификатор ссылк reference id')&&has('результат сохраненн полученн result saved'))return 'table.page';
  if(table&&keyedComparison(q,words,keyed)&&!has('sql duckdb'))return 'table.diff';
  if(table&&(has('одинаков совпадающ identical')&&has('строк записи rows records')&&!has('сравн сопостав двух compare match two')||
     has('единиц unit')&&has('количеств quantity quantities')&&has('итог сумм total sums')&&has('провер свер check validate')||
     has('дубл дубликат задво уникальн пропуск незаполнен обязательн недостающ полнот duplicate missing unique required повторя повторн repeated')||
     (words.has('повторы')||words.has('повторов'))&&has('позици строк код артикул ключ')||
     has('ключ key')&&has('провер свер check validate')&&has('единиц unit количеств сумм ограничен bounds sums')))return 'table.check';
  if(table&&has('сохранить записа запиши экспортиру выгруз export write save')&&has('parquet csv')&&!has('формул стил formula style'))return 'table.write';
  if(document&&has('извле прочит прочти прочесть чита разобрат получ text read extract')&&
     has('текст ссылк привязк странице страницам первоисточник source citation page text')&&
     !has('координат геометр рамк границ верстк изображен картинк блоков bbox layout image coordinates border position'))return 'document.read';
}
export function findOperations(topics,p){return rank(topics,p,parse(p))}
function rank(topics,p,{q,words}){
  const groupsFound=new Map(Object.entries(groupTerms).map(([k,v])=>[k,matches(v,words)]));
  const readBytes=matches(grammar('байт bytes'),words)&&matches(grammar('объект набор object dataset'),words)&&
    matches(grammar('возьм нужн чита прочит получ дочит диапазон range read get'),words);
  const recipeWords=groupsFound.get('recipe')
    ?new Set(tokens(q.replace(recipeNegative,'$1')).filter(w=>!savedDescriptor.test(w))):words;
  const comparing=groupsFound.get('table')&&matches(compareRows,words);
  const checking=!comparing&&groupsFound.get('table')&&matches(tableChecks,words);
  const sheetRead=matches(sheetNames,words)&&matches(docReads,words)&&!groupsFound.get('index');
  const rowRead=groupsFound.get('table')&&matches(rowReads,words)&&words.has('ref');
  const stats=matches(callWords,words)&&matches(statsWords,words);
  const candidates=[];
  // A recipe has its own version. That word alone is not an object history request.
  const recipeVersion=groupsFound.get('recipe')&&matches(grammar('верси version'),words)&&
    !matches(grammar('объект набор байт object bytes dataset'),words);
  for(const [name,description] of Object.entries(topics)){
    const [group]=name.split('.');
    if(p.topic!=null&&p.topic!==group)continue;
    if(recipeVersion&&group==='object'&&p.topic==null&&!q.startsWith('object.'))continue;
    const section=groupsFound.get(group)??0;
    const context=group==='recipe'?recipeWords:words;
    const intent=matches(opTerms[name],context);
    const exact=q===name;
    const orchestration=name==='kit'&&(
      words.has('граф')&&matches(grammar('вызов зависим шаг'),words)||
      words.has('code')&&words.has('mode')&&matches(grammar('пакет ячейк граф зависим batch'),words));
    const cue=(name==='profile'&&stats)||(name==='document.read'&&sheetRead&&!comparing)||
      (name==='table.diff'&&comparing)||
      (name==='table.page'&&rowRead)||(name==='table.check'&&checking);
    if(!(exact||section||intent||orchestration||cue))continue;
    const priority=orchestration?14:readBytes&&name==='object.page'?10:
      cue?(name==='document.read'?14:name==='table.check'?4:6):
      (name!=='recipe.search'||section)&&matches(emphatic[name],context)?5:0;
    if(!exact&&!cue&&section&&!intent&&name!==firstByGroup[group])continue;
    const score=exact?1000:(section*4+intent*3+priority+(section&&intent?4:0));
    candidates.push({name,description,score});
  }
  candidates.sort((a,b)=>b.score-a.score);
  const best=candidates[0]?.score??0;
  const result=candidates.filter(x=>x.score>=best*.5).slice(0,3);
  if(result[0]?.score===1000)result.length=1;
  return Object.fromEntries(result.map(x=>[x.name,x.description]));
}
