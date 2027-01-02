import {createHash, randomBytes, randomUUID} from 'node:crypto';
import {agentRules,firstRulesNotice} from './native-agent-rules.mjs';
import {lstatSync, readFileSync} from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
const sqlite=createRequire(import.meta.url);
import {appMimeType, executionViewScope, nativeViewPage, rawViewUri} from './native-raw-view.mjs';
import {languageSessionScope, reportScope} from './native-repl-card-budget.mjs';
import {isCodeModeItemId, requestCodeModeParent} from './native-code-mode-parent.mjs';

const uri = 'ui://native-execution/settings.html';
const codeModeUri = 'ui://native-execution/code-mode.html';
const settingsKey = 'native-execution/settings';
const historyKey = 'native-execution/code-mode-history';
const cellKey = 'native-execution/code-mode-cell';
const resource = {uri, mimeType:appMimeType, name:'Настройки Native'};
const codeModeResource = {uri:codeModeUri, mimeType:appMimeType, name:'Code Mode'};
const defaults = Object.freeze({default_format:'report', preview_lines:80, background_after_ms:1200});
const formats = ['report', 'raw_view'];
const lineOptions = [20, 40, 80, 120];
const languages = new Set(['python', 'powershell', 'bun']);
// Process pages resolve their mode with the preview request in native-execution.
const executionTools = new Set(['js', 'exec_wait', 'exec_job', ...languages]);
const resultCursorSchema = (withSource = false, minimumPosition = 1) => ({
  type:'object', properties:{
    position:{type:'integer', minimum:minimumPosition},
    block:{type:'integer', minimum:0},
    offset:{type:'integer', minimum:0},
    ...(withSource && {source:{type:'string', enum:['journal','archive']}}),
  }, required:['position','block','offset'], additionalProperties:false,
});
const tools = [
  {
    name:'native_settings', title:resource.name,
    description:'Открыть настройки Native, предпросмотр и рекомендации AGENTS.md. Вызывать по просьбе пользователя. Инструкции не изменяются.',
    inputSchema:{type:'object', properties:{}, additionalProperties:false},
    annotations:{readOnlyHint:true},
    _meta:{ui:{resourceUri:uri}},
  },
  {
    name:'native_code_mode_view', title:codeModeResource.name,
    description:'По просьбе пользователя открыть виджет Code Mode с кодом ячейки, результатом и дочерними вызовами этого чата.',
    inputSchema:{type:'object', properties:{}, additionalProperties:false},
    annotations:{readOnlyHint:true},
    _meta:{ui:{resourceUri:codeModeUri}},
  },
  {
    name:'native_settings_save', title:'Сохранить настройки Native',
    inputSchema:{type:'object', properties:{
      token:{type:'string', pattern:'^[a-f0-9]{48}$'},
      revision:{type:'integer', minimum:0},
      default_format:{enum:formats, type:'string'},
      preview_lines:{enum:lineOptions, type:'integer'},
      background_after_ms:{type:'integer', minimum:0, maximum:15000},
    }, required:['token','revision',...Object.keys(defaults)], additionalProperties:false},
    annotations:{readOnlyHint:false, destructiveHint:false, idempotentHint:true, openWorldHint:false},
    _meta:{ui:{resourceUri:uri, visibility:['app']}},
  },
  {
    name:'native_code_mode_history', title:'История Code Mode',
    inputSchema:{type:'object', properties:{
      token:{type:'string', pattern:'^[a-f0-9]{48}$'},
      segment:{type:'integer', minimum:0},
      watch_after:{type:'integer', minimum:0},
      before:{type:'integer', minimum:0},
      cell:{type:'integer', minimum:0},
      item_id:{type:'string', pattern:'^[a-zA-Z0-9_-]{1,128}$'},
      invocation:{type:'integer', minimum:0},
      offset:{type:'integer', minimum:0},
      diagnostics:{type:'boolean', const:true},
      view:{enum:['context', 'file_changes', 'tool_activity', 'cell_calls']},
      cell_output:resultCursorSchema(true),
      read_result:resultCursorSchema(),
      wait_for_result:{type:'boolean', const:true},
      wait_watch_key:{type:'string', pattern:'^[a-f0-9]{48}$'},
      result:resultCursorSchema(true, 0),
    }, required:['token'], additionalProperties:false},
    annotations:{readOnlyHint:true},
    _meta:{ui:{resourceUri:uri, visibility:['app']}},
  },
  {
    name:'native_code_mode_cell', title:'Ячейка Code Mode',
    inputSchema:{type:'object', properties:{
      item_id:{type:'string', pattern:'^[a-zA-Z0-9_-]{1,128}$'},
      started_at:{type:'integer', minimum:0},
      cell:{type:'integer', minimum:0},
      offset:{type:'integer', minimum:0},
      before:{type:'integer', minimum:0},
      native_source:{type:'boolean', const:true},
      invocation:{type:'integer', minimum:0},
      read_native_result:{type:'object', properties:{
        block:{type:'integer',minimum:0},
        offset:{type:'integer',minimum:0},
        include_source:{type:'boolean',const:true},
      },
        required:['block','offset'], additionalProperties:false},
      archive_token:{type:'string', pattern:'^[a-f0-9]{48}$'},
      saved_archives:{type:'boolean', const:true},
      wait_for_result:{type:'boolean', const:true},
      read_result:resultCursorSchema(),
      cell_output:resultCursorSchema(true),
    }, required:['item_id'], additionalProperties:false},
    annotations:{readOnlyHint:true},
    _meta:{ui:{resourceUri:rawViewUri, visibility:['app']}},
  },
];

