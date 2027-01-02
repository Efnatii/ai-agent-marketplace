import { execFile, spawn } from 'node:child_process';
import { createHash, randomBytes, randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { Script } from 'node:vm';
import { nativeHelper } from './native-package-layout.mjs';
const bundledSupervisor = fileURLToPath(new URL('./native-process-job.exe', import.meta.url));
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { createStreamStore } from './native-stream-store.mjs';
import {observeJobs,waitForJobs} from './native-job-observation.mjs';
import { stripVTControlCharacters } from 'node:util';
import { deflateRawSync } from 'node:zlib';
import {createValueStore,describeTransfer} from './native-shared-values.mjs';
import {jobGroupFields,transferFields,sessionField,nameForSession} from './native-inline-routing.mjs';
import { decodeOutputPage, hasWideReportLine, isPlainReportLog, languageSessionScope, outputPagePreview, outputPageRange, pagePreviewField, previewLiteralText, previewReportText, reportScope, reportScopeFailure, reportTailPreview, stderrTailPreview } from './native-repl-card-budget.mjs';
import { codeBlock, formatResultText, hasPowerShellDiagnostic, nativeOutputFormat, powershellDiagnosticText, powershellErrorExcerpt, rawReportPreview, readableRawText, reportTextPreview, resultLanguageField, structuredPreviewMaxBytes } from './native-repl-presentation.mjs';
import { reportCodeFence, attachJobOutputView, attachRawResultView, attachRawView, attachReadPageView, attachReportView, descriptiveTitle, outputLanguage } from './native-raw-view.mjs';
import { createLanguageSessions, sessionPathKey, CONNECTION_CAPACITY, recoveryNotice } from './native-language-sessions.mjs';
import {environmentRoot,projectModulePath} from './native-project.mjs';
import { observePowerShellSession } from './native-powershell-session-receipt.mjs';
import { ARCHIVE_MAX_BYTES, JOB_ARCHIVE_LIFETIME, JOB_ARCHIVE_READ_BYTES, JOB_OUTPUT_PAGE } from './native-retained-output.mjs';

const HOUR = 3_600_000;
const MAX_JOBS = CONNECTION_CAPACITY;
const INLINE_JOB_RECEIPT_BYTES = 1024;
const INLINE_BYTES = 12_000;
const PAGE_BYTES = JOB_OUTPUT_PAGE; // Nested base64 and metadata fit below the 64 KiB MCP preview cap.
const JOB_CARD_PAGE_BYTES = JOB_ARCHIVE_READ_BYTES; // App-only metadata bypasses the MCP text preview cap.
const MAX_SOURCE = 6000;
const MAX_PYTHON_SOURCE = 12_000;
const WAIT_DEFAULT = 1200;
const WAIT_MAX = 15000;
const languages = ['python', 'powershell', 'bun'];
const REASONS = { cancelled: 'Запуск отменён.', timeout: 'Время выполнения истекло.' };
const STOP_REQUEST = { cancelled: 'Запрошена отмена.', timeout: 'Запрошена остановка по таймауту.' };
const OUTPUT_UNAVAILABLE = 'Исходный вывод недоступен после переподключения.';
const TERMINAL_STATUS = {
  ...REASONS,
  completed: 'Запуск завершился.',
  no_matches: 'Совпадений нет.',
  failed: 'Запуск завершился с ошибкой.',
  error: 'При выполнении произошла ошибка.',
};
const titles = { js: 'Ячейка JavaScript в Node.js', rg: 'Поиск по файлам', python: 'Native Python', powershell: 'Native PowerShell', bun: 'Native Bun', program: 'Запустить программу' };
const runtimeTitles = {js:'Node.js', python:'Python', powershell:'PowerShell', bun:'Bun'};
const jobActionTitles = {wait:'Дождаться запуска', status:'Проверить состояние запуска', cancel:'Остановить запуск'};
const jobActionLabels = {wait:'Ожидание', status:'Статус', cancel:'Отмена'};

// Only called with a job returned by getJob for the current thread and profile.
function followUpLabel(job, action) {
  const source = descriptiveTitle(job.title)?.replace(/\s+/gu, ' ');
  if (!source) return action;
  return (action + ' · ' + source).slice(0, 300).replace(/[\uD800-\uDBFF]$/, '');
}

export function executionTitle(name, {title, script_path, source_type, action, code, wait_ms} = {}) {
  const description = descriptiveTitle(title);
  if (description) return description;
  if (name === 'exec_wait') return wait_ms === 0 ? jobActionTitles.status : jobActionTitles.wait;
  if (name === 'exec_job') return jobActionTitles[action];
  if (!Object.hasOwn(runtimeTitles, name) || (name === 'js' && script_path === undefined)) return titles[name];
  const runtime = runtimeTitles[name];
  if (typeof script_path === 'string') {
    const filename = path.win32.basename(script_path).replace(/\p{C}/gu, '·').slice(0, 120);
    if (filename) return 'Запустить ' + filename + ' в ' + runtime;
  }
  if (name === 'bun') return source_type === 'typescript' ? 'Выполнить TypeScript в Bun' : 'Выполнить JavaScript в Bun';
  if (name === 'powershell' && typeof code === 'string') {
    const cmdlet = /^\s*(Get-Item|Get-ChildItem|Get-Content|Get-FileHash|Get-Process|Get-Service)(?=\s|$)/i.exec(code)?.[1];
    if (cmdlet) return 'Выполнить ' + cmdlet + ' в PowerShell';
  }
  return 'Выполнить код ' + runtime;
}

const text = (description, maxLength = 200) => ({ type: 'string', description, maxLength });
const ms = (description, minimum, maximum) => ({ type: 'integer', minimum, maximum, description });
const pick = (values, description) => ({ type: 'string', enum: values, description });
const argsField = { type: 'array', maxItems: 128, items: text('One literal argument.', 4000) };
const titleField = text('Short task-specific title for the App card.');
const formatField = nativeOutputFormat;
const common = {
  title: titleField, output_format: {...formatField, description:formatField.description + ' A background report has a native-job.json resource link (state and job_id) for exec_wait.'}, result_language: resultLanguageField,
  timeout_ms: ms('Execution deadline in milliseconds. Defaults to 60000, or 3600000 for detached jobs.', 1, 3_600_000),
  yield_after_ms: ms(`Wait before returning job_id, 0–${WAIT_MAX} ms (profile default initially ${WAIT_DEFAULT}). timeout_ms limits total execution.`, 0, WAIT_MAX),
};
const modeField = pick(['session', 'isolated', 'detached'], 'Default session by chat, permissions, language, cwd and interpreter until 300 s idle. Isolated: fresh process. Detached: immediate job_id, supervised children until exit, cancellation, timeout_ms (1h default) or disconnect.');
const sessionOptions = {session_id:sessionField,...transferFields};
const workingDirectoryField = text('Absolute directory under the chat sandbox. Relative script_path is resolved here. Each directory has a separate session.', 4000);
const pythonInterpreter = text('Absolute path to a project or virtual environment python.exe. Sessions are separate per interpreter. Omit for the managed Python environment.', 4000);
const uuidPattern = /^[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}$/;
const jobID = {
  ...text('Native UUID from structuredContent.job_id or native-job.json. Keep it across cells. Do not use cell/session IDs.', 36),
  pattern: uuidPattern.source,
};
const groupFields = jobGroupFields(jobID);
const tool = (name, title, description, properties, required, readOnlyHint = false) => ({
  name, title, description,
  inputSchema: { type: 'object', properties, required, additionalProperties: false },
  annotations: { title, readOnlyHint },
});

export const executionTools = [
  tool('js', titles.js, 'Execute a JavaScript file in its Node.js session or a standalone JavaScript module in an explicitly separate job.', {
    code: text('Node.js in isolated or detached mode. Use await import() for ESM. A leading require() selects CommonJS.', 12000),
    script_path: text('An existing .js, .mjs or .cjs path.', 4000), args: argsField,
    mode: modeField,
    cwd: text('Absolute working directory under the chat sandbox. Relative script_path is resolved here.', 4000), ...sessionOptions, ...common,
  }, []),
  tool('python', titles.python, 'Run inline Python or a .py file. Select interpreter for a project virtual environment and use the returned job ID for long runs. Files and inline calls share a session for this chat, sandbox, folder and interpreter by default.', {
    code: text('Python source to execute.', MAX_PYTHON_SOURCE), script_path: text('An existing Python script, run directly under the chat sandbox.', 4000),
    interpreter: pythonInterpreter, args: argsField, mode: modeField, cwd: workingDirectoryField, ...sessionOptions, ...common,
  }, []),
  tool('powershell', titles.powershell, [
    'Run PowerShell cmdlets inline, including Get-Item, Get-ChildItem, Get-Content and Where-Object.',
    'Командлеты Windows. Свойства файлов и папок, даты изменения, службы, процессы, фильтрация объектов.',
    'Variables, functions and modules persist in this chat and sandbox. Use script_path to run a .ps1 file under the Windows execution policy, or mode isolated for a fresh inline call.',
  ].join(' '), {
    code: text('PowerShell source to execute.', MAX_SOURCE), script_path: text('Path to a .ps1 file; normal execution policy applies.', 4000),
    args: argsField, mode: modeField, cwd: workingDirectoryField, ...sessionOptions, ...common,
  }, []),
  tool('bun', titles.bun, 'Evaluate JavaScript or TypeScript in one persistent Bun context shared by the two languages. The Node js tool is a separate context. Files share the session by default. Use mode isolated for a fresh process. In a session use require() or return a Promise from dynamic import(); use isolated mode for full modules or scripts with top-level await.', {
    code: text('JavaScript or TypeScript source to execute in Bun. For inline code, literal args begin at process.argv[1]; for a script file they begin at index 2.', MAX_SOURCE), script_path: text('An existing JavaScript or TypeScript file.', 4000), source_type: pick(['javascript','typescript'], 'Language of the submitted source.'), args: argsField, mode: modeField, cwd: workingDirectoryField, ...sessionOptions, ...common,
  }, []),
  tool('rg', titles.rg, 'Read-only search with the installed rg.exe. Use content mode (default) to find matching lines and files mode to list matching paths by glob. No shell.', {
    mode: pick(['content','files'], 'Search contents (default) or list paths (rg --files).'),
    pattern: text('Required in content mode; omitted in files mode.', 4000),
    paths: argsField,
    globs: { type: 'array', minItems: 1, maxItems: 32, items: text('One ripgrep glob passed as a literal argument.', 2000) },
    kind: pick(['regex','literal'], 'Search expression or literal text.'),
    case: pick(['match','ignore','smart'], 'Case matching; defaults to match.'),
    max_matches_per_file: ms('Optional maximum matches reported per file.', 1, 100000),
    ...common,
  }, [], true),
  tool('program', titles.program, 'Run rg, git, or a named absolute .exe with an argument array. Pass each argument separately. No shell expansion or terminal session.', {
    executable: text('rg, git, or an absolute .exe path.', 4000), args: argsField, ...common,
  }, ['executable']),
  tool('exec_wait', 'Дождаться запуска', 'Дождаться фонового запуска в этом чате и профиле. Wait or check status by job_id. Read native-job.json for state, exit and streams. Cancel via exec_job.', {
    job_id: jobID,
    wait_ms: ms(`0–${WAIT_MAX} ms, default ${WAIT_DEFAULT}. Zero checks status. For running jobs wait on the same job_id.`, 0, WAIT_MAX),
    wait_total_ms: ms('One cancellable wait for a long job or group, 1–300000 ms, instead of wait_ms. Expiry returns the current state without stopping the job.', 1, 300000),
    output_format: formatField, result_language: resultLanguageField, title: titleField,
  }, ['job_id'], true),
  tool('exec_job', 'Продолжить работу с запуском', 'Cancel a Native background execution from the same chat and permission profile. Отменить фоновый запуск. For waiting or reading its status, use exec_wait. Older clients can still use the wait and status actions here.', {
    job_id: jobID,
    action: pick(['wait', 'status', 'cancel'], 'Requested job action.'),
    wait_ms: ms(`Milliseconds to wait for completion or acknowledge cancellation (0–${WAIT_MAX}, default ${WAIT_DEFAULT}).`, 0, WAIT_MAX),
    output_format: formatField, result_language: resultLanguageField, title: titleField,
  }, ['job_id', 'action']),
  tool('exec_session_reset', 'Сбросить языковой сеанс', 'Reset only a selected interpreter session in this chat and sandbox. Discards bindings and cancels pending work in that session. Other sessions are unaffected. For execution use js.', {
    language: pick([...languages, 'js'], 'Language session to reset. js resets the Node file session. For the inline Node REPL use js_reset. Bun JavaScript and TypeScript share a session.'),
    interpreter: text('For Python only. Absolute path to the python.exe of the project session to reset. Omit to reset managed Python.', 4000),
    cwd: text('Absolute working directory selected when opening the session. Omit for the chat working directory.', 4000),
    session_id:sessionField,
    title: titleField,
  }, ['language']),
  tool('exec_output', 'Прочитать исходный вывод', 'Read exact stdout or stderr by job_id from native-job.json. Each page has {base64, offset, next_offset, bytes, sha256}. Follow next_offset until null.', {
    job_id: jobID,
    stream: pick(['stdout', 'stderr'], 'Only with job_id. Code Mode has no atob, TextDecoder or crypto. For result r: const b=Uint8Array.fromBase64,utf=x=>decodeURIComponent(x.toHex().replace(/../g,"%$&")),p=JSON.parse(utf(b(r.content.find(x=>x.type==="resource_link").uri.split(",")[1]))); Join b(p.base64) bytes up to next_offset=null before utf(all). Use p.sha256. Never print r.'),
    offset: ms('Byte offset, starting at 0.', 0, Number.MAX_SAFE_INTEGER),
    limit_bytes: ms('Maximum bytes at offset. Omit for a full page.', 1, PAGE_BYTES),
    tail_bytes: ms('Read the last bytes. Omit offset and limit_bytes.', 1, PAGE_BYTES),
    output_format: {...formatField, description:'Every format returns the same original bytes. Report and raw include a short readable preview unless disabled. Explicit raw_view opens an interactive preview with its output language. Omit to use the profile setting unless preview is false.'},
    result_language: resultLanguageField,
    title: titleField, preview: pagePreviewField,
  }, ['job_id', 'stream'], true),
];
const allowedNames = new Set(executionTools.map(item => item.name));
const byName = new Map(executionTools.map(item => [item.name, item]));

function validate(name, payload) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) throw Error('Ожидаются именованные параметры вызова.');
  const group = name === 'exec_wait' && (Object.hasOwn(payload,'job_ids') || Object.hasOwn(payload,'wait_for'));
  const { properties, required } = group
    ? {properties:{...groupFields,wait_ms:byName.get(name).inputSchema.properties.wait_ms,
        wait_total_ms:byName.get(name).inputSchema.properties.wait_total_ms,output_format:formatField,
        result_language:resultLanguageField,title:titleField},required:['job_ids']}
    : byName.get(name).inputSchema;
  if (name === 'exec_output' && Object.hasOwn(payload,'tail_bytes') &&
      (Object.hasOwn(payload,'offset') || Object.hasOwn(payload,'limit_bytes'))) {
    throw Error('Для конца потока укажите только tail_bytes без offset и limit_bytes.');
  }
  if ((name === 'exec_output' || name === 'exec_wait') && (Object.hasOwn(payload, 'code') || Object.hasOwn(payload, 'script_path'))) {
    const mixed = ['job_id', 'job_ids', 'wait_for', 'wait_ms', 'wait_total_ms', 'stream', 'offset', 'limit_bytes', 'tail_bytes', 'preview'].filter(k => Object.hasOwn(payload, k));
    if (mixed.length) throw Error('Код не запускался. Для запуска уберите ' + mixed.join(', ') +
      '. Для ожидания или чтения уже запущенного задания передайте job_id без code и script_path.');
  }
  for (const k of required) if (!Object.hasOwn(payload, k)) throw Error('Отсутствует параметр ' + k + '.');
  if (properties.job_id === jobID &&
      (typeof payload.job_id !== 'string' || payload.job_id.length !== jobID.maxLength || !uuidPattern.test(payload.job_id))) {
    throw Error('Передайте UUID из job_id в ответе фонового запуска Native. ID терминального сеанса и ID ячейки Code Mode относятся к другим операциям.');
  }
  for (const [k, v] of Object.entries(payload)) {
    const p = properties[k];
    if (!Object.hasOwn(properties, k)) throw Error('Неизвестный параметр ' + k + '.');
    if (k === 'code' && typeof v === 'string' && v.length > p.maxLength) {
      throw Error(`Длина кода: ${v.length}. Допустимо до ${p.maxLength}. Для более длинного кода укажите путь к существующему скрипту.`);
    }
    if (p.type === 'integer' && (!Number.isSafeInteger(v) || v < p.minimum || v > p.maximum)) {
      if (k === 'wait_ms' && Number.isSafeInteger(v) && v > p.maximum) {
        throw Error(`Один вызов ожидания ограничен ${p.maximum} мс. Повторите ожидание с тем же job_id и wait_ms: ${p.maximum}. ${name==='exec_wait'?'Для длительного ожидания можно передать только wait_total_ms до 300000. ':''}Срок жизни задания задан в timeout_ms исходного запуска.`);
      }
      throw Error(`Параметр ${k} должен быть целым числом от ${p.minimum} до ${p.maximum}.`);
    }
    const validString = (item, spec) => typeof item === 'string' && item.length <= spec.maxLength && !item.includes('\0') && item.isWellFormed();
    if ((p.enum && !p.enum.includes(v)) ||
        (p.type === 'string' && !p.enum && !validString(v, p)) ||
        (p.type === 'array' && (!Array.isArray(v) || v.length < (p.minItems ?? 0) || v.length > p.maxItems || !v.every(item => validString(item, p.items)))) ||
        (p.pattern && !new RegExp(p.pattern).test(v)) ||
        (p.type === 'boolean' && typeof v !== 'boolean')) throw Error('Недопустимое значение параметра ' + k + '.');
  }
  if (name==='exec_wait' && Object.hasOwn(payload,'wait_ms') && Object.hasOwn(payload,'wait_total_ms'))
    throw Error('Выберите один срок ожидания. Для короткого запроса укажите wait_ms, для длинного — wait_total_ms.');
  if (group) {
    const ids = payload.job_ids.map(id=>id.toLowerCase());
    if (!ids.every(id=>uuidPattern.test(id)) || ids.includes(undefined) ||
        new Set(ids).size !== ids.length) throw Error('Укажите от 1 до 32 разных UUID фоновых запусков Native.');
  }
}

