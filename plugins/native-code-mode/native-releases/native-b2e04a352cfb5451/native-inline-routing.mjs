// Route inline source by language through the shared tool.
// The original request metadata and each runtime's own validation are retained.
const revisionName = {type:'string',minLength:1,maxLength:64,pattern:'^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,63}$'};
export const sourceNamePattern = new RegExp(revisionName.pattern,'u');
export const sourceLine = {type:'integer',minimum:1,maximum:1048577};
export const sourceActions = ['apply','rerun','fork','rollback','history','show'];
export const sourceFields = {
  code_ref:{...revisionName,description:'Optional unique name for this inline source revision. Immutable within this chat and profile. Distinct from a saved value.'},
  edit:{type:'object',additionalProperties:false,description:'Use an earlier Native source instead of code. edit:{ref:"calc",changes:[{start:3,end:5,text:"print(42)"}]}. All line numbers are 1-based, inclusive, before editing. No implicit retry. history lists references including failed cells.',
    properties:{
      action:{type:'string',enum:sourceActions,description:'apply (default) patches the latest version on this branch. rerun runs unchanged. fork from any version. rollback restores a previous source, not variable state or effects. history and show do not execute.'},
      ref:{...revisionName,description:'Exact code_ref or generated reference. Omit only for history across the chat.'},
      changes:{type:'array',minItems:1,maxItems:128,items:{type:'object',additionalProperties:false,required:['start','text'],properties:{
        start:{...sourceLine,description:'First original line, 1-based.'},
        end:{...sourceLine,minimum:0,description:'Last original line inclusive. Omit for one line. start-1 inserts before start.'},
        text:{type:['string','null'],description:'Replacement source, with newlines for multiple rows. null removes the range. Empty string gives a blank line.'},
      }}},
      to:{...revisionName,description:'Ancestor on rollback. Defaults to the parent.'},
      run:{type:'boolean',description:'apply runs by default. fork and rollback only save a version unless run:true. Rerun always executes.'},
      start:sourceLine,end:sourceLine,
      before:{type:'integer',minimum:1,maximum:Number.MAX_SAFE_INTEGER,description:'History cursor from the preceding page.'},
    }},
};
const flat = /^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,47}$/;
const key = {type:'string',minLength:1,maxLength:48,pattern:flat.source};
export const validValueName = name => typeof name==='string' && flat.test(name);
export const sessionField = {...key, description:'Stable chat-local session name. Inline defaults to main. Use different names or auto for independent parallel work. Concurrent files reuse available workers unless pinned. Reuse the exact returned session_id to access its variables. Not for isolated or detached jobs.'};
export const transferFields={
  save_as:{...key,description:'Publish one typed value to this chat on success only. If state is running, wait with the returned job_id and wait_ms (up to 15000) until completed. Check transfer.saved before consuming. Call nativeSend(value) in Node/Bun, native_send(value) in Python or assign $NativeExport in PowerShell. Name must be new unless if_version matches. The data stays outside stdout and survives a kernel restart while connected.'},
  load_values:{type:'array',items:key,minItems:1,maxItems:16,uniqueItems:true,description:'Load named snapshots from the same chat and permissions. Read nativeValues in Node/Bun, native_values in Python, $NativeValues in PowerShell. Session mode only.'},
  if_version:{type:'integer',minimum:0,maximum:Number.MAX_SAFE_INTEGER,description:'Expected version for save_as. Zero creates a new name. Existing values require their current version.'},
};
export const valuesField={type:'string',enum:['list','drop'],description:'List saved names, sizes and versions only, or drop one by save_as and if_version. No code or other launch options.'};
export function nameForSession(args,{reset=false}={}) {
  const id=args.session_id;
  if (id!==undefined&&(!validValueName(id)||reset&&id==='auto'))throw Error('Укажите точное имя сеанса длиной до 48 символов.');
  if (['isolated','detached'].includes(args.mode) && (id!==undefined||args.save_as!==undefined||args.load_values!==undefined||args.if_version!==undefined))
    throw Error('Имена сеансов и обмен значениями доступны в режиме session. Код не выполнялся.');
  return id ?? 'main';
}
const languages = Object.freeze(['python', 'powershell', 'bun']);
export const nativeDisplayTitle = 'Native';
const stockInstructions = 'Use `js` for `node_repl` execution with persistent, redeclarable top-level bindings, `js_reset` to clear bindings, and `js_add_node_module_dir` to add package directories.';
const languageChoice = 'Omit language for Node.js. Set language to python, powershell, or bun for other inline code. For inline TypeScript in Bun, also set source_type to typescript. A script file selects the runtime by its extension unless language is set.';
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
  'Run local code with Native Node.js, Native Python, Native PowerShell, or Native Bun TypeScript and JavaScript.',
  languageChoice,
  'Pass the original source or script path to Native. In Code Mode, JavaScript coordinates calls and Native runs the supplied source.',
].join(' ');

