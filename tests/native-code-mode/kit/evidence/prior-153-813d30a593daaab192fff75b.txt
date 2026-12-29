// Optional, local lookup. Imported only by op:help. Recommendations are inert data.
// Names and parameter summaries always come from the same table as the dispatcher.
import {needsBlenderModule,requestedTools} from './native-search-language.mjs';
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
  ['save_source','save_source','Передайте code, code_ref и save_source:true или путь. Для исправления edit:{ref,changes} и тот же путь. Для экспорта без запуска edit:{ref,action:"export"} и новый путь.'],
  ['catalog','библиотек пакет зависимост library package','catalog:{query:"формат"} или catalog.queries для нескольких задач, без op и inputs'],
  ['job_ids','нескольк параллельн jobs','job_ids с wait_for any или all и wait_ms до 15000 либо wait_total_ms до 300000'],
  ['load_parts','срез slice','load_parts с name, version, start, count для среза переменной. Для строк таблицы по ref используйте op table.page'],
  ['job_id','дочит дожда дождис подожд ожидат ожидани wait stderr stdout','job_id с wait_ms, для долгой задачи с wait_total_ms до 300000. Для чтения — stream и offset в байтах'],
  ['edit','исправ правк перепис замен rerun поправ подправ измени поменя переимен rename редактир отредактир replace rewrite modify fix update','edit.ref и changes для строк от 1. Без правок — edit.action="rerun". Для сравнения — "diff", для ветки — "fork"'],
  ['script_path','скрипт script','script_path и args для существующего файла'],
  ['save_as','передат переда обмен переиспользоват transfer','save_as, затем load_values по имени в следующем вызове'],
].map(([field,list,hint])=>[field,terms(list),hint]);
const directHint=name=>({name,hint:directFields.find(([id])=>id===name)[2]});
// A cmdlet is a single verb-noun pair. Splitting it on the dash lets "get"
// and "content" outrank the interpreter. Do not treat indexed text as a command.
const shellRequest=/(?:^|[\s;|])(?:[\x60"'& ]*)(?:[\w.]+\\)?(?:get|set|write|read|where|select|measure|sort|group|test|resolve|import|export|convertfrom|convertto|join|split|new|invoke|start|stop|wait|find|foreach|format|out|compare)-[a-z][a-z0-9]*(?![\w-])/u;
const explicitShell=/(?:^|\s)(?:powershell|pwsh)(?:\.exe)?[\s:]+(?:\$[\w]+\s*=\s*)?[\x60"']?(?:[\w.]+\\)?[a-z]+-[a-z][a-z0-9]*(?![\w-])/u;
const maskScriptNames=(q,replacement=' ')=>q.includes('.')?q.replace(/[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)*\.(?:sql|r|jl|rs|lua|csx|c(?:c|pp|xx)?|m|wat|pyw?|ps1|[cm]?[tj]s|tsx)(?![\p{L}\p{N}_/\\-]|\.[\p{L}\p{N}_-]|[?#]\S)/gu,replacement):q;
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
  if(!matches(editWords,words)&&!words.has('edit')&&!words.has('change'))return null;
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
const serviceCount=countBefore('параллельн|разн|сторонн|внешн|независим|подключен|parallel|различн','сервис|mcp|вызов|запрос|обращени|чтени|ветк|service|request|call');
export function findField(query){
  const q=clean(query.trim());
  return fieldHint(q,terms(q));
}
function fieldHint(q,words){
  // A name such as edit.rs or job_id.lua is one file, not a tool argument.
  const prose=maskScriptNames(q);
  if(prose!==q)words=terms(prose);
  const has=list=>matches(grammar(list),words)>0;
  // Resolve a field by its exact name first. «Пакет» can mean a batch or a library.
  for(const [name,,hint] of directFields)if(q===name||(name!=='edit'&&words.has(name)))return {name,hint};
  // An existing file, a requested deliverable, and an in-memory cell require
  // different actions. No path is inferred and no files are opened here.
  const cell=has('ячейк repl cell inline')&&has('код исходник выполненн запущенн native source code run executed')&&
    !has('таблиц excel xlsx sheet workbook');
  const noSave=/(?:^|[\s,;])(?:не (?:нужно )?(?:сохран|запис)|без (?:записи|сохранения)|(?:without|never|not|don't)\s+(?:sav|writ|creat|persist|export))/u.test(q);
  const runNew=has('запусти запустить выполни запуская исполни run execute');
  const create=has('напиш напис создай создать сделай сгенерир create generate write');
  const marked=prose===q?q:maskScriptNames(q,'<script>');
  const isPath=prose!==q&&!/(?:^|\s)node\.js(?=$|[,.!?\s])/u.test(q);
  const existing=has('существующ имеющ готов сохраненн существу existing already saved');
  const keep=/(?:^|\s)(?:с сохранением|(?:сохрани(?:ть)?|остав(?:ь|ить)) (?:его |ее )?(?:исходник|код|файл|скрипт)|save (?:its )?(?:source|code)|keep (?:its )?source)(?:[\s,.]|$)/u.test(q);
  if(cell&&has('экспортир экспорт export')&&!noSave&&has('уже выполненн предыдущ executed previous'))
    return {name:'edit',hint:'Для готовой ревизии используйте edit:{ref,action:"export"} с save_source и новым путём. Код не запускается.'};
  const newScript=isPath&&targetScript(marked);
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
  if(prose!==q){
    const forbid=/(?:^|[\s,;])(?:не (?:запус|выполн|испол|компил)|без (?:запуска|выполнения|исполнения|компиляции)|как текст)|\b(?:without (?:running|executing|compiling)|(?:never|not|don't) (?:run|execute|compile)|as text)\b/u.test(q)||
      /\bwithout\b[^;\n]{0,150}\bor (?:executing|running|compiling)\b/u.test(q);
    const read=has('прочт прочит просмотреть покажи открой read inspect show')&&!has('запуст запуск выполн исполн вычисл скомпилир результат вывод run execute calculate compile output result');
    if(forbid||read||has('комментари комментар слово comment literal')&&has('прочт прочит покажи read inspect show'))return {name:'code',sourceText:true,hint:'Для просмотра прочитайте файл как текст, например через fs.readFile. Оставьте script_path пустым.'};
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
  if(writeSource&&has('код исходник скрипт source script')&&
     !has('форматир подсвет анализ style lint format parse итог результат лог журнал рецепт снимо таблиц архив output result log recipe snapshot table')&&
     !/(?:не |без |without |never |don.t )(?:нужно )?(?:сохран|запис|sav(?:e|ing)|export)/u.test(q))
    return directHint('save_source');
  if(q==='project'||has('проект project')&&has('окружен сред виртуальн venv environment node_modules интерпретатор')&&!has('индекс index'))
    return {name:'project',hint:'Поиск — op:"help", inputs:{project:true,query:"задача"}. Для запуска передайте selection.launch и code. Для общей среды опустите project.'};
  const asksWait=has('дожда ожидан дождис подожд жди wait');
  if(asksWait&&has('задач задан запуск работ вызов job')){
    const many=has('пакет групп нескольк параллельн списо jobs any all')||['все','всех','любого','любой','любую'].some(w=>words.has(w))||
      jobCount.test(q);
    if(many)return directHint('job_ids');
  }
  if(has('переменн массив variable array')&&has('срез диапазон slice')&&!has('таблиц table'))return directHint('load_parts');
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
  if(has('рецепт ячейк библиотек пакет модул recipe package library module cell')&&!has('индекс index'))return;
  const change=has('измен правк замен редакт обновл корректировк change edit revision modifi replac');
  const impact=has('влиян влияе последств затрон завис завися связан повлия downstream impact affect depend consequence');
  const revise=has('каки что which what')&&has('обнови проверить пересмотр актуализир update review revise');
  if((impact||revise)&&change||impact&&has('индекс index'))return {intent:'index.impact'};
}
// Require two sources or an identity column, not merely the number of columns.
// A key audit is local to each source. It does not merge arbitrary tables.
const tablePair=/(?:^|[^\p{L}\p{N}])(?:дв(?:а|е|ух|умя)|об(?:а|е|оих|еих)|2|both|two)\s+(?:[^\s,;]{1,25}\s+){0,2}(?:файл|таблиц|ведомост|редакци|спецификац|верс|набор|выгруз|лист|csv\b|xlsx?\b|excel\b|parquet\b|tsv\b|table|version|file|export|spreadsheet|workbook|dataset|sheet)/u;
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
const laterAction=/(?:[,;.!?]|(?:^|\s)(?:а|но|только|лишь|лучше|вместо этого|зато|but|just|only|instead|then)\s)\s*(?:(?:а|но|только|лишь|лучше|просто|just|only)\s+)?(?:покаж|проч|най|провер|проверь|зап|сдел|исправ|созд|сохран|откро|выве|посмотр|использ|дай|объясн|подбер|получ|рассчи|посчи|измени|верни|сравн|выпол|предлож|свер|состав|run|read|print|show|check|inspect|edit|save|find|use|test)/u;
function restriction(q,words){
  if(/(?:без программирования|без написания кода|\bwithout (?:writing code|programming)\b)/u.test(q)&&
     /минимум|максимум|реши\p{L}* (?:уравнен|неравен)|\b(?:solve|minimum|maximum)\b/u.test(q)&&
     !/\b(?:excel|calc|gui|solver|wolfram|matlab)\b|таблиц|интерфейс|надстройк|готов\p{L}* (?:средств|инструмент)/u.test(q))return noAction;
  if(/\b(?:do not|don't|never) (?:install or )?(?:use|invoke|call) (?:any )?tools\b/u.test(q)||
     /ничего не (?:вызывай|делай)|без (?:инструментов|вызовов|вызова инструментов)|\b(?:no tool calls|without (?:any )?tools)\b/u.test(q)||
     /^(?:только\s+)?(?:опиши|объясни|поясни|расскажи)(?=[\s,.:!?]|$)/u.test(q)&&/(?:только|словами|на словах|без (?:вызова|запуска|выполнения|создания))/u.test(q)||
     onlyNegative.test(q)&&/(?:[,;.]\s*|\s+а\s+)(?:просто |лишь |только )?(?:опиши|объясни|поясни|расскажи)(?=[\s,.:!?]|$)/u.test(q)&&
       !laterAction.test(q.replace(/(?:опиши|объясни|поясни|расскажи)/gu,'пояснение'))||
     /(?:^|[\s,])(?:только (?:инструкци[юия]|объяснение|описание|текст ответа)|(?:just |only )?explain\b.+\bwithout (?:running|executing|any tool)|instructions only\b)/u.test(q)||
     onlyNegative.test(q)&&(!laterAction.test(q)||/(?:объясн|опиши|расскаж)\p{L}*\s+(?:только\s+)?словами|\bjust explain\b/u.test(q)))return noAction;
  if(!matches(grammar('выполни запусти исполни запустить исполнить запуск execute run compile'),words))return;
  if(/(?:путь|имя файла).{0,14}(?:неизвест|не указан|не задан)|(?:unknown|missing) (?:file|path)/u.test(q))return ambiguous;
  if(/(?:^|\s)(?:или|либо|or)\s/u.test(q)&&new Set(maskScriptNames(q).match(/(?<![\p{L}\p{N}_./\\])(?:python|node|bun|typescript|powershell|matlab|octave|julia|rust|lua|c\+\+|c#|c|r|sql|wasm|webassembly)(?![\p{L}\p{N}_:/\\])/gu)).size>1)return ambiguous;
  if(q.includes('.')&&q.split(/(?:\s+(?:и|или|and|or)\s+|,\s*)/u).filter(s=>maskScriptNames(s)!==s).length>1)return ambiguous;
}
function priority(q,words){
  const has=s=>matches(grammar(s),words)>0;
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
  if(has('документ pdf docx pptx document')&&has('сравн отличи разниц сопостав compare diff')&&
     has('редакци верси документ documents versions revisions')&&!has('таблиц формул изображен картинк визуальн координат pixels images layout sql'))return {intent:'document.diff'};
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
    // Two distinct explicit tools are a plan, not a popularity contest.
    if(requestedTools(q).size>1)
      return {route:{route:'code_mode',input:'Разделите задачи по явно заданным инструментам. Сверьте их за один help с inputs.queries, затем передайте результат зависимому шагу. Не заменяйте обе операции одним пакетом.'},operations:{}};
    if(Object.hasOwn(topics,'catalog')&&(q==='catalog'||/^(?:показать|покажи|открой|справка по) каталог(?:у)?(?: |$)/u.test(q)&&
       matches(grammar('установлен библиотек программ пакет модул'),words)))return {operations:{catalog:topics.catalog}};
    const analysis=analysisTarget(topics,q,words);
    if(analysis&&Object.hasOwn(topics,analysis.intent))
      return {...analysis,operations:{[analysis.intent]:topics[analysis.intent]}};
    const preferred=priority(q,words);
    if(preferred&&(!preferred.intent||Object.hasOwn(topics,preferred.intent)))
      return {...preferred,operations:preferred.intent?{[preferred.intent]:topics[preferred.intent]}:{}};
    const field=fieldHint(q,words);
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
     has('дубл дубликат уникальн пропуск незаполнен обязательн недостающ полнот duplicate missing unique required повторя повторн repeated')||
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