export function authority(meta) {
  const scope = reportScope(meta);
  const launcher = meta?.['codex/sandbox-launcher']?.codexExecutable;
  const state = meta?.['codex/sandbox-state'] ?? meta?.['codex/sandbox-state-meta'];
  if (!scope || !path.isAbsolute(launcher)) {
    const reason = scope ? 'Путь к средству запуска Codex должен быть абсолютным.' : reportScopeFailure(meta);
    throw Error('Codex не передал проверенный запуск и профиль чата. ' + reason);
  }
  const cwd = state.sandboxCwd.startsWith('file:') ? fileURLToPath(state.sandboxCwd) : state.sandboxCwd;
  if (!path.isAbsolute(cwd)) throw Error('В профиле Codex не указан абсолютный рабочий каталог.');
  return { scope, sessionScope: languageSessionScope(meta, scope), thread: meta.threadId, launcher, state, cwd };
}

function executionEnvironment() {
  // An MCP process can hold desktop pipes and credentials. Only pass the
  // environment needed to run a local program. No authority comes from argv.
  const inherited = /^(path|systemroot|windir|systemdrive|userprofile|username|homedrive|homepath|localappdata|appdata|temp|tmp|programfiles(?:\(x86\))?|programw6432|programdata|pathext|processor_architecture|number_of_processors|lang|lc_all|codex_home)$/i;
  const env=Object.fromEntries(Object.entries(process.env).filter(([key]) => inherited.test(key)));
  // CPython asks WMI first, then these standard variables. WMI may be
  // unavailable inside a managed profile. Use the OS, never fake CPU flags.
  if (process.platform==='win32' && !Object.keys(env).some(k=>k.toLowerCase()==='processor_architecture' && env[k])) {
    const actual={x86_64:'AMD64',amd64:'AMD64',arm64:'ARM64',aarch64:'ARM64',i386:'x86',i686:'x86',x86:'x86'}[os.machine().toLowerCase()];
    if(actual)env.PROCESSOR_ARCHITECTURE=actual;
  }
  return env;
}

const roots = () => [
  process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs/Python'),
  path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/python'),
].filter(Boolean);

async function firstExecutable(options) {
  for (const candidate of options) {
    if (!candidate) continue;
    try {
      if ((await fs.stat(candidate)).isFile()) return candidate;
    } catch (error) {
      if (!['ENOENT', 'ENOTDIR'].includes(error.code)) throw error;
    }
  }
  throw Error('Установленный исполняемый файл не найден.');
}