export function inlineServerInstructions(instructions, languageTools) {
  if (!languages.every(name => languageTools.some(tool => tool.name === name))) return instructions;
  // Codex includes the server instructions in every tool's search entry.
  // Runtime names belong to js, so a language query finds execution first.
  return instructions.replace(stockInstructions, '').trim();
}

export function addInlineLanguageOptions(tool, languageTools) {
  const properties = tool?.inputSchema?.properties;
  if (!properties?.code) return;
  const definitions = languages.map(name => languageTools.find(item => item.name === name)?.inputSchema?.properties);
  if (definitions.some(item => !item)) return;
  const [python, powershell, bun] = definitions;
  tool.inputSchema.required = (tool.inputSchema.required ?? []).filter(name => name !== 'code');
  properties.show_error = {type:'boolean', enum:[true], description:
    'Read the first failed batch into an empty Native panel. In the same Code Mode cell, after all branches settle, if all failed call js once with only title and show_error:true. Keep the original failure. Never re-executes code.'};
  properties.code = {...properties.code, description: [
    'Launch only. Omit job_id, wait_ms, stream, offset and preview. For UTF-8 files in Windows PowerShell use [Console]::Write((Get-Content -LiteralPath $path -Raw -Encoding UTF8)).',
    `Inline source limits in UTF-16 code units: Python ${python.code.maxLength}, PowerShell ${powershell.code.maxLength}, Bun ${bun.code.maxLength}.`,
  ].join(' ')};
  properties.language = {
    type: 'string', enum: [...languages],
    description: languageChoice,
  };
  properties.script_path = {...bun.script_path, description:'Run a file in its chat session. Node.js files (.js, .mjs, .cjs) use a separate worker from inline JS. Python runs .py/.pyw, PowerShell runs .ps1, and Bun runs TypeScript. Set language: bun for a JS file in Bun. Choose isolated for a standalone CLI entry point.'};
  if (properties.title) properties.title = {...properties.title, description:'Give each call, including waits and reads, a short action and target in the user’s language (up to 80 characters). The App uses title for the collapsed row.'};
  properties.mode = {...bun.mode, description: bun.mode.description + ' Default inline Node.js uses the stock REPL. Explicit detached or isolated inline JavaScript runs a separate Node.js ES module with console.log, without nodeRepl.'};
  properties.cwd = {...bun.cwd};
  Object.assign(properties,{session_id:sessionField,...transferFields,values:valuesField,...sourceFields});
  properties.interpreter = {...python.interpreter, description: 'For Python files or inline Python. ' + python.interpreter.description};
  properties.args = {...bun.args, description: 'Literal arguments for a script file or for inline Python, Bun and separate Node modules. Omit for inline PowerShell and the stock Node REPL.'};
  if (properties.output_format) properties.output_format = {...properties.output_format, description:
    properties.output_format.description + ' Node script files also return job_id and streams.'};
  properties.yield_after_ms = {...bun.yield_after_ms, description: 'For script files, separate Node modules or Python, PowerShell and Bun cells. ' + bun.yield_after_ms.description + ' For a Node.js REPL cell, set yield_time_ms on the enclosing Code Mode cell and wait on its cell ID.'};
  properties.source_type = {...bun.source_type, description: 'Bun source language. Defaults to JavaScript.'};
  const wait = languageTools.find(item => item.name === 'exec_wait')?.inputSchema?.properties;
  const page = languageTools.find(item => item.name === 'exec_output')?.inputSchema?.properties;
  if (wait && page) {
    properties.job_id = {...wait.job_id, description:'Observe an existing Native UUID in this chat. Omit code and launch options. Only wait if state is running. Set stream to read original bytes.'};
    properties.wait_ms = {...wait.wait_ms, description:'Wait on job_id for 0–15000 ms. Zero reads status. Omit for a stream read.'};
    properties.stream = {...page.stream};
    properties.offset = {...page.offset, description:'Only with job_id and stream. Byte offset from zero.'};
    properties.preview = {...page.preview, description:'Only with job_id and stream. False skips the page preview. Omit on launch.'};
  }
  const nodeDetails = (tool.description ?? '').replace(/^Execute JavaScript in a persistent `node_repl` with top-level await\. /, 'Top-level await is supported. ');
  tool.description = [
    nativeInstructions,
    'PowerShell runs Windows cmdlets such as Get-ChildItem, Get-Item, Get-Content, Get-FileHash, Get-Process, Get-Service, and Where-Object. Командлеты Windows для чтения файлов и папок, свойств и дат изменения, процессов и служб.',
    'Use language directly, never wrap interpreters in Node.js. For rg.exe (ripgrep) or Git use Node.js node:child_process execFile or spawn.',
    'Поиск по локальным файлам через rg (ripgrep) выполняй в Native Node.js.',
    'Pass rg an explicit path e.g. ["-n", "--", pattern, "."] to avoid waiting for stdin.',
    'Use code for inline, script_path for files, interpreter for project Python. Chat sessions close after 300 idle seconds. After a restart, check the warning before reusing state. Use mode: detached for managed jobs.',
    'For parallel calls of the same language use different session_id names or auto. Pin the same name to reuse variables. To transfer typed data between languages use save_as and load_values.',
    'Inline code is versioned even on failure. For a correction pass edit with ref and changes instead of generating the whole code. Rows start at 1, end inclusive. edit:{action:"history"} finds recent refs without code. Check prior effects before any run.',
    ...(wait && page ? ['For Code Mode analysis use raw. Return selected fields only. Call js again with job_id, title and either wait_ms or stream. Never rerun to get output.'] : []),
    'Node.js only: the homeDir field can be null; use node:os homedir() for the Windows user home. ' + nodeDetails,
  ].join(' ');
  return languages;
}

// An observation can never start code. The original handler validates all
// arguments, including mixed or incomplete requests, under the same authority.
export function inlineJobOperation(args) {
  if (!args || typeof args !== 'object' || Array.isArray(args)) return;
  if (Object.hasOwn(args, 'stream') || Object.hasOwn(args, 'offset') || Object.hasOwn(args, 'preview')) return 'exec_output';
  if (Object.hasOwn(args, 'job_id') || Object.hasOwn(args, 'wait_ms')) return 'exec_wait';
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
  if (!languages.includes(language)) return {error:'language должен быть python, powershell или bun. Для Node.js опустите language.'};
  if (Object.hasOwn(args, 'code') === Object.hasOwn(args, 'script_path'))
    return {error:'Передайте либо исходный код в code, либо путь к скрипту в script_path.'};
  if (language === 'bun' && detected === 'bun' && args.source_type === undefined) args.source_type = 'typescript';
  return {call:{...message, params:{...params, name:language, arguments:args}}};
}
