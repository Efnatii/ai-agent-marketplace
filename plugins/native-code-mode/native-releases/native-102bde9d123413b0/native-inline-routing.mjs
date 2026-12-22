// Route inline source by language through the shared tool.
// The original request metadata and each runtime's own validation are retained.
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
  properties.code = {...properties.code, description: [
    'Launch only. Omit job_id, wait_ms, stream, offset and preview. For UTF-8 files in Windows PowerShell use [Console]::Write((Get-Content -LiteralPath $path -Raw -Encoding UTF8)).',
    `Inline source limits in UTF-16 code units: Python ${python.code.maxLength}, PowerShell ${powershell.code.maxLength}, Bun ${bun.code.maxLength}.`,
  ].join(' ')};
  properties.language = {
    type: 'string', enum: [...languages],
    description: languageChoice,
  };
  properties.script_path = {...bun.script_path, description:'Run an existing script in a fresh process under the chat sandbox. Node.js runs .js, .mjs and .cjs. Python runs .py/.pyw, PowerShell runs .ps1, and Bun runs TypeScript files. Set language: bun to run a JavaScript file with Bun.'};
  if (properties.title) properties.title = {...properties.title, description:'Give each call, including waits and reads, a short action and target in the user’s language (up to 80 characters). The App uses title for the collapsed row.'};
  properties.mode = {...bun.mode, description: 'For inline Python, PowerShell or Bun, the default is session only if both cwd and interpreter are omitted. With either option, explicitly set mode: session on every call to reuse variables. Use isolated for a fresh process. Script files always run separately.'};
  properties.cwd = {...bun.cwd};
  properties.interpreter = {...python.interpreter, description: 'For Python files or inline Python. ' + python.interpreter.description};
  properties.args = {...bun.args, description: 'Literal arguments for a script file or for inline Python or Bun. Omit for inline PowerShell.'};
  if (properties.output_format) properties.output_format = {...properties.output_format, description:
    properties.output_format.description + ' Node script files also return job_id and streams.'};
  properties.yield_after_ms = {...bun.yield_after_ms, description: 'For script files or Python, PowerShell and Bun cells. ' + bun.yield_after_ms.description + ' For a Node.js REPL cell, set yield_time_ms on the enclosing Code Mode cell and wait on its cell ID.'};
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
    'Use code for inline, script_path for existing files, interpreter for project Python. Preserve state with mode: session when specifying cwd or interpreter.',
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