async function resolveProgram(name, auth, configured) {
  if (configured[name]) return firstExecutable([configured[name]]);
  if (name === 'rg') return firstExecutable([path.join(path.dirname(auth.launcher), 'rg.exe')]);
  if (name === 'git') return firstExecutable([
    process.env.ProgramFiles && path.join(process.env.ProgramFiles, 'Git/cmd/git.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Programs/Git/cmd/git.exe'),
  ]);
  if (name === 'python') {
    const [user, bundled] = roots().length === 2 ? roots() : [null, ...roots()];
    const versions = user ? await fs.readdir(user).catch(error => {
      if (error.code === 'ENOENT') return [];
      throw error;
    }) : [];
    return firstExecutable([path.join(bundled, 'python.exe'),
      ...versions.filter(item => /^Python\d+$/.test(item)).sort((a, b) => Number(b.slice(6)) - Number(a.slice(6)))
        .map(item => path.join(user, item, 'python.exe'))]);
  }
  if (name === 'powershell') return firstExecutable([
    process.env.SystemRoot && path.join(process.env.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe'),
  ]);
  if (name === 'bun') return firstExecutable([path.join(os.homedir(), '.bun/bin/bun.exe')]);
  throw Error('Неизвестная программа.');
}

const powershellInlineSource = code => '[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)\n' + code;

// A pasted CommonJS import belongs to a fresh process, never to the shared REPL.
// Parse without executing. Keep ESM for static imports, import.meta and top-level
// await. Never retry user code under another loader after a runtime error.
export function inlineNodeType(code) {
  if (!code.includes('require')) return 'module';
  let start = code.trimStart();
  while (start.startsWith('//') || start.startsWith('/*') || start.startsWith('#!')) {
    const block = start.startsWith('/*');
    const end = block ? start.indexOf('*/', 2) : start.search(/[\n\r\u2028\u2029]/u);
    if (end < 0) return 'module';
    start = start.slice(end + (block ? 2 : 1)).trimStart();
  }
  const firstImport = /^(?:(?:const|let|var)\s+(?:[$\w]+|\{[^{};]*\}|\[[^\[\];]*\])\s*=\s*|(?:console\.log|process\.stdout\.write)\s*\(\s*)?require\s*(?:\.\s*resolve\s*)?\(/u;
  if (!firstImport.test(start)) return 'module';
  try {
    new Script(code);
    return 'commonjs';
  } catch {
    return 'module';
  }
}

async function command(name, payload, auth, configured, workingDirectory) {
  if (name === 'program') {
    const value = payload.executable;
    if (['rg', 'git'].includes(value)) return [await resolveProgram(value, auth, configured), ...(payload.args ?? [])];
    if (!path.isAbsolute(value) || !/\.exe$/i.test(value) ||
        /^(?:cmd|command|conhost|wt|wsl|powershell|pwsh|bash|sh|zsh)\.exe$/i.test(path.basename(value)))
      throw Error('Укажите rg, git или абсолютный путь к .exe. Для сценария PowerShell используйте отдельный инструмент.');
    return [value, ...(payload.args ?? [])];
  }
  const exe = payload.interpreter ?? await resolveProgram(name, auth, configured);
  if (name === 'js') {
    const {script_path, args = []} = payload;
    if (payload.code !== undefined) {
      if (script_path !== undefined || !['isolated', 'detached'].includes(payload.mode))
        throw Error('Выберите файл или отдельный запуск модуля JavaScript.');
      return [exe, '--input-type=' + inlineNodeType(payload.code), '--eval', payload.code, '--', ...args];
    }
    if (!/\.[cm]?js$/i.test(script_path)) throw Error('Укажите существующий файл .js, .mjs или .cjs.');
    return [exe, path.resolve(workingDirectory, script_path), ...args];
  }
  if (name === 'rg') {
    const paths = payload.paths?.length ? payload.paths : ['.'];
    const globs = payload.globs ?? [];
    if (globs.some(glob => !glob.length)) throw Error('Укажите непустую маску файла.');
    const selection = globs.flatMap(glob => ['--glob', glob]);
    const base = [exe, '--no-config', '--color=never'];
    if (payload.mode === 'files') {
      if (['pattern', 'kind', 'case', 'max_matches_per_file'].some(k => Object.hasOwn(payload, k)))
        throw Error('В режиме files укажите маски и пути; поиск текста выполняется в режиме content.');
      return [...base, '--files', ...selection, '--', ...paths];
    }
    if (typeof payload.pattern !== 'string') throw Error('Для поиска по содержимому укажите pattern.');
    return [...base, '--line-number', ...selection,
      ...(payload.kind === 'literal' ? ['--fixed-strings'] : []),
      ...(payload.case === 'ignore' ? ['--ignore-case'] : payload.case === 'smart' ? ['--smart-case'] : []),
      ...(payload.max_matches_per_file ? ['--max-count', String(payload.max_matches_per_file)] : []),
      '-e', payload.pattern, '--', ...paths];
  }
  if (name === 'python' || name === 'bun') {
    const { code, script_path, args = [] } = payload;
    if (typeof script_path === 'string') {
      const allowed = name === 'python' ? /\.pyw?$/i : /\.[cm]?[jt]sx?$/i;
      if (code !== undefined || !allowed.test(script_path)) throw Error('Укажите исходник или существующий файл нужного языка.');
      const file = path.resolve(workingDirectory, script_path);
      return name === 'python' ? [exe, '-X', 'utf8', '-u', file, ...args] : [exe, 'run', file, ...args];
    }
    if (typeof code !== 'string' || !code.trim()) throw Error('Укажите исходник или существующий файл нужного языка.');
    return name === 'python' ? [exe, '-X', 'utf8', '-u', '-c', code, ...args] : [exe, '--eval', code, '--', ...args];
  }
  const flags = [exe, '-NoLogo', '-NoProfile', '-NonInteractive'];
  if (typeof payload.script_path === 'string') {
    if (payload.code !== undefined || !/\.ps1$/i.test(payload.script_path)) throw Error('Выберите исходник PowerShell или один файл .ps1.');
    const file = payload.cwd === undefined ? payload.script_path : path.resolve(workingDirectory, payload.script_path);
    return [...flags, '-File', file, ...(payload.args ?? [])];
  }
  if (typeof payload.code !== 'string' || payload.args?.length)
    throw Error('Для встроенного PowerShell передайте code без args; параметры файла передаются с script_path.');
  const source = powershellInlineSource(payload.code);
  return [...flags, '-EncodedCommand', Buffer.from(source, 'utf16le').toString('base64')];
}

function pythonInterpreterPath(value) {
  if (value === undefined) return;
  if (!/^[a-z]:[\\/]/i.test(value) || !/^python\.exe$/i.test(path.win32.basename(value)))
    throw Error('Укажите полный путь к python.exe выбранного окружения.');
  return path.win32.normalize(value);
}

function executionDirectory(value) {
  if (value === undefined) return;
  if (!path.win32.isAbsolute(value) || path.win32.parse(value).root.length <= 1)
    throw Error('Параметр cwd принимает полный путь к рабочей папке.');
  return path.resolve(value);
}

function sessionDirectory(directory, auth) {
  return sessionPathKey(directory) === sessionPathKey(path.resolve(auth.cwd)) ? undefined : directory;
}

const bunEntry = async () => {
  const data = await fs.readFile(new URL('./native-bun-entry.mjs', import.meta.url));
  return 'const {runFile}=await import("data:text/javascript;base64,' + data.toString('base64') + '");\n';
};
async function restrictedBunFile(argv) {
  // The CLI scans parent directories to resolve "bun run file". A restricted
  // MXC grant can allow the exact file without granting a directory listing.
  // The entry loader reads it inside Bun, never in the privileged bridge.
  const source = await bunEntry() +
    'const script=process.argv[1];await runFile({script,token:crypto.randomUUID()});';
  return [argv[0], '--eval', source, '--', ...argv.slice(2)];
}

// Cache only fixed, version-pinned helpers. The user source, launch directory,
// tokens and permission profile never enter this bundle. Large MXC profiles
// need headroom for their command line even when the user's cell is tiny.
let bunBootstrap;
async function prepareBunBootstrap() {
  const [source, details, fileObserver, codec, entry] = await Promise.all([
    fs.readFile(new URL('./native-bun-session.mjs', import.meta.url), 'utf8'),
    fs.readFile(new URL('./native-process-launch-details.mjs', import.meta.url)),
    fs.readFile(new URL('./native-named-file-observer.mjs', import.meta.url)),
    fs.readFile(new URL('./native-value-codec.mjs',import.meta.url)),
    bunEntry(),
  ]);
  // The same stdin queue carries the immutable first frame and the cells.
  // Only the reader and a digest are placed on the Windows command line.
  const packed = bytes => JSON.stringify(deflateRawSync(bytes).toString('base64'));
  const imports =
    'import { inflateRawSync } from "node:zlib";\n' +
    'const loadNativeHelper = (packed) => import("data:text/javascript;base64," + ' +
      'inflateRawSync(Buffer.from(packed, "base64")).toString("base64"));\n' +
    'const [{ describeLaunch, maxCountedOmissions, renderObservedProcesses }, ' +
      '{ displayLocalFilePath, observeNamedFiles },{bindNativeExchange,exposeNativeInputs}] = await Promise.all([' +
      'loadNativeHelper(' + packed(details) + '), loadNativeHelper(' + packed(fileObserver) + '), loadNativeHelper(' + packed(codec) + ')]);\n';
  const body = deflateRawSync(imports + entry + source).toString('base64');
  const digest = createHash('sha256').update(body).digest('hex');
  const loader = [
    'import { createInterface } from "node:readline";',
    'import { inflateRawSync } from "node:zlib";',
    'import { createHash } from "node:crypto";',
    'const reader = createInterface({input:process.stdin,crlfDelay:Infinity,terminal:false});',
    'const lines = reader[Symbol.asyncIterator]();',
    'const { value } = await lines.next();',
    'if (!value || createHash("sha256").update(value).digest("hex") !== "' + digest + '") throw Error("Invalid Bun startup frame");',
    'const url = "data:text/javascript;base64," + inflateRawSync(Buffer.from(value,"base64")).toString("base64");',
    'const app = await import(url);',
    'await app.runNativeSession(lines,url);',
  ].join('\n');
  return { loader, frame: body + '\n' };
}
async function sessionCommand(name, payload, auth, configured, interpreter) {
  if (!payload.script_path && (typeof payload.code !== 'string' || !payload.code.trim()))
    throw Error('Укажите фрагмент кода или путь к скрипту.');
  if (name === 'powershell' && !payload.script_path && payload.args?.length)
    throw Error('Для встроенного PowerShell передайте code без args; параметры файла передаются с script_path.');
  const exe = interpreter ?? await resolveProgram(name, auth, configured);
  if (name === 'js') return [exe, fileURLToPath(new URL('./native-node-script-session.mjs', import.meta.url))];
  if (name === 'python') return [exe, '-X', 'utf8', '-u', fileURLToPath(new URL('./native-python-session.py', import.meta.url))];
  if (name === 'bun') {
    bunBootstrap ??= prepareBunBootstrap().catch(error => {
      bunBootstrap = undefined;
      throw error;
    });
    const { loader, frame } = await bunBootstrap;
    return Object.assign([exe, '--eval', loader], { bootFrame:frame });
  }
  const source = await fs.readFile(new URL('./native-powershell-session.ps1', import.meta.url), 'utf8');
  const host = fileURLToPath(new URL('./native-powershell-host.dll', import.meta.url));
  const loadHost = "Add-Type -LiteralPath '" + host.replaceAll("'", "''") + "' -ErrorAction Stop\n";
  return [exe, '-NoLogo', '-NoProfile', '-NonInteractive', '-OutputFormat', 'Text', '-Command', loadHost + source];
}

function displayedSource(name, payload, argv, hideScriptArgs = false) {
  const nativeSource=payload[Symbol.for('native-execution/display-source')];
  if(nativeSource)return codeBlock(nativeSource.code,nativeSource.language);
  const language = name === 'bun' ? payload.source_type ?? 'javascript'
    : ({js:'javascript', python:'python', powershell:'powershell'})[name] ?? 'text';
  const hidden = hideScriptArgs && typeof payload.script_path === 'string' ? payload.args?.length ?? 0 : 0;
  const prefix = hidden ? argv.slice(0, -hidden) : argv;
  if (payload.code === undefined && typeof payload.script_path === 'string' && process.platform === 'win32') {
    // Display the direct Windows invocation without composing a PowerShell command.
    const renderArgument = value => {
      if (value && !/[\s"]/u.test(value)) return value;
      return '"' + value.replace(/(\\*)"/g, '$1$1\\"').replace(/\\+$/g, '$&$&') + '"';
    };
    const command = prefix.map(renderArgument).join(' ');
    return codeBlock(command + (hidden ? ' …' : ''), 'text');
  }
  const source = payload.code ?? (prefix.map(arg => /^[a-zA-Z0-9_.:/\\-]+$/.test(arg) ? arg : JSON.stringify(arg)).join(' ') + (hidden ? ' …' : ''));
  return codeBlock(source, payload.code === undefined ? 'text' : language);
}

function executionOutcome(job) {
  return job.exitCode != null ? (job.session ? 'код ячейки ' : 'код завершения ') + job.exitCode : job.signal;
}

function executionLine(job) {
  const runtime = job.runtime
    ? (job.runtime.adapter??job.runtime.language)+' · «'+job.runtime.executable+'»'
    : (job.session ? 'Сеанс ' : '') + '«' + job.executable + '»';
  const location = job.workingDirectory;
  const launchLabel = job.session && job.kind === 'powershell' ? 'папка запуска сеанса' : 'папка запуска';
  const folder = location
    ? 'рабочая папка ячейки «' + location.start + '»' + (location.start === location.end ? '' : ' → «' + location.end + '»')
    : job.launchCwd && launchLabel + ' «' + job.launchCwd + '»';
  const args = job.argumentCount ? 'аргументы скрыты (' + job.argumentCount + ')' : '';
  return [runtime, job.script && 'файл «'+job.script.path+'»', job.runtime?.sourceAlias && 'временное имя MATLAB · исходный путь в NATIVE_SOURCE_PATH', job.detached && 'отдельное задание', folder, args, executionOutcome(job)].filter(Boolean).join(' · ');
}

function response(line, structuredContent, isError = false) {
  return { content: [{ type: 'text', text: line }], ...(structuredContent && { structuredContent }), ...(isError && { isError: true }) };
}

function recordSessionTiming(result, timing) {
  if (timing) (result._meta ??= {})['native-execution/session-timing'] = timing;
  return result;
}

// Only describe what the file invocation actually reported. The same
// script may behave differently in a different profile. Never retry it here.
export function powerShellFileDiagnostic(text) {
  if (typeof text !== 'string') return;
  const first = stripVTControlCharacters(text).trim().split(/\r?\n/,1)[0];
  if (/^(?:Запрошенный доступ к реестру запрещ[её]н|Requested registry access is not allowed)\.?$/iu.test(first))
    return {code:'powershell_registry_access', message:'PowerShell сообщил об отказе в доступе к реестру при запуске файла. Проверьте доступ в текущем профиле.'};
  if (/^(?:Ошибка при проверке AuthorizationManager|AuthorizationManager check failed)\.?$/iu.test(first))
    return {code:'powershell_authorization_check', message:'PowerShell сообщил об ошибке проверки разрешений на сценарий. Проверьте политику запуска файла в текущем профиле.'};
}

function jobState(job) {
  if (!job.finished) return job.stop ? 'stopping' : 'running';
  if (job.error) return 'error';
  if (job.stop) return job.stop;
  if (job.kind === 'rg' && job.exitCode === 1) return 'no_matches';
  return job.exitCode === 0 ? 'completed' : 'failed';
}

// A confirmed cancellation fulfils the explicit cancel request. The job itself
// remains cancelled. A later wait, timeout, unconfirmed stop or failure must
// still report its own result, including the unmodified streams and exit code.
export function executionCallFailed(state, action) {
  if (state === 'cancelled' && action === 'cancel') return false;
  return !['completed', 'no_matches', 'running', 'stopping'].includes(state);
}

function terminalJobReceipt(job) {
  return {
    record:'terminal-job-status-v1', state:jobState(job), exit_code:job.exitCode, signal:job.signal,
    finished_at_ms:job.finished, elapsed_ms:job.finished-job.started,
    ...(job.streams && {stdout_bytes:job.streams.stdout.bytes, stderr_bytes:job.streams.stderr.bytes}),
    ...(job.sessionTiming && {session_timing:job.sessionTiming}),
    ...(job.executionWindow && {execution_window:job.executionWindow}),
    ...(job.validation && {validation:job.validation}),
    ...(job.sessionLost && {session_lost:true}),
  };
}

export function rejectedExecution(name, payload, reason, argv = []) {
  const result = response(reason, undefined, true);
  const {code, output_format:format} = payload ?? {};
  const maxSourceBytes = 32 * 1024;
  if (typeof code === 'string' ? code.length > maxSourceBytes || !code.isWellFormed() || code.includes('\0') : !argv.length) return result;
  const source = displayedSource(name, payload, argv, format !== 'raw_view');
  if (Buffer.byteLength(JSON.stringify(source)) > maxSourceBytes) return result;
  const title = executionTitle(name, payload);
  if (format === 'raw') {
    attachRawResultView(result, source, {title});
  } else if (format === 'raw_view') {
    result.content.unshift({type:'text', text:source});
    attachRawView(result, undefined, undefined, title);
  } else {
    result.content[0].text = source + '\n\n' + reason;
    attachReportView(result, undefined, title);
  }
  return result;
}

function withJobReceipt(result, value, title) {
  const receipt = Buffer.from(JSON.stringify(value), 'utf8').toString('base64');
  let description;
  if (value.original) {
    description = 'The exact stdout and stderr bytes are included in original (Base64).';
  } else if (value.streams && value.output_available !== false) {
    description = 'Call js with this job_id, stream and title. Decode resource_link inside Code Mode as shown in stream. Return selected facts only.';
  } else if (['running', 'stopping'].includes(value.state)) {
    description = 'Call js with this job_id, wait_ms and title. Use exec_job to cancel.';
  }
  result.content.push({type:'resource_link', name:'native-job.json', title,
    ...(description && {description}),
    mimeType:'application/json', uri:'data:application/json;base64,' + receipt});
  return result;
}

async function range(handle, offset, bytes) {
  if (Buffer.isBuffer(handle)) return handle.subarray(offset, offset + bytes);
  const data = Buffer.alloc(bytes);
  for (let received = 0; received < bytes;) {
    const { bytesRead } = await handle.read(data, received, bytes - received, offset + received);
    if (!bytesRead) throw Error('Полный исходный вывод недоступен.');
    received += bytesRead;
  }
  return data;
}

function decoded(data, partial = false) {
  try {
    return { encoding: 'utf8', text: new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data, {stream:partial}) };
  } catch {
    return { encoding: 'base64', base64: data.toString('base64') };
  }
}

function styledLogLines(rows, excerpt) {
  return excerpt.split('\n').map((line, index) => {
    const raw = rows[index];
    return raw && stripVTControlCharacters(raw) === line ? raw : line;
  }).join('\n');
}

async function readStderrTail(handle, bytes, limit) {
  const size = Math.min(bytes, 8 * 1024);
  const tail = await range(handle, bytes - size, size);
  const firstBreak = tail.indexOf(10);
  let start = bytes > size && firstBreak >= 0 && firstBreak < tail.length - 1 ? firstBreak + 1 : 0;
  while (start < 3 && (tail[start] & 0xc0) === 0x80) start++;
  const ending = decoded(tail.subarray(start));
  if (ending.encoding === 'utf8' && !ending.text.includes('\0')) {
    return stderrTailPreview(stripVTControlCharacters(ending.text), limit);
  }
}

async function readPowerShellError(handle, bytes, inlineSource) {
  const window = 64 * 1024;
  const stride = window / 2;
  const readExcerpt = async (offset, end) => {
    const data = await range(handle, offset, end - offset);
    // A byte window can start partway through a UTF-8 character.
    let start = 0;
    while (start < 3 && (data[start] & 0xc0) === 0x80) start++;
    const sample = decoded(data.subarray(start), end < bytes);
    if (sample.encoding === 'utf8') return powershellErrorExcerpt(sample.text, inlineSource);
  };
  const tailStart = bytes - window;
  const lastError = await readExcerpt(tailStart, bytes);
  if (lastError) return lastError;
  // A script can write more warnings after reporting an error. Look back
  // through the archivable middle in overlapping windows of complete records.
  const end = Math.min(tailStart, ARCHIVE_MAX_BYTES);
  for (let offset = structuredPreviewMaxBytes - stride; offset < end; offset += stride) {
    const error = await readExcerpt(offset, Math.min(offset + window, bytes));
    if (error) return error;
  }
}

function unfinishedUtf8(data, end) {
  if (!end) return;
  let start = end - 1;
  const first = Math.max(0, end - 3);
  while (start > first && (data[start] & 0xc0) === 0x80) start--;
  const lead = data[start];
  if (lead < 0xc2 || lead > 0xf4) return;
  const width = lead < 0xe0 ? 2 : lead < 0xf0 ? 3 : 4;
  const missing = width - (end - start);
  if (missing > 0) return {start, missing};
}

async function until(promise, ms) {
  await waitForJobs([promise],ms);
}

// Windows PowerShell -File can write OEM text to either pipe. Decode for
// presentation only. The original bytes and their hashes always stay exact.
const oemLabels = new Map([
  ['866','ibm866'], ['874','windows-874'], ['932','shift_jis'],
  ['936','gbk'], ['949','euc-kr'], ['950','big5'], ['65001','utf-8'],
]);
let windowsOem;
function oemEncoding() {
  const root = process.env.SystemRoot;
  if (process.platform !== 'win32' || !root || !path.isAbsolute(root)) return;
  return windowsOem ??= new Promise(resolve => {
    execFile(path.join(root, 'System32', 'reg.exe'),
      ['query', 'HKLM\\SYSTEM\\CurrentControlSet\\Control\\Nls\\CodePage', '/v', 'OEMCP'],
      {shell:false, windowsHide:true, timeout:1500, maxBuffer:8192},
      (error, value) => resolve(error ? undefined : oemLabels.get(/\bOEMCP\s+REG_SZ\s+(\d+)/i.exec(value)?.[1])));
  });
}
function powerShellErrorId(bytes) {
  return /\bFullyQualifiedErrorId[ \t]*:[ \t]*([!-~]{1,150})/.exec(bytes.toString('latin1'))?.[1];
}

async function legacyPowerShellError(bytes) {
  const id = powerShellErrorId(bytes);
  if (!id || bytes.includes(0)) return;
  const encoding = await oemEncoding();
  if (encoding) {
    try {
      return new TextDecoder(encoding, {fatal:true}).decode(bytes).replace(/\r\n?/g, '\n').trimEnd();
    } catch {}
  }
  return 'Ошибка Windows PowerShell: ' + id + '.';
}

async function powerShellFileText(job, data, byteRange = false) {
  if (job.kind !== 'powershell' || path.win32.basename(job.executable).toLowerCase() !== 'powershell.exe' ||
      job.args?.[3] !== '-File' || !data.includes(10) || data.includes(0)) return;
  const encoding = await oemEncoding();
  if (!encoding || (byteRange && !['ibm866','windows-874'].includes(encoding))) return;
  try {
    const text = new TextDecoder(encoding, {fatal:true}).decode(data);
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]/u.test(text) || !/\p{L}/u.test(text)) return;
    return {text, label:'Предпросмотр в системной кодировке ' + encoding.toUpperCase()};
  } catch { /* The report can still identify this stream by size. */ }
}

export function nativeExecution({ configured = {}, exchange = createValueStore(), packages = null, launch = spawn, temp = os.tmpdir(), retained, archiveWriter, previewLineCount, preferredFormat } = {}) {
  const jobSupervisor = nativeHelper(bundledSupervisor, packages?.root);
  const jobs = new Map();
  let recovered;
  let startingJobs = 0;
  let archiveForSlot;
  let closing = false;
  const requests = new Map();
  const sessions = createLanguageSessions((argv, auth, directory, name) => {
    const processObserver = name === 'powershell' ? observePowerShellSession() : undefined;
    return { child: launchProgram(argv, auth, '--session', directory, processObserver, false, name), processObserver };
  });

  function launchProgram(argv, auth, duration, workingDirectory, receipt, detached = false, runtimeName) {
    // The Windows launcher filters inherited env. Set only this runtime's package paths explicitly.
    const executable = path.normalize(argv[0]).toLowerCase();
    const language = packages && ['python', 'bun', 'powershell'].find(name => path.normalize(packages[name]).toLowerCase() === executable);
    const nodePackages=runtimeName==='js' && packages?.nodeModules;
    const base=nodePackages?{NODE_PATH:nodePackages}:language?packages.environments[language]:{};
    const values=auth.project&&language==='powershell'
      ?{...base,PSModulePath:projectModulePath(auth.project,base.PSModulePath)}:base;
    // These are data pipes, not interactive terminals. An inherited FORCE_COLOR=1
    // would turn a JSON number into a sequence of terminal control codes. Do
    // not alter the captured bytes or the caller's profile and keep explicit ANSI.
    const childEnv=runtimeName==='bun'||runtimeName==='js'?{...values,FORCE_COLOR:'0'}:values;
    const options=Object.entries(childEnv).flatMap(([key,value]) =>
      ['--config', 'shell_environment_policy.set.' + key + '=' + JSON.stringify(value)]);
    const directoryOption = workingDirectory === undefined ? [] : ['--cwd', workingDirectory];
    const prefix = ['sandbox', ...options, '--sandbox-state-json', JSON.stringify(auth.state), '--', jobSupervisor, String(duration), ...directoryOption];
    if (detached) prefix.push('--keep-tree');
    // Importing a misspelled dependency must not silently download code into
    // the global Bun cache. Explicit installs use the verified package manager.
    const args = nodePackages
      ? ['--',argv[0],'--import',new URL('./native-node-modules.mjs?native',import.meta.url).href,...argv.slice(1)]
      : runtimeName === 'bun' ? ['--',argv[0],'--no-install',...argv.slice(1)] : ['--',...argv];
    // Windows CreateProcess has one command line even with literal argv.
    const commandSize = values => values.reduce((size, arg) => size + arg.length + (arg.match(/["\\]/g)?.length ?? 0) + 3, auth.launcher.length);
    const sampler = receipt && packages?.python && path.isAbsolute(packages.python)
      ? ['--observe-directories', packages.python] : [];
    const withSampler = receipt && [...prefix, ...receipt.option, ...sampler, ...args];
    const exact = withSampler && commandSize(withSampler) <= 30000 ? withSampler
      : receipt && commandSize([...prefix, ...receipt.option, ...args]) <= 30000
      ? [...prefix, ...receipt.option, ...args] : [...prefix, ...args];
    if (commandSize(exact) > 30000)
      throw Error('Исходник и параметры слишком длинные для прямого запуска в Windows. Используйте файл в разрешённой области.');
    return launch(auth.launcher, exact, {
      cwd: auth.cwd, env: executionEnvironment(), shell: false, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'],
    });
  }

  // Fixed, non-evaluating readers and writer under the caller's original sandbox.
  async function readSourceFile(auth,input) {
    if(auth.state.permissionProfile?.type==='disabled'){
      const {readGuestFile}=await import('./native-guest-file.mjs');
      return readGuestFile(input);
    }
    return runHelper(auth,input,false,true);
  }
  async function inspectEnvironment(auth,input) {
    if(auth.state.permissionProfile?.type==='disabled'){
      const {inspectProject}=await import('./native-project-inspect.mjs');
      return inspectProject(input);
    }
    return runHelper(auth,input,false);
  }
  // One permission scope, one request and no retained file metadata. Separate
  // workspaces within a help batch are still validated individually by the reader.
  inspectEnvironment.batch=(auth,projects)=>{
    if(auth.state.permissionProfile?.type==='disabled'||projects.length<2||
       projects.length>12||Buffer.byteLength(JSON.stringify(projects))+1>49152)return;
    return runHelper(auth,projects,false,false,true);
  };
  async function discoverPrimary(auth,names){
    const paths=await Promise.all(names.map(async language=>{
      if(!['node','python','powershell','bun'].includes(language))throw Error('Неизвестный интерпретатор.');
      const path=await resolveProgram(language==='node'?'js':language,auth,configured).catch(()=>null);
      return [language,path];
    }));
    return Object.fromEntries(paths);
  }
  async function writeSourceFile(auth,input) {
    if(auth.state.permissionProfile?.type==='disabled'){
      const {writeSource}=await import('./native-save-source.mjs');
      return writeSource(input);
    }
    return runHelper(auth,input,true);
  }
  // Keep at most one idle, read-only metadata reader for a short burst.
  // One in-flight request. Parallel lookups retain the single-use path.
  // Do not cache the results or share a reader across authorization changes.
  let metadataReader;
  const retiringReaders=new Set();
  function readerFor(node,probe,auth) {
    if(!auth.scope||!auth.sessionScope||!auth.thread||metadataReader?.busy)return;
    const key=createHash('sha256').update(JSON.stringify([auth.scope,auth.sessionScope,
      auth.thread,auth.cwd,auth.launcher,auth.state,node,probe])).digest('hex');
    if(metadataReader?.key===key)return metadataReader;
    metadataReader?.dispose();
    if(closing)return;
    const child=launchProgram([node,probe,'--metadata-session'],auth,'--session');
    const done=new Promise(resolve=>child.once('close',resolve));
    retiringReaders.add(done);
    done.then(()=>retiringReaders.delete(done));
    let current, idle, closed=false;
    const error=()=>Error('Не удалось проверить среду проекта в текущем профиле. Права не менялись.');
    function dispose(){
      if(closed)return;
      closed=true;
      if(metadataReader===reader)metadataReader=undefined;
      clearTimeout(idle);
      clearTimeout(current?.timer);
      current?.reject(error());
      current=undefined;
      child.stdin.end();
    }
    const reader={key,dispose,get busy(){return !!current},read(packet,limit){
      clearTimeout(idle);
      return new Promise((resolve,reject)=>{
        if(closed||current)return reject(error());
        current={resolve,reject,limit,size:0,parts:[],timer:setTimeout(dispose,12500)};
        try{child.stdin.write(packet)}catch{dispose()}
      });
    }};
    child.stderr.resume();
    for(const stream of [child,child.stdin,child.stdout,child.stderr])stream.on('error',dispose);
    child.once('close',dispose);
    child.stdout.on('data',bytes=>{
      const frame=current;
      if(!frame||(frame.size+=bytes.length)>frame.limit+2)return dispose();
      frame.parts.push(bytes);
      const lf=bytes.indexOf(10);
      if(lf<0)return;
      if(lf!==bytes.length-1)return dispose();
      let result;
      try{result=JSON.parse(Buffer.concat(frame.parts).toString('utf8'))}catch{return dispose()}
      clearTimeout(frame.timer);
      current=undefined;
      idle=setTimeout(dispose,8000);
      idle.unref?.();
      if(result===null)frame.reject(error());
      else frame.resolve(result);
    });
    metadataReader=reader;
    return reader;
  }
  async function runHelper(auth,input,save,source=false,group=false) {
    if(closing)throw Error('Завершение Native.');
    const node=await resolveProgram('js',auth,configured);
    const probe=fileURLToPath(new URL(save?'./native-save-source-probe.mjs':'./native-project-probe.mjs',import.meta.url));
    const packet=JSON.stringify(input)+'\n';
    if(Buffer.byteLength(packet)>(save?7*1024*1024:49152))throw Error('Слишком большой запрос к среде проекта.');
    const argv=source?[node,probe,'--read-source']:group?[node,probe,'--projects']:[node,probe];
    const limit=source?1400000:group?1+input.length*(65536+1):65536;
    if(closing)throw Error('Завершение Native.');
    if(!source&&!save){
      const reader=readerFor(node,probe,auth);
      if(reader)return reader.read(packet,limit);
    }
    const child=launchProgram(argv,auth,'--session');
    const chunks=[];
    let size=0;
    const fail=()=>{throw Error('Каталог проекта не удалось прочитать в текущем профиле. Права не менялись.');};
    try{
      const exit=new Promise((resolve,reject)=>{
        child.once('error',reject);
        child.once('close',resolve);
        child.stderr.resume();
        child.stdout.on('data',block=>{
          size+=block.length;
          if(size>limit)child.stdin.end();
          else chunks.push(block);
        });
        child.stdin.once('error',reject);
      });
      const timer=setTimeout(()=>child.stdin.end(),12500);
      try{
        child.stdin.write(packet);
        if(await exit!==0||size>limit)return fail();
      }finally{clearTimeout(timer);}
      return JSON.parse(Buffer.concat(chunks).toString('utf8'));
    }catch{return fail();}
    finally{child.stdin.end();}
  }

  async function forget(job) {
    jobs.delete(job.id);
    await job.storage.close();
  }

  function stop(job, reason) {
    if (job.finished || job.stop) return;
    if (job.cell) {
      if (!job.cell.cancel(reason)) return;
    } else if (!job.child || job.child.exitCode !== null || job.child.signalCode !== null) {
      return;
    }
    job.stop = reason;
    if (!job.cell) job.child.stdin?.end();
    if (job.wasYielded) rememberPending(job, 'stopping');
  }

  function rememberPending(job, state) {
    const observedAt = Date.now();
    const metadata = {
      record: 'pending-job-v1', state, observedAt,
      ...(state === 'stopping' && { stopRequest: job.stop }),
    };
    if (!retained?.putJobStatus?.(job.scope, job.id, metadata)) {
      retained?.put('job', job.scope, job.id, observedAt + HOUR, metadata, [], { replacePending: state === 'stopping' });
    }
  }

  function idle(job) {
    return job.finished && !job.readers && !job.archiving;
  }

  async function reserve() {
    const now = Date.now();
    const cleanup = [...jobs.values()].filter(job => idle(job) && job.finished + HOUR <= now).map(forget);
    const failedArchives = new Set();
    let busyStores;
    while (jobs.size + startingJobs >= MAX_JOBS) {
      const completed = [...jobs.values()].filter(idle);
      const disposable = completed.find(job => job.reclaimable || job.outputRetained);
      if (disposable) {
        cleanup.push(forget(disposable));
        continue;
      }
      // Retry short originals if both stores were unavailable at publication.
      if (!archiveForSlot && retained) {
        const candidate = completed.find(job => !failedArchives.has(job.id) && job.streams &&
          Object.values(job.streams).every(stream => stream.bytes <= INLINE_BYTES));
        if (candidate) {
          // Concurrent callers waiting for this same transfer share its lock
          // observations. A later reservation starts with a fresh budget.
          busyStores ??= new Set();
          archiveForSlot = archiveFinished(candidate, busyStores, true)
            .then(saved => saved ? undefined : {id:candidate.id, busyStores})
            .finally(() => { archiveForSlot = undefined; });
        }
      }
      if (!archiveForSlot) {
        const reason = completed.length
          ? 'Исходный вывод завершённых запусков пока не удалось перенести в архив.'
          : 'Дождитесь завершения одного из запусков.';
        throw Error('Достигнут лимит запусков в этом подключении. ' + reason);
      }
      const failed = await archiveForSlot;
      if (failed) {
        failedArchives.add(failed.id);
        busyStores = failed.busyStores;
      }
    }
    // Removing a retained job updates the map synchronously. Claim the freed
    // slot before waiting for its files to close or another start can take it.
    startingJobs++;
    await Promise.allSettled(cleanup);
  }

  function checkStart(request) {
    if (closing || request.cancelled) throw Error('Запуск отменён до начала. Код не выполнялся.');
  }

  async function start(name, p, auth, request) {
    checkStart(request);
    const directory = executionDirectory(p.cwd);
    const workingDirectory = directory ?? auth.cwd;
    const interpreter = pythonInterpreterPath(p.interpreter);
    const environment=interpreter??auth.project;
    const language = languages.includes(name) || name === 'js';
    const detached = language && p.mode === 'detached';
    const session = language && !detached && p.mode !== 'isolated';
    const duration = p.timeout_ms ?? (detached ? 3_600_000 : 60_000);
    const file = p.script_path === undefined ? undefined : path.resolve(workingDirectory,p.script_path);
    const transfer=language ? exchange.prepare(auth.sessionScope,auth.thread,p) : undefined;
    const cellInput = session ? {...p,...(file&&{script_path:file}),...(transfer&&{exchange:transfer.frame})} : p;
    if (session && transfer) delete cellInput.inputs; // Only the typed frame belongs in the kernel queue.
    // Keep the actual script and arguments on the receipt. The driver command
    // is private to the launcher and must never replace the user's source.
    const invocation = !session || file ? await command(name, p, auth, configured, workingDirectory) : undefined;
    const restrictedBun = name === 'bun' && auth.state.useMxc &&
      auth.state.permissionProfile?.file_system?.type === 'restricted';
    const restrictedFile = !session && file && restrictedBun;
    const argv = session ? await sessionCommand(name, cellInput, auth, configured, interpreter) :
      restrictedFile ? await restrictedBunFile(invocation) : invocation;
    const displayed = invocation ?? argv;
    checkStart(request);
    await reserve();
    const storage = createStreamStore(temp, INLINE_BYTES, fs, archiveWriter?.warm);
    let job, child, cell, receipt;
    try {
      checkStart(request);
      job = {
        id: randomUUID(), scope: auth.sessionScope, storage, handles: storage.handles, exitCode: null, signal: null, kind: name, session,
        readers: 1,
        sourceTicket:p[Symbol.for('native-execution/source-ticket')],
        argumentTicket:p[Symbol.for('native-execution/argument-ticket')],
        ...(p[Symbol.for('native-execution/display-source')]?.language==='matlab'&&{matlab:true}),
        ...(p[Symbol.for('native-execution/guest-file')]&&{script:p[Symbol.for('native-execution/guest-file')]}),
        ...(file&&Object.hasOwn(runtimeTitles,name)&&!p[Symbol.for('native-execution/display-source')]&&{
          fileCommand:{runtime:runtimeTitles[name],file:path.win32.basename(file).replace(/\p{C}/gu,'·').slice(0,255).replace(/[\uD800-\uDBFF]$/,''),
            argumentCount:p.args?.length??0}}),
        started: Date.now(), title: executionTitle(name, p), source: displayedSource(name, p, displayed), resultLanguage:p.result_language, sourceInStart: p.output_format !== 'raw',
        executable: argv[0], args: p.code === undefined ? displayed.slice(1) : p.args ?? [], launchCwd: workingDirectory, detached,
        argumentCount: Object.hasOwn(runtimeTitles, name) ? p.args?.length : undefined,
        ...(name === 'powershell' && file && {powerShellFile:true}),
        ...(auth.project&&{projectRoot:auth.project}),
        ...(restrictedBun&&{restrictedBun:true}),
        ...(p.script_path !== undefined && p.args?.length && { reportSource: displayedSource(name, p, displayed, true) }),
        ...(name === 'powershell' && !session && typeof p.code === 'string' && { inlineSource: powershellInlineSource(p.code) }),
      };
      if (name === 'powershell' && !session) receipt = observePowerShellSession({ isolated:true });
      if (session) await sessions.waitForIdleClose(auth.sessionScope, name, environment, sessionDirectory(directory, auth),p.session_id);
      // No asynchronous step between this check and handing off the work.
      checkStart(request);
      if (session) {
        const admissionMs = Math.round(performance.now() - request.arrived);
        job.cell = cell = sessions.run(name, cellInput, argv, {...auth, scope: auth.sessionScope}, environment, sessionDirectory(directory, auth), admissionMs);
        job.sessionId=cell.sessionId;
      }
      else job.child = child = launchProgram(argv, auth, duration, directory, receipt, detached, name);
      jobs.set(job.id, job);
      request.job = job;
      request.releaseDispatch?.();
      request.releaseDispatch = undefined;
    } catch (error) {
      receipt?.close();
      await storage.close();
      throw error;
    } finally {
      startingJobs--;
    }
    const timer = child && setTimeout(() => stop(job, 'timeout'), duration);
    child?.stdin?.on('error', error => { if (error.code !== 'EPIPE' && error.code !== 'ERR_STREAM_DESTROYED') job.error = 'Ошибка передачи сигнала завершения: ' + (error.code ?? error.name); });
    const closed = cell?.done ?? new Promise(resolve => {
      let spawnedAt;
      const eventTime = () => Math.round(performance.timeOrigin + performance.now());
      child.once('spawn', () => { spawnedAt = eventTime(); });
      child.once('exit', () => {
        if (spawnedAt !== undefined) {
          job.executionWindow = {kind:'sandbox', started_at_ms:spawnedAt, finished_at_ms:eventTime()};
        }
      });
      child.once('error', error => { job.error = 'Не удалось запустить Codex sandbox: ' + (error.code ?? error.name); });
      child.once('close', (code, signal) => {
        child.stdin?.destroy();
        resolve({ code, signal, ...(code === 124 && Date.now() - job.started >= duration && {stop:'timeout'}) });
      });
    });
    const source = cell ?? child;
    const untrack=transfer?.track(job.id);
    if(untrack) job.waitingValue=p.save_as;
    const stderr = receipt ? receipt.stream(source.stderr) : source.stderr;
    const collect = (stream, input) => storage.capture(stream,input).catch(error => {
      stop(job, 'cancelled');
      throw error;
    });
    job.done = Promise.allSettled([
      closed, collect('stdout', source.stdout), collect('stderr', stderr),
    ]).then(async ([result, out, err]) => {
      clearTimeout(timer);
      const observedProcesses = receipt?.readJob();
      receipt?.close();
      if (result.status === 'fulfilled') {
        const info = result.value;
        job.exitCode = info.code;
        job.signal = info.signal;
        job.stop ??= info.stop;
        job.error ??= info.error;
        job.sessionLost = info.session_lost;
        if (info.recovery) job.recovery = {reason:info.recovery, message:recoveryNotice(info.recovery,name), replayed:false};
        const sessionProcesses = await cell?.readProcessReport(true);
        job.launches = info.launches ?? observedProcesses ?? sessionProcesses?.text;
        job.pendingChildExit = sessionProcesses?.running === true;
        job.fileChanges = info.fileChanges;
        if(info.presentation && p[Symbol.for('native-execution/display-source')]){
          job.presentation=info.presentation;
          const {op,validation}=info.presentation;
          if(validation && op===p.inputs?.nativeLabControl?.op && typeof op==='string' && op.length<=40){
            const flags=['ok','complete','review_required'].filter(k=>typeof validation[k]==='boolean');
            if(flags.length)job.validation={op,...Object.fromEntries(flags.map(k=>[k,validation[k]]))};
          }
          // Runtime evidence is display-only. Never use it to resolve the next command.
          const engine=info.presentation.runtime;
          if(engine?.language===p[Symbol.for('native-execution/display-source')].language&&
             typeof engine?.executable==='string'&&engine.executable.length<=4000&&
             !/[\p{C}\u2028\u2029]/u.test(engine.executable)&&path.isAbsolute(engine.executable)){
            const {language,executable,adapter}=engine;
            job.runtime={language,executable,...(['Fengari','WABT + WebAssembly','DuckDB'].includes(adapter)&&{adapter}),
              ...(language==='matlab'&&engine.temporaryPreferences===true&&{temporaryPreferences:true}),
              ...(language==='matlab'&&engine.sourceAlias===true&&{sourceAlias:true})};
          }
          // Issue one immutable, scoped range grant when the worker finishes.
          // A subsequent wait has no authority to create or replace it.
          try {p[Symbol.for('native-execution/authorize-view')]?.(job.presentation)}
          catch {job.presentation.notice='Полное окно недоступно. Сохранена исходная ссылка.'}
        }
        job.workingDirectory = info.workingDirectory;
      } else job.error ??= String(result.reason);
      job.sessionTiming = cell?.timing;
      if (cell) job.executionWindow = cell.executionWindow;
      if (out.status === 'fulfilled' && err.status === 'fulfilled') {
        job.streams = { stdout: out.value, stderr: err.value };
      } else {
        job.error = 'Не удалось сохранить полный вывод: ' + ([out, err].find(r => r.status === 'rejected')?.reason?.code ?? 'ошибка записи');
      }
      if (transfer && !job.stop && !job.error && job.exitCode===0 && result.status==='fulfilled') {
        try { job.transfer=transfer.finish(result.value.exported); }
        catch(error) { job.error=error.message; }
        delete result.value.exported;
      }
      untrack?.();
      const saveSource=p[Symbol.for('native-execution/save-source')];
      if(saveSource)job.sourceFile=await saveSource();
      job.finished = Date.now();
      if (retained && (job.wasYielded || job.pendingChildExit ||
          Object.values(job.streams ?? {}).some(s => s.bytes > INLINE_BYTES))) {
        await archiveFinished(job);
      }
    }).finally(()=>untrack?.());
    try {
      if (!detached) await until(job.done, p.yield_after_ms ?? WAIT_DEFAULT);
      const result = await present(job, auth.thread, p.output_format, true, p.result_language);
      // A host can terminate the bridge without waiting for close(). Persist
      // short, referenced results before returning their ID. Do not wait on a
      // busy database here. reserve() can retry while the live job is held.
      if (retained && job.finished && job.streams && !job.reclaimable &&
          !job.wasYielded && !job.outputRetained && !job.pendingChildExit &&
          Object.values(job.streams).every(stream => stream.bytes <= INLINE_BYTES)) {
        await rememberFinished(job, new Set(['output', 'archive']));
      }
      if (job.wasYielded && request.activity) {
        // Let the start response register its tab before notifying it of a fast exit.
        void job.done.then(() => new Promise(resolve => setImmediate(resolve))).then(() => {
          if (closing || request.cancelled) return;
          return request.activity.complete(job.id, async () => {
            const finished = getJob(job.id, job.scope);
            if (!finished.finished) return;
            finished.readers = (finished.readers ?? 0) + 1;
            try {
              const format = p.output_format === 'raw_view' ? 'raw_view' : 'report';
              return await present(finished, auth.thread, format, true, p.result_language, true);
            } finally {
              finished.readers--;
            }
          });
        }).catch(() => {});
      }
      if (request.activity && session && name === 'powershell' && (job.wasYielded || job.pendingChildExit)) {
        let announced = result._meta?.['native-execution/launch'];
        job.publishLaunches = () => {
          if (!job.finished || !job.launches || closing || request.cancelled) return;
          const launch = [executionLine(job), job.launches].join('\n');
          if (launch === announced || Buffer.byteLength(launch) > 8 * 1024) return;
          announced = launch;
          // The existing application subscription owns display updates after the call returns.
          setImmediate(() => {
            if (!closing && !request.cancelled) request.activity.launches(job.id, launch);
          });
        };
        // The process may exit while the initial response is being prepared.
        if (job.pendingChildExit) job.publishLaunches();
      }
      return result;
    } finally {
      job.readers--;
    }
  }

  function archiveFinished(job, busyStores = new Set(), forAdmission = false) {
    job.archiving = true;
    return rememberFinished(job, busyStores, forAdmission).then(async saved => {
      if (job.kind !== 'powershell' || !job.cell) return saved;
      const {id, scope, outputExpires = job.finished + HOUR} = job;
      let archivedLaunches = job.launches;
      await job.cell.followProcessReport(launches => {
        if (!launches || launches === archivedLaunches) return true;
        if (Date.now() >= outputExpires) return true;
        if (job.launches !== launches) {
          job.launches = launches;
          job.publishLaunches?.();
        }
        const saved = retained.putJobLaunches(scope, id, outputExpires, launches);
        if (saved) archivedLaunches = launches;
        return saved;
      });
      return saved;
    }).finally(() => { job.archiving = false; });
  }

  async function rememberFinished(job, busyStores, forAdmission = false) {
    const {exitCode,signal,kind,started,finished,title,source,sourceInStart,resultLanguage,executable,args,launchCwd,inlineSource,error,sessionLost,stop,streams,session,argumentCount,reportSource,launches,fileChanges,workingDirectory} = job;
    if (job.wasYielded) {
      retained.putJobStatus?.(job.scope, job.id, terminalJobReceipt(job), busyStores);
    }
    const metadata = {exitCode,signal,kind,started,finished,title,source,sourceInStart,resultLanguage,executable,args,launchCwd,inlineSource,error,sessionLost,stop,streams,session,argumentCount,reportSource,launches,fileChanges,workingDirectory};
    if(job.sourceFile)metadata.sourceFile=job.sourceFile;
    if(job.wasYielded && job.argumentTicket)metadata.argumentTicket=job.argumentTicket;
    if(job.wasYielded && job.sourceTicket && (job.sourceTicket.explicit || executionCallFailed(jobState(job)) || job.sourceFile?.ok===false))
      metadata.sourceTicket=job.sourceTicket;
    if(job.script)metadata.script=job.script;
    if(job.fileCommand)metadata.fileCommand=job.fileCommand;
    if(job.runtime)metadata.runtime=job.runtime;
    if (job.sessionTiming) metadata.sessionTiming = job.sessionTiming;
    if (job.powerShellFile) metadata.powerShellFile = true;
    if(job.projectRoot)metadata.projectRoot=job.projectRoot;
    if (job.detached) metadata.detached = true;
    if(job.sessionId)metadata.sessionId=job.sessionId;
    if(job.transfer)metadata.transfer=job.transfer;
    if(job.validation)metadata.validation=job.validation;
    if (job.recovery) metadata.recovery = job.recovery;
    if (job.executionWindow) metadata.executionWindow = job.executionWindow;
    const expires = finished + HOUR;
    const total = streams && streams.stdout.bytes + streams.stderr.bytes;
    if (streams && total <= ARCHIVE_MAX_BYTES) {
      try {
        const needsArchive = Object.values(streams).some(stream => stream.bytes > INLINE_BYTES);
        const archiveExpires = finished + JOB_ARCHIVE_LIFETIME;
        const queued = needsArchive && archiveWriter?.write(job,archiveExpires,metadata,busyStores);
        const savedInWriter = queued ? await queued : undefined;
        if (savedInWriter === false && total >= 32*1024*1024) throw Error('Archive unavailable');
        const blocks = savedInWriter ? [] : await Promise.all([
          range(job.handles.stdout, 0, streams.stdout.bytes),
          range(job.handles.stderr, 0, streams.stderr.bytes),
        ]);
        if (!savedInWriter && blocks.some((block,i)=>{
          const info=i===0 ? streams.stdout : streams.stderr;
          return block.length!==info.bytes || (queued && createHash('sha256').update(block).digest('hex')!==info.sha256);
        })) throw Error('Saved process output is incomplete.');
        const retainedForDay = needsArchive && (savedInWriter ??
          retained.putJobArchive(job.scope, job.id, archiveExpires, metadata, blocks, busyStores));
        const saved = retainedForDay || (total < 32 * 1024 * 1024 &&
          retained.put('job', job.scope, job.id, expires, metadata, blocks, {replacePending: true, busyStores, forAdmission}));
        if (saved || (!needsArchive && retained.putJobArchive(job.scope, job.id, expires, metadata, blocks, busyStores))) {
          job.outputRetained = true;
          job.outputExpires = retainedForDay ? archiveExpires : expires;
          retainJobCard(job);
          return true;
        }
      } catch { /* Live output may still be readable after a failed archive copy. */ }
    }
    // Preserve an observed exit or stop even if the original bytes could not be archived.
    if (job.wasYielded) {
      retained.put('job', job.scope, job.id, expires, {...metadata, record:'terminal-job-v1'}, [], {replacePending: true, busyStores});
    }
    return false;
  }

  function archiveHandle(scope, id, stream, expires) {
    return {
      read(buffer, offset, length, position) {
        const target = buffer.subarray(offset, offset + length);
        const bytesRead = retained.readJobArchiveRange(scope, id, stream, position, target, expires);
        return {bytesRead};
      },
    };
  }

  const unavailableJob = () => Error('Запуск недоступен в этом чате или профиле; возможно, срок хранения истёк.');

  function getJob(id, scope, exactScope = scope) {
    const job = jobs.get(id);
    const now = Date.now();
    const matches = savedScope => savedScope === scope || savedScope === exactScope;
    if ((recovered?.outputExpires ?? recovered?.finished + HOUR) <= now) recovered = undefined;
    if (job && !matches(job.scope)) throw unavailableJob();
    if (job && (!job.finished || job.finished + HOUR > now)) return job;
    if (recovered?.id === id && matches(recovered.scope)) return recovered;
    // Older releases stored jobs under the original policy, including duplicate grants.
    const saved = restoreJob(id, scope) ?? (scope === exactScope ? undefined : restoreJob(id, exactScope));
    if (!saved) throw unavailableJob();
    return saved;
  }

  function restoreJob(id, scope) {
    const saved = retained?.get('job', scope, id);
    if (saved && saved.metadata.finished + HOUR === saved.expires && saved.blocks.length === 2 &&
        saved.metadata.streams?.stdout?.bytes === saved.blocks[0].length &&
        saved.metadata.streams?.stderr?.bytes === saved.blocks[1].length) {
      return recovered = {...saved.metadata, id, scope, handles:{stdout:saved.blocks[0],stderr:saved.blocks[1]}, outputRetained:true, outputExpires:saved.expires, done:Promise.resolve()};
    }
    const archive = retained?.getJobArchive(scope, id);
    if (archive && Number.isSafeInteger(archive.metadata.finished) &&
        [HOUR, JOB_ARCHIVE_LIFETIME].includes(archive.expires - archive.metadata.finished) && archive.blocks.length === 0) {
      const handles = {
        stdout: archiveHandle(scope, id, 'stdout', archive.expires),
        stderr: archiveHandle(scope, id, 'stderr', archive.expires),
      };
      return recovered = {...archive.metadata, id, scope, handles, outputRetained:true, outputExpires:archive.expires, done:Promise.resolve()};
    }
    const observed = saved?.metadata;
    if (observed?.record === 'terminal-job-v1' && saved.blocks.length === 0 &&
        Number.isSafeInteger(observed.finished) && saved.expires === observed.finished + HOUR) {
      return recovered = {...observed, id, scope, statusOnly:true, done:Promise.resolve()};
    }
    const receipt = retained?.getJobStatus?.(scope, id);
    if (receipt?.record === 'terminal-job-status-v1' && Object.hasOwn(TERMINAL_STATUS, receipt.state) &&
        Number.isSafeInteger(receipt.finished_at_ms)) {
      return {id, statusReceipt:receipt};
    }
    const pending = receipt ?? (!saved?.blocks.length && saved?.expires === observed?.observedAt + HOUR ? observed : undefined);
    if (pending?.record === 'pending-job-v1' && ['running', 'stopping'].includes(pending.state) &&
        Number.isSafeInteger(pending.observedAt)) {
      const stopRequest = pending.state === 'stopping' && Object.hasOwn(STOP_REQUEST, pending.stopRequest)
        ? pending.stopRequest : undefined;
      return {id, unconfirmed:true, lastKnown:pending.state, observedAt:pending.observedAt, stopRequest};
    }
  }

  function retainJobCard(job) {
    const card = job.card;
    if (job.outputRetained && card && !card.saved) {
      card.saved = retained.putJobCard(card.thread, card.key, job.id, job.scope, job.outputExpires);
    }
  }

  function jobCardGrant(job, thread) {
    if (!job.finished || job.statusOnly || !/^[a-f0-9-]{36}$/i.test(thread ?? '')) return;
    // A compact sibling tab can clip a short stream when the other stream
    // requires an archive. Its existing job grant must cover both streams.
    const streams = Object.fromEntries(Object.entries(job.streams ?? {})
      .filter(([, stream]) => stream.bytes > 0 && stream.bytes <= ARCHIVE_MAX_BYTES));
    if (!Object.values(streams).some(stream => stream.bytes > INLINE_BYTES)) return;
    job.card ??= {thread, key:randomBytes(24).toString('hex'), saved:false};
    if (job.card.thread !== thread) return;
    retainJobCard(job);
    return {job_id:job.id, key:job.card.key, streams, expires:job.card.saved ? job.outputExpires : job.finished + HOUR};
  }

  // An explicit copy of one stream. Use the same job lookup and policy
  // as the public page reader. Never run a job or return partial data.
  async function captureStream(auth,{job_id:id,stream},limit) {
    validate('exec_output',{job_id:id,stream});
    const job=getJob(id,auth.sessionScope,auth.scope);
    if(job.unconfirmed || job.statusOnly || job.statusReceipt) throw Error(OUTPUT_UNAVAILABLE);
    if(!job.finished) throw Error('Запуск ещё не завершён. Дождитесь результата по job_id.');
    const info=job.streams?.[stream];
    if(!Number.isSafeInteger(info?.bytes)||info.bytes<0||!job.handles?.[stream]) throw Error(OUTPUT_UNAVAILABLE);
    if(info.bytes>limit)throw Error('Поток больше '+limit+' байт. Используйте постраничное чтение или файл.');
    job.readers=(job.readers??0)+1;
    try {
      const bytes=await range(job.handles[stream],0,info.bytes);
      if(bytes.length!==info.bytes || createHash('sha256').update(bytes).digest('hex')!==info.sha256)
        throw Error('Полнота потока не подтверждена. Данные не сохранены.');
      return {bytes,receipt:{job_id:id,stream,state:jobState(job),exit_code:job.exitCode,
        bytes:info.bytes,sha256:info.sha256}};
    } finally {job.readers--;}
  }

  async function readJobCard(thread, {job_id:id, key, stream, offset}) {
    if ((stream !== 'stdout' && stream !== 'stderr') || !Number.isSafeInteger(offset) || offset < 0) return;
    if (!thread || typeof key !== 'string') return;
    const live = jobs.get(id);
    const card = live?.card;
    const scope = card?.thread === thread && card.key === key ? live.scope : retained?.getJobCard(thread, key, id);
    if (!scope) return;
    let job;
    try { job = getJob(id, scope); } catch { return; }
    const info = job.finished && !job.statusOnly && job.streams?.[stream];
    if (!info || info.bytes > ARCHIVE_MAX_BYTES || offset >= info.bytes) return;
    job.readers = (job.readers ?? 0) + 1;
    try {
      const end = Math.min(offset + JOB_CARD_PAGE_BYTES, info.bytes);
      const page = await range(job.handles[stream], offset, end - offset);
      if (page.length !== end - offset) return;
      return {job_id:id, stream, offset, next_offset:end < info.bytes ? end : null,
        total:info.bytes, sha256:info.sha256, base64:page.toString('base64'),
        ...(offset === 0 && {range_bytes:JOB_CARD_PAGE_BYTES})};
    } finally {
      job.readers--;
    }
  }

  async function readSettledJob(scope, thread, id, {launch, exactScope = scope} = {}) {
    if (launch !== undefined) {
      const childProcesses = retained.getJobLaunches(scope, id) ??
        (scope === exactScope ? undefined : retained.getJobLaunches(exactScope, id));
      if (childProcesses) return [launch.split('\n', 1)[0], childProcesses].join('\n');
      return;
    }
    let job;
    try { job = getJob(id, scope, exactScope); } catch { return; }
    if (job.statusReceipt) {
      const {state} = job.statusReceipt;
      return {failed:state !== 'completed' && state !== 'no_matches',
        presentation:{jobOutput:{status:TERMINAL_STATUS[state] + ' Исходный вывод недоступен.'}}};
    }
    if (!job.finished) return;
    job.readers = (job.readers ?? 0) + 1;
    try {
      const result = await present(job, thread, 'raw_view', false, undefined, true);
      const meta = result._meta;
      const jobOutput = meta?.['native-execution/output'];
      if (!jobOutput) return;
      const jobArchive = meta['native-execution/job-archive'];
      const launch = meta['native-execution/launch'];
      const fileChanges = meta['native-execution/file-changes'];
      return {failed:result.isError === true, presentation:{jobOutput, jobArchive, launch, fileChanges}};
    } finally {
      job.readers--;
    }
  }

  function watchJobs(scope, ids, exactScope = scope) {
    const running = [];
    for (const id of ids) {
      const job = jobs.get(id);
      if (job && (job.scope === scope || job.scope === exactScope) && !job.finished) running.push(job.done);
    }
    if (!running.length) return;
    return () => waitForJobs(running, 12000);
  }

  function jobGroup(auth, args, signal) {
    const {sessionScope,scope} = auth;
    return observeJobs(args, id => {
      const live = jobs.get(id);
      if (live && live.scope !== sessionScope && live.scope !== scope) return;
      if (live && (!live.finished || live.finished + HOUR > Date.now())) return live;
      if (!retained) return;
      const saved = readJobStatus(sessionScope,id,scope);
      if (saved?.record === 'terminal-job-status-v1') return {saved};
      if (saved?.record === 'pending-job-v1') return {saved:{state:'unknown'}};
    }, (ref,now) => ref.saved ?? (ref.finished ? terminalJobReceipt(ref)
      : {state:jobState(ref),elapsed_ms:now-ref.started}), signal);
  }

  function readJobStatus(scope, id, exactScope = scope) {
    const job = jobs.get(id);
    if (job && job.scope !== scope && job.scope !== exactScope) return;
    if (job?.finished) return terminalJobReceipt(job);
    if (job) return;
    return storedJobStatus(scope, id) ?? (scope === exactScope ? undefined : storedJobStatus(exactScope, id));
  }

  function storedJobStatus(scope, id) {
    const receipt = retained.getJobStatus(scope, id);
    if (receipt?.record === 'terminal-job-status-v1') return receipt;
    // Older releases could retain the output but run out of compact status entries.
    const archived = retained.getJobArchive(scope, id)?.metadata ??
      retained.get('job', scope, id, 64 * 1024)?.metadata;
    if (Number.isSafeInteger(archived?.finished) && Number.isSafeInteger(archived.started)) {
      return terminalJobReceipt(archived);
    }
    return receipt;
  }

  async function present(job, thread, outputFormat = 'report', includeSource = true, resultLanguage, keepReceipt = false, followUpTitle, followUpAction) {
    const literal = outputFormat === 'raw_view';
    resultLanguage ??= job.resultLanguage;
    // A short job may complete while the process observer is reading its file.
    // Take the state, streams and receipt from the same side of that await.
    const observed = await job.cell?.readProcessReport();
    const pendingValue=job.waitingValue&&!job.finished ? {transfer:{pending:{name:job.waitingValue,job_id:job.id}}} : {};
    const state = jobState(job);
    const sessionTiming = job.sessionTiming ?? job.cell?.timing;
    const readableStreams = job.statusOnly ? undefined : job.streams;
    const details = {
      ...pendingValue,
      state, job_id: job.id, executable: job.executable, args: job.args, launch_cwd: job.launchCwd, exit_code: job.exitCode, signal: job.signal,
      ...(job.sourceFile&&{source_file:job.sourceFile}),
      ...(job.script&&{script:job.script}),
      ...(job.runtime&&{runtime:job.runtime}),
      ...(job.validation&&{validation:job.validation}),
      elapsed_ms: (job.finished ?? Date.now()) - job.started, ...(job.streams && { streams: job.streams }),
      ...(job.workingDirectory && {working_directory:job.workingDirectory}),
      ...(job.statusOnly && {output_available:false}),
      ...(job.error && { error: job.error }), ...(job.sessionLost && { session_lost: true }),
      ...(job.recovery && {recovery:job.recovery}), ...(job.detached && {detached:true}),
      ...(job.sessionId&&{session_id:job.sessionId}),...(job.transfer&&{transfer:job.transfer}),
    };
    const failed = executionCallFailed(state);
    const callFailed = executionCallFailed(state, followUpAction);
    const automaticPreview = outputFormat === 'raw' && !failed && !resultLanguage && (preferredFormat?.() ?? 'report') === 'report';
    const lineLimit = outputFormat !== 'raw' || automaticPreview ? previewLineCount?.() : undefined;
    const updatedLaunches = job === recovered && job.kind === 'powershell' && job.session
      ? retained.getJobLaunches(job.scope, job.id) : undefined;
    const childProcesses = observed?.text ?? updatedLaunches ?? job.launches;
    const changes=[job.sourceFile?.note,job.fileChanges].filter(Boolean).join('\n');
    const launch = [executionLine(job), childProcesses].filter(Boolean).join('\n');
    const rawPreview = {};
    const attachTiming=result=>{
      if(job.presentation)(result._meta??={})['native-execution/workbench']=job.presentation;
      if(job.script)(result._meta??={})['native-execution/script']=job.script;
      if(job.fileCommand)(result._meta??={})['native-execution/file-command']=job.fileCommand;
      // A delayed wait can outlive the five visible groups. Only a filtered
      // ticket created at launch can be used to label the recovered job.
      if(keepReceipt && job.argumentTicket && !(outputFormat==='raw_view' && job.fileCommand))
        (result._meta??={})['native-execution/arguments']=job.argumentTicket;
      if(job.sourceFile){
        (result._meta??={})['native-execution/source-file']=job.sourceFile;
        if(!job.sourceFile.ok)result.isError=true;
      }
      return recordSessionTiming(result,sessionTiming);
    };
    const rawResult = (body, jobArchive, status) => {
      // The stock error row renders the first text block instead of the widget.
      // Keep that fallback useful while retaining the original structured stream.
      const errorText = state === 'failed'
        ? rawPreview.stderrReport?.text ?? details.stderr?.text ?? rawPreview.stderr : undefined;
      const plainError = errorText && stripVTControlCharacters(errorText).trim();
      const diagnostic = plainError && !/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/u.test(plainError)
        ? previewLiteralText(plainError, 300, 3).text.trimEnd() : '';
      const fallbackBody = diagnostic ? body + '\n' + diagnostic : body;
      const result = attachTiming(response(job.sourceFile&&!job.sourceFile.ok?fallbackBody+'\n'+job.sourceFile.note:fallbackBody, details, callFailed));
      // A successful unnamed program keeps its small original response.
      // The ticket is internal to this job and never includes the source.
      if (job.sourceTicket && (job.sourceTicket.explicit || result.isError===true))
        result.structuredContent.source_revision=job.sourceTicket.revision;
      if (job.recovery) (result._meta ??= {})['native-execution/recovery'] = job.recovery;
      const original = automaticPreview && details.stdout?.encoding === 'utf8' ? details.stdout.text : undefined;
      const readable = readableRawText(original);
      if (!readable && original) {
        const preview = rawReportPreview(original, lineLimit);
        if (preview) rawPreview.stdoutReport = preview;
      }
      attachRawResultView(result, job.reportSource ?? job.source, {
        job:true, language:resultLanguage, launch,
        preview:Object.keys(rawPreview).length ? rawPreview : undefined, readable, title:followUpTitle ?? job.title,
        fileChanges:changes, jobArchive, status:status ?? (diagnostic ? body : undefined),
      });
      return result;
    };
    const languageReport = outputFormat === 'report' && Object.hasOwn(runtimeTitles, job.kind);
    const showExecution = languageReport && includeSource;
    const followUpOutcome = languageReport && keepReceipt && state === 'completed' && !job.statusOnly
      ? executionOutcome(job) : '';
    const widget = (result, output, jobArchive) => {
      attachTiming(result);
      if (job.recovery) (result._meta ??= {})['native-execution/recovery'] = job.recovery;
      if (literal || languageReport) {
        // A file wait needs its masked command alongside the status, even before completion.
        const source = !includeSource && (job.finished || job.fileCommand) ? job.reportSource ?? job.source : undefined;
        attachJobOutputView(result, {source:includeSource, combined:!literal}, output, launch,
          followUpTitle ?? job.title, changes, jobArchive, source);
      }
      return result;
    };
    const view = (body, isError = false) => {
      if (!includeSource || !literal) {
        const source = includeSource ? reportCodeFence(job.reportSource ?? job.source) + '\n\n' : '';
        const execution = showExecution ? launch
          : [followUpOutcome, languageReport && childProcesses].filter(Boolean).join('\n');
        return response(source + body + (execution ? '\n\n' + execution : '') + (job.sourceFile?'\n\n'+job.sourceFile.note:''), undefined, isError);
      }
      return {content:[{type:'text',text:job.source},{type:'text',text:body}], ...(isError && {isError:true})};
    };
    // A small completed result can ride in the existing MCP data link. Larger streams use the existing paging path.
    const inlineOriginal = (outputFormat === 'report' || literal) && readableStreams &&
      Object.values(readableStreams).reduce((sum, item) => sum + item.bytes, 0) <= INLINE_JOB_RECEIPT_BYTES ? {} : undefined;
    const jobLink = shown => {
      const value = {
        state, job_id:job.id, executable:job.executable, launch_cwd:job.launchCwd,
        ...pendingValue,
        ...(job.validation&&{validation:job.validation}),
        ...(job.recovery && {recovery:job.recovery}), ...(job.detached && {detached:true}),
        ...(job.sessionId&&{session_id:job.sessionId}),...(job.transfer&&{transfer:job.transfer}),
        ...(job.workingDirectory && {working_directory:job.workingDirectory}),
        exit_code:job.exitCode, signal:job.signal,
        ...(job.finished && {
          streams:job.streams, ...(inlineOriginal && {original:inlineOriginal}),
          ...(job.statusOnly && {output_available:false}),
          ...(job.sessionLost && {session_lost:true}),
        }),
      };
      if (details.diagnostic) value.diagnostic = details.diagnostic;
      return withJobReceipt(shown, value, job.finished ? 'Сведения об исходном выводе' : 'Сведения о запуске');
    };
    if (!job.finished) {
      if (!job.wasYielded && !keepReceipt) {
        job.wasYielded = true;
        rememberPending(job, state);
      }
      const progress = state === 'stopping' ? 'Останавливается.' :
        sessionTiming?.dispatch === 'queued' ? 'В очереди сеанса.' : 'Продолжается в фоне.';
      const body = (job.detached ? 'Отдельное задание выполняется в фоне.' : progress) + ' Запуск «' + job.id + '».' +
        (job.waitingValue?'\nДождитесь завершения, чтобы получить «'+job.waitingValue+'».':'')+
        (job.matlab&&state==='running'?'\nMATLAB ещё работает. Продолжайте ожидать тот же job_id с wait_ms:15000 до итогового состояния.':'');
      if (outputFormat === 'raw') return rawResult(body);
      return widget(jobLink(view(body)), {status:body});
    }
    const summary = [job.error, REASONS[state], job.sessionLost && !job.error ? 'Переменные этого сеанса больше недоступны.' : undefined, state === 'no_matches' ? 'Совпадений нет.' : undefined, job.statusOnly ? OUTPUT_UNAVAILABLE : undefined].filter(Boolean);
    if (job.recovery) summary.unshift(job.recovery.message);
    if(job.sessionId&&job.sessionId!=='main')summary.push('Сеанс «'+job.sessionId+'».');
    if(job.transfer)summary.push(describeTransfer(job.transfer));
    if (sessionTiming?.dispatch === 'not_dispatched' && !job.error) summary.push('Код не выполнялся.');
    const widgetStatus = [...summary];
    if (state === 'failed') widgetStatus.push('Код завершения: ' + (job.exitCode ?? job.signal ?? 'неизвестен') + '.');
    const pagedAccess = job.outputRetained ? 'доступен по страницам.' : 'доступен по страницам в текущем подключении.';
    const literalOutput = [];
    const widgetStreams = {};
    let showJob = false;
    let originalStreamDiffers = false;
    if (readableStreams) for (const stream of ['stdout', 'stderr']) {
      const { bytes } = readableStreams[stream];
      if (inlineOriginal && !bytes) inlineOriginal[stream] = {base64:''};
      if (!bytes) continue;
      if (bytes <= INLINE_BYTES || outputFormat !== 'raw') {
        const received = await range(job.handles[stream], 0, Math.min(INLINE_BYTES, bytes));
        if (inlineOriginal) inlineOriginal[stream] = {base64:received.toString('base64')};
        if (outputFormat !== 'raw') {
          const partial = bytes > received.length;
          const prefix = partial ? received.subarray(0, 4096) : received;
          const language = stream === 'stdout' ? resultLanguage : undefined;
          let sample;
          try {
            const decodedPrefix = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(prefix, {stream:partial});
            // The preview may end inside the next terminal instruction.
            const completePrefix = partial ? decodedPrefix.replace(/(?:\x1b|(?:\x1b\[|\x9b)[0-?]*[ -/]*|(?:\x1b\]|\x9d)[^\x07\x1b\x9c]*)$/u, '') : decodedPrefix;
            const printableText = stripVTControlCharacters(completePrefix);
            if (!/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(printableText)) {
              // Color is interpreted only by the widget. The readable report below uses plain text.
              sample = {text:completePrefix, language};
            }
          } catch { /* Show binary bytes as base64. */ }
          widgetStreams[stream] = {...(sample ?? {text:prefix.toString('base64'), language:'base64'}), partial};
        }
        // Display a prefix only through its last complete line. It can end
        // mid-record or mid-codepoint; the original byte stream remains intact.
        const cut = bytes > INLINE_BYTES ? received.lastIndexOf(10) + 1 : received.length;
        const visible = received.subarray(0, cut || received.length);
        let data = decoded(visible);
        if (!cut && bytes > INLINE_BYTES) {
          try { data = {encoding:'utf8', text:new TextDecoder('utf-8', {fatal:true}).decode(visible,{stream:true})}; }
          catch { /* Keep the binary classification. */ }
        }
        let psFileText;
        if ((job.powerShellFile || job.kind==='powershell') && state === 'failed' && stream === 'stderr' &&
            (!job.powerShellFile || readableStreams.stdout?.bytes === 0) && bytes <= INLINE_BYTES) {
          if (data.encoding === 'base64' && powerShellErrorId(visible))
            psFileText = await powerShellFileText(job, visible);
          let diagnostic = powerShellFileDiagnostic(psFileText?.text ?? data.text);
          if(diagnostic&&!job.powerShellFile&&!job.projectRoot){
            diagnostic={...diagnostic,message:diagnostic.code==='powershell_registry_access'?
              'PowerShell не получил доступ к реестру. Сверьте ограничения текущего профиля до повтора.':
              'PowerShell не завершил проверку разрешений. Сверьте политику запуска файлов в текущем профиле. Эта ошибка не означает, что модуль нужно переустановить.'};
          } else if(diagnostic&&!job.powerShellFile){
            diagnostic={...diagnostic,message:diagnostic.code==='powershell_registry_access'?
              'PowerShell не получил доступ к реестру при работе с модулем проекта. Проверьте текущий профиль.':
              'PowerShell не завершил проверку разрешений для модуля проекта. Проверьте доступ к реестру и политику запуска файлов.'};
          }
          if (diagnostic) {
            details.diagnostic = diagnostic;
            widgetStatus.push(diagnostic.message);
            if (!literal) summary.push(diagnostic.message);
          }
        }
        if ((job.projectRoot || job.restrictedBun) && job.kind==='bun' && state==='failed' && stream==='stderr' &&
            bytes<=INLINE_BYTES && /(?:^|\n)(?:ResolveMessage|error): Cannot find (?:package|module) /u.test(stripVTControlCharacters(data.text??''))) {
          const message='Bun не нашёл зависимость в выбранной среде. Проверьте версию и доступ к каталогу пакета в node_modules. В ограниченном профиле EPERM при чтении каталога может мешать импорту даже при доступном файле. Не переустанавливайте пакет по одному этому сообщению.';
          details.diagnostic={code:job.projectRoot?'bun_project_import':'bun_restricted_import',message};
          widgetStatus.push(message);
          if(!literal)summary.push(message);
        }
        if (outputFormat === 'raw' && bytes <= INLINE_BYTES) {
          details[stream] = data;
          if (failed && stream === 'stderr' && data.encoding === 'base64' &&
              job.kind === 'powershell' && powerShellErrorId(visible)) {
            const legacy = psFileText ?? await powerShellFileText(job, visible);
            if (legacy) {
              const original = legacy.text.trimEnd();
              const {text} = previewLiteralText(original, 1600, 8);
              rawPreview.stderrReport = {text, partial:text !== original, language:'text'};
            }
          }
        }
        const displayText = (literal || outputFormat === 'report') && data.encoding === 'utf8'
          ? stripVTControlCharacters(data.text) : undefined;
        const printable = displayText !== undefined && !/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/u.test(displayText);
        originalStreamDiffers ||= printable && displayText !== data.text;
        if (literal) {
          if (printable) {
            const startupProgressOnly = job.kind === 'powershell' && stream === 'stderr' &&
              bytes <= INLINE_BYTES && powershellDiagnosticText(displayText, job.inlineSource) === '';
            originalStreamDiffers ||= startupProgressOnly;
            const shown = startupProgressOnly ? '' : bytes > INLINE_BYTES ? previewLiteralText(displayText, undefined, lineLimit).text : displayText;
            if (shown) literalOutput.push({stream, shown, language:outputLanguage(displayText)});
          } else {
            summary.push(stream === 'stderr' ? 'Двоичный поток ошибок.' : 'Двоичный вывод.');
            showJob = true;
          }
        }
        if (outputFormat === 'report') {
          if (printable) {
            const plainText = displayText.replace(/\r\n?/g, '\n').trimEnd();
            const psDiagnostic = job.kind === 'powershell' && stream === 'stderr' && hasPowerShellDiagnostic(displayText);
            const partialDiagnostic = psDiagnostic && bytes > structuredPreviewMaxBytes;
            let projection;
            let powerShellError;
            // Use a bounded byte prefix. The complete-line preview can stop at
            // the CLIXML header or discard the start of a long JSON record.
            if (bytes > INLINE_BYTES && (psDiagnostic ||
                bytes <= structuredPreviewMaxBytes && /[\[{"]/.test(received.toString('utf8')))) {
              const full = decoded(await range(job.handles[stream], 0, Math.min(bytes, structuredPreviewMaxBytes)), partialDiagnostic);
              if (full.encoding === 'utf8') {
                const fullText = stripVTControlCharacters(full.text);
                projection = psDiagnostic
                  ? powershellDiagnosticText(fullText, job.inlineSource, partialDiagnostic) : reportTextPreview(fullText);
                if (failed && psDiagnostic) powerShellError = powershellErrorExcerpt(fullText, job.inlineSource);
              }
            } else if (psDiagnostic && bytes <= INLINE_BYTES) {
              projection = powershellDiagnosticText(displayText, job.inlineSource);
            }
            let formattedText = projection ?? formatResultText(plainText, false, false,
              stream === 'stdout' && bytes <= INLINE_BYTES && !failed ? resultLanguage : undefined);
            if (!psDiagnostic && bytes <= INLINE_BYTES && hasWideReportLine(formattedText)) {
              const clean = reportTextPreview(plainText);
              if (clean !== undefined && !hasWideReportLine(clean)) formattedText = clean;
            }
            const compact = keepReceipt || bytes > INLINE_BYTES;
            const shortPreview = keepReceipt || (failed && bytes > INLINE_BYTES);
            let formatted = compact ? previewReportText(formattedText, shortPreview ? 1600 : undefined, shortPreview ? 8 : lineLimit).text : formattedText;
            if (compact && psDiagnostic && projection && (partialDiagnostic || !formatted)) {
              formatted = outputPagePreview(projection, partialDiagnostic, Math.min(lineLimit, 5));
            } else if (compact && !formatted && !psDiagnostic && projection === undefined && plainText.trim()) {
              const excerpt = previewLiteralText(plainText, 640, 2).text;
              if (excerpt) formatted = codeBlock(excerpt, 'text');
            }
            if (failed && partialDiagnostic && !powerShellError) {
              powerShellError = await readPowerShellError(job.handles[stream], bytes, job.inlineSource);
            }
            if (powerShellError) {
              const excerpt = previewLiteralText(powerShellError, 640, 4).text;
              if (excerpt && !formatted.includes(excerpt)) {
                formatted = [formatted, excerpt].filter(Boolean).join('\n\n');
              }
            }
            if (failed && stream === 'stderr' && bytes > INLINE_BYTES && !psDiagnostic) {
              const excerpt = await readStderrTail(job.handles[stream], bytes);
              if (excerpt && !formatted.includes(excerpt)) {
                formatted = [formatted, codeBlock('…\n' + excerpt, 'text')].filter(Boolean).join('\n\n');
                const firstLines = previewLiteralText(plainText, 1600, 8).text;
                const styledHead = styledLogLines(widgetStreams.stderr.text.split(/\r\n?|\n/), firstLines);
                const separator = styledHead === firstLines ? '\n…\n' : '\x1b[0m\n…\n';
                widgetStreams.stderr = {text:[styledHead, excerpt].filter(Boolean).join(separator), language:'text', partial:true};
              }
            }
            const hiddenPowerShellDiagnostic = psDiagnostic && (projection === undefined || projection === '') && !powerShellError;
            if (hiddenPowerShellDiagnostic) {
              if (failed) {
                formatted = 'PowerShell завершился с ошибкой; полный stderr доступен в исходном выводе.';
                const original = widgetStreams.stderr;
                widgetStreams.stderr = {text:formatted, language:'text', partial:original.partial,
                  ...(!original.partial && {original:original.text})};
              } else {
                formatted = '';
                delete widgetStreams.stderr;
              }
              originalStreamDiffers = true;
            } else if (psDiagnostic && (projection !== undefined || powerShellError)) {
              const original = widgetStreams.stderr;
              if (formatted && formatted !== original.text) {
                widgetStreams.stderr = {text:formatted, language:'text', partial:original.partial,
                  ...(!original.partial && {original:original.text})};
              }
            }
            if (state === 'completed' && stream === 'stdout' && bytes > INLINE_BYTES && lineLimit >= 5 &&
                projection === undefined && isPlainReportLog(plainText)) {
              const tailBytes = await range(job.handles.stdout, bytes - 4096, 4096);
              const firstLF = tailBytes.indexOf(10);
              const ending = firstLF >= 0 ? decoded(tailBytes.subarray(firstLF + 1)) : undefined;
              const plainEnding = ending?.encoding === 'utf8' ? stripVTControlCharacters(ending.text) : '';
              const tail = plainEnding ? reportTailPreview(plainEnding) : '';
              const head = previewReportText(formattedText, 1200, Math.min(4, lineLimit - 2)).text;
              if (head && tail && !head.includes(tail)) {
                formatted = head + '\n\n…\n\n' + tail;
                const headRows = widgetStreams.stdout.text.split(/\r\n?|\n/);
                const tailRows = ending.text.split(/\r\n?|\n/).filter(row => stripVTControlCharacters(row).trim());
                const styledTail = styledLogLines(tailRows.slice(-tail.split('\n').length), tail);
                const styledHead = styledLogLines(headRows, head);
                const separator = styledHead === head ? '\n\n…\n\n' : '\x1b[0m\n\n…\n\n';
                widgetStreams.stdout = {text:styledHead + separator + styledTail, language:'text', partial:true};
              }
            }
            if (formatted) summary.push(formatted);
            // A hidden progress stream is still accessible through the output receipt.
            if (formatted !== plainText && !hiddenPowerShellDiagnostic) showJob = true;
          } else {
            const legacy = data.encoding === 'base64' ? psFileText ?? await powerShellFileText(job, visible, bytes > visible.length) : undefined;
            const diagnostic = !legacy && job.kind === 'powershell' && stream === 'stderr'
              ? await legacyPowerShellError(visible) : undefined;
            if (legacy || diagnostic) {
              const value = (legacy?.text ?? diagnostic).replace(/\r\n?/g, '\n').trimEnd();
              const excerpt = bytes > INLINE_BYTES || keepReceipt ? previewLiteralText(value, 1600, lineLimit).text : value;
              summary.push([legacy?.label, excerpt].filter(Boolean).join('\n'));
              widgetStreams[stream] = {text:excerpt, language:stream === 'stdout' ? resultLanguage ?? 'text' : 'text',
                partial:bytes > visible.length || excerpt !== value};
              if (legacy && !widgetStatus.includes(legacy.label)) widgetStatus.push(legacy.label);
            } else if (bytes <= INLINE_BYTES) {
              summary.push((stream === 'stderr' ? 'Двоичный поток ошибок' : 'Двоичный вывод') +
                ' · ' + bytes.toLocaleString('ru') + ' байт.');
            }
            showJob = true;
          }
        }
      }
      if (bytes > INLINE_BYTES) {
        if (outputFormat === 'raw') {
          try {
            const sample = await range(job.handles[stream], 0, 1536);
            const text = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(sample, {stream:true});
            if (!text.includes('\0')) {
              if (stream === 'stdout' && automaticPreview && bytes <= structuredPreviewMaxBytes && /[\[{"]/.test(text)) {
                const full = decoded(await range(job.handles[stream], 0, bytes));
                const preview = full.encoding === 'utf8' ? rawReportPreview(full.text, lineLimit) : undefined;
                if (preview?.formatted) rawPreview.stdoutReport = preview;
              }
              rawPreview[stream] = text;
              if (failed && stream === 'stderr') {
                const ending = await readStderrTail(job.handles[stream], bytes, 240);
                if (ending) rawPreview.stderr = previewLiteralText(text, 150, 1).text.trimEnd() + '\n…\n' + ending;
              }
            }
          } catch { /* A display-only excerpt must not prevent retrieval of an original. */ }
        }
        summary.push((stream === 'stderr' ? 'Ошибки' : 'Вывод') + ': ' + bytes.toLocaleString('ru') + ' байт. Полный вывод запуска «' + job.id + '» ' + pagedAccess);
      }
    }
    if ((!showExecution || (job.exitCode == null && !job.signal)) &&
        (state === 'failed' || (job.statusOnly && state === 'completed'))) {
      summary.push('Код завершения: ' + (job.exitCode ?? job.signal ?? 'неизвестен') + '.');
    }
    const needsPages = Object.values(readableStreams ?? {}).some(s => s.bytes > INLINE_BYTES);
    const jobArchive = needsPages ? jobCardGrant(job, thread) : undefined;
    if (originalStreamDiffers && !inlineOriginal) showJob = true;
    if (outputFormat === 'raw') {
      const coversPages = jobArchive && Object.entries(readableStreams)
        .every(([stream, info]) => info.bytes <= INLINE_BYTES || jobArchive.streams[stream]);
      return rawResult(summary.join('\n') || 'Запуск завершён.', jobArchive, coversPages ? widgetStatus.join('\n') : undefined);
    }
    if (showJob && !needsPages && !inlineOriginal) summary.push('Исходный вывод запуска «' + job.id + '» ' + pagedAccess);
    if (literalOutput.length) {
      const first = literalOutput[0];
      const body = literalOutput.length === 1 ? first.shown
        : literalOutput.map(part => (part.stream === 'stderr' ? 'Поток ошибок:\n' : '') + part.shown).join('\n\n');
      // Preserve the output language when it is the only part of the result.
      // When there is also a status, both are displayed as one literal text block.
      summary.unshift(summary.length ? body : codeBlock(body, resultLanguage ?? (literalOutput.length === 1 ? first.language : 'text')));
    }
    const noOutput = failed ? 'Запуск завершился с ошибкой без вывода.' : 'Программа завершилась без вывода.';
    const shown = view(summary.join('\n\n') || noOutput, callFailed);
    const needsReceipt = keepReceipt || failed || needsPages || showJob || job.pendingChildExit;
    if (!job.wasYielded && !keepReceipt && !needsReceipt && !originalStreamDiffers &&
        !showJob && !needsPages && job.streams) {
      job.reclaimable = true; // The response contains the result and exposes no reference to this job.
    }
    return widget(needsReceipt || originalStreamDiffers ? jobLink(shown) : shown, {
      ...widgetStreams.stdout, stderr:widgetStreams.stderr,
      status:widgetStatus.join('\n') || (widgetStreams.stdout || widgetStreams.stderr ? '' : noOutput),
    }, jobArchive);
  }

  async function streamPagePreview(job, stream, data, offset, more, bytes, maxLines, startsWithinLine, literalLanguage) {
    if (!data.length) return bytes ? 'На этой позиции вывод закончился.' : 'Этот поток пуст.';

    let text = decodeOutputPage(data, offset, more);
    if (text === undefined) {
      if (!literalLanguage) {
        const page = await powerShellFileText(job, data, offset > 0 || more);
        if (page) return page.label + '\n' + outputPagePreview(page.text, more, maxLines, startsWithinLine);
      }
      const legacy = !offset && !more && job.kind === 'powershell' && stream === 'stderr' ? await legacyPowerShellError(data) : undefined;
      return legacy ? outputPagePreview(legacy, false, maxLines) : 'Двоичный фрагмент. Исходные байты доступны по ссылке.';
    }
    if (text.includes('\0')) return 'Двоичный фрагмент. Исходные байты доступны по ссылке.';

    if (literalLanguage) {
      const excerpt = outputPagePreview(text, more, maxLines, startsWithinLine);
      return codeBlock(excerpt, literalLanguage === 'auto' ? outputLanguage(text) : literalLanguage);
    }
    if (!offset && job.kind === 'powershell' && stream === 'stderr') {
      const diagnostic = powershellDiagnosticText(text, job.inlineSource, more);
      if (diagnostic !== undefined) return outputPagePreview(diagnostic, more, maxLines);
    }
    if (!offset && !more) text = formatResultText(text, false);
    return outputPagePreview(text, more, maxLines, startsWithinLine);
  }

  async function output(job, {stream, offset = 0, limit_bytes = PAGE_BYTES, tail_bytes, title, preview, output_format:format, result_language:language}) {
    if (job.statusOnly) throw Error(OUTPUT_UNAVAILABLE);
    if (!job.streams) throw Error('Полный вывод доступен после завершения запуска.');
    const { bytes, sha256 } = job.streams[stream];
    if (tail_bytes !== undefined) offset = Math.max(0, bytes - tail_bytes);
    if (offset > bytes) throw Error('Смещение выходит за границы потока.');
    const handle = job.handles[stream];
    const preceding = offset < bytes ? Math.min(3, offset) : 0;
    const length = Math.min(limit_bytes, bytes - offset);
    const lookahead = Math.min(3, bytes - offset - length);
    const read = await range(handle, offset - preceding, preceding + length + lookahead);
    const boundary = preceding + length;
    const content = read.subarray(preceding, boundary);
    const startsWithinLine = preceding > 0 && ![10, 13].includes(read[preceding - 1]);
    const consumed = offset + content.length;
    // Keep the byte receipt unchanged. Boundary bytes are only for displaying complete UTF-8 characters.
    const utf8 = {};
    const head = unfinishedUtf8(read, preceding);
    if (head && head.missing <= content.length &&
        decoded(read.subarray(head.start, preceding + head.missing)).encoding === 'utf8') {
      utf8.skip = head.missing;
    }
    const tail = unfinishedUtf8(read, boundary);
    if (tail && tail.start >= preceding && boundary + tail.missing <= read.length &&
        decoded(read.subarray(tail.start, boundary + tail.missing)).encoding === 'utf8') {
      utf8.tail = read.subarray(boundary, boundary + tail.missing).toString('base64');
    }
    const displayBoundary = utf8.skip || utf8.tail ? utf8 : undefined;
    const lineStart = preceding > 0 && !startsWithinLine && content.length > 0;
    const record = { base64: content.toString('base64'), offset, next_offset: consumed < bytes ? consumed : null,
      bytes, sha256, ...(displayBoundary && {utf8:displayBoundary}), ...(lineStart && {line_start:true}) };
    const byteRange = outputPageRange(offset, consumed, bytes);
    const originalTitle = job.title + ' · ' + (stream === 'stdout' ? 'вывод' : 'ошибки');
    const caption = title?.trim();
    // Codex App adds the reading action when it displays a resource link.
    const resourceCaption = caption?.match(/^прочитать\s+(.+)$/iu)?.[1] ??
      (stream === 'stdout' ? 'вывод' : 'ошибки') + ' · «' + (caption || job.title) + '»';
    const blocks = [{
      type: 'resource_link', uri: 'data:application/json;base64,' + Buffer.from(JSON.stringify(record)).toString('base64'),
      name: stream, title: resourceCaption + ' · ' + byteRange,
      ...(caption && { description: originalTitle + ' · ' + byteRange }),
      mimeType: 'application/json',
    }];
    const pageFormat = format ?? (preview === false ? 'report' : preferredFormat?.() ?? 'report');
    const literalLanguage = pageFormat === 'raw_view' ? language ?? 'auto' : undefined;
    const derived = !descriptiveTitle(title) && followUpLabel(job, stream === 'stderr' ? 'stderr' : 'Вывод');
    const result = {content:blocks, ...(derived && {_meta:{'native-execution/title':derived}})};
    if (preview === false && !literalLanguage) return result;

    const maxLines = preview === true || offset === 0 || tail_bytes !== undefined || limit_bytes !== PAGE_BYTES ? 3 : 1;
    const excerpt = await streamPagePreview(job, stream, content, offset, record.next_offset !== null, bytes, maxLines, startsWithinLine, literalLanguage);
    if (preview !== false) {
      const paged = content.length && (offset > 0 || record.next_offset !== null);
      blocks.push({type:'text', text:paged ? byteRange + '\n\n' + excerpt : excerpt});
    }
    if (!literalLanguage) return result;

    return attachReadPageView(result, derived || caption || originalTitle, byteRange, excerpt,
      literalLanguage === 'auto' ? undefined : literalLanguage, displayBoundary);
  }

  async function handle(message, request) {
    const { name, arguments: p, _meta } = message.params;
    let validated = false, releaseDispatch;
    try {
      validate(name, p);
      validated = true;
      const auth = authority(_meta);
      auth.project=environmentRoot(p);
      if (name === 'exec_wait' && p.job_ids) return await jobGroup(auth,p,request?.abort?.signal);
      const observesJob = name === 'exec_wait' || name === 'exec_output';
      const reset = name === 'exec_session_reset';
      const pinned = request && Object.hasOwn(runtimeTitles, name) &&
        p.mode !== 'isolated' && p.mode !== 'detached' && p.session_id !== 'auto' &&
        (p.session_id !== undefined || p.script_path === undefined);
      if (pinned || reset) {
        releaseDispatch = await sessions.acquireDispatch(auth.sessionScope, reset ? p.language : name,
          pythonInterpreterPath(p.interpreter)??auth.project, sessionDirectory(executionDirectory(p.cwd), auth),
          nameForSession(p, {reset}));
        if (request) {
          request.releaseDispatch = releaseDispatch;
          checkStart(request);
        }
      }
      if (!observesJob) await sessions.authorize({...auth, scope: auth.sessionScope});
      // Waiting owns a subscription, never the running job or its session.
      if (request && !observesJob) return await start(name, p, auth, request);
      if (name === 'exec_session_reset') {
        if (p.interpreter !== undefined && p.language !== 'python')
          throw Error('Параметр interpreter применяется только к Python.');
        const interpreter = pythonInterpreterPath(p.interpreter);
        const directory = sessionDirectory(executionDirectory(p.cwd), auth);
        return response(await sessions.reset(auth.sessionScope, p.language, interpreter, directory,nameForSession(p,{reset:true})) ? 'Сеанс очищен.' : 'Активного сеанса нет.');
      }
      const job = getJob(p.job_id, auth.sessionScope, auth.scope);
      const showReceipt = name !== 'exec_output' && p.output_format !== 'raw';
      if (job.statusReceipt) {
        const {state, exit_code, signal, finished_at_ms, elapsed_ms, session_lost, session_timing} = job.statusReceipt;
        const status = {state, job_id:job.id, exit_code, signal, finished_at_ms, elapsed_ms,
          ...(job.statusReceipt.validation && {validation:job.statusReceipt.validation}),
          output_available:false, ...(session_lost && {session_lost:true})};
        const exit = exit_code != null ? ' Код завершения: ' + exit_code + '.' : signal ? ' Сигнал: ' + signal + '.' : '';
        const skipped = session_timing?.dispatch === 'not_dispatched' ? ' Код не выполнялся.' : '';
        const verdict = status.validation?.ok===false?' Проверка выявила ошибки.':'';
        const body = TERMINAL_STATUS[state] + exit + skipped + verdict + ' ' + OUTPUT_UNAVAILABLE;
        const result = response(body, p.output_format === 'raw' ? status : undefined,
          name === 'exec_output' || executionCallFailed(state, name === 'exec_job' ? p.action : undefined));
        if (showReceipt) withJobReceipt(result, status, 'Сведения о запуске');
        return recordSessionTiming(result, session_timing);
      }
      if (job.unconfirmed) {
        const prefix = name === 'exec_output' ? 'Исходный вывод недоступен. ' :
          p.action === 'cancel' ? 'Отмену подтвердить не удалось. ' : '';
        const last = job.lastKnown === 'stopping' ? (STOP_REQUEST[job.stopRequest] ?? 'Запрошена остановка.') : 'Фоновый запуск был принят.';
        const body = prefix + last + ' Итог запуска неизвестен. ' +
          'Часть действий могла выполниться. Перед повтором проверьте результат.';
        const status = {
          state: 'unknown', job_id: job.id, last_known_state: job.lastKnown,
          last_observed_at_ms: job.observedAt, exit_code: null, signal: null,
          ...(job.stopRequest && {last_stop_request: job.stopRequest}),
        };
        const shown = response(body, p.output_format === 'raw' ? status : undefined, true);
        return showReceipt ? withJobReceipt(shown, status, 'Сведения о запуске') : shown;
      }
      job.readers = (job.readers ?? 0) + 1;
      try {
        if (name === 'exec_output') return await output(job, p);
        if (name === 'exec_job' && p.action === 'cancel') stop(job, 'cancelled');
        const waitMs = p.wait_total_ms ?? p.wait_ms ?? WAIT_DEFAULT;
        if (name==='exec_wait') {
          if (!job.finished && waitMs>0) await waitForJobs([job.done],waitMs,'any',request?.abort?.signal);
          if (request?.cancelled) return;
        } else if (p.action !== 'status') await until(job.done, waitMs);
        const includeSource = Boolean(job.finished) && (job.sourceInStart !== true || p.output_format === 'raw_view');
        const action = name === 'exec_wait' ? (p.wait_ms === 0 ? 'status' : 'wait') : p.action;
        const suppliedTitle = descriptiveTitle(p.title);
        // Code Mode commonly reuses the start title on every poll. Keep a
        // meaningful custom title, but distinguish repeated waits in the tab strip.
        const repeatedTitle = suppliedTitle && suppliedTitle.trim() === job.title?.trim();
        const stage = action === 'wait' && repeatedTitle
          ? job.finished ? 'Итог' : 'Ожидание ' + (job.waitNumber = (job.waitNumber ?? 0) + 1)
          : jobActionLabels[action] ?? executionTitle(name, p);
        const visibleTitle = suppliedTitle && !repeatedTitle ? suppliedTitle : followUpLabel(job, stage);
        return await present(job, auth.thread, p.output_format, includeSource, p.result_language, true, visibleTitle, action);
      } finally {
        job.readers--;
      }
    } catch (error) {
      if (!Object.hasOwn(runtimeTitles, name)) return response(error.message, undefined, true);
      const argv = validated && typeof p.script_path === 'string' ? [p.script_path, ...(p.args ?? [])] : [];
      return rejectedExecution(name, p, error.message, argv);
    } finally {
      if (request) request.releaseDispatch?.();
      else releaseDispatch?.();
    }
  }

  return {
    tools: executionTools,
    inspectEnvironment,
    readSourceFile,
    discoverPrimary,
    writeSourceFile,
    captureStream,
    readJobCard,
    readSettledJob,
    readJobStatus,
    watchJobs,
    handles(message) {
      return message.method === 'tools/call' && message.id !== undefined && allowedNames.has(message.params?.name);
    },
    cancelRequest(id) {
      const request = requests.get(id);
      if (!request) return false;
      request.cancelled = true;
      request.abort?.abort();
      if (request.job) stop(request.job, 'cancelled');
      return true;
    },
    async call(message, activity) {
      const observer = message.params.name === 'exec_wait';
      if (['exec_job', 'exec_output', 'exec_session_reset'].includes(message.params.name)) return handle(message);
      const request = { cancelled: false, activity, arrived: performance.now(), ...(observer && {abort:new AbortController()}) };
      requests.set(message.id, request);
      try {
        request.done = handle(message, request);
        const result = await request.done;
        // The MCP client has stopped waiting for this request.
        if (!request.cancelled) return result;
      } finally {
        requests.delete(message.id);
      }
    },
    async close() {
      closing = true;
      for (const request of requests.values()) request.abort?.abort();
      for (const job of jobs.values()) stop(job, 'cancelled');
      metadataReader?.dispose();
      await sessions.close();
      await Promise.allSettled([...retiringReaders]);
      const preparing = [...requests.values()].filter(request => !request.job);
      await Promise.allSettled(preparing.map(request => request.done));
      await Promise.allSettled([...jobs.values()].map(job => job.done));
      await archiveWriter?.close();
      await Promise.allSettled([...jobs.values()].map(forget));
    },
  };
}
