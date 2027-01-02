// Route inline source by language through the shared tool.
// The original request metadata and each runtime's own validation are retained.
const revisionName = {type:'string',minLength:1,maxLength:64,pattern:'^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,63}$'};
export const sourceNamePattern = new RegExp(revisionName.pattern,'u');
export const sourceLine = {type:'integer',minimum:1,maximum:1048577};
export const sourceActions = ['apply','rerun','fork','rollback','history','show','find','diff','export'];
export const sourceFields = {
  save_source:{anyOf:[{type:'boolean'},{type:'string',minLength:1,maxLength:3000}],
    description:'For reusable scripts run inline code and save exact source in ONE call. true writes .native/sources or use a file path. Also on error. Repeat path for edit. Check source_file. Never wrap another language to write its script.'},
  code_ref:{...revisionName,description:'Name the first inline source once. Keep its ref in Code Mode, not a copy of the program. Use the returned source_revision.ref for each next edit. Each code_ref must be unique.'},
  edit:{type:'object',additionalProperties:false,description:'Use this instead of store/load + replace or eval on Native source. Do not resend code. edit:{ref:"calc",changes:[{start:3,end:5,text:"print(42)"}]},save_source:"calc.py". Lines are 1-based inclusive in the original. Omit save_source to keep in memory.',
    properties:{
      action:{type:'string',enum:sourceActions,description:'apply (default) patches the latest version on this branch. rerun runs unchanged. fork from any version. rollback restores a previous source, not variable state or effects. history, show, find (literal lines) and diff (parent changes) never execute. export requires save_source and writes exact source without running.'},
      ref:{...revisionName,description:'Use the original code_ref or structuredContent.source_revision.ref, never job_id. If unknown, read edit.action=history.'},
      changes:{type:'array',minItems:1,maxItems:128,items:{type:'object',additionalProperties:false,required:['start','text'],properties:{
        start:{...sourceLine,description:'First original line, 1-based.'},
        end:{...sourceLine,minimum:0,description:'Last original line inclusive. Omit for one line. start-1 inserts before start.'},
        expected:{type:'string',description:'Optional guard on replaced original lines joined by LF, without the last line ending. A mismatch prevents saving and running.'},
        text:{type:['string','null'],description:'Replacement source, with newlines for multiple rows. null removes the range. Empty string gives a blank line.'},
      }}},
      to:{...revisionName,description:'Ancestor on rollback. Defaults to the parent.'},
      run:{type:'boolean',description:'apply runs by default. fork and rollback only save a version unless run:true. Rerun always executes.'},
      start:sourceLine,end:sourceLine,
      query:{type:'string',minLength:1,maxLength:96,description:'history: words in metadata. find: exact case-sensitive text on a line.'},
      limit:{type:'integer',minimum:1,maximum:20,description:'History, find or diff page size. Continue find/diff with start=next_start.'},
      before:{type:'integer',minimum:1,maximum:Number.MAX_SAFE_INTEGER,description:'History cursor from the preceding page.'},
    }},
};
const flat = /^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,47}$/;
const key = {type:'string',minLength:1,maxLength:48,pattern:flat.source};
export const validValueName = name => typeof name==='string' && flat.test(name);
export const sessionField = {...key, description:'Inline defaults to main. Pin a name to reuse variables in FIFO order. Use different names or auto for parallel work. Unpinned files may use other workers. Session mode only.'};
const version={type:'integer',minimum:1,maximum:Number.MAX_SAFE_INTEGER};
const part={type:'object',additionalProperties:false,required:['name','version'],properties:{
  name:key,version,path:{type:'array',maxItems:20,items:{type:['string','integer'],minimum:0,maximum:Number.MAX_SAFE_INTEGER}},
  start:{type:'integer',minimum:0,maximum:262144},count:{type:'integer',minimum:0,maximum:262144},
}};
export const transferFields={
  inputs:{type:'object',minProperties:1,maxProperties:16,propertyNames:key,additionalProperties:true,
    description:'Per-call data, e.g. inputs:{rows:[...]}. Read nativeValues.rows (JS/TS), native_values["rows"] (Python), $NativeValues.rows (PS). Alias inputs when not shadowed. Session only. Pass again on rerun.'},
  load_parts:{type:'object',minProperties:1,maxProperties:16,propertyNames:key,additionalProperties:part,
    description:'Slice a named variable by version. For rows by table ref use op table.page. E.g. {rows:{name:"orders",version:3,path:["items"],start:0,count:10}}. Optional path uses keys or 0-based indices. start+count require an exact array or byte slice.'},
  load_versions:{type:'object',minProperties:1,maxProperties:16,propertyNames:key,additionalProperties:version,
    description:'Read saved values at these exact versions, e.g. {"orders":3}. Alone or a subset of load_values. Stale inputs stop before execution.'},
  save_as:{...key,description:'On success only. Node/Bun nativeSend(value), Python native_send(value), PowerShell $NativeExport. For a running job wait on job_id then check transfer.saved. Survives kernel restart within the connection. Use if_version to replace.'},
  load_values:{type:'array',items:key,minItems:1,maxItems:16,uniqueItems:true,description:'Load named snapshots from the same chat and permissions. Read nativeValues in Node/Bun, native_values in Python, $NativeValues in PowerShell. Session mode only.'},
  if_version:{type:'integer',minimum:0,maximum:Number.MAX_SAFE_INTEGER,description:'Expected version for save_as. Zero creates a new name. Existing values require their current version.'},
};
export const valuesField={type:'string',enum:['list','drop','put','read','capture'],description:
  'No code. put: save inputs atomically, replace one with if_version. capture: save completed job_id + stream as bytes under save_as. read: small JSON via load_versions or load_parts (raw structuredContent.values). list: names and versions. drop: save_as + if_version.'};