const preferencesAreValid = input => formats.includes(input?.default_format)
  && lineOptions.includes(input.preview_lines) && Number.isInteger(input.background_after_ms)
  && input.background_after_ms >= 0 && input.background_after_ms <= 15000;

function threadOf(meta) {
  const id = meta?.threadId ?? meta?.['codex/sandbox-state']?.threadId ?? meta?.['codex/sandbox-state-meta']?.threadId;
  return typeof id === 'string' && /^[a-zA-Z0-9-]{1,128}$/.test(id) ? id : undefined;
}

export function installedRelease(codexHome) {
  return installedPlugin(codexHome)?.engine;
}
export function installedPlugin(codexHome) {
  const directory = path.join(codexHome, 'code-mode');
  // When the plug-in takes ownership, the legacy loader is intentionally kept for rollback.
  // Accept a marker only if the installed entry and its release still match.
  const current = path.join(directory, 'native-plugin', 'current.json');
  try {
    const stat=lstatSync(current);
    if (!stat.isFile()||stat.size>16384) return;
    const receipt=JSON.parse(readFileSync(current,'utf8'));
    if(receipt.active===true) {
      if(!/^native-[a-z\d.-]+$/i.test(receipt.engine)||!/^\d+\.\d+\.\d+(?:-[a-z\d.-]+)?$/i.test(receipt.version)||
          !/^[0-9a-f]{64}$/.test(receipt.entryHash))return;
      const base=path.join(codexHome,'plugins','cache','native-local','native-code-mode',receipt.version);
      if (path.resolve(receipt.installed)!==path.resolve(base))return;
      const entry=path.join(base,'server.mjs');
      if(!lstatSync(entry).isFile()||lstatSync(entry).size>16384)return;
      if(createHash('sha256').update(readFileSync(entry)).digest('hex')!==receipt.entryHash)return;
      if(!lstatSync(path.join(base,'native-releases',receipt.engine,'native-repl-bridge.mjs')).isFile())return;
      return {engine:receipt.engine,version:receipt.version};
    }
  } catch (error) {if(error.code!=='ENOENT'||error.path!==current)return;}
  const entry = path.join(directory, 'native-repl-bridge.mjs');
  try {
    const stat = lstatSync(entry);
    if (!stat.isFile() || stat.size > 1024) return;
    const match = /^\s*import\s+(["'])\.\/native-releases\/(native-[a-z\d.-]+)\/native-repl-bridge\.mjs\1;?\s*$/i
      .exec(readFileSync(entry, 'utf8'));
    if (match && lstatSync(path.join(directory, 'native-releases', match[2], 'native-repl-bridge.mjs')).isFile()) {
      return {engine:match[2]};
    }
  } catch { /* Report the active release even if the installed entry is unavailable. */ }
}

export function nativeSettings(codexHome, retained, release, readSettledJob, readJobStatus, watchJobs) {
  const file = path.join(codexHome, 'code-mode', 'native-presentation.sqlite');
  const tokens = new Map();
  const cellGrants = new Map();
  const pages = new Map();

  function open(write, notice = false) {
    const stat = lstatSync(file, {throwIfNoEntry:false});
    if (stat && (!stat.isFile() || stat.isSymbolicLink() || stat.nlink !== 1)) throw Error('Invalid settings file');
    if (!stat && !write) return;
    const {DatabaseSync}=sqlite('node:sqlite');
    const db = new DatabaseSync(file, {readOnly:!write, allowExtension:false});
    try {
      db.exec(notice ? 'PRAGMA trusted_schema=OFF; PRAGMA busy_timeout=0' : 'PRAGMA trusted_schema=OFF; PRAGMA busy_timeout=500');
      // A notice can be the first write in an empty profile. Readers must
      // already be able to open the preferences and obtain their defaults.
      if (write) db.exec(
        "CREATE TABLE IF NOT EXISTS presentation(id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL CHECK(revision>0), default_format TEXT NOT NULL CHECK(default_format IN ('report','raw_view')), preview_lines INTEGER NOT NULL CHECK(preview_lines IN (20,40,80,120)), background_after_ms INTEGER NOT NULL CHECK(background_after_ms BETWEEN 0 AND 15000)) STRICT"
      );
      return db;
    } catch (error) {
      db.close();
      throw error;
    }
  }

  function read(db) {
    const value = db?.prepare('SELECT revision, default_format, preview_lines, background_after_ms FROM presentation WHERE id=1').get();
    if (!value) return {...defaults, revision:0};
    if (!preferencesAreValid(value) || !Number.isSafeInteger(value.revision) || value.revision < 1) throw Error('Invalid settings record');
    return {...value};
  }

  function current() {
    const db = open(false);
    try { return read(db); }
    finally { db?.close(); }
  }

  function presentation() {
    try { return current(); }
    catch { return defaults; }
  }

  function retainCodeModeParent(meta) {
    const thread = threadOf(meta);
    const parent = requestCodeModeParent(meta);
    if (!thread || !parent) return;
    let db;
    try {
      db = open(true);
      db.exec('CREATE TABLE IF NOT EXISTS code_mode_links(thread TEXT, child TEXT, parent TEXT NOT NULL, PRIMARY KEY(thread, child)) STRICT, WITHOUT ROWID');
      db.prepare('INSERT OR IGNORE INTO code_mode_links(thread, child, parent) VALUES (?, ?, ?)')
        .run(thread, meta.callId, parent);
    } catch { /* The live tool response must still reach Codex. */ }
    finally { db?.close(); }
  }

  function retainedCodeModeParents(thread) {
    let db;
    try {
      db = open(false);
      const rows = db?.prepare('SELECT child, parent FROM code_mode_links WHERE thread = ?').all(thread);
      return rows && new Map(rows.map(({child, parent}) => [child, parent]));
    } catch { /* Existing profiles may have no retained links yet. */ }
    finally { db?.close(); }
  }

  function settingsGrant(token, thread) {
    const grant = tokens.get(token);
    if (thread && grant?.thread === thread && grant.expires > Date.now()) return grant;
  }

  function rememberHistoryView(token, {thread, scope, sessionId, openingCell}) {
    let db;
    try {
      db = open(true);
      db.exec(`CREATE TABLE IF NOT EXISTS history_views(
        thread TEXT NOT NULL, token TEXT NOT NULL, scope TEXT, session_id TEXT, opening_cell TEXT,
        PRIMARY KEY(thread, token)
      ) STRICT, WITHOUT ROWID`);
      db.prepare('INSERT INTO history_views VALUES (?, ?, ?, ?, ?)')
        .run(thread, token, scope ?? null, sessionId ?? null, openingCell ?? null);
    } catch { /* A live widget can still use its in-memory grant. */ }
    finally { db?.close(); }
  }

  function savedHistoryView(token, thread) {
    if (!thread || typeof token !== 'string' || !/^[a-f0-9]{48}$/.test(token)) return;
    let db;
    try {
      db = open(false);
      const view = db?.prepare('SELECT scope, session_id, opening_cell FROM history_views WHERE thread = ? AND token = ?')
        .get(thread, token);
      if (view) return {scope:view.scope ?? undefined, sessionId:view.session_id ?? undefined,
        openingCell:view.opening_cell ?? undefined};
    } catch { /* Existing installations may have no saved view grants. */ }
    finally { db?.close(); }
  }

  function save(args, thread) {
    if (!settingsGrant(args?.token, thread)?.canSave) {
      return failure('Откройте настройки заново в этом чате.');
    }
    if (!preferencesAreValid(args) || !Number.isSafeInteger(args.revision) || args.revision < 0
        || Object.keys(args).length !== 5) return failure('Проверьте значения настроек.');
    const db = open(true);
    try {
      db.exec('BEGIN IMMEDIATE');
      const value = read(db);
      if (value.revision !== args.revision) {
        db.exec('ROLLBACK');
        return failure('Настройки уже изменились. Обновите значения перед сохранением.', value);
      }
      const {default_format, preview_lines, background_after_ms} = args;
      const revision = value.revision + 1;
      db.prepare('INSERT INTO presentation VALUES (1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, default_format=excluded.default_format, preview_lines=excluded.preview_lines, background_after_ms=excluded.background_after_ms')
        .run(revision, default_format, preview_lines, background_after_ms);
      db.exec('COMMIT');
      return {content:[{type:'text',text:'Настройки сохранены.'}], _meta:{
        [settingsKey]:{revision, default_format, preview_lines, background_after_ms},
      }};
    } finally { db.close(); }
  }

  function failure(text, value) {
    return {isError:true, content:[{type:'text',text}], ...(value && {_meta:{[settingsKey]:value}})};
  }

  function jobReaders(meta, exactScope) {
    if (!exactScope) return {};
    const scope = languageSessionScope(meta, exactScope);
    return {
      status: id => readJobStatus ? readJobStatus(scope, id, exactScope) :
        retained.getJobStatus(scope, id) ?? (scope === exactScope ? undefined : retained.getJobStatus(exactScope, id)),
      settled: readSettledJob && ((id, options) => readSettledJob(scope, meta.threadId, id, {...options, exactScope})),
      watch: watchJobs && (ids => watchJobs(scope, ids, exactScope)),
    };
  }

  function archiveReader(scope) {
    if (!scope || !retained.getArchive) return;
    return (id, offset, bytes) => retained.getArchive(scope, id, offset, bytes);
  }

  function cellTokenDigest(token) {
    return createHash('sha256').update(token).digest('hex');
  }

  function rememberCellGrant(scope, grant, now) {
    let db;
    try {
      db = open(true);
      db.exec(`CREATE TABLE IF NOT EXISTS cell_archive_grants(
        thread TEXT NOT NULL, token_digest TEXT NOT NULL, session_id TEXT NOT NULL,
        scope TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(thread, token_digest)
      ) STRICT, WITHOUT ROWID`);
      db.exec('BEGIN IMMEDIATE');
      db.prepare('DELETE FROM cell_archive_grants WHERE expires <= ?').run(now);
      db.prepare(`INSERT INTO cell_archive_grants (thread, token_digest, session_id, scope, expires)
        SELECT ?, ?, ?, ?, ? WHERE (SELECT count(*) FROM cell_archive_grants) < 512`)
        .run(grant.thread, cellTokenDigest(grant.token), grant.sessionId, scope, grant.expires);
      db.exec('COMMIT');
    } catch { /* The live grant still works when local persistence is unavailable. */ }
    finally { db?.close(); }
  }

  function savedCellGrant(thread, token, now) {
    let db;
    try {
      db = open(false);
      return db?.prepare(`SELECT session_id AS sessionId, scope FROM cell_archive_grants
        WHERE thread = ? AND token_digest = ? AND expires > ?`)
        .get(thread, cellTokenDigest(token), now);
    } catch { /* Existing profiles may not yet have persisted grants. */ }
    finally { db?.close(); }
  }

  function issueCellGrant(meta) {
    const scope = reportScope(meta);
    if (!scope) return;
    const now = Date.now();
    const previous = cellGrants.get(scope);
    if (previous?.expires > now) return previous.token;
    for (const [key, grant] of cellGrants) if (grant.expires <= now) cellGrants.delete(key);
    if (cellGrants.size === 64) cellGrants.delete(cellGrants.keys().next().value);
    const token = randomBytes(24).toString('hex');
    const grant = {token, sessionId:meta.sessionId, thread:meta.threadId, expires:now + 60 * 60 * 1000};
    cellGrants.set(scope, grant);
    rememberCellGrant(scope, grant, now);
    return token;
  }

  function cellAuthority(meta, thread, token) {
    if (!thread || thread !== meta?.threadId || typeof token !== 'string' || !/^[a-f0-9]{48}$/.test(token)) return;
    const now = Date.now();
    // A webview callback can omit sessionId. Its current sandbox and launcher still have to match.
    const authorize = (grant, scope) => {
      const caller = {...meta, sessionId:meta.sessionId ?? grant.sessionId};
      if (reportScope(caller) === scope) return {caller, scope};
    };
    for (const [scope, grant] of cellGrants) {
      if (grant.token !== token || grant.thread !== thread || grant.expires <= now) continue;
      return authorize(grant, scope);
    }
    const saved = savedCellGrant(thread, token, now);
    if (saved) return authorize(saved, saved.scope);
  }

  async function codeModeHistory(args, thread, meta) {
    const grant = settingsGrant(args?.token, thread) ?? savedHistoryView(args?.token, thread);
    if (!grant) return failure('Откройте виджет заново в этом чате.');
    const {token, watch_after, before, cell, item_id, invocation, offset, result, diagnostics, view, segment,
      cell_output, read_result, wait_for_result, ...extra} = args;
    const index = value => Number.isSafeInteger(value) && value >= 0;
    const caller = {...meta, sessionId:meta?.sessionId ?? grant.sessionId};
    const scope = reportScope(caller);
    const sameScope = () => scope === grant.scope;
    if (watch_after !== undefined && (!index(watch_after) || !sameScope() ||
        Object.keys(args).some(key => key !== 'token' && key !== 'watch_after'))) {
      return failure('Неверная ссылка для обновления истории Code Mode.');
    }
    const jobs = jobReaders(caller, sameScope() ? scope : undefined);
    if (item_id !== undefined) {
      if (Object.keys(extra).length || [invocation, result, diagnostics, view, segment].some(value => value !== undefined) ||
          !sameScope()) return failure('Неверная ссылка в истории Code Mode.');
      return codeModeCell({item_id, cell, offset, before, cell_output, read_result, wait_for_result},
        thread, historyKey, jobs.status, read_result ? archiveReader(scope) : undefined,
        read_result ? jobs.settled : undefined, jobs.watch);
    }
    const selected = cell !== undefined || invocation !== undefined;
    const fileBody = view === 'file_changes' && result !== undefined;
    const cellArchive = cell !== undefined && view === undefined && diagnostics === undefined && sameScope();
    const validResult = result === undefined || ((selected || fileBody) && offset === undefined && result
      && !Array.isArray(result) && [result.position, result.block, result.offset].every(index)
      && Object.keys(result).every(key => ['position','block','offset'].includes(key) ||
        key === 'source' && cellArchive && ['journal','archive'].includes(result.source))
      && (invocation === undefined || result.position === invocation));
    const validInvocation = invocation === undefined || (index(invocation)
      && [before, cell, diagnostics, view].every(value => value === undefined) && sameScope());
    const validView = view === undefined || (fileBody
      ? [before, cell, invocation, offset, diagnostics].every(value => value === undefined) && sameScope()
      : diagnostics === undefined && offset === undefined && result === undefined &&
      ((view === 'context' && before === undefined) ||
        (view === 'cell_calls' && cell !== undefined && (before === undefined || before > cell)) ||
        (['file_changes', 'tool_activity'].includes(view) && cell === undefined)));
    if (Object.keys(extra).length || [cell_output, read_result, wait_for_result].some(value => value !== undefined)
        || (before !== undefined && cell !== undefined && view !== 'cell_calls')
        || (offset !== undefined && !selected)
        || (diagnostics !== undefined && (diagnostics !== true || [before, offset, result].some(value => value !== undefined)))
        || !validView || !validResult || !validInvocation || [before, cell, offset, segment].some(value => value !== undefined && !index(value))) {
      return failure('Неверная страница истории Code Mode.');
    }
    try {
      const lineLimit = view === undefined && !diagnostics && selected ? presentation().preview_lines : undefined;
      const retainedParents = view === 'cell_calls' || view === 'tool_activity' ? retainedCodeModeParents(thread) : undefined;
      const {readCodeModeHistory} = await import('./native-code-mode-history.mjs');
      const history = await readCodeModeHistory(codexHome, thread, {before, cell, invocation, offset, result, diagnostics, view, segment, lineLimit, retainedParents,
        openingCell:grant.openingCell, readJobStatus:jobs.status, readArchive:sameScope() ? archiveReader(scope) : undefined,
        cellArchive, recordedJobView:invocation !== undefined && sameScope(),
        watchAfter:watch_after, followList:grant.canSave !== true});
      if (history) {
        const calls = (history.cellCalls ?? history.toolActivity)?.entries ?? [];
        const callIds = new Set(calls.map(call => call.callId).filter(Boolean));
        if (callIds.size) {
          // The app callback omits sessionId. Reuse the widget's trusted session and check the current profile.
          const archives = scope && scope === grant.scope ? retained.recentRaw(scope, callIds) : [];
          for (const call of calls) {
            const match = archives.find(archive => archive.callId === call.callId);
            delete call.callId;
            if (match) {
              const {callId, ...archive} = match;
              call.archive = archive;
            }
          }
        }
        return {content:[{type:'text',text:'История Code Mode'}], _meta:{[historyKey]:history}};
      }
    } catch {}
    return failure(diagnostics ? 'Диагностика этого чата недоступна.' : 'Журнал Code Mode этого чата недоступен.');
  }

  async function codeModeCell(args, thread, replyKey = cellKey, readJobStatus, readArchive, readJobOutput, watchCellJobs) {
    const {item_id:linkedItem, cell, offset, before, started_at:startedAt,
      native_source:nativeSource, invocation, read_result:readResult, saved_archives:savedArchives,
      read_native_result:nativeResult, wait_for_result:waitForResult, cell_output:cellOutput,
      wait_watch_key:waitWatchKey, ...extra} = args ?? {};
    const cursor = readResult === undefined ? cellOutput : readResult;
    if (!thread || !isCodeModeItemId(linkedItem) || Object.keys(extra).length ||
        (waitWatchKey !== undefined && (typeof waitWatchKey !== 'string' || !/^[a-f0-9]{48}$/.test(waitWatchKey) ||
          [cell, offset, before, nativeSource, invocation, readResult, savedArchives, nativeResult, waitForResult,
            cellOutput].some(value => value !== undefined))) ||
        (readResult !== undefined && cellOutput !== undefined) ||
        [cell, offset, before, startedAt, invocation].some(value =>
          value !== undefined && (!Number.isSafeInteger(value) || value < 0)) ||
        (nativeSource === true
          ? cell !== undefined || before !== undefined || (invocation !== undefined && startedAt !== undefined) ||
            (offset > 0 && invocation === undefined)
          : nativeSource !== undefined || invocation !== undefined) ||
        (before !== undefined && (offset !== undefined || cell === undefined)) ||
        (nativeResult !== undefined && (nativeSource !== true || offset !== undefined || !nativeResult ||
          Array.isArray(nativeResult) ||
          Object.keys(nativeResult).some(key => !['block', 'offset', 'include_source'].includes(key)) ||
          (nativeResult.include_source !== undefined && nativeResult.include_source !== true) ||
          ![nativeResult.block, nativeResult.offset].every(value => Number.isSafeInteger(value) && value >= 0))) ||
        (savedArchives !== undefined && (savedArchives !== true || nativeSource !== undefined ||
          cursor !== undefined || before !== undefined || offset !== undefined)) ||
        (waitForResult !== undefined && (waitForResult !== true || cell === undefined || nativeSource !== undefined ||
          cursor !== undefined || before !== undefined || offset !== undefined || startedAt !== undefined)) ||
        (cursor !== undefined && (!cursor || Array.isArray(cursor) ||
          Object.keys(cursor).some(key => !['position','block','offset'].includes(key) &&
            !(key === 'source' && cellOutput && ['journal','archive'].includes(cursor.source))) ||
          ![cursor.position, cursor.block, cursor.offset].every(value =>
            Number.isSafeInteger(value) && value >= 0) ||
          cell === undefined || cursor.position <= cell || offset !== undefined ||
          before !== undefined || startedAt !== undefined || nativeSource !== undefined))) {
      return failure('Ссылка на ячейку Code Mode недействительна.');
    }
    try {
      const retainedParents = offset || nativeSource ? undefined : retainedCodeModeParents(thread);
      const {readCodeModeHistory} = await import('./native-code-mode-history.mjs');
      const page = await readCodeModeHistory(codexHome, thread,
        nativeSource ? {nativeSource:linkedItem, invocation, offset, nativeResult, startedAt, readJobOutput, readArchive}
          : {linkedItem, cell, offset, before, startedAt, savedArchives, retainedParents, readJobStatus, readResult, readArchive,
            waitForResult, cellOutput, readJobOutput, watchCellJobs, waitWatchKey});
      if (page) return {content:[{type:'text',text:nativeResult ? 'Результат Native' : nativeSource ? 'Исходник Native' :
        readResult ? 'Результат чтения' : cellOutput ? 'Результат ячейки Code Mode' : 'Ячейка Code Mode'}],
        _meta:{[replyKey]:page}};
    } catch {}
    return failure(nativeResult ? 'Результат этого вызова недоступен в журнале чата.'
      : nativeSource ? 'Исходник этого вызова пока недоступен в журнале чата.'
      : readResult ? 'Результат этого чтения недоступен в журнале ячейки.'
      : cellOutput ? 'Результат ячейки Code Mode недоступен в журнале этого чата.'
      : 'Ячейка Code Mode пока недоступна в истории этого чата.');
  }

  function launch(thread, meta, view) {
    const codeMode = view === 'code_mode';
    const panelResource = codeMode ? codeModeResource : resource;
    const scope = reportScope(meta);
    let values = {view}, error;
    if (!codeMode) {
      try { values = current(); }
      catch {
        values = {...defaults, revision:0};
        error = 'Хранилище настроек недоступно. Предпросмотр работает.';
      }
    }
    let token;
    if (thread && !error) {
      const now = Date.now();
      for (const [key, grant] of tokens) if (grant.expires <= now) tokens.delete(key);
      if (tokens.size === 64) tokens.delete(tokens.keys().next().value);
      token = randomBytes(24).toString('hex');
      const grant = {thread,scope,sessionId:scope ? meta.sessionId : undefined,
        openingCell:codeMode ? requestCodeModeParent(meta) : undefined,
        canSave:!codeMode,expires:now + 30 * 60 * 1000};
      tokens.set(token,grant);
      rememberHistoryView(token,grant);
    }
    const connection = release && {active:release, installed:installedRelease(codexHome)};
    const widgetScope = executionViewScope(meta);
    const panel = codeMode ? 'code-mode' : 'settings';
    return {
      content:[{type:'text',text:panelResource.name}],
      _meta:{ui:{resourceUri:panelResource.uri},
        'openai/widgetSessionId':widgetScope ? `native-${panel}-${widgetScope}` : randomUUID(),
        [settingsKey]:{...values, ...(token && {token}), ...(error && {error}), ...(connection && {connection}),
          ...(!codeMode && {agentRules:agentRules(codexHome)})},
        ...(!codeMode && {'native-execution/recent-raw':retained.recentRaw(scope)})},
    };
  }

  return {
    tools,
    issueCellGrant,
    firstRulesNotice:firstRulesNotice(codexHome, () => open(true,true)),
    presentation,
    retainCodeModeParent,
    resources: [resource, codeModeResource],
    applyDefaults(message) {
      const {name, arguments:args} = message.params ?? {};
      if (message.method !== 'tools/call' || !executionTools.has(name) || !args || Array.isArray(args)) return;
      const timed = languages.has(name) || (name === 'js' && (languages.has(args.language) || typeof args.script_path === 'string'));
      const needsFormat = args.output_format === undefined;
      const needsYield = timed && args.yield_after_ms === undefined;
      if (!needsFormat && !needsYield) return;
      const values = presentation();
      if (needsFormat && values.default_format !== defaults.default_format) args.output_format = values.default_format;
      if (needsYield && values.background_after_ms !== defaults.background_after_ms) args.yield_after_ms = values.background_after_ms;
    },
    resource(uriToRead) {
      if (uriToRead !== uri && uriToRead !== codeModeUri) return;
      let page = pages.get(uriToRead);
      if (page) return page;
      const kind = uriToRead === codeModeUri ? 'code_mode' : 'settings';
      page = nativeViewPage(kind).then(text => ({contents:[{uri:uriToRead, mimeType:appMimeType, text}]}))
        .catch(error => {
          pages.delete(uriToRead);
          throw error;
        });
      pages.set(uriToRead, page);
      return page;
    },
    call(message) {
      if (message.method !== 'tools/call' || message.id == null) return;
      const {name, arguments:args, _meta} = message.params ?? {};
      if (!tools.some(tool => tool.name === name)) return;
      const thread = threadOf(_meta);
      if (name === 'native_settings') return launch(thread, _meta);
      if (name === 'native_code_mode_view') return launch(thread, _meta, 'code_mode');
      if (name === 'native_code_mode_history') return codeModeHistory(args, thread, _meta);
      if (name === 'native_code_mode_cell') {
        const {archive_token:token, ...cellArgs} = args ?? {};
        const {caller, scope} = (token === undefined
          ? {caller:_meta, scope:reportScope(_meta)} : cellAuthority(_meta, thread, token)) ?? {};
        const jobs = jobReaders(caller, scope);
        const readResult = cellArgs.read_result || cellArgs.read_native_result;
        return codeModeCell(cellArgs, thread, cellKey, jobs.status,
          readResult ? archiveReader(scope) : undefined, readResult ? jobs.settled : undefined, jobs.watch);
      }
      try { return save(args, thread); }
      catch { return failure('Не удалось сохранить настройки Native. Повторите попытку.'); }
    },
  };
}
