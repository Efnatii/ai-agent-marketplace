import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {outputPageRange} from './native-repl-card-budget.mjs';
import {nativePageExcerpt, recordedNativePage, summarizeNativePages} from './native-code-mode-native-pages.mjs';
import {recordServicePage, summarizeServicePages} from './native-code-mode-service-pages.mjs';
import {recordedCodeModeCallId, recordedCodeModeParent} from './native-code-mode-parent.mjs';
import {inlineJobOperation, nativeScriptLanguage, guestLanguage, extraLanguages, revisionLanguages} from './native-inline-routing.mjs';
import {codeBlock, codeFromRawRevision, descriptiveTitle, isLegacyExecutionView, latestViewUri} from './native-raw-view.mjs';

const namePattern = /^[a-zA-Z][\w.-]{0,119}$/u;
const fingerprintPattern = /^[a-f0-9]{64}$/u;
const contextTurnPattern = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/iu;
const contextTurnEvents = new Set(['task_started', 'task_complete', 'turn_aborted']);
const pathPattern = /^[^\u0000-\u001f\u007f]+$/u;
const changeTypes = new Set(['add', 'delete', 'update']);
const changeStatuses = new Set(['completed', 'failed', 'declined', 'inProgress']);
const fileChangePageSize = 10;
const toolActivityPageSize = 12;
const toolStatuses = new Set(['completed', 'failed', 'declined', 'interrupted', 'inProgress']);
const inlineLanguages = new Set(['python', 'powershell', 'bun']);
const jobStates = new Set(['running', 'stopping', 'completed', 'failed', 'error', 'cancelled', 'timeout', 'no_matches', 'unknown']);
const terminalJobStates = new Set(['completed', 'failed', 'error', 'cancelled', 'timeout', 'no_matches']);
const errorCodes = new Set(['execution_timeout', 'execution_reset', 'reference_error', 'type_error', 'syntax_error']);
const jobDataUri = /^data:application\/json;base64,([A-Za-z0-9+/]+={0,2})$/u;

