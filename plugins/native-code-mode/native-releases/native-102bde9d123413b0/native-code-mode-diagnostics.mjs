import {lstat, realpath} from 'node:fs/promises';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';

const hostTarget = 'codex_code_mode::timing';
const toolTarget = 'codex_core::tools::parallel';
const turnTarget = 'codex_core::session::turn';
const retryTarget = 'codex_core::responses_retry';
const mcpTarget = 'codex_mcp::connection_manager::tool_catalog';

// These are the fixed event suffixes recorded by Codex. Keep IDs and durations
// from the event fields; never return arbitrary diagnostic text to the view.
const hostEvent = /: code-mode host operation completed event\.name="codex\.code_mode\.host_timing" conversation_id=([\w-]+) turn_id=([\w-]+) call_id=([\w-]+) cell_id="[^"\r\n]+" tool_name="exec" code_mode_host_duration_ns=(\d+)$/;
const toolEvent = /: tool call completed event\.name="codex\.tool_call" trace_id=\S* conversation\.id=([\w-]+) turn_id=([\w-]+) tool_name=exec call_id=([\w-]+) tool_source="direct" execution_started=true dispatch_duration_ms=(\d+) handler_duration_ms=(\d+) total_duration_ms=(\d+)$/;
const runTurn = /:run_turn\{conversation\.id=([\w-]+) turn\.id=([\w-]+)\}:/;
const samplingRetry = 'stream disconnected - retrying sampling request (';
const compactRetry = 'remote compaction v2 stream failed; retrying request after delay';
const samplingRetryFields = /(?:^|:) stream disconnected - retrying sampling request \([^()\r\n]*\)\.\.\. turn_id=([\w-]+) retries=([1-9]\d*)(?: max_retries=([1-9]\d*)(?= |$))?/;
const compactRetryFields = /(?:^|:) remote compaction v2 stream failed; retrying request after delay turn_id=([\w-]+) retries=([1-9]\d*)(?: max_retries=([1-9]\d*)(?= |$))?/;
const mcpOmission = /(?:^|:) omitting (MCP server without an exact ready client|pending optional MCP server) server_name=([a-zA-Z0-9_.-]{1,128})(?: \(environment [a-zA-Z0-9_.-]+\))?$/;
const unexpectedStatus = /^unexpected status ([45]\d{2})(?=[ ,:\r\n]|$)/;
const reportSize = 20;

function cellTiming(db, thread, turn, call) {
  if (!/^[\w-]{1,128}$/.test(call) || typeof turn !== 'string') return {};
  const result = {};
  const rows = db.prepare(
    "SELECT target, substr(feedback_log_body,-1600) AS body FROM logs WHERE thread_id=? AND target IN (?,?) AND instr(feedback_log_body,?)>0 ORDER BY ts DESC, ts_nanos DESC LIMIT 12"
  ).all(thread, hostTarget, toolTarget, 'call_id=' + call + ' ');
  for (const {target, body} of rows) {
    const host = target === hostTarget;
    const match = (host ? hostEvent : toolEvent).exec(body);
    if (!match || match[1] !== thread || match[2] !== turn || match[3] !== call) continue;
    const durations = match.slice(4).map(Number);
    if (!durations.every(Number.isSafeInteger)) continue;
    if (host) result.host_ms ??= durations[0] / 1e6;
    else result.tool ??= {dispatch_ms:durations[0], handler_ms:durations[1], total_ms:durations[2]};
  }
  return result;
}

