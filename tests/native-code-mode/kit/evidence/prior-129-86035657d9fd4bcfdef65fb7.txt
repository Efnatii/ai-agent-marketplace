// Route inline source by language through the shared tool.
// The original request metadata and each runtime's own validation are retained.
const revisionName = {type:'string',minLength:1,maxLength:64,pattern:'^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,63}$'};
export const sourceNamePattern = new RegExp(revisionName.pattern,'u');
export const sourceLine = {type:'integer',minimum:1,maximum:1048577};
export const sourceActions = ['apply','rerun','fork','rollback','history','show','find','diff'];
export const sourceFields = {
  code_ref:{...revisionName,description:'Optional unique name for this inline source revision. Immutable within this chat and profile. Distinct from a saved value.'},
  edit:{type:'object',additionalProperties:false,description:'Use an earlier Native source instead of code. edit:{ref:"calc",changes:[{start:3,end:5,text:"print(42)"}]}. All line numbers are 1-based, inclusive, before editing. No implicit retry. history lists references including failed cells.',
    properties:{
      action:{type:'string',enum:sourceActions,description:'apply (default) patches the latest version on this branch. rerun runs unchanged. fork from any version. rollback restores a previous source, not variable state or effects. history, show, find (literal lines) and diff (parent changes) never execute.'},
      ref:{...revisionName,description:'Exact code_ref or generated reference. Omit only for history across the chat.'},
      changes:{type:'array',minItems:1,maxItems:128,items:{type:'object',additionalProperties:false,required:['start','text'],properties:{
        start:{...sourceLine,description:'First original line, 1-based.'},
        end:{...sourceLine,minimum:0,description:'Last original line inclusive. Omit for one line. start-1 inserts before start.'},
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
    description:'Per-call JSON parameters, also with edit.rerun. Session only. Read nativeValues (Node/Bun), native_values (Python), $NativeValues (PowerShell). Not saved in revisions.'},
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
  if (['isolated','detached'].includes(args.mode) && (id!==undefined || Object.keys(transferFields).some(k=>Object.hasOwn(args,k))))
    throw Error('Имена сеансов и обмен значениями доступны в режиме session. Код не выполнялся.');
  return id ?? 'main';
}
const languages = Object.freeze(['python', 'powershell', 'bun']);
const nodeAliases = Object.freeze(['node', 'js', 'javascript']);

// Explicit Node spelling is equivalent to the original implicit REPL. Keep
// metadata, policy, source and session intact. Never coerce data operations,
// edits, mixed requests or a script for a different runtime into JavaScript.
export function normalizeNodeInvocation(message) {
  const params = message?.params, a = params?.arguments;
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
export const nativeDisplayTitle = 'Native';
const stockInstructions = 'Use `js` for `node_repl` execution with persistent, redeclarable top-level bindings, `js_reset` to clear bindings, and `js_add_node_module_dir` to add package directories.';
const languageChoice = 'PowerShell cmdlet → language:"powershell" even for a single command. Python → language:"python". TypeScript → language:"bun",source_type:"typescript". Node.js → language:"node" or omit.';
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
  'Native (native_js.js) runs local code. Start every call with title in the user’s language, e.g. {title:"Проверить каталог",script_path:"verify_catalog.py"}.',
  languageChoice,
  'Файл .py/.ps1/.ts → script_path + args без code. Ячейка → code дословно. Правка файла → apply_patch. Сервис → service MCP. Пакет → Code Mode, Promise.allSettled, проверка, зависимый запрос.',
  'Библиотеки: catalog:{query:"OCR"} без op. Время вызовов: op:"profile" без code и inputs. Знаешь op — сразу op и inputs. Иначе op help с inputs.query.',
  'Локальные документы PDF, DOCX, Excel, OCR: извлечь текст страницы document.read, сравнить редакции document.diff, проверить извлечение document.verify.',
  'Таблицы CSV, XLSX: сравнить по ключу table.diff, проверить полноту, единицы и дубли table.check, страница сохранённой таблицы по ref — op table.page (start, limit), SQL query. Сверить ведомость engineering.check. Итоги calc.total, пересчёт calc.update.',
  'Проект: поиск в индексе index.search, первоисточник index.source, связи index.impact. Найти рецепт recipe.search, шаги recipe.plan, продолжить recipe.resume. Загрузить контрольную точку checkpoint.get.',
  'Данные: происхождение object.trace, байты object.page, снимок snapshot.save и snapshot.load.',
].join(' ');

export function inlineServerInstructions(instructions, languageTools) {
  if (!languages.every(name => languageTools.some(tool => tool.name === name))) return instructions;
  // Codex includes the server instructions in every tool's search entry.
  // Runtime names belong to js, so a language query finds execution first.
  return instructions.replace(stockInstructions, '').trim();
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
    'After all branches fail in an empty panel call js once in the same Code Mode cell with only title and show_error:true. Reads the error without rerunning.'};
  properties.code = {...properties.code, description: [
    'Inline source verbatim. Never with script_path, wait or stream. For text in PowerShell use Get-Content -LiteralPath $path -Raw -Encoding UTF8.',
    `Inline source limits in UTF-16 code units: Python ${python.code.maxLength}, PowerShell ${powershell.code.maxLength}, Bun ${bun.code.maxLength}.`,
  ].join(' ')};
  properties.language = {
    type: 'string', enum: [...languages,...nodeAliases,...extraLanguages],
    description: 'PowerShell cmdlet: powershell. Python: python. TypeScript: bun + source_type typescript. Node.js: node (default, also js or javascript). Omit for script_path.',
  };
  properties.script_path = {...bun.script_path, description:'Run a file in this chat session directly. Pass args, omit code. .py/.pyw → Python, .ps1 → PowerShell, .ts → Bun. .js/.mjs/.cjs use a separate worker for Node or set language bun.'};
  properties.op={type:'string',maxLength:48,description:'Omit inputs when empty. profile: past call times and resource usage. help: {query:"задача"} finds actions, {topic:"table"} lists the topic, {action:"table.diff"} returns fields. Also view, kit (Code Mode), api, doctor.'};
  properties.catalog={type:'object',additionalProperties:false,description:'Only catalog, title and output_format. Search installed packages, OCR, CAD, docs, Excel, etc. In raw read items (query) or results[].items (queries). No code runs.',properties:{
    query:{type:'string',maxLength:100},
    queries:{type:'array',minItems:1,maxItems:12,items:{type:'string',minLength:1,maxLength:100},
      description:'Instead of query. Find several packages/tasks in a single scan. results[] follows query order. limit per query, 20 total.'},
    language:{type:'string',enum:['python','node','bun','powershell','program']},
    limit:{type:'integer',minimum:1,maximum:20,description:'Default 6 for query, up to 3 per query in a batch.'},offset:{type:'integer',minimum:0,maximum:100000},
    manager:{type:'boolean',description:'Include checked packages.mjs path for an explicit install request.'}
  }};
  properties.title = {type:'string',maxLength:80,...properties.title,minLength:1,pattern:'\\S',
    description:'Short action and target in the user’s language for every call, including waits and reads (80 chars). Use a distinct title for each parallel branch, also in raw.'};
  properties.mode = {...bun.mode, description: bun.mode.description + ' Isolated/detached JS uses an ES module with console.log, without nodeRepl.'};
  properties.cwd = {...bun.cwd};
  Object.assign(properties,{session_id:sessionField,...transferFields,values:valuesField,...sourceFields});
  properties.interpreter = {...python.interpreter};
  properties.args = {...bun.args, description: 'One literal per argument for script_path, inline Python, Bun or separate Node modules.'};
  if (properties.output_format) properties.output_format = {...properties.output_format, description:
    properties.output_format.description + ' Node script files also return job_id and streams.'};
  properties.yield_after_ms = {...bun.yield_after_ms, description: 'For script files, separate Node modules or Python/PowerShell/Bun. ' + bun.yield_after_ms.description + ' For Node REPL use Code Mode yield_time_ms.'};
  properties.source_type = {...bun.source_type, description: 'Set typescript for inline TypeScript with language bun. Defaults to javascript.'};
  const wait = languageTools.find(item => item.name === 'exec_wait')?.inputSchema?.properties;
  const page = languageTools.find(item => item.name === 'exec_output')?.inputSchema?.properties;
  if (wait && page) {
    properties.job_id = {...wait.job_id, description:'Observe an existing Native UUID in this chat. Omit code and launch options. Only wait if state is running. Set stream to read original bytes.'};
    properties.wait_ms = {...wait.wait_ms, description:'Wait on job_id or job_ids for 0–15000 ms. Zero reads status. Omit for a stream read.'};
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
    'SQL: language sql + inputs.tables. C#: csharp. Проверить доступные среды и интерпретаторы: op doctor.',
    'Командлеты Windows и файлы — Get-ChildItem, Get-Item, Get-Content, Get-FileHash, Get-Process, Get-Service, Where-Object.',
    'Never wrap interpreters in JS. Поиск через rg.exe (ripgrep) и работа с Git из Node.js через execFile или spawn с shell:false. Give rg a path ["-n","--",pattern,"."].',
    'Use interpreter for project Python. Sessions expire after 300 idle seconds. Check restart warning. Use mode: detached for supervised jobs.',
    'Reuse session_id, parallelize with auto or different names. Между языками: inputs, сохранить save_as или values:put, читать load_values, load_versions. Срез переменной по имени и версии: load_parts.',
    'edit.ref — только для сохранённой ячейки, changes с номерами строк от 1 включительно. action history доступна и после ошибки. Перед повтором проверь последствия.',
    ...(wait && page ? ['Report by default. Code Mode: raw, return selected fields. Дождаться одной фоновой задачи: job_id + wait_ms, нескольких: job_ids (wait_for). Дочитать: job_id + stream + offset. Never relaunch.'] : []),
    'Node.js only: the homeDir field can be null; use node:os homedir() for the Windows user home. ' + nodeDetails,
  ].join(' ');
  return languages;
}

// An observation can never start code. The original handler validates all
// arguments, including mixed or incomplete requests, under the same authority.
export function inlineJobOperation(args) {
  if (!args || typeof args !== 'object' || Array.isArray(args) || Object.hasOwn(args,'values')) return;
  if (['stream','offset','preview','limit_bytes','tail_bytes'].some(key=>Object.hasOwn(args,key))) return 'exec_output';
  if (['job_id','wait_ms','job_ids','wait_for'].some(key=>Object.hasOwn(args,key))) return 'exec_wait';
}

export function inlineLanguageInvocation(message) {
  const params = message.params;
  const payload = params?.arguments;
  if (message.method !== 'tools/call' || message.id === undefined || params?.name !== 'js' || !payload || Array.isArray(payload)) return;
  const followUp = inlineJobOperation(payload);
  if (Object.hasOwn(payload,'values')) return {values:true};
  if (followUp) return {call:{...message, params:{...params, name:followUp}}};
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