export function nameForSession(args,{reset=false}={}) {
  const id=args.session_id;
  if (id!==undefined&&(!validValueName(id)||reset&&id==='auto'))throw Error('Укажите точное имя сеанса длиной до 48 символов.');
  // The preflight runs before a guest task is lowered to the internal
  // dispatcher. Its inputs are per-call program options (SQL rows, WAT args),
  // never a request for an existing session or a persisted binding.
  const guest=args.mode==='isolated'&&extraLanguages.includes(args.language);
  if (['isolated','detached'].includes(args.mode) && (id!==undefined ||
    Object.keys(transferFields).some(k=>Object.hasOwn(args,k)&&!(guest&&k==='inputs'))))
    throw Error('Имена сеансов и обмен значениями доступны в режиме session. Код не выполнялся.');
  return id ?? 'main';
}
const languages = Object.freeze(['python', 'powershell', 'bun']);
const nodeAliases = Object.freeze(['node', 'js', 'javascript']);

// Inspect a bounded first statement only. Never use strings inside a
// submitted program as the source or change execution after a failed attempt.
export function detectInlineSource(a) {
  if(typeof a?.script_path==='string'&&!Object.hasOwn(a,'code')){
    const language=nativeScriptLanguage(a.script_path);
    return language?{language}:null;
  }
  if(typeof a?.code!=='string'||Object.hasOwn(a,'script_path'))return null;
  const sample=a.code.slice(0,4096).trimStart();
  if(!sample)return null;
  const front=sample.split(/\r?\n/u,12).map(s=>s.trim()).find(s=>s&&!/^(?:#|\/\/)/u.test(s));
  if(!front)return null;
  if(a.source_type==='typescript'&&a.language==='auto')return {language:'bun',source_type:'typescript'};
  if(/^(?:from\s+[\w.]+\s+import\s+|import\s+[\w.]+(?:\s*,\s*[\w.]+)*(?:\s+as\s+\w+)?\s*(?:#|$)|(?:async\s+)?def\s+\w+\s*\(|(?:if |for |while |class |with ).+:\s*(?:#.*)?$|print\s*\(|native_send\s*\()/u.test(front))
    return {language:'python'};
  if(/^(?:\[(?:System\.)?[\w.]+\]::|\$(?:env:|PSVersionTable|ErrorActionPreference|NativeExport\b)|(?:\$[\w]+\s*=\s*)?(?:[\w.]+\\)?(?:Get|Set|Write|Out|Add|Convert(?:To|From)?|Test|Select|Measure|Resolve|Import|Export|Invoke|New|ForEach|Where|Start|Stop|Join|Read|Remove|Copy|Move)-[A-Z]\w*\b)/iu.test(front))
    return {language:'powershell'};
  if(/^(?:(?:const|let|var)\s+[$\w]+\s*:|(?:export\s+)?(?:interface|type|enum)\s+\w+\s*[\{=<]|import\s+type\s+|(?:export\s+)?(?:async\s+)?function\s+\w+\s*\(\s*\w+\s*:)/u.test(front))
    return {language:'bun',source_type:'typescript'};
  if(/^(?:(?:const|let|var)\s+[$\w]+\s*=\s*)?(?:await\s+)?Bun\./u.test(front))return {language:'bun'};
  if(/^(?:nodeRepl\.|(?:const|let|var)\s+|console\.|(?:await\s+)?import\s*\(|(?:async\s+)?function\s+\w+\s*\()/u.test(front))return {language:'node'};
  return null;
}

// When language is omitted, retain stock JavaScript unless the opening line
// unmistakably belongs to a different runtime. In particular a bare print(),
// a subtraction and an assignment remain JavaScript, as in previous releases.
function implicitRuntime(a) {
  if(typeof a.code!=='string'||Object.hasOwn(a,'script_path')||Object.hasOwn(a,'source_type'))return null;
  const first=a.code.slice(0,4096).trimStart().split(/\r?\n/u,12).map(s=>s.trim()).find(s=>s&&!/^(?:#|\/\/)/u.test(s));
  if(!first)return null;
  const possible=detectInlineSource(a);
  if(possible?.language==='python'&&/^(?:from\s+[\w.]+\s+import\s+|import\s+|(?:async\s+)?def\s+\w+\s*\()/u.test(first))return possible;
  if(possible?.language==='powershell'&&/^(?:\[(?:System\.)?[\w.]+\]::|\$env:|(?:Get|Select|Test|Measure|Resolve)-[A-Z]\w+\s+-[A-Z])/iu.test(first))return possible;
  if(possible?.source_type==='typescript')return possible;
  return null;
}

// Explicit Node spelling is equivalent to the original implicit REPL. Keep
// metadata, policy, source and session intact. Never coerce data operations,
// edits, mixed requests or a script for a different runtime into JavaScript.
export function normalizeNodeInvocation(message) {
  const params = message?.params;
  let a = params?.arguments;
  // Recognise only unambiguous lookup envelopes. A read must never be
  // combined with code, job control, another operation or a second query.
  if(message?.method==='tools/call'&&message.id!==undefined&&params?.name==='js'&&
     a&&typeof a==='object'&&!Array.isArray(a)&&
     Object.keys(a).every(k=>['op','title','output_format','inputs','catalog','language'].includes(k))&&
     (!Object.hasOwn(a,'op')||a.op==='catalog')){
    const {op,inputs,catalog,...options}=a;
    const nested=inputs&&typeof inputs==='object'&&!Array.isArray(inputs)&&
      Object.keys(inputs).length===1&&Object.hasOwn(inputs,'catalog');
    const src=op==='catalog'&&Object.hasOwn(a,'catalog')&&!Object.hasOwn(a,'inputs')?catalog:
      !Object.hasOwn(a,'catalog')?(nested?inputs.catalog:op==='catalog'?inputs:undefined):undefined;
    if(src&&typeof src==='object'&&!Array.isArray(src)&&(Object.hasOwn(src,'query')||Object.hasOwn(src,'queries'))){
      return {...message,params:{...params,arguments:{...options,catalog:src}}};
    }
  }
  if(a&&typeof a==='object'&&!Array.isArray(a)&&message.method==='tools/call'&&message.id!==undefined&&params?.name==='js'&&
      !inlineJobOperation(a)&&!['op','values','edit','catalog'].some(k=>Object.hasOwn(a,k))){
    let target;
    if(a.language==='auto')target=detectInlineSource(a);
    else if(!Object.hasOwn(a,'language'))target=implicitRuntime(a);
    else if(['typescript','ts'].includes(a.language)&&[undefined,'typescript'].includes(a.source_type)&&
        (typeof a.code==='string'&&!Object.hasOwn(a,'script_path')||
         nativeScriptLanguage(a.script_path)==='bun'&&!Object.hasOwn(a,'code')))
      target={language:'bun',source_type:'typescript'};
    if(target){
      a={...a,...target};
      message={...message,params:{...params,arguments:a}};
    }
  }
  if (message?.method !== 'tools/call' || message.id === undefined || params?.name !== 'js' ||
      !a || Array.isArray(a) || !nodeAliases.includes(a.language) ||
      inlineJobOperation(a) || ['op','values','edit','catalog'].some(k => Object.hasOwn(a,k))) return message;
  const file = Object.hasOwn(a,'script_path');
  if (file === Object.hasOwn(a,'code') ||
      (file ? nativeScriptLanguage(a.script_path) !== 'node' : typeof a.code !== 'string') ||
      (Object.hasOwn(a,'source_type') && a.source_type !== 'javascript')) return message;
  const {language, source_type, ...args} = a;
  return {...message, params:{...params, arguments:args}};
}
export const extraLanguages=Object.freeze(['sql','csharp','c','cpp','rust','julia','r','matlab','octave','lua','wasm']);
// Canonical source tags plus "bun" from older RAW revisions. The renderer
// and the journal share this registry without widening the execution schema.
export const revisionLanguages=Object.freeze(['javascript','typescript',...languages,...extraLanguages]);
// Recognise only supported source files. A bare .m needs an explicit runtime.
const guestExtensions=new Map([
  ['c','c'],['cc','cpp'],['cpp','cpp'],['cxx','cpp'],['csx','csharp'],
  ['rs','rust'],['jl','julia'],['r','r'],['wat','wasm'],['lua','lua'],
  ['m','m'],['sql','sql']
]);
export function guestLanguage(file){
  if(typeof file!=='string'||file.length>4000)return;
  const suffix=/[^.\\/:]\.([a-z]{1,3})$/iu.exec(file);
  return suffix&&suffix[0].length+suffix.index===file.length?guestExtensions.get(suffix[1].toLowerCase()):undefined;
}
export const nativeDisplayTitle = 'Native';
// One registry for validation, tools/list, single and batch help. Some MCP
// clients omit field descriptions when projecting a schema to a TS signature.
export const topics={
  help:'Выбрать действие · query, topic или action',
  api:'Найти модули для передачи таблиц через Node.js, Bun и Python',
  kit:'Получить локальную библиотеку Code Mode · output_format raw',
  profile:'Время и объём вызовов этого подключения · limit',
  doctor:'Проверить доступность сред и библиотек',
  query:'Сверить данные через DuckDB · sql, tables, bind, plan, save, limit',
  'table.write':'Сохранить таблицу · source, save, format, if_version',
  'table.page':'Открыть строки таблицы · ref, start, limit, columns',
  'table.check':'Дубли и полнота · source, key, duplicate_columns (значения у дублей), required, units, bounds (min, max, integer), sums, expected, pages, page_count',
  'table.diff':'Сравнить таблицы и проверить ключи обеих · before, after, key, audit:true',
  'calc.total':'Разовый расчёт без записи индекса · key, formulas, sums, source',
  'calc.update':'Пересчитать затронутые строки · name, key, formulas, sums, source или changes, remove, if_version',
  'calc.page':'Открыть расчёт · name, version, start, limit',
  'object.put':'Сохранить данные · name, value или path, if_version',
  'object.list':'Найти версии данных · name, history, offset, limit',
  'object.info':'Проверить хеш и получить путь · ref',
  'object.read':'Получить значение · ref',
  'object.page':'Дочитать байты · ref, start, count',
  'object.fork':'Создать ветку данных · ref, name',
  'object.restore':'Вернуть версию данных · ref, name, if_version',
  'object.trace':'Установить происхождение · ref, depth',
  'snapshot.save':'Сохранить снимок · name, values, code_refs, libraries, if_version',
  'snapshot.load':'Восстановить снимок · ref, keys, into_session, replace',
  'snapshot.watch':'Сохранять изменения переменных Python · name, keys, if_version, storage, space',
  'snapshot.unwatch':'Завершить наблюдение · те же name, storage и space',
  'document.read':'Разобрать документ · path, pages, ocr, save',
  'document.diff':'Сравнить документы · before, after, key',
  'document.verify':'Проверить извлечение · path, pages, ocr',
  'index.update':'Обновить индекс · name, project, paths, ocr',
  'index.search':'Найти в созданном индексе · name и query обязательны, limit',
  'index.impact':'Найти связанные документы · name, tags, paths',
  'index.source':'Показать страницу или ячейку · name, id',
  'engineering.check':'Сверить ведомость и источники · source, evidence, requirements, key, quantity, price, compare, expected_total',
  'recipe.save':'Проверить и сохранить рецепт · name, steps, tests, dependencies, if_version',
  'recipe.search':'Найти проверенный рецепт · query, limit',
  'recipe.impact':'Проверить зависимые рецепты · name',
  'recipe.test':'Проверить рецепт · ref, dependents',
  'recipe.plan':'Показать проверенные шаги и необходимые привязки для Code Mode · ref',
  'recipe.run':'Выполнить рецепт · ref, params, run_id',
  'recipe.resume':'Продолжить проверенные шаги · ref, params, run_id',
  'recipe.export':'Подготовить перенос · ref',
  'recipe.import':'Проверить пакет перед установкой · path, name',
  'recipe.parameters':'Выделить изменяемые поля · before, after',
  'checkpoint.get':'Загрузить контрольную точку · id, version',
  'checkpoint.put':'Записать контрольную точку · id, version, value',
  view:'Подготовить данные для просмотра · kind, data, title',
};
Object.freeze(topics);
// catalog is handled by the transport normalizer, not the workbench dispatcher.
// The help index and public enum must still describe the same set of operations.
export const helpTopics=Object.freeze({...topics,
  catalog:'Найти установленный пакет или программу · query или queries, language, offset, limit, manager. Используйте op:"catalog" с inputs либо поле catalog отдельно.'
});
const stockInstructions = 'Use `js` for `node_repl` execution with persistent, redeclarable top-level bindings, `js_reset` to clear bindings, and `js_add_node_module_dir` to add package directories.';
const languageChoice = 'language: PowerShell → "powershell", Python → "python", TypeScript → "bun" и source_type:"typescript", Node.js → "node".';
const scriptLanguages = [
  [/\.pyw?$/i, 'python'],
  [/\.ps1$/i, 'powershell'],
  [/\.(?:tsx?|[cm]ts)$/i, 'bun'],
  [/\.[cm]?js$/i, 'node'],
];

export function nativeScriptLanguage(script) {
  if (typeof script !== 'string') return;
  return scriptLanguages.find(([extension]) => extension.test(script))?.[1];
}

const nativeInstructions = [
  'Native (native_js.js). title — действие и объект. Известный op сразу. Обрыв → op:"profile", проверка эффекта до повтора.',
  'До стороннего импорта, сложного разбора или выбора метода → op:"help",inputs:{query:"задача",project:true} без code. Вне cwd задай путь. Используй selection.launch целиком. Для повторов сразу code_ref и inputs или args. Храни source_revision.ref. Логика → edit.changes, данные → rerun.',
  'Сверка двух таблиц CSV, Excel или массивов с аудитом ключей → op:"table.diff",inputs:{before,after,key,audit:true},yield_after_ms:15000. Проверь ok,issues. Обычно опусти audit. Дубли одной → table.check {source,key,duplicate_columns}. PDF, DOCX → document.read {path}. SQL → query {sql,tables}.',
  'До 12 задач → help {queries:["задача",{query,language}]}. Проверь готовые пакеты перед установкой через $native-install с разрешением. Метаданные не исполняй.',
  'Синтаксис, импорты и подпись → help с именем файла. При selection.analysis.execute=false запусти только анализатор. Исходник передай как данные. Прежний вывод → исходный job_id.',
  'Источники → engineering.check. Итог → calc.total, пересчёт → calc.update. Индекс → index.search (inputs.name, inputs.query), index.impact. Рецепт → recipe.search, recipe.resume. catalog:{query:"OCR"}. Версия → op:"profile".',
  'Ответ известен → без запуска. Новый код → code, файл на выходе → save_source. Готовый файл → script_path и args. Правка файла → apply_patch. Сервис → его MCP. В Code Mode независимые чтения → Promise.allSettled. Проверь каждую ветку, isError, exit_code, stderr, блоки и нужные страницы. running → жди тот же job_id. До повтора проверь эффект.',
  languageChoice,
  'До пакета проверь общие параметры. При ошибке проверь ok, issues, полноту и native_view.show_error. Потерял ref → edit:{action:"history",query:"слова задачи"} без ref. Часто читаемый JSON в Node REPL → nativeJSON(path,select).',
].join(' ');

const routeHint = 'Native · native_js.js · mcp__native_js__js. Известный op сразу. До импорта → op:"help",inputs:{project:true,query:"задача"}. Сверь selection.launch. Анализ без запуска → analysis.execute=false. Повтор → code_ref и inputs/args. Логика → edit.changes, данные → rerun. Новый код → code + save_source, файл → script_path. running → жди job_id. Сверка ключей → table.diff с audit:true.';

export function inlineServerInstructions(instructions, languageTools) {
  if (!languages.every(name => languageTools.some(tool => tool.name === name))) return instructions;
  // Also visible before tool search. Keep the specific languages and extended
  // examples on js only, so the discovery index can distinguish it from wait.
  const rest = (instructions ?? '').replace(stockInstructions, '').trim();
  return rest.includes(routeHint) ? rest : [routeHint,rest].filter(Boolean).join('\n');
}

export function jobGroupFields(id) {
  return {
    job_ids:{type:'array',minItems:1,maxItems:32,uniqueItems:true,items:{type:'string',maxLength:36,pattern:id.pattern},
      description:'Observe many background UUIDs instead of job_id. No code. Default wait_ms 0. Raw jobs in input order, no stdout or stderr.'},
    wait_for:{type:'string',enum:['any','all'],description:'Only with job_ids. First settled job (default) or all within one deadline.'},
  };
}

export function addInlineLanguageOptions(tool, languageTools) {
  const properties = tool?.inputSchema?.properties;
  if (!properties?.code) return;
  const definitions = languages.map(name => languageTools.find(item => item.name === name)?.inputSchema?.properties);
  if (definitions.some(item => !item)) return;
  const [python, powershell, bun] = definitions;
  // Codex labels the collapsed row from invocation arguments, before the MCP response.
  // Advertise title to new callers. Previously stored, unlabelled calls still execute.
  tool.inputSchema.required = [...new Set(['title', ...(tool.inputSchema.required ?? []).filter(name => name !== 'code')])];
  properties.show_error = {type:'boolean', enum:[true], description:
    'If every branch fails, call js once in this same Code Mode cell with only title and show_error:true. Opens the saved error without rerunning, even after an earlier success.'};
  properties.code = {...properties.code, description: [
    'Inline source verbatim. No tools object inside code. For complex tasks first call op="help" without code. Do not install from code. Never with script_path, wait or stream. For text in PowerShell use Get-Content -LiteralPath $path -Raw -Encoding UTF8.',
    `Inline source limits in UTF-16 code units: Python ${python.code.maxLength}, PowerShell ${powershell.code.maxLength}, Bun ${bun.code.maxLength}.`,
  ].join(' ')};
  properties.language = {
    type: 'string', enum: [...languages,...nodeAliases,'typescript','ts','auto',...extraLanguages],
    description: 'PowerShell cmdlet: powershell. Python: python. TypeScript: typescript (Bun), or bun + source_type typescript. Node.js: node (default, also js or javascript). Omit for script_path. Omission detects distinct import/def, [Console]:: and typed declarations. auto rejects ambiguous code.',
  };
  properties.script_path = {...bun.script_path, description:'File in this chat session, omit code. Node .js/.mjs/.cjs uses a separate worker. .py/.pyw, .ps1, .ts, .c/.cpp, .csx, .rs, .R, .jl, .lua, .wat, .sql. For .m set language matlab or octave.'};
  properties.op={type:'string',enum:Object.keys(helpTopics),maxLength:48,description:'Omit inputs when empty. help: {query:"задача"} or {queries:[string | {query,language?,project?}]} (1–12). Check results in order. Use selection.launch, never execute metadata. {topic:"table"} lists the topic, {action:"table.diff"} returns fields. profile measures calls, kit provides Code Mode choose/auto. Also view, api, doctor.'};
  properties.catalog={type:'object',additionalProperties:false,description:'Only catalog, title and output_format. Find installed packages by task, including newly installed modules and CLI. Use 2–4 domain keywords, e.g. cable tray capacity. Omit language if unknown. Check version, usage, mode and import. In raw read items (query) or results[].items (queries). No imports.',properties:{
    query:{anyOf:[{type:'string',maxLength:100},{type:'array',minItems:1,maxItems:12,items:{type:'string',minLength:1,maxLength:100}}],description:'One task as a string. For an array of tasks the reply is results[].items, as with queries.'},
    queries:{type:'array',minItems:1,maxItems:12,items:{type:'string',minLength:1,maxLength:100},
      description:'Instead of query. Find several packages/tasks in a single scan. results[] follows query order. limit per query, 20 total.'},
    language:{type:'string',enum:['python','node','bun','powershell','program','typescript','ts','javascript','js']},
    limit:{type:'integer',minimum:1,maximum:20,description:'Default 6 for query, up to 3 per query in a batch.'},offset:{type:'integer',minimum:0,maximum:100000},
    manager:{type:'boolean',description:'Include checked packages.mjs path for an explicit install request.'}
  }};
  properties.title = {type:'string',maxLength:80,...properties.title,minLength:1,pattern:'\\S',
    description:'Short action and target in the user’s language for every call, including waits and reads (80 chars). Use a distinct title for each parallel branch, also in raw.'};
  properties.mode = {...bun.mode, description: bun.mode.description + ' Omit mode for extended languages. Only session or isolated. Use yield_after_ms to return a job_id. Isolated/detached JS uses console.log. Use await import() for ESM, leading require() for CommonJS.'};
  properties.cwd = {...bun.cwd,description:'Working directory of a script or worker. For a Node REPL import use project with the absolute project root, omit cwd. To change the actual Node working directory use mode isolated, cwd and console.log.'};
  properties.project={anyOf:[{type:'boolean'},{type:'string',minLength:3,maxLength:3500}],
    description:'Use this project only. True for cwd or absolute project directory. Python chooses .venv or the only venv, env or .runtime/python. Preserve selection.launch.interpreter. JS/TS node_modules, PowerShell Modules. Inspect with op help and inputs.project first. Omit for shared Native environment.'};
  Object.assign(properties,{session_id:sessionField,...transferFields,values:valuesField,...sourceFields});
  properties.interpreter = {...python.interpreter};
  properties.args = {...bun.args, description: 'Literal argv, one entry per argument. Inline: sys.argv[1:] (Python), process.argv.slice(1) (Bun or separate Node modules in isolated or detached mode). Scripts: script_path with args. For inline PowerShell use inputs instead.'};
  if (properties.output_format) properties.output_format = {...properties.output_format, description:
    properties.output_format.description + ' Node script files also return job_id and streams.'};
  properties.yield_after_ms = {...bun.yield_after_ms, description: 'For workers, script files, separate Node modules and extended languages including MATLAB and Octave. ' + bun.yield_after_ms.description + ' For Node REPL use Code Mode yield_time_ms.'};
  properties.source_type = {...bun.source_type, description: 'Set typescript for inline TypeScript with language bun. Defaults to javascript.'};
  const wait = languageTools.find(item => item.name === 'exec_wait')?.inputSchema?.properties;
  const page = languageTools.find(item => item.name === 'exec_output')?.inputSchema?.properties;
  if (wait && page) {
    properties.job_id = {...wait.job_id, description:'Observe an existing Native UUID in this chat. Omit code and launch options. Only wait if state is running. Set stream to read original bytes.'};
    properties.wait_ms = {...wait.wait_ms, description:'Wait on job_id or job_ids for 0–15000 ms. Zero reads status. Omit for a stream read.'};
    if(wait.wait_total_ms)properties.wait_total_ms={...wait.wait_total_ms};
    if(languageTools.some(item=>item.name==='exec_job'&&item.inputSchema?.properties?.action?.enum?.includes('cancel')))
      properties.action={type:'string',enum:['cancel'],description:'Cancel one job_id only when requested. Optional wait_ms. Never mix with code, stream, wait_total_ms or job_ids.'};
    Object.assign(properties,jobGroupFields(wait.job_id));
    properties.stream = {...page.stream};
    properties.offset = {...page.offset, description:'Only with job_id and stream. Byte offset from zero.'};
    properties.limit_bytes = {...page.limit_bytes};
    properties.tail_bytes = {...page.tail_bytes};
    properties.preview = {...page.preview, description:'Only with job_id and stream. False skips the page preview. Omit on launch.'};
  }
  const nodeDetails = (tool.description ?? '').replace(/^Execute JavaScript in a persistent `node_repl` with top-level await\. /, 'Top-level await is supported. ');
  tool.description = [
    nativeInstructions,
    'SQL, C, C++, C#, Rust, R, Julia, MATLAB, Octave, Lua и WAT → op doctor с inputs.languages, затем language и code или script_path. Для .m уточни matlab либо octave.',
    'Never wrap interpreters in JS. rg.exe и Git → execFile, shell:false. Окружение .venv, .runtime/python, node_modules → project и interpreter из selection.launch.',
    'Node REPL → project вместо cwd. Для process и cwd → mode:"isolated", console.log. session_id, 300 idle seconds. Restart warning → проверь исход до повтора. Фон → yield_after_ms. mode: detached для Node, Bun, Python, PowerShell.',
    'В session inputs:{rows} → nativeValues.rows (JS/TS), native_values["rows"] (Python), $NativeValues.rows (PS). Обмен → save_as, load_values.',
    'Храни structuredContent.source_revision.ref. Вместо load + replace передай edit:{ref,changes:[{start:2,expected:"…",text:"…"}]}. Строки от 1. Правка уже запущена, обнови ref. Нет ссылки → edit:{action:"history"}. Новые inputs → edit:{ref,action:"rerun"}. Без повтора → edit:{ref,action:"export"},save_source:"путь".',
    ...(wait && page ? ['Report по умолчанию. Code Mode → raw. running → job_id для результата, job_ids для статусов без текста. До 15 с → wait_ms. Дольше → wait_total_ms до 300000 вместо опроса. Чтение → job_id, stream, offset.'] : []),
    'Node.js only: the homeDir field can be null; use node:os homedir() for the Windows user home. ' + nodeDetails,
  ].join(' ');
  return languages;
}

// An observation can never start code. The original handler validates all
// arguments, including mixed or incomplete requests, under the same authority.
export function inlineJobOperation(args) {
  if (!args || typeof args !== 'object' || Array.isArray(args) || Object.hasOwn(args,'values')) return;
  if (args.action==='cancel') return 'exec_job';
  if (['stream','offset','preview','limit_bytes','tail_bytes'].some(key=>Object.hasOwn(args,key))) return 'exec_output';
  if (['job_id','wait_ms','wait_total_ms','job_ids','wait_for'].some(key=>Object.hasOwn(args,key))) return 'exec_wait';
}

export function inlineLanguageInvocation(message) {
  const params = message.params;
  const payload = params?.arguments;
  if (message.method !== 'tools/call' || message.id === undefined || params?.name !== 'js' || !payload || Array.isArray(payload)) return;
  const followUp = inlineJobOperation(payload);
  if (Object.hasOwn(payload,'values')) return {values:true};
  if (followUp) return {call:{...message, params:{...params, name:followUp}}};
  if(payload.language==='auto')return {error:'Укажите язык явно. Не удалось однозначно выбрать среду до запуска.'};
  const detected = nativeScriptLanguage(payload.script_path);
  const {language = detected, ...args} = payload;
  if (detected === 'node' && !Object.hasOwn(payload, 'language')) {
    if (Object.hasOwn(payload, 'code')) return {error:'Передайте либо исходный код в code, либо путь к скрипту в script_path.'};
    return {runScript:true};
  }
  const optionNames = ['mode', 'args', 'source_type', 'interpreter', 'cwd'];
  if (!Object.hasOwn(payload, 'language') && !detected) {
    if (Object.hasOwn(payload, 'script_path'))
      return {error:'Расширение скрипта не определяет среду.'};
    if (typeof payload.code === 'string' && ['detached','isolated'].includes(payload.mode)) return {runScript:true};
    if (payload.mode === 'session') delete payload.mode; // The stock REPL already owns this default.
    if (Object.hasOwn(payload, 'yield_after_ms'))
      return {error:'Для фонового Node.js задайте yield_time_ms в ячейке Code Mode и дождитесь её через functions.wait. Параметр yield_after_ms передаётся с language для Python, PowerShell или Bun.'};
    if (Object.hasOwn(payload,'cwd')&&typeof payload.code==='string')
      return {error:'Запуск не начат. Для импорта в Node REPL укажите project с абсолютным путём вместо cwd. Для смены рабочей папки передайте mode:"isolated", cwd и console.log вместо nodeRepl.write.'};
    if (optionNames.some(name => Object.hasOwn(payload, name)))
      return {error:'Параметры среды требуют language. Для Node.js передайте JavaScript в code.'};
    if (typeof payload.code !== 'string') return {error:'Передайте JavaScript в code.'};
    return;
  }
  if (nodeAliases.includes(language)) return {error:'Для Node.js передайте JavaScript в code либо путь к .js, .mjs или .cjs. Для TypeScript выберите language:"bun" и source_type:"typescript".'};
  if (!languages.includes(language)) return {error:'Выберите поддерживаемую среду в language. Для Node.js подойдёт node или вызов без language.'};
  if (Object.hasOwn(args, 'code') === Object.hasOwn(args, 'script_path'))
    return {error:'Передайте либо исходный код в code, либо путь к скрипту в script_path.'};
  if (language === 'bun' && detected === 'bun' && args.source_type === undefined) args.source_type = 'typescript';
  return {call:{...message, params:{...params, name:language, arguments:args}}};
}