function turnEvents(db, thread) {
  const rows = db.prepare(`
    SELECT target, ts,
      CASE WHEN target=? THEN substr(feedback_log_body, -1600)
        ELSE substr(feedback_log_body, instr(feedback_log_body, ':run_turn{'), 1600)
      END AS body
    FROM logs WHERE thread_id=? AND (
      (target=? AND instr(feedback_log_body, ': Turn error: ') > 0) OR
      (target=? AND (instr(feedback_log_body, ?) > 0 OR instr(feedback_log_body, ?) > 0)) OR
      (target=? AND (instr(feedback_log_body, ': omitting MCP server without an exact ready client ') > 0
        OR instr(feedback_log_body, ': omitting pending optional MCP server ') > 0))
    ) ORDER BY ts DESC, ts_nanos DESC LIMIT 100
  `).all(mcpTarget, thread, turnTarget, retryTarget, ': ' + samplingRetry, ': ' + compactRetry, mcpTarget);
  const events = [];
  const seenStates = new Set();
  for (const {target, ts, body} of rows) {
    if (!body || !Number.isSafeInteger(ts) || ts < 0 || ts > 8640000000000) continue;
    const scope = runTurn.exec(body);
    if (!scope || scope[1] !== thread) continue;
    const turn = scope[2];
    // The span may contain more context between run_turn and the event itself.
    const message = body.slice(scope.index + scope[0].length);
    let kind, server, details = {};
    if (target === turnTarget) {
      if (!message.startsWith(' Turn error: ')) continue;
      const error = message.slice(' Turn error: '.length);
      kind = /^You[’']ve hit your usage limit\b/.test(error) ? 'provider_limit' : 'turn_error';
      details = providerStatus(error);
    } else if (target === retryTarget) {
      const retry = retryDetails(message, turn);
      if (!retry) continue;
      ({kind, ...details} = retry);
    } else {
      const omission = mcpOmission.exec(message);
      if (!omission) continue;
      server = omission[2];
      details.reason = omission[1] === 'pending optional MCP server' ? 'startup_pending' : 'no_ready_client';
      kind = 'mcp_not_ready';
    }
    // Retry numbers can restart for a later request in the same turn.
    if (target !== retryTarget) {
      const key = [turn, kind, server, details.reason, details.http_status].join('/');
      if (seenStates.has(key)) continue;
      seenStates.add(key);
    }
    events.push({kind, turn, timestamp_ms:ts * 1000, ...(server && {server}), ...details});
    if (events.length === reportSize) break;
  }
  return events;
}

function providerStatus(error) {
  const match = unexpectedStatus.exec(error);
  return match ? {http_status:Number(match[1])} : {};
}

function retryDetails(message, turn) {
  const sampling = samplingRetryFields.exec(message);
  const compact = !sampling && compactRetryFields.exec(message);
  const retry = sampling || compact;
  if (!retry || retry[1] !== turn) return;
  const kind = compact ? 'compact_retry' : 'sampling_retry';
  const attempt = Number(retry[2]);
  const maxAttempts = Number(retry[3]);
  if (!Number.isSafeInteger(attempt) || !Number.isSafeInteger(maxAttempts) || attempt > maxAttempts) return {kind};
  const error = message.slice(retry.index + retry[0].length);
  const errorPrefix = compact ? ' compact_error=' : ' sampling_error=';
  return {kind, attempt, max_attempts:maxAttempts,
    ...(error.startsWith(errorPrefix) && providerStatus(error.slice(errorPrefix.length)))};
}

export async function readCodeModeDiagnostics(home, thread, cell) {
  const directory = process.env.CODEX_SQLITE_HOME || home;
  if (!path.isAbsolute(directory)) return {available:false};
  const root = await realpath(directory).catch(error => {
    if (error.code !== 'ENOENT' && error.code !== 'ENOTDIR') throw error;
  });
  if (!root) return {available:false};
  const database = path.join(root, 'logs_2.sqlite');
  const stat = await lstat(database, {throwIfNoEntry:false});
  if (!stat?.isFile() || stat.nlink !== 1 || await realpath(database) !== database) return {available:false};
  const db = new DatabaseSync(database, {readOnly:true, allowExtension:false, timeout:300});
  try {
    db.exec('PRAGMA trusted_schema=OFF');
    return {available:true, ...(cell ? {timing:cellTiming(db, thread, cell.turn, cell.call)} : {events:turnEvents(db,thread)})};
  } finally {
    db.close();
  }
}