function object(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function recordedTime(value) {
  if (typeof value === 'string' && value.length <= 48 && Number.isFinite(Date.parse(value))) return value;
}

function updateNames(target, patch) {
  if (patch === null) target.clear();
  if (!object(patch)) return;
  for (const [name, value] of Object.entries(patch)) {
    if (!namePattern.test(name)) continue;
    if (typeof value === 'string') target.add(name);
    if (value === null) target.delete(name);
  }
}

function nativeSkillPath(key) {
  if (!key.includes('native-execution')) return;
  try {
    const parts = JSON.parse(key);
    const file = Array.isArray(parts) && parts.at(-1);
    if (typeof file === 'string' && pathPattern.test(file) &&
        /(?:^|[/\\])native-execution[/\\]SKILL\.md$/iu.test(file)) return file;
  } catch {}
}

function updateSkills(target, patch, source) {
  if (patch === null || patch?.entries === null) target.clear();
  if (!object(patch?.entries)) return;
  for (const [key, value] of Object.entries(patch.entries)) {
    const file = nativeSkillPath(key);
    if (!file) continue;
    if (value === null) {
      target.delete(key);
    } else if (object(value)) {
      const next = target.get(key) ?? {file};
      if (typeof value.shown === 'boolean') {
        next.shown = value.shown;
        next.catalogSource = source;
      }
      if (value.fingerprint === null) {
        delete next.fingerprint;
        delete next.fingerprintSource;
      }
      if (typeof value.fingerprint === 'string' && fingerprintPattern.test(value.fingerprint)) {
        next.fingerprint = value.fingerprint;
        next.fingerprintSource = source;
      }
      target.set(key, next);
    }
  }
}

function summarizeContext(records, latestTurn) {
  let tools;
  const builtins = new Set();
  const hostSkills = new Map();
  const skills = new Map();
  let agents;
  let agentsSource;
  let snapshot;
  for (const {state, source} of records.reverse()) {
    if (state.agents_md === null) {
      agents = undefined;
      agentsSource = undefined;
    }
    if (object(state.agents_md)) {
      agents = {...agents, ...state.agents_md};
      if (typeof state.agents_md.text === 'string') agentsSource = source;
    }
    if (object(state.tools) || state.tools === null) {
      tools ??= new Set();
      updateNames(tools, state.tools);
    }
    updateNames(builtins, state.top_level_tools);
    updateSkills(hostSkills, state.host_skills, source);
    updateSkills(skills, state.skills, source);
    if (['agents_md', 'tools', 'top_level_tools', 'host_skills', 'skills']
      .some(key => Object.hasOwn(state, key))) snapshot = source;
  }
  const instructions = typeof agents?.text === 'string' ? {
    bytes:Buffer.byteLength(agents.text),
    sha256:createHash('sha256').update(agents.text).digest('hex'),
    source:agentsSource,
    ...(typeof agents.directory === 'string' && pathPattern.test(agents.directory) &&
      {directory:agents.directory}),
  } : undefined;
  const nativeSkills = [...new Map([...skills.values(), ...hostSkills.values()]
    .map(entry => [entry.file, entry])).values()];
  return {state:'recorded', timestamp:snapshot?.timestamp, turn:snapshot?.turn, latestTurn,
    ...(tools && {tools:[...tools].sort()}), builtins:[...builtins].sort(),
    instructions, nativeSkills};
}

function selectedNativeSkill(row) {
  const saved = row?.payload;
  if (row?.type !== 'response_item' || saved?.type !== 'message' ||
      saved.role !== 'user' || !Array.isArray(saved.content)) return;
  const metadata = saved.internal_chat_message_metadata_passthrough;
  if (typeof metadata?.turn_id !== 'string' || !contextTurnPattern.test(metadata.turn_id)) return;
  for (const [index, part] of saved.content.entries()) {
    if (metadata.content_item_kinds?.[index] !== 'skills.selected_skill_instructions' ||
        metadata.content_item_metadata?.[index]?.provenance?.type !== 'skills' ||
        part?.type !== 'input_text' || typeof part.text !== 'string') continue;
    const match = /^<skill>\n<name>native-execution<\/name>\n<path>([^<>\r\n]+)<\/path>\n([\s\S]*)\n<\/skill>$/u.exec(part.text);
    if (!match || !pathPattern.test(match[1]) || !/(?:^|[/\\])native-execution[/\\]SKILL\.md$/iu.test(match[1])) continue;
    return {file:match[1], bytes:Buffer.byteLength(match[2]),
      sha256:createHash('sha256').update(match[2]).digest('hex'),
      source:{timestamp:recordedTime(row.timestamp), turn:metadata.turn_id}};
  }
}

export async function readRecordedChatContext(lines, readLimit) {
  const records = [];
  const pending = [];
  let latestTurn;
  let skillAttachment;
  let full = false;
  for await (const {row} of lines) {
    const saved = row?.payload;
    skillAttachment ??= selectedNativeSkill(row);
    if (row?.type === 'event_msg' && contextTurnEvents.has(saved?.type) &&
        typeof saved.turn_id === 'string' && contextTurnPattern.test(saved.turn_id)) {
      latestTurn ??= saved.turn_id;
      // A terminal event separates turns. Only a start can attribute newer snapshots.
      if (saved.type === 'task_started') for (const source of pending) source.turn = saved.turn_id;
      pending.length = 0;
      if (full) break;
    }
    if (full || row?.type !== 'world_state' || typeof saved?.full !== 'boolean' || !object(saved.state)) continue;
    const source = {timestamp:recordedTime(row.timestamp)};
    records.push({state:saved.state, source});
    pending.push(source);
    full = saved.full;
  }
  const context = full ? summarizeContext(records, latestTurn)
    : {state:readLimit > 0 || records.length ? 'incomplete' : 'missing'};
  if (skillAttachment) context.skillAttachment = skillAttachment;
  return context;
}

function savedFileChange(row, thread) {
  const event = row?.payload;
  const item = event?.item;
  if (row?.type !== 'event_msg' || event?.type !== 'item_completed' || event.thread_id !== thread ||
      item?.type !== 'FileChange' || !object(item.changes)) return;
  return item;
}

function validFileChange(file, change) {
  return pathPattern.test(file) && changeTypes.has(change?.type);
}

function fileChangeText(change) {
  return change.type === 'update' ? change.unified_diff : change.content;
}

export function recordedFileChangeBody(row, thread, block) {
  const item = savedFileChange(row, thread);
  if (!item) return;
  const entry = Object.entries(item.changes)[block];
  if (!entry) return;
  const [file, change] = entry;
  if (!validFileChange(file, change)) return;
  const text = fileChangeText(change);
  if (typeof text === 'string') return {file, type:change.type, text};
}

function recordedFileChange(row, thread) {
  const item = savedFileChange(row, thread);
  if (!item) return;
  const changes = Object.entries(item.changes).flatMap(([file, change], block) => {
    if (!validFileChange(file, change)) return [];
    return [{file, type:change.type,
      ...(typeof change.move_path === 'string' && pathPattern.test(change.move_path) &&
        {destination:change.move_path}),
      ...(typeof fileChangeText(change) === 'string' && {block})}];
  });
  if (!changes.length) return;
  return {timestamp:recordedTime(row.timestamp),
    status:changeStatuses.has(item.status) ? item.status : 'unknown', changes};
}

export async function readRecordedFileChanges(lines, thread, readLimit, before) {
  const entries = [];
  let earliest = before;
  for await (const {row, start} of lines) {
    earliest = start;
    const entry = recordedFileChange(row, thread);
    if (!entry) continue;
    entries.push({...entry, position:start});
    if (entries.length === fileChangePageSize) return {entries, before:start};
  }
  return {entries, ...(readLimit > 0 && {before:earliest < before ? earliest : readLimit})};
}

// Classify a shared-entry observation once at each journal boundary.
// Never modify the saved MCP item or its authenticated parent reference.
function recordedOperation(item) {
  if (item?.server !== 'native_js' || item.tool !== 'js') return item;
  const operation = inlineJobOperation(item.arguments);
  return operation ? {...item, tool:operation} : item;
}

// A local action has a result even if it has no interpreter source. In
// particular, a language filter in help is not evidence of a Node/Python run.
function recordedAction(item) {
  if (item?.server !== 'native_js' || item.tool !== 'js') return;
  const args = item.arguments;
  if (!object(args) || typeof args.code === 'string' || typeof args.script_path === 'string' ||
      object(args.edit) || Object.hasOwn(args, 'values') || args.job_id || args.job_ids) return;
  if (typeof args.op === 'string' && /^[a-z][a-z0-9_.-]{0,47}$/u.test(args.op)) return args.op;
  if (object(args.catalog)) return 'catalog';
}

function nativeRoute(item) {
  if (recordedAction(item)) return 'action';
  if (item.server === 'native_js' && inlineLanguages.has(item.tool)) return item.tool;
  if (item.server === 'native_js' && item.tool === 'js') {
    if (item.arguments && Object.hasOwn(item.arguments,'values')) return 'values';
    const {language, script_path:script} = item.arguments ?? {};
    if (extraLanguages.includes(language)) return language;
    if (['node','javascript','js'].includes(language)) return 'node';
    if (language==='typescript' || language==='ts') return 'bun';
    if (language !== undefined && language !== 'auto') return inlineLanguages.has(language) ? language : 'other';
    if (script !== undefined) {
      const guest=guestLanguage(script);
      return extraLanguages.includes(guest) ? guest : (nativeScriptLanguage(script) ?? 'other');
    }
    if (object(item.arguments?.edit)) {
      const meta = item.result?._meta;
      const revision = meta?.['native-execution/revision'];
      if (revision?.language === 'typescript' || revision?.engine === 'bun') return 'bun';
      if (inlineLanguages.has(revision?.language) || extraLanguages.includes(revision?.language)) return revision.language;
      if (revision?.language !== 'javascript') return 'other';
      // Older JavaScript revisions may predate the engine tag.
      const executable = readNativeJobReceipt(item.result)?.executable;
      if (typeof executable === 'string' && /(?:^|[\\/])bun(?:\.exe)?$/iu.test(executable)) return 'bun';
    }
  }
  if (item.tool === 'js') return 'node';
  return 'other';
}

function hasStockNodeSource(item) {
  return item?.type === 'McpToolCall' && item.server === 'node_repl' &&
    item.tool === 'js' && typeof item.arguments?.code === 'string';
}

// A revision belongs only to the completed item. Never resolve a movable
// branch head or search a different thread by title when replaying history.
function recordedRevision(item) {
  const rev = item.result?._meta?.['native-execution/revision'];
  if (!object(rev) || !Number.isSafeInteger(rev.version) || rev.version < 1 ||
      typeof rev.ref !== 'string' || !revisionLanguages.includes(rev.language)) return;
  const {ref,version,lines,language,hunks,start,end,key,readOnly} = rev;
  const revision = {ref,version,lines,language,start,end,readOnly};
  if (rev.lazy && typeof key === 'string') return {revision:{...revision,key,lazy:true}};
  if (Array.isArray(hunks)) revision.hunks = hunks;
  const {units} = rev;
  const code = rev.from_raw ? codeFromRawRevision(rev,item.result?._meta?.['native-execution/raw']) : rev.code;
  if (!Number.isSafeInteger(units) || units < 0) return {revision};
  if (typeof code === 'string') return code.length === units ? {revision,source:code} : undefined;
  // RAW View keeps one copy. Accept only an exact fence of the recorded
  // source length and syntax, never the stdout block or a diff preview.
  if (item.arguments?.output_format === 'raw') return;
  const first = item.result?.content?.[0];
  const opening = first?.type === 'text' && typeof first.text === 'string' &&
    /^\x60{3,}([a-z]{1,16})\n/u.exec(first.text);
  if (!opening || opening[1] !== language || units > first.text.length - opening[0].length) return;
  const source = first.text.slice(opening[0].length, opening[0].length + units);
  const expected = codeBlock(source,language);
  if (first.text === expected || first.text.startsWith(expected + '\n\n')) return {revision,source};
}

function recordedNativeInvocation(item, {includeCallsWithWidget = true} = {}) {
  if (!isMcpCall(item) || item.server !== 'native_js' ||
      (item.tool !== 'js' && !inlineLanguages.has(item.tool))) return;
  const meta = item.result?._meta;
  const failed = item.status === 'failed' || item.result?.isError === true;
  if (!includeCallsWithWidget && !failed) {
    const resource = item.mcpAppUi?.resourceUri || item.mcpAppResourceUri || meta?.ui?.resourceUri ||
      meta?.['ui/resourceUri'] || meta?.['openai/outputTemplate'];
    // The bridge no longer serves these widgets. Recover their code and output from the journal.
    if (resource && !isLegacyExecutionView(resource)) return;
  }
  if (item.arguments && Object.hasOwn(item.arguments,'values')) {
    // The widget shows the receipt. Never infer an interpreter or recover
    // a script from data supplied with a storage request.
    return {item, native:{language:'text'}};
  }
  const operation = recordedAction(item);
  if (operation) {
    const source = operation === 'query' ? item.arguments.inputs?.sql : undefined;
    if (typeof source === 'string') return {item, source, native:{language:'sql', operation}};
    return {item, native:{language:'text', operation}};
  }
  const {code, script_path:script, source_type:sourceType} = item.arguments ?? {};
  const edit = object(item.arguments?.edit);
  if (!edit && typeof code !== 'string' && typeof script !== 'string') return;
  const saved = recordedRevision(item);
  const route = nativeRoute(item);
  const typescript = sourceType === 'typescript' || ['ts','typescript'].includes(item.arguments?.language) || (sourceType === undefined && item.tool === 'js' &&
    nativeScriptLanguage(script) === 'bun');
  const language = route === 'bun' && typescript ? 'typescript'
    : route === 'node' || route === 'bun' ? 'javascript' : route === 'other' ? 'text' : route;
  return {item, source:typeof code === 'string' ? code : saved?.source,
    ...(saved?.revision && {revision:saved.revision}),
    native:{language:saved?.revision?.language ?? language,...(typeof script === 'string' && {script})}};
}

export function isMcpCall(item) {
  return item?.type === 'McpToolCall' && typeof item.server === 'string' && namePattern.test(item.server) &&
    typeof item.tool === 'string' && namePattern.test(item.tool);
}

function hasServiceResult(item) {
  const content = item.result?.content;
  return Array.isArray(content) || item.result?.structuredContent !== undefined ||
    item.result?.isError === true || typeof item.error === 'string' || typeof item.error?.message === 'string';
}

export function isNativePageRead(item) {
  return item.server === 'native_js' && (item.tool === 'exec_output' || item.tool === 'js_read_report');
}

export function isNativeJobFollowUp(item) {
  return item.server === 'native_js' && (item.tool === 'exec_wait' || item.tool === 'exec_job');
}

export function isResourceOperation(item) {
  if (!object(item.arguments)) return false;
  if (item.tool === 'read_mcp_resource') return typeof item.arguments.uri === 'string' &&
    item.arguments.server === item.server;
  return (item.tool === 'list_mcp_resources' || item.tool === 'list_mcp_resource_templates') &&
    (item.arguments.server === item.server || (item.server === 'codex' && item.arguments.server == null));
}

function hasRecordedServiceResult(item) {
  return isMcpCall(item) && hasServiceResult(item) &&
    (isResourceOperation(item) || isNativePageRead(item) || isNativeJobFollowUp(item) ||
      (item.server !== 'native_js' && item.server !== 'node_repl'));
}

function recordedWorkingDirectory(value) {
  if (typeof value !== 'string') return;
  if (value.startsWith('file:')) {
    try { return fileURLToPath(value); } catch { return value; }
  }
  return value;
}

function recordedCommand(item) {
  const cwd = recordedWorkingDirectory(item.cwd);
  const argv = item.command;
  if (!Array.isArray(argv) || !argv.length || !argv.every(arg => typeof arg === 'string')) {
    return {item, command:{cwd}};
  }
  const executable = argv[0];
  const shell = executable.split(/[/\\]/u).at(-1).toLowerCase().replace(/\.exe$/u, '');
  const flag = argv.length >= 3 ? argv.at(-2) : '';
  const powershell = /^(?:pwsh|powershell)$/u.test(shell) && /^-command$/iu.test(flag);
  const bash = /^(?:bash|sh|zsh)$/u.test(shell) && /^-[il]*c$/u.test(flag);
  const language = powershell ? 'powershell' : bash ? 'bash' : 'text';
  const script = powershell || bash;
  const source = script ? argv.at(-1)
    : argv.map(arg => arg && !/[\s"']/u.test(arg) ? arg : JSON.stringify(arg)).join(' ');
  const options = script ? argv.slice(1, -1) : undefined;
  return {item, source, command:{executable, cwd, language, options}};
}

export function recordedToolInvocation(row, thread) {
  const event = row?.payload;
  if (row?.type !== 'event_msg' || event?.type !== 'item_completed' || event.thread_id !== thread) return;
  const item = recordedOperation(event.item);
  if (item?.type === 'CommandExecution') return recordedCommand(item);
  if (hasStockNodeSource(item)) return {item, source:item.arguments.code};
  const native = recordedNativeInvocation(item);
  if (native) return native;
  if (hasRecordedServiceResult(item)) {
    return {item};
  }
}

export function isNativeJobStart(item) {
  if (item.server !== 'native_js') return false;
  const edit = item.arguments?.edit;
  if (object(edit) && (edit.run === false || ['history','show','find','diff'].includes(edit.action) ||
      (['fork','rollback'].includes(edit.action) && edit.run !== true))) return false;
  const route = nativeRoute(item);
  if (route === 'action') return Boolean(readNativeJobReceipt(item.result));
  if (route === 'node') {
    const a = item.arguments;
    // Inline Node runs in a real job when isolated or detached. A plain REPL
    // expression has no job. Edits in old transcripts may omit the original mode.
    return typeof a?.script_path === 'string' && a.code === undefined ||
      typeof a?.code === 'string' && ['isolated','detached'].includes(a.mode) ||
      !!(edit && readNativeJobReceipt(item.result));
  }
  return extraLanguages.includes(route) || inlineLanguages.has(route);
}

export function recordedJob(item, result = item.result) {
  if (!isNativeJobFollowUp(item) && !isNativeJobStart(item)) return;
  return readNativeJobReceipt(result);
}

export function readNativeJobReceipt(result) {
  const isJob = value => jobStates.has(value?.state) && typeof value.job_id === 'string' &&
    /^[0-9a-f-]{36}$/iu.test(value.job_id);
  if (isJob(result?.structuredContent)) return result.structuredContent;
  if (!Array.isArray(result?.content)) return;
  for (const block of result.content) {
    if (block?.type !== 'resource_link' || block.name !== 'native-job.json' ||
        typeof block.uri !== 'string' || block.uri.length > 48 * 1024) continue;
    const match = jobDataUri.exec(block.uri);
    if (!match) continue;
    try {
      const receipt = JSON.parse(Buffer.from(match[1], 'base64').toString('utf8'));
      if (isJob(receipt)) return receipt;
    } catch {}
  }
}

export function recordedInvocationFailed(item, result) {
  if (item.status === 'failed' || result?.isError === true) return true;
  if (item.type === 'CommandExecution') return Number.isSafeInteger(item.exit_code) && item.exit_code !== 0;
  if (item.server !== 'native_js') return false;
  if (result?._meta?.['native-execution/is-error'] === true) return true;
  const job = recordedJob(item, result);
  if (!job || job.state === 'no_matches') return false;
  return ['failed', 'error', 'timeout', 'cancelled'].includes(job.state) ||
    (Number.isSafeInteger(job.exit_code) && job.exit_code !== 0);
}

function resourceDisplayName(uri) {
  if (uri.length > 4096 || !/^[a-z][a-z\d+.-]*:\/\//iu.test(uri)) return;
  try {
    const url = new URL(uri);
    if (url.username || url.password || ['data:', 'blob:', 'javascript:'].includes(url.protocol)) return;
    const leaf = decodeURIComponent(url.pathname.replace(/\/+$/u, '').split('/').at(-1)).trim();
    if (/^[\p{L}\p{N}][\p{L}\p{M}\p{N} ._()–-]{0,62}$/u.test(leaf) &&
        !/[A-Za-z0-9_-]{32,}/u.test(leaf)) return leaf;
  } catch {
    // Opaque or malformed addresses keep the server-level description.
  }
}

// Older stdout/stderr reads kept the action only on the returned resource.
// Use that same response and stream. Never look up a launch in another cell.
function savedOutputTitle(item) {
  if (item.server !== 'native_js' || item.tool !== 'exec_output' || item.status !== 'completed' ||
      !Array.isArray(item.result?.content) || recordedInvocationFailed(item, item.result)) return;
  const stream = item.arguments?.stream;
  if (stream !== 'stdout' && stream !== 'stderr') return;
  const links = item.result.content.filter(p => p?.type === 'resource_link' && p.name === stream);
  if (links.length !== 1 || links[0].mimeType !== 'application/json') return;
  const label = links[0].title;
  if (typeof label !== 'string' || label.length > 512 || /[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(label)) return;
  const range = recordedNativePage(item, item.status)?.range;
  if (!range) return;
  const suffix = ' · ' + (stream === 'stdout' ? 'вывод' : 'ошибки') +
    ' · ' + outputPageRange(range.offset, range.end, range.total);
  if (!label.endsWith(suffix)) return;
  const action = descriptiveTitle(label.slice(0, -suffix.length));
  if (action) return recordedNativeTitle((stream === 'stdout' ? 'Вывод · ' : 'stderr · ') + action);
}

export function recordedMcpTitle(item) {
  const title = descriptiveTitle(item.arguments?.title) ??
    descriptiveTitle(item.result?._meta?.['native-execution/title']);
  if (title) return title;
  if (item.server === 'native_js') {
    if (item.tool === 'exec_output' || item.tool === 'js') return savedOutputTitle(recordedOperation(item));
    if (item.tool === 'native_code_mode_view') return 'Открыть историю Code Mode';
    if (item.tool === 'native_code_mode_history') return 'Прочитать историю Code Mode';
    if (item.tool === 'native_code_mode_cell') return 'Прочитать ячейку Code Mode';
    if (item.tool === 'native_settings') return 'Открыть настройки Native';
    if (item.tool === 'native_settings_save') return 'Сохранить настройки Native';
  }
  if (isResourceOperation(item)) {
    if (item.tool === 'list_mcp_resources' || item.tool === 'list_mcp_resource_templates') {
      const templates = item.tool === 'list_mcp_resource_templates';
      if (item.arguments.cursor) {
        return (templates ? 'Продолжить список шаблонов · ' : 'Продолжить список ресурсов · ') + item.server;
      }
      return (templates ? 'Показать шаблоны ресурсов · ' : 'Показать ресурсы · ') + item.server;
    }
    if (item.server === 'native_js') {
      if (item.arguments.uri === 'ui://native-execution/code-mode.html') return 'Прочитать виджет Code Mode';
      if (item.arguments.uri === latestViewUri) return 'Прочитать виджет Native';
      if (item.arguments.uri === 'ui://native-execution/settings.html') return 'Прочитать настройки Native';
    }
    const name = resourceDisplayName(item.arguments.uri);
    return (name ? 'Прочитать «' + name + '» · ' : 'Прочитать ресурс · ') + item.server;
  }
  if (item.server === 'dbhub') {
    if (item.tool === 'execute_sql') return item.readOnlyHint === true ? 'Прочитать данные SQL' : 'Выполнить SQL-запрос';
    if (item.tool === 'explain_sql') return 'Посмотреть план SQL-запроса';
    if (item.tool === 'search_objects') {
      const {pattern, table} = item.arguments ?? {};
      const target = [pattern, table].find(value =>
        typeof value === 'string' && /^[A-Za-z_][A-Za-z0-9_]{0,62}$/u.test(value));
      const suffix = target ? ' · ' + target : '';
      switch (item.arguments?.object_type) {
        case 'schema': return 'Найти схемы базы данных' + suffix;
        case 'table': return 'Найти таблицы' + suffix;
        case 'view': return 'Найти представления' + suffix;
        case 'column': return 'Найти столбцы' + suffix;
        case 'procedure': return 'Найти процедуры' + suffix;
        case 'function': return 'Найти функции базы данных' + suffix;
        case 'index': return 'Найти индексы' + suffix;
        default: return 'Найти объекты базы данных' + suffix;
      }
    }
  }
  if (item.server !== 'kompas3d') return;

  if (item.tool === 'kompas3d_search_catalog') return 'Найти материалы в каталоге КОМПАС';
  if (item.tool === 'kompas3d_search_sdk') {
    const queries = item.arguments?.queries;
    const symbol = Array.isArray(queries) && queries[0];
    if (typeof symbol === 'string' && /^(?:[A-Za-z_]\w*\.)+[A-Za-z_]\w*$/u.test(symbol) && symbol.length <= 90) {
      return 'Поиск в SDK · ' + symbol + (queries.length > 1 ? ` и ещё ${queries.length - 1}` : '');
    }
    return 'Поиск в SDK';
  }
  if (item.tool === 'kompas3d_read_catalog') return 'Прочитать запись каталога KOMPAS';
}

function recordedCallError(item, meta) {
  const code = meta?.['codex/telemetry']?.error_code;
  if (errorCodes.has(code)) return code;
  if (item.type !== 'McpToolCall' || item.status !== 'failed') return;
  const message = typeof item.error === 'string' ? item.error : item.error?.message;
  if (message === 'MCP tool call requires approval, but approval policy is never') return 'approval_required';
  const call = item.server + '/' + item.tool;
  if (message === 'tool call error: tool call failed for `' + call + '`\n\nCaused by:\n    Transport closed') {
    return 'transport_closed';
  }
}

function recordedSessionTiming(value) {
  const {dispatch, queued_ms, after_dispatch_ms} = value ?? {};
  if (!['queued', 'dispatched', 'not_dispatched'].includes(dispatch) ||
      !Number.isSafeInteger(queued_ms) || queued_ms < 0) return;
  if (dispatch !== 'dispatched') return {dispatch, queued_ms};
  if (Number.isSafeInteger(after_dispatch_ms) && after_dispatch_ms >= 0) {
    return {dispatch, queued_ms, after_dispatch_ms};
  }
}

// Saved calls can predate the current 80-character title schema. Keep the
// original description up to the same limit as the recorded reading group.
function recordedNativeTitle(value) {
  const text = value.trim().replace(/\s+/g, ' ');
  if (text.length <= 300) return text;
  const head = text.slice(0, 299);
  const boundary = text[299] === ' ' ? head.length : head.lastIndexOf(' ');
  if (boundary >= 240) return head.slice(0, boundary).trimEnd() + '…';
  // An uninterrupted path or identifier may contain multi-unit characters.
  const parts = new Intl.Segmenter(undefined, {granularity:'grapheme'}).segment(text);
  return text.slice(0, parts.containing(299).index).trimEnd() + '…';
}

function recordedToolCall(row, thread, retainedParents, resolveDispatch) {
  const event = row.payload;
  const item = recordedOperation(event?.item);
  if (row.type !== 'event_msg' || event?.type !== 'item_completed' || event.thread_id !== thread) return;
  let tool, route;
  if (isMcpCall(item)) {
    tool = item.server + '/' + event.item.tool;
    route = ['native_js', 'node_repl'].includes(item.server) && !isResourceOperation(item)
      ? 'native/' + nativeRoute(item) : 'mcp/' + item.server;
  } else if (item?.type === 'CommandExecution') {
    route = 'shell';
    const command = Array.isArray(item.command) && typeof item.command[0] === 'string'
      ? item.command[0].split(/[/\\]/u).at(-1) : '';
    if (namePattern.test(command)) tool = command;
  } else {
    return;
  }
  const meta = item.result?._meta;
  const parent = recordedCodeModeParent(item, retainedParents);
  const parentCall = recordedCodeModeCallId(item) ?? resolveDispatch?.(event);
  const error = recordedCallError(item, meta);
  const isNativeNode = tool === 'native_js/js' && route === 'native/node';
  const isNativeExecution = route.startsWith('native/') && route!=='native/values' && item.server === 'native_js' &&
    (item.tool === 'js' || inlineLanguages.has(item.tool));
  const isNativeJob = isNativeJobFollowUp(item);
  const launch = isNativeExecution || isNativeJob ? meta?.['native-execution/launch'] : undefined;
  const sessionTiming = isNativeExecution || isNativeJob
    ? recordedSessionTiming(meta?.['native-execution/session-timing']) : undefined;
  const callId = isNativeNode && typeof item.id === 'string' &&
    item.id.length > 0 && item.id.length <= 128 ? item.id : undefined;
  const argumentTitle = typeof item.arguments?.title === 'string' ? item.arguments.title.trim() : '';
  const viewTitle = meta?.['native-execution/title'];
  // An older caller may label a wait or read with the runtime alone.
  // Prefer the job description already returned for this exact invocation.
  const nativeTitle = descriptiveTitle(argumentTitle) ?? descriptiveTitle(viewTitle) ??
    savedOutputTitle(item) ?? (argumentTitle || viewTitle);
  const title = route.startsWith('native/') && typeof nativeTitle === 'string'
    ? recordedNativeTitle(nativeTitle)
    : isMcpCall(item) ? recordedMcpTitle(item)?.slice(0, 120).replace(/\s+/g, ' ') : undefined;
  const pageOffset = isNativePageRead(item) ? item.arguments?.offset ?? 0 : undefined;
  const job = recordedJob(item);
  const status = item.result?.isError === true && item.status === 'completed' ? 'failed'
    : toolStatuses.has(item.status) ? item.status : 'unknown';
  const exit = route === 'shell' ? item.exit_code : job?.exit_code;
  const {started_at_ms:start, completed_at_ms:end} = event;
  const timed = Number.isSafeInteger(start) && start >= 0 && Number.isSafeInteger(end) && end >= start;
  return {route, tool, timestamp:recordedTime(row.timestamp), status,
    ...(item !== event.item && {operation:item.tool}),
    ...(route === 'native/action' && {operation:recordedAction(item)}),
    ...(typeof item.id === 'string' && item.id.length > 0 && item.id.length <= 128 && {itemId:item.id}),
    ...(callId && {callId}),
    ...(parent && {parent}),
    ...(parentCall && {parentCall}),
    ...(title && {title}),
    ...(Number.isSafeInteger(pageOffset) && pageOffset >= 0 && {pageOffset}),
    ...(timed && {durationMs:end - start}),
    ...(terminalJobStates.has(job?.state) && Number.isSafeInteger(job.elapsed_ms) &&
       job.elapsed_ms >= 0 && {jobElapsedMs:job.elapsed_ms}),
    ...(Number.isSafeInteger(exit) && {exit}),
    ...(error && {error}),
    ...(typeof launch === 'string' && launch.length && launch.length <= 8192 &&
       Buffer.byteLength(launch) <= 8192 && {launch}),
    ...(jobStates.has(job?.state) && {jobState:job.state}),
    ...(job && {recordedJobId:job.job_id}),
    ...(sessionTiming && {sessionTiming}),
    ...(['running', 'stopping'].includes(job?.state) && {pendingJobId:job.job_id}),
    ...(timed && typeof event.turn_id === 'string' && {interval:{turn:event.turn_id, start, end}})};
}

function finishRecordedJob(entry, pendingJobId, readJobStatus) {
  if (!pendingJobId || !readJobStatus) return;
  const receipt = readJobStatus(pendingJobId);
  if (receipt?.record !== 'terminal-job-status-v1' ||
      !terminalJobStates.has(receipt.state) || !Number.isSafeInteger(receipt.finished_at_ms)) return;
  entry.jobState = receipt.state;
  const sessionTiming = recordedSessionTiming(receipt.session_timing);
  if (sessionTiming) entry.sessionTiming = sessionTiming;
  else delete entry.sessionTiming;
  if (Number.isSafeInteger(receipt.exit_code)) entry.exit = receipt.exit_code;
  if (Number.isSafeInteger(receipt.elapsed_ms) && receipt.elapsed_ms >= 0) entry.jobElapsedMs = receipt.elapsed_ms;
  return receipt.execution_window;
}

function recordedCallOutcome(entry) {
  if (entry.jobState === 'cancelled') return 'interrupted';
  if (entry.status !== 'completed') return entry.status;
  switch (entry.jobState) {
    case 'failed':
    case 'error':
    case 'timeout':
      return 'failed';
    case 'running':
    case 'stopping':
      return 'background';
    case 'unknown':
      return 'unknown';
    default:
      return entry.status;
  }
}

function peakOverlap(turns, mixed = false) {
  let peak;
  let totalMs = 0;
  let windows = 0;
  for (const intervals of turns.values()) {
    if (intervals.length < 2) continue;
    const boundaries = intervals.flatMap(({start, end, kind}) => [
      {time:start, delta:1, session:kind === 'session'},
      {time:end, delta:-1, session:kind === 'session'},
    ]);
    boundaries.sort((a, b) => a.time - b.time);
    let count = 0;
    let sessions = 0;
    let previous = boundaries[0].time;
    let previousOverlapEnd;
    for (const {time, delta, session} of boundaries) {
      const ms = time - previous;
      if (ms > 0 && count >= 2 && (!mixed || (sessions > 0 && sessions < count))) {
        totalMs += ms;
        if (previousOverlapEnd !== previous) windows++;
        previousOverlapEnd = time;
        if (!peak || count > peak.count || (count === peak.count && ms > peak.ms)) {
          peak = {intervals, count, ms, startedAtMs:previous};
        }
      }
      count += delta;
      if (session) sessions += delta;
      previous = time;
    }
  }
  if (!peak) return;
  const {intervals, count, ms, startedAtMs} = peak;
  const calls = intervals
    .filter(({start, end}) => start <= startedAtMs && end >= startedAtMs + ms)
    .sort((a, b) => a.start - b.start || b.end - a.end)
    .slice(0, toolActivityPageSize)
    .map(({route, tool, title, direct}) => ({route, tool, ...(title && {title}), ...(direct && {direct})}));
  return {count, ms, startedAtMs, calls, totalMs, windows};
}

function recordBackgroundWindow(groups, seen, jobId, entry, window) {
  const {kind, started_at_ms:start, finished_at_ms:end} = window;
  if ((kind !== 'session' && kind !== 'sandbox') || !Number.isSafeInteger(start) ||
      !Number.isSafeInteger(end) || start < 0 || end <= start || seen.has(jobId)) return;
  seen.add(jobId);
  const intervals = groups.get(kind) ?? [];
  intervals.push({start, end, kind, route:entry.route, tool:entry.tool, title:entry.title});
  groups.set(kind, intervals);
}

function nativeJobActivity(item, call) {
  if (item.server !== 'native_js') return;
  if (isNativeJobStart(item)) {
    return call.recordedJobId && {id:call.recordedJobId, kind:'launch'};
  }
  const id = item.arguments?.job_id;
  if (typeof id !== 'string' || !/^[0-9a-f-]{36}$/iu.test(id) ||
      (call.recordedJobId && call.recordedJobId !== id)) return;
  if (item.tool === 'exec_output') return {id, kind:'read'};
  if (item.tool === 'exec_wait' || (item.tool === 'exec_job' && item.arguments?.action === 'wait')) {
    return {id, kind:'wait'};
  }
}

function connectJobActivity(groups) {
  for (const steps of groups.values()) {
    let launch, previousWait;
    for (const step of steps.sort((left, right) => left.start - right.start || left.end - right.end)) {
      if (step.kind === 'launch') {
        launch = step;
        previousWait = undefined;
      } else if (launch && launch.end <= step.start) {
        const earlierWait = previousWait?.end <= step.start ? previousWait : undefined;
        if (step.kind === 'wait') {
          step.entry.jobRelation = earlierWait?.rejected ? 'waitRetry' : 'wait';
          // Use only an earlier reply for this same job. Later status polling may
          // have updated the launch row after the actual wait began.
          if (launch.settled || earlierWait?.settled) step.entry.alreadySettled = true;
          previousWait = step;
        } else {
          step.entry.jobRelation = earlierWait?.settled ? 'readAfterWait' : 'read';
        }
      }
    }
  }
}

export async function readRecordedToolActivity(lines, thread, readLimit, before,
  {overview, includeNativeReads, includeArchives, pageExcerpts, cellWindow, confirmedOnly,
    retainedParents, readJobStatus, pendingJobs, waitWatchKey, resolveDispatch} = {}) {
  if (waitWatchKey) return recoverCellWaits(lines, thread, cellWindow, retainedParents, waitWatchKey);
  const entries = [];
  const totals = new Map();
  const turns = new Map();
  const seenCellItems = cellWindow && new Set();
  const outcomes = cellWindow && new Map();
  const backgroundWindows = overview && cellWindow && new Map();
  const seenJobs = backgroundWindows && new Set();
  const reads = includeNativeReads ? [] : undefined;
  const otherReads = reads && cellWindow ? [] : undefined;
  const serviceReads = overview && cellWindow ? {sources:new Map(), limited:false} : undefined;
  const jobActivity = cellWindow && new Map();
  const earlierNative = overview && !cellWindow ? [] : undefined;
  let confirmed = 0;
  let measured = 0;
  let oldest = before;
  let cursor;
  let hasMore = false;
  let first, last;
  for await (const {row, start:position} of lines) {
    oldest = position;
    const call = row && recordedToolCall(row, thread, retainedParents, resolveDispatch);
    if (!call) continue;
    const {interval, itemId, parent, parentCall, pendingJobId, recordedJobId, ...entry} = call;
    if (cellWindow) {
      if (cellWindow.directIds.has(itemId)) entry.direct = true;
      else if (parentCall && parentCall !== cellWindow.callId) continue;
      else if (parentCall) entry.inCell = true;
      else if (parent && parent !== cellWindow.itemId) continue;
      else if (parent) entry.inCell = true;
      else entry.nearCell = true;
    } else if (parent) {
      entry.parentCell = parent;
    }
    if (confirmedOnly && !entry.inCell) continue;
    if (seenCellItems && itemId) {
      if (seenCellItems.has(itemId)) continue;
      seenCellItems.add(itemId);
    }
    const item = recordedOperation(row.payload.item);
    const page = reads || (pageExcerpts && entries.length < toolActivityPageSize)
      ? recordedNativePage(item, entry.status) : undefined;
    const visible = entries.length < toolActivityPageSize;
    if (jobActivity && entry.inCell && interval) {
      const activity = nativeJobActivity(item, call);
      if (activity) {
        const group = jobActivity.get(activity.id);
        if ((group && group.at(-1).kind !== 'launch') || (!group && visible && activity.kind !== 'launch')) {
          const steps = group ?? [];
          steps.push({kind:activity.kind, entry, start:interval.start, end:interval.end,
            rejected:entry.status === 'failed' && !recordedJobId,
            settled:terminalJobStates.has(entry.jobState) && entry.status === 'completed'});
          jobActivity.set(activity.id, steps);
        }
      }
    }
    const keepEarlier = !visible && earlierNative && earlierNative.length < toolActivityPageSize &&
      (isNativeJobFollowUp(item) ? hasRecordedServiceResult(item) :
        recordedNativeInvocation(item, {includeCallsWithWidget:false}));
    if (visible || keepEarlier || (overview && outcomes)) {
      const window = finishRecordedJob(entry, pendingJobId, readJobStatus);
      if (window && backgroundWindows && entry.inCell && isNativeJobStart(item)) {
        recordBackgroundWindow(backgroundWindows, seenJobs, pendingJobId, entry, window);
      }
    }
    if (pendingJobId && (entry.jobState === 'running' || entry.jobState === 'stopping')) {
      pendingJobs?.add(pendingJobId);
    }
    const outcome = recordedCallOutcome(entry);
    if (outcome !== entry.status) entry.outcome = outcome;
    if (visible) {
      if (entry.inCell && interval && Number.isSafeInteger(cellWindow.start)) {
        entry.startedAfterMs = interval.start - cellWindow.start;
      }
      if (entry.route === 'shell' || hasStockNodeSource(item) || recordedNativeInvocation(item)) {
        entry.invocation = position;
      } else if (hasRecordedServiceResult(item)) {
        entry.invocation = position;
        entry.serviceResult = true;
      }
      if (pageExcerpts && page?.range) entry.pageExcerpt = nativePageExcerpt(page.range, 1);
      entries.push(entry);
      cursor = position;
    } else {
      hasMore = true;
      if (!overview && !reads) break;
      if (keepEarlier) {
        earlierNative.push({...entry, invocation:position,
          ...(isNativeJobFollowUp(item) && {serviceResult:true})});
      }
    }
    if (reads && page) {
      const destination = otherReads && !entry.inCell ? otherReads : reads;
      destination.push(includeArchives ? {...page, position} : page);
    }
    if (serviceReads && entry.route.startsWith('mcp/') && entry.status === 'completed') {
      const relation = entry.inCell ? 'cell' : entry.direct ? 'direct' : 'nearby';
      recordServicePage(serviceReads, item, entry.tool, relation);
    }
    if (!overview) continue;
    first = entry.timestamp ?? first;
    last ??= entry.timestamp;
    const group = totals.get(entry.route) ?? {route:entry.route, count:0, failed:0, declined:0};
    const groupOutcome = outcomes ? outcome : entry.status;
    group.count++;
    if (groupOutcome === 'failed') group.failed++;
    if (groupOutcome === 'declined') group.declined++;
    totals.set(entry.route, group);
    if (outcomes) outcomes.set(outcome, (outcomes.get(outcome) ?? 0) + 1);
    if (entry.inCell) confirmed++;
    if (interval && (!cellWindow || itemId)) {
      const {turn} = interval;
      const start = cellWindow ? Math.max(interval.start, cellWindow.start) : interval.start;
      const end = cellWindow ? Math.min(interval.end, cellWindow.end) : interval.end;
      if (!(end > start)) continue;
      if (entry.inCell && start === interval.start && end === interval.end) measured++;
      const group = turns.get(turn) ?? [];
      group.push({start, end, route:entry.route, tool:entry.tool,
        ...(cellWindow && {title:entry.title, direct:entry.direct, inCell:entry.inCell})});
      turns.set(turn, group);
    }
  }
  if (jobActivity?.size) connectJobActivity(jobActivity);
  const page = {entries, ...(hasMore && {before:cursor}), ...(earlierNative?.length && {earlierNative})};
  if (serviceReads?.sources.size) page.serviceReads = summarizeServicePages(serviceReads.sources);
  if (serviceReads?.limited) page.serviceReadLimit = true;
  if (reads?.length || otherReads?.length) {
    const numbers = {job:new Map(), report:new Map()};
    if (reads.length) page.nativeReads = summarizeNativePages(reads, numbers, includeArchives);
    if (otherReads?.length) page.otherNativeReads = summarizeNativePages(otherReads, numbers);
  }
  if (overview) {
    const routes = [...totals.values()].sort((a, b) => b.count - a.count || a.route.localeCompare(b.route));
    const count = routes.reduce((sum, entry) => sum + entry.count, 0);
    const confirmedTurns = cellWindow && new Map([...turns].map(([turn,calls]) => [turn,calls.filter(call => call.inCell)]));
    const cellOverlap = confirmed >= 2 ? peakOverlap(confirmedTurns) : undefined;
    const cellSerial = cellWindow?.complete && readLimit === 0 && confirmed >= 2 && measured === confirmed &&
      !cellOverlap && [...confirmedTurns.values()].some(calls => calls.length === confirmed);
    const backgroundOverlap = backgroundWindows && [...backgroundWindows].flatMap(([kind, intervals]) => {
      const overlap = peakOverlap(new Map([[kind, intervals]]));
      return overlap ? [{kind, ...overlap}] : [];
    });
    if (backgroundWindows?.size === 2) {
      const intervals = [...backgroundWindows.values()].flat();
      const overlap = peakOverlap(new Map([['mixed', intervals]]), true);
      if (overlap) backgroundOverlap.push({kind:'mixed', ...overlap});
    }
    page.overview = {first, last, count, routes:routes.slice(0, 32), incomplete:readLimit > 0,
      ...(outcomes && {outcomes:Object.fromEntries(outcomes), confirmed, cellOverlap,
        ...(backgroundOverlap?.length && {backgroundOverlap}),
        ...(cellSerial && {cellSerial:true})}),
      overlap:peakOverlap(turns)};
  }
  if (page.before === undefined && readLimit > 0) page.before = oldest < before ? oldest : readLimit;
  return page;
}

// A historical widget may have been delivered after a transport failure but
// before the terminal response of the same call. Only reconcile a complete,
// explicitly linked cell. Return cursors, never a second copy of the outputs.
function savedBranchReferences(cell, host, peers) {
  const {batch, id} = host;
  if (!cell.complete || !Array.isArray(batch?.titles) || !Array.isArray(batch.parts) ||
      !Array.isArray(batch.states) || !Array.isArray(batch.companions)) return;
  const indices = batch.cellGroups?.find(group => group.id === cell.itemId)?.indices ??
    (batch.cellGroups === undefined ? batch.parts.map((_, i) => i) : undefined);
  if (!Array.isArray(indices) || !indices.includes(batch.current) || indices.length !== peers.length ||
      new Set(indices).size !== peers.length || new Set(peers.map(peer => peer.id)).size !== peers.length) return;
  const remaining = new Map(peers.map(peer => [peer.id, peer]));
  if (!remaining.delete(id)) return;
  const unresolved = [];
  for (const index of indices) {
    if (index === batch.current) continue;
    if (!Number.isSafeInteger(index) || !Number.isSafeInteger(batch.parts[index]) ||
        batch.pageGroups?.includes(index)) return;
    const peerId = batch.recordedResults?.[index] ?? batch.companions.find(x => x.index === index)?.result_id;
    if (peerId) {
      if (!remaining.delete(peerId)) return;
    } else {
      unresolved.push(index);
    }
  }
  // Legacy snapshots did not give a cursor to an unfinished sibling.
  // A label alone cannot identify it. Require a unique remaining ID as well.
  if (unresolved.length !== 1 || remaining.size !== 1) return;
  const [index] = unresolved;
  const [peer] = remaining.values();
  if (!['error', 'pending'].includes(batch.states[index]) || batch.companions.some(x => x.index === index) ||
      !peer.title || peer.title !== batch.titles[index] ||
      peers.some(other => other !== peer && other.title === peer.title)) return;
  return [{id:peer.id, part:batch.parts[index], failed:peer.failed}];
}

// Entries are read newest first. Only the original watched invocation can
// identify a report. A title, path or adjacent request is never an ID.
function savedReportPageTitle(result, pages) {
  const id = result?._meta?.['native-execution/archive']?.report_id;
  const page = pages.get(id);
  if (!page || !Array.isArray(result.content)) return;
  for (const block of result.content) {
    if (block?.type !== 'resource_link' || block.name !== 'native-js-report-reference.json' ||
        typeof block.uri !== 'string' || block.uri.length > 4096) continue;
    const match = jobDataUri.exec(block.uri);
    if (!match) continue;
    let ref;
    try { ref = JSON.parse(Buffer.from(match[1], 'base64').toString('utf8')); }
    catch { continue; }
    if (ref?.format === 'native-result-json-v1' && ref.report_id === id &&
        ref.block === 0 && ref.offset === 0 && ref.sha256 === page.hash && ref.bytes === page.total) return page.title;
  }
}

// A tab represents all the reads in this cell, not the first stream to finish.
export function addReadingTitle(group, item) {
  const title = descriptiveTitle(item.arguments?.title)?.slice(0, 300) ?? null;
  if (group.readingTitle === undefined) group.readingTitle = title;
  else if (group.readingTitle !== title) group.readingTitle = null;
  const stream = item.tool === 'exec_output' ? item.arguments?.stream : undefined;
  // An inferred caption is valid only for one unnamed job and one stream.
  // Mixed groups use the collective title, irrespective of completion order.
  const job = !title && stream ? item.arguments?.job_id ?? null : null;
  if (group.readingJob === undefined) group.readingJob = job;
  else if (group.readingJob !== job) group.readingJob = null;
  if (group.readingJob && !group.sourceCaption) {
    group.sourceCaption = descriptiveTitle(item.result?._meta?.['native-execution/title'])?.slice(0, 300) ??
      savedOutputTitle(item);
  }
  group.stdout ||= stream === 'stdout';
  group.stderr ||= stream === 'stderr';
  group.otherRead ||= stream !== 'stdout' && stream !== 'stderr';
}

export function readingGroupTitle(group) {
  if (group.readingTitle) return group.readingTitle;
  if (!group.otherRead) {
    if (group.stdout && group.stderr) return 'Дочитать stdout и stderr';
    if (group.readingJob && group.sourceCaption) return group.sourceCaption;
    if (group.stdout || group.stderr) return group.stdout ? 'Дочитать stdout' : 'Дочитать stderr';
  }
  return 'Прочитать данные';
}

async function recoverCellWaits(lines, thread, cell, retainedParents, watchKey) {
  const starts = new Map();
  const waits = new Map();
  const pages = new Map();
  const reportPages = new Map();
  // The initial widget can precede both the reads and a subsequent execution.
  // Save references only, scoped to a completed cell and its original watch.
  const following = new Map();
  // Older single-result snapshots only flushed failures, pages and waits.
  // Recover the missing suffix from exact completed child IDs in the same
  // sealed cell. Do not copy output, resolve unscoped calls or infer parents.
  const tail = new Map();
  let legacyAnchor;
  let ambiguousAnchor = false;
  // The frozen widget may contain just the initial background call. The scan
  // runs backwards, so stop collecting as soon as we reach its exact item.
  let pendingOwner;
  let order = 0;
  let watchedRead;
  let reportTitle;
  let watchedWait = false;
  const reading = {};
  let host, completePeers = true;
  const peers = [];
  let validAnchor = false;
  let available = 40 * 1024;
  for await (const {row} of lines) {
    const recorded = row && recordedToolCall(row, thread, retainedParents);
    if (!recorded?.itemId || (recorded.parentCall ? recorded.parentCall !== cell.callId :
      recorded.parent !== cell.itemId)) continue;
    const item = recordedOperation(row.payload.item);
    if (item.server !== 'native_js') continue;
    const result = item.result;
    --order;
    const sameCell = cell.complete && recorded.parent === cell.itemId &&
      result?._meta?.['native-execution/code-mode-parent'] === cell.itemId;
    if (sameCell && ['completed','failed'].includes(item.status) && Array.isArray(result.content)) {
      const key = result._meta['native-execution/failure-watch'];
      if (key) {
        const batch = result._meta['native-execution/latest-batch'];
        const indices = batch?.cellGroups?.find(g => g.id === cell.itemId)?.indices ??
          (!batch?.cellGroups && batch?.parts?.length === 1 ? [0] : []);
        if (legacyAnchor || key !== watchKey) ambiguousAnchor = true;
        if (key === watchKey && !batch?.tracksContinuations && !batch?.key &&
            Array.isArray(indices) && indices.length === 1 && indices[0] === batch?.current &&
            Number.isSafeInteger(batch?.parts?.[indices[0]]) && !recordedInvocationFailed(item,result)) {
          legacyAnchor = recorded.itemId;
        }
      } else if (!legacyAnchor && recorded.title && tail.size < 32 &&
                 (item.tool === 'js' || inlineLanguages.has(item.tool) ||
                  (isNativeJobFollowUp(item) && item.arguments?.job_id === recorded.recordedJobId &&
                   (item.arguments.action === 'cancel' || descriptiveTitle(item.arguments.title))))) {
        tail.set(recorded.itemId, {id:recorded.itemId,order,title:recorded.title,
          failed:recordedInvocationFailed(item,result),afterAnchor:true});
      }
    }
    const control = isNativeJobFollowUp(item) && item.arguments?.job_id === recorded.recordedJobId &&
      terminalJobStates.has(recorded.jobState) && (item.arguments?.action === 'cancel' ||
        (typeof item.arguments?.title === 'string' && item.arguments.title.trim() &&
          (item.tool === 'exec_wait' || item.arguments.action === 'wait')));
    // Older completed waits could own the widget before any read arrived.
    // Only the authenticated cell and its original watch may restore a tab.
    if (cell.complete && recorded.parent === cell.itemId && item.status === 'completed' &&
        !recordedInvocationFailed(item, result)) {
      const needsTitle = reading.readingTitle !== null || (!reading.otherRead &&
        (item.tool !== 'exec_output' || !reading.stdout || !reading.stderr));
      if (needsTitle && isNativePageRead(item) && recordedNativePage(item, item.status)?.range) {
        addReadingTitle(reading, item);
      } else if (isNativeJobFollowUp(item) && result?._meta?.['native-execution/failure-watch'] === watchKey) {
        const receipt = recordedJob(item);
        if (receipt && receipt.job_id === item.arguments?.job_id && terminalJobStates.has(receipt.state)) {
          watchedWait = true;
        }
      }
    }
    if (sameCell && !pendingOwner && (item.tool === 'js' || control) && recorded.title &&
        !result._meta['native-execution/failure-watch'] && Array.isArray(result.content) &&
        ['completed','failed'].includes(item.status) && !recorded.pendingJobId &&
        following.size < 32 && !following.has(recorded.itemId)) {
      following.set(recorded.itemId, {id:recorded.itemId, order, title:recorded.title,
        controlJob:control ? recorded.recordedJobId : undefined, afterRead:!pages.size,
        failed:recordedInvocationFailed(item, result)});
    }
    if (cell.complete && completePeers) {
      if (item.tool !== 'js' || !['completed','failed'].includes(item.status) ||
          !Array.isArray(result?.content) || recorded.parent !== cell.itemId || peers.length >= 32) {
        completePeers = false;
      } else {
        if (result._meta?.['native-execution/failure-watch'] === watchKey) {
          if (host) completePeers = false;
          host = {id:item.id, batch:result._meta['native-execution/latest-batch']};
        }
        peers.push({id:item.id, title:recorded.title, failed:recordedInvocationFailed(item,result)});
      }
    }
    if (item.tool === 'js_read_report') {
      const {output_format:format, preview, report_id:id} = item.arguments ?? {};
      if (item.status !== 'completed' || !result || recordedInvocationFailed(item, result) ||
          (format !== 'raw_view' && (preview === false || (format === 'raw' && preview !== true))) ||
          (!reportPages.has(id) && reportPages.size >= 32)) continue;
      const page = recordedNativePage(item, item.status);
      if (page?.source.block !== 0 || !page.range?.archive) continue;
      const {hash, total} = page.range;
      const previous = reportPages.get(id);
      // Discard the page bytes immediately. Reloading the tab only needs its
      // first visible title and integrity fields. The normal viewer reads data.
      reportPages.set(id, previous === null || (previous && (previous.hash !== hash || previous.total !== total))
        ? null : {hash, total, title:descriptiveTitle(item.arguments.title) ?? previous?.title ?? 'Прочитать данные'});
      continue;
    }
    if (item.tool === 'js' && item.status === 'completed' && recorded.parent === cell.itemId &&
        result?._meta?.['native-execution/failure-watch'] === watchKey && !recordedInvocationFailed(item, result)) {
      reportTitle = savedReportPageTitle(result, reportPages);
    }
    if (item.tool === 'exec_output') {
      const {job_id:jobId, output_format:format, preview, stream} = item.arguments ?? {};
      const visible = format === 'raw_view' || (preview !== false && (format !== 'raw' || preview === true));
      if (visible && typeof jobId === 'string' && /^[a-f0-9-]{36}$/iu.test(jobId) &&
          ['stdout', 'stderr'].includes(stream) && !recordedInvocationFailed(item, result) &&
          Array.isArray(result?.content) && result.content.some(block =>
            block?.type === 'resource_link' && block.name === stream) &&
          (pages.has(jobId) || pages.size < 32)) {
        const previous = pages.get(jobId);
        const title = descriptiveTitle(item.arguments.title);
        // The journal is scanned newest first. Keep the first visible title
        // for one stream, never assign one stream's name to another.
        const range = recordedNativePage(item, item.status)?.range;
        const source = range && stream + ':' + range.hash + ':' + range.total;
        if (previous && (!source || previous.source !== source)) {
          pages.set(jobId, {title:previous.title === title ? title : undefined});
        } else {
          pages.set(jobId, {source, title:title ?? previous?.title});
        }
      }
      continue;
    }
    const job = recordedJob(item);
    if (!job) continue;
    if (isNativeJobStart(item)) {
      if (result?._meta?.['native-execution/failure-watch'] === watchKey) {
        validAnchor = true;
        const batch = result._meta['native-execution/latest-batch'];
        if (sameCell && recorded.pendingJobId && Array.isArray(batch?.cellGroups) &&
            Array.isArray(batch.parts) && Number.isSafeInteger(batch.parts[batch.current])) {
          const indices = batch.cellGroups.find(group => group?.id === cell.itemId)?.indices;
          if (Array.isArray(indices) && indices.length === 1 && indices[0] === batch.current) pendingOwner = job.job_id;
        }
        if (pages.get(job.job_id)?.source && recorded.parent === cell.itemId &&
            batch?.current === 0 && batch.parts?.length === 1 && batch.parts[0] === 0) {
          watchedRead = recorded.itemId;
        }
      }
      if ((waits.has(job.job_id) || pages.has(job.job_id)) && ['running','stopping'].includes(job.state)) {
        starts.set(job.job_id, {id:recorded.itemId, title:recorded.title});
      }
      continue;
    }
    const wait = item.tool === 'exec_wait' || (item.tool === 'exec_job' && item.arguments?.action === 'wait');
    const cancel = sameCell && item.tool === 'exec_job' && item.arguments?.action === 'cancel';
    if ((!wait && !cancel) || item.arguments?.job_id !== job.job_id || !terminalJobStates.has(job.state) ||
        waits.has(job.job_id) || waits.size === 32) continue;
    const title = typeof item.arguments.title === 'string' ? item.arguments.title.trim().slice(0, 300) : '';
    const failed = recordedInvocationFailed(item, result);
    const bytes = Buffer.byteLength(JSON.stringify(result));
    const inline = Array.isArray(result?.content) && bytes <= available;
    if (inline) available -= bytes;
    waits.set(job.job_id, {id:recorded.itemId, jobId:job.job_id, title:title || (cancel ? recorded.title : ''), failed, order,
      ...(inline && {result, format:item.arguments.output_format})});
  }
  const recoveredBranches = completePeers && host && savedBranchReferences(cell, host, peers);
  const extra = recoveredBranches?.length ? {recoveredBranches} : {};
  if (legacyAnchor && !ambiguousAnchor && tail.size && !tail.has(legacyAnchor)) {
    extra.recoveredBranches = [...tail.values()].reverse();
  }
  if (watchedWait && reading.readingTitle !== undefined) extra.savedPageTitle = readingGroupTitle(reading);
  else if (reportTitle) extra.savedPageTitle = reportTitle;
  if (!validAnchor) return {entries:[], settledWaits:[], ...extra};
  const matches = [...waits.values()].filter(wait => starts.has(wait.jobId)).reverse();
  const titles = new Set([...pages].flatMap(([jobId, page]) =>
    starts.has(jobId) ? [page.title ?? 'Прочитать данные'] : []));
  const savedPageTitle = titles.size === 1 ? titles.values().next().value : titles.size ? 'Прочитать данные' : undefined;
  if (pendingOwner && matches.some(wait => wait.jobId === pendingOwner)) {
    const settled = new Set(matches.map(wait => wait.id));
    const suffix = [...following.values()].reverse()
      .filter(ref => !settled.has(ref.id) && (!ref.controlJob || ref.controlJob === pendingOwner))
      .map(({id, title, failed, order}) => ({id, title, failed, order, afterStart:true}));
    if (suffix.length) extra.recoveredBranches = suffix;
  } else if (watchedRead && savedPageTitle && following.size && !following.has(watchedRead) &&
      matches.some(wait => starts.get(wait.jobId).id === watchedRead)) {
    const suffix = [...following.values()].reverse().filter(ref => ref.afterRead && !ref.controlJob)
      .map(({id, title, failed}) => ({id, title, failed, afterRead:true}));
    if (suffix.length) extra.recoveredBranches = suffix;
  }
  return {entries:[], ...extra, settledWaits:matches.map(({order, ...wait}) => ({...wait,
    ...(pendingOwner && {order}), start:starts.get(wait.jobId)})),
    ...(savedPageTitle && {savedPageTitle})};
}
