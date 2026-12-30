import {open, readdir, realpath, watch} from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {isDeepStrictEqual} from 'node:util';
import {isMcpCall, isNativeJobFollowUp, isNativePageRead, isResourceOperation, readRecordedChatContext,
  readRecordedFileChanges, readRecordedToolActivity, recordedFileChangeBody, recordedInvocationFailed, recordedJob, recordedMcpTitle,
  recordedToolInvocation} from './native-code-mode-chat-records.mjs';
import {readCodeModeDiagnostics} from './native-code-mode-diagnostics.mjs';
import {revisionKey,revisionReport} from './native-source-edits.mjs';
import {recordedCodeModeParent, savedNativePageResult} from './native-code-mode-parent.mjs';
import {recordedCodeModeCallId} from './native-code-mode-parent.mjs';
import {desktopDispatch} from './native-code-mode-dispatch.mjs';
import {codeBlock, rawReportPreview, readableRawText, structuredPreviewMaxBytes} from './native-repl-presentation.mjs';
import {argumentView, descriptiveTitle, localImagePath, reportDataReference, truncatedMcpEnvelope, truncatedNativeResult} from './native-raw-view.mjs';
import {ARCHIVE_MAX_BYTES} from './native-retained-output.mjs';

const scanBytes = 2 * 1024 * 1024;
const contextScanBytes = 32 * 1024 * 1024;
const historyChunkBytes = 256 * 1024;
const exactSearchChunkBytes = 2 * 1024 * 1024;
const readChunkBytes = 64 * 1024;
const pageSize = 10;
const sourcePageSize = 8192;
const resultPageBlocks = 16;
// Leave room in the host's 64 KiB response envelope for the metadata.
const archiveMediaChunkSize = 48 * 1024;
const archiveResultBytes = 56 * 1024;
const archiveReplyBytes = 60 * 1024;
const archivedMediaInfo = new WeakMap();
const cellOutputHeader = /^Script (completed|failed|terminated|running with cell ID ((?:g\d+:)?\d+))\r?\nWall time (\d+(?:\.\d+)?) seconds\r?\nOutput:\r?\n$/;
const linkedCellCacheLimit = 256;
const linkedRolloutCacheLimit = 2;
const linkedRolloutCellLimit = 131072;
const cellCallOffsetLimit = 512;
const cellCallRetainedBytes = 64 * 1024;
const cellJournalWaitMs = 8000;
const listJournalWaitMs = 24000;
const listWatchWindow = 512 * 1024;
const listWatches = new Map();
const toolRecordMarkers = ['"McpToolCall"', '"CommandExecution"'];
const turnEndMarkers = ['"task_complete"', '"turn_aborted"'];
const linkedCellPositions = new Map();
const linkedCellMisses = new Map();
const linkedCellSearches = new Map();
const linkedRolloutIndexes = new Map();
const linkedRolloutSearches = new Map();
const emptyJournalSearches = new Set();
const jsonLineEnd = 10;
const compactionRecordHeader = /^\{"timestamp":"[^"]+",(?:"ordinal":\d+,)?"type":"compacted","payload":/;
const savedImage = /^data:image\/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/]+={0,2}$/;
const savedAudio = /^data:audio\/(?:mpeg|mp3|wav|x-wav|ogg|opus|webm|aac|mp4|flac);base64,[A-Za-z0-9+/]+={0,2}$/;
const uuid = '[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}';
const rolloutName = new RegExp(`^rollout-\\d{4}-\\d{2}-\\d{2}T\\d{2}-\\d{2}-\\d{2}-(${uuid})(?:_${uuid})?\\.jsonl$`, 'u');

function withoutWindowsPathPrefix(file) {
  return file.replace(/^\\\\\?\\(?=[a-z]:\\)/i, '');
}

async function sqliteDirectory(home) {
  const directory = process.env.CODEX_SQLITE_HOME || home;
  if (!path.isAbsolute(directory)) throw Error('Unexpected SQLite directory');
  return realpath(directory);
}

async function findRollout(home, thread) {
  const root = await realpath(home);
  const database = path.join(await sqliteDirectory(root), 'state_5.sqlite');
  if (await realpath(database) !== database) throw Error('Unexpected state database path');
  const db = new DatabaseSync(database, {readOnly:true, allowExtension:false, timeout:300});
  let rollout;
  try {
    db.exec('PRAGMA trusted_schema=OFF');
    rollout = db.prepare('SELECT rollout_path FROM threads WHERE id=?').get(thread)?.rollout_path;
  } finally {
    db.close();
  }
  if (typeof rollout !== 'string') return;
  const recorded = withoutWindowsPathPrefix(rollout);
  const name = path.basename(recorded);
  if (!path.isAbsolute(recorded) || rolloutName.exec(name)?.[1] !== thread) {
    throw Error('Unexpected rollout name');
  }
  const file = await realpath(recorded);
  const relative = path.relative(root, file).split(path.sep);
  if (!['sessions', 'archived_sessions'].includes(relative[0]) ||
      relative.at(-1) !== name) throw Error('Rollout is outside the current profile');
  return file;
}

async function readBytes(file, start, count) {
  const data = Buffer.allocUnsafe(count);
  let read = 0;
  while (read < count) {
    const {bytesRead} = await file.read(data, read, count - read, start + read);
    if (bytesRead === 0) break;
    read += bytesRead;
  }
  return data.subarray(0, read);
}

// A resumed paginated thread may have a new rollout. Only the prefix named in
// its history_base belongs to this history; the old file can contain a later,
// abandoned continuation after that boundary.
async function* sameThreadRollouts(home, thread, activePath) {
  const root = await realpath(home);
  const sessions = path.join(root, 'sessions');
  const stampedDate = new Date(Number.parseInt(thread.replaceAll('-', '').slice(0, 12), 16));
  // Session folders use local calendar dates. Include both sides of the UTC day.
  const earliest = thread[14] === '7'
    ? new Date(stampedDate.getTime() - 86400000).toISOString().slice(0, 10) : '0000-01-01';
  const latest = path.basename(activePath).slice(8, 18);
  const list = async dir => {
    try { return await readdir(dir, {withFileTypes:true}); }
    catch (error) { if (error.code === 'ENOENT') return []; throw error; }
  };
  async function* names(dir) {
    if (await realpath(dir).catch(() => undefined) !== dir) return;
    for (const entry of await list(dir)) {
      if (!entry.isFile() || rolloutName.exec(entry.name)?.[1] !== thread) continue;
      const file = path.join(dir, entry.name);
      if (file !== activePath && await realpath(file).catch(() => undefined) === file) yield file;
    }
  }
  if (await realpath(sessions).catch(() => undefined) === sessions) {
    for (const year of await list(sessions)) {
      if (!year.isDirectory() || !/^\d{4}$/.test(year.name) || year.name < earliest.slice(0,4) || year.name > latest.slice(0,4)) continue;
      const yearDir = path.join(sessions, year.name);
      for (const month of await list(yearDir)) {
        const ym = year.name + '-' + month.name;
        if (!month.isDirectory() || !/^\d{2}$/.test(month.name) || ym < earliest.slice(0,7) || ym > latest.slice(0,7)) continue;
        const monthDir = path.join(yearDir, month.name);
        for (const day of await list(monthDir)) {
          const date = ym + '-' + day.name;
          if (day.isDirectory() && /^\d{2}$/.test(day.name) && date >= earliest && date <= latest) {
            yield* names(path.join(monthDir, day.name));
          }
        }
      }
    }
  }
  yield* names(path.join(root, 'archived_sessions'));
}

async function matchesPrefix(file, size, base) {
  const end = base.end_byte_offset;
  if (size < end || (await readBytes(file, end - 1, 1))[0] !== jsonLineEnd) return false;
  // Compare the ordinal of the last included event, even when the file
  // continues with different data or has no following event at all.
  let at = end - 1;
  while (at > 0) {
    const start = Math.max(0, at - readChunkBytes);
    const bytes = await readBytes(file, start, at - start);
    const newline = bytes.lastIndexOf(jsonLineEnd);
    if (newline >= 0 || !start) {
      const position = start + newline + 1;
      const prefix = await readBytes(file, position, Math.min(256, end - position));
      const ordinal = /^\uFEFF?\{"timestamp":"[^"]+","ordinal":(\d+),/.exec(prefix.toString('utf8'))?.[1];
      return ordinal !== undefined && Number(ordinal) === base.end_ordinal_exclusive - 1;
    }
    at = start;
  }
  return false;
}

async function* inheritedRollouts(home, thread, activePath, header) {
  let base = header.payload.history_base;
  const candidates = [];
  for await (const name of sameThreadRollouts(home, thread, activePath)) candidates.push(name);
  while (base?.thread_id === thread && Number.isSafeInteger(base.end_byte_offset) && base.end_byte_offset > 0 &&
      Number.isSafeInteger(base.end_ordinal_exclusive) && base.end_ordinal_exclusive === header.ordinal) {
    let parent;
    try {
      for (const name of candidates) {
        const handle = await open(name, 'r');
        try {
          const info = await handle.stat();
          if (!info.isFile() || info.nlink !== 1 || info.size < base.end_byte_offset) continue;
          const first = await firstLine(handle, 0, Math.min(scanBytes, info.size));
          const meta = first && record(first.data);
          if (meta?.type !== 'session_meta' || meta.payload?.id !== thread ||
              !Number.isSafeInteger(meta.ordinal) || meta.ordinal >= header.ordinal ||
              !await matchesPrefix(handle, info.size, base)) continue;
          if (parent) throw Error('Ambiguous rollout prefix');
          parent = {handle, name, meta, limit:base.end_byte_offset};
        } finally { if (parent?.handle !== handle) await handle.close(); }
      }
      if (!parent) return;
      yield parent;
      header = parent.meta;
      base = header.payload.history_base;
    } finally { await parent?.handle.close(); }
  }
}

async function storedCell(file, size, pos) {
  if (!Number.isSafeInteger(pos) || pos <= 0 || pos >= size ||
      (await readBytes(file, pos - 1, 1))[0] !== jsonLineEnd) return;
  const line = await firstLine(file, pos, size);
  return line && codeCall(record(line.data));
}

async function readInheritedCell(home, thread, activePath, header, options) {
  let found;
  for await (const {handle, limit, name, meta} of inheritedRollouts(home, thread, activePath, header)) {
    if (options.startedAt < Date.parse(meta.timestamp)) continue;
    let pos = options.cell;
    if (pos === undefined && options.linkedItem && options.startedAt !== undefined) {
      // The persisted item's timestamp locates an immutable page. Never index a
      // multi-gigabyte parent just because a client sends an unknown item ID.
      const window = await linkedCellWindow(handle, limit, options.startedAt);
      if (window) pos = await findCellPosition(handle, window.before, window.from, options.linkedItem);
      if (pos === undefined) {
        const indexed = await indexedCellWindow(home, thread, options.startedAt, limit);
        if (indexed) pos = await findCellPosition(handle, indexed.before, indexed.from, options.linkedItem);
      }
    }
    const call = await storedCell(handle, limit, pos);
    if (!call || (options.linkedItem && options.linkedItem !== call.id)) continue;
    if (options.linkedItem) return await readJournalPage(handle, limit, name, meta, home, thread,
      {...options, cell:pos}, true);
    if (found) throw Error('Ambiguous historical cell position');
    found = await readJournalPage(handle, limit, name, meta, home, thread, options, true);
  }
  return found;
}

async function journalSearchKey(file, size, from, to, query) {
  if (to - from < contextScanBytes) return;
  const stamp = await file.stat({bigint:true});
  if (stamp.ino === 0n || stamp.size !== BigInt(size)) return;
  const identity = [stamp.dev, stamp.ino, stamp.birthtimeNs, stamp.ctimeNs, stamp.mtimeNs].map(String);
  return JSON.stringify([identity, size, from, to, query]);
}

function rememberEmptySearch(key) {
  emptyJournalSearches.add(key);
  if (emptyJournalSearches.size > linkedCellCacheLimit) {
    emptyJournalSearches.delete(emptyJournalSearches.values().next().value);
  }
}

function record(data, reviver) {
  try { return JSON.parse(data.toString('utf8').replace(/^\uFEFF/, ''), reviver); }
  catch { return undefined; }
}

function segmentedRecord(parts) {
  return {
    includes(marker) {
      const needle = Buffer.from(marker);
      const overlap = needle.length - 1;
      let tail;
      for (const part of parts) {
        if (part.includes(needle)) return true;
        if (!overlap) continue;
        if (tail?.length) {
          const boundary = Buffer.concat([tail, part.subarray(0, overlap)]);
          if (boundary.includes(needle)) return true;
          if (part.length < overlap) {
            tail = boundary.subarray(-overlap);
            continue;
          }
        }
        tail = part.subarray(-overlap);
      }
      return false;
    },
  };
}

async function* recordedLines(file, from, limit, chunkBytes = readChunkBytes, mayMatch, mayMatchRecord) {
  let lineStart = from;
  let preceding = [];
  let nextChunkBytes = readChunkBytes;
  while (from < limit) {
    const chunk = await readBytes(file, from, Math.min(nextChunkBytes, limit - from));
    if (chunk.length === 0) break;
    nextChunkBytes = chunkBytes;
    let start = 0;
    let end;
    let checkChunk = mayMatch !== undefined;
    while ((end = chunk.indexOf(jsonLineEnd, start)) !== -1) {
      // Check first any record that started in a previous chunk. It can
      // change which replies the caller is listening for.
      if (checkChunk && preceding.length === 0) {
        checkChunk = false;
        if (!mayMatch(chunk.subarray(start))) {
          start = chunk.lastIndexOf(jsonLineEnd) + 1;
          lineStart = from + start;
          break;
        }
      }
      const final = chunk.subarray(start, end);
      const parts = preceding.length ? [...preceding, final] : undefined;
      // The complete record can be tens of MiB. Look for the required markers
      // across buffer boundaries before allocating the contiguous record.
      if (!parts || !mayMatchRecord || mayMatchRecord(segmentedRecord(parts))) {
        const data = parts ? Buffer.concat(parts) : final;
        yield {data, start:lineStart, next:from + end + 1};
      }
      start = end + 1;
      lineStart = from + start;
      preceding = [];
    }
    if (start < chunk.length) preceding.push(chunk.subarray(start));
    from += chunk.length;
  }
}

async function firstLine(file, from, limit) {
  for await (const line of recordedLines(file, from, limit)) return line;
}

async function* previousRecords(file, before, limit, marker, required, {matchingOnly = false} = {}) {
  let tail;
  let complete = false;
  const markers = (Array.isArray(marker) ? marker : [marker]).map(value => Buffer.from(value));
  const requiredBytes = required && Buffer.from(required);
  const overlap = Math.max(requiredBytes?.length ?? 0, ...markers.map(value => value.length)) - 1;
  const selected = data => (!requiredBytes || data.includes(requiredBytes)) &&
    markers.some(value => data.includes(value)) ? record(data) : undefined;
  const matches = (head, rest) => {
    const boundary = rest && overlap > 0
      ? Buffer.concat([head.subarray(-overlap), rest.prefix]) : undefined;
    const contains = needle => head.includes(needle) || boundary?.includes(needle);
    return {
      marker:rest?.marker || markers.some(contains),
      required:!requiredBytes || rest?.required || contains(requiredBytes)
    };
  };
  const selectedAcross = async (head, start, rest) => {
    const match = matches(head, rest);
    if (!match.marker || !match.required) return;
    const length = rest.end - start;
    const data = await readBytes(file, start, length);
    if (data.length !== length) throw Error('Rollout changed while reading');
    return record(data);
  };
  const chunkBytes = matchingOnly ? exactSearchChunkBytes : historyChunkBytes;
  while (before > limit) {
    const from = Math.max(limit, before - chunkBytes);
    const chunk = await readBytes(file, from, before - from);
    if (chunk.length !== before - from) throw Error('Rollout changed while reading');
    // For exact lookups, a chunk without the ID can have a match only
    // in a record that crosses the chunk boundary.
    const skipInnerLines = matchingOnly && (requiredBytes
      ? !chunk.includes(requiredBytes) : !markers.some(value => chunk.includes(value)));
    let end = chunk.length;
    let delimiter = chunk.lastIndexOf(jsonLineEnd);
    while (delimiter >= 0) {
      if (complete) {
        const head = chunk.subarray(delimiter + 1, end);
        // Context snapshots can span several chunks and repeat the search
        // markers inside their payload. History views use the original records.
        const start = from + delimiter + 1;
        const isCompaction = tail && compactionRecordHeader.test(head.toString('ascii', 0, 128));
        const row = isCompaction ? undefined : tail ? await selectedAcross(head, start, tail) : selected(head);
        if (!matchingOnly || row) yield {start, row};
      }
      complete = true;
      tail = undefined;
      end = skipInnerLines ? chunk.indexOf(jsonLineEnd) : delimiter;
      delimiter = !skipInnerLines && delimiter > 0 ? chunk.lastIndexOf(jsonLineEnd, delimiter - 1) : -1;
    }
    if (complete && end > 0) {
      const head = chunk.subarray(0, end);
      if (from === 0) {
        const row = tail ? await selectedAcross(head, 0, tail) : selected(head);
        if (!matchingOnly || row) yield {start:0, row};
        return;
      }
      // Keep a small overlap for markers that straddle two reads. Only a
      // matching record is loaded in full, once its start and end are known.
      const prefix = head.length >= overlap ? Buffer.from(head.subarray(0, overlap))
        : Buffer.concat([head, tail?.prefix.subarray(0, overlap - head.length) ?? Buffer.alloc(0)]);
      tail = {end:tail?.end ?? from + end, prefix, ...matches(head, tail)};
    }
    before = from;
  }
}

function chatRecords(file, thread, before, view) {
  const limit = Math.max(0, before - contextScanBytes);
  if (view === 'context') {
    const markers = ['"world_state"', '"task_started"', '<name>native-execution</name>', ...turnEndMarkers];
    return readRecordedChatContext(previousRecords(file, before, limit, markers), limit);
  }
  return readRecordedFileChanges(previousRecords(file, before, limit, '"FileChange"'), thread, limit, before);
}

function codeCall(row) {
  const call = row?.payload;
  return row?.type === 'response_item' && call?.type === 'custom_tool_call'
    && call.name === 'exec' && typeof call.call_id === 'string'
    && typeof call.input === 'string' ? call : undefined;
}

async function listCells(file, before, size, thread, openingCell, retainedParents) {
  const from = Math.max(0, before - contextScanBytes);
  const after = Math.min(size, before + scanBytes);
  const markers = ['"custom_tool_call"', '"codeMode"', 'native-execution/code-mode-parent'];
  const resolveDispatch = await desktopDispatch(thread);
  if (resolveDispatch) markers.push('"McpToolCall"', '"CommandExecution"');
  const groupsByCell = new Map();
  const seenCalls = new Set();
  const cells = [];
  let earlier = from;
  for await (const {start, row} of previousRecords(file, after, from, markers)) {
    const event = row?.payload;
    const item = event?.item;
    if (row?.type === 'event_msg' && event?.type === 'item_completed' && event.thread_id === thread &&
        typeof event.turn_id === 'string' && (isMcpCall(item) || item?.type === 'CommandExecution')) {
      const parent = recordedCodeModeParent(item, retainedParents);
      const parentCall = recordedCodeModeCallId(item) ?? resolveDispatch?.(event);
      const title = item.type === 'CommandExecution' ? undefined : recordedMcpTitle(item);
      const childKey = `${event.turn_id}:${item.id}`;
      if ((parent || parentCall) && typeof item.id === 'string' && !seenCalls.has(childKey)) {
        seenCalls.add(childKey);
        const itemKey = parent && `${event.turn_id}:item:${parent}`;
        const callKey = parentCall && `${event.turn_id}:call:${parentCall}`;
        const group = groupsByCell.get(itemKey) ?? groupsByCell.get(callKey) ??
          {titles:[], tools:new Set(), count:0, failed:0, panelOpens:0};
        if (itemKey) groupsByCell.set(itemKey, group);
        if (callKey) groupsByCell.set(callKey, group);
        group.count++;
        if (recordedInvocationFailed(item, item.result)) group.failed++;
        else if (item.server === 'native_js' && item.tool === 'native_code_mode_view') group.panelOpens++;
        if (title) {
          const label = title.replace(/\s+/g, ' ');
          const shortTitle = label.slice(0, textEnd(label, 0, 120));
          if (group.titles.length < 2 && !group.titles.includes(shortTitle)) group.titles.unshift(shortTitle);
        } else {
          const tool = item.type === 'CommandExecution' ? 'Выполнить системную команду' : `${item.server}/${item.tool}`;
          if (group.tools.size < 2) group.tools.add(tool);
        }
      }
    }
    if (start >= before) continue;
    earlier = start;
    const call = codeCall(row);
    if (!call) continue;
    const timestamp = typeof row.timestamp === 'string' ? row.timestamp.slice(0, 48) : undefined;
    const turn = turnId(call);
    let titles, recordedCalls, onlyOpensPanel;
    if (typeof turn === 'string') {
      const callKey = `${turn}:call:${call.call_id}`;
      const itemKey = `${turn}:item:${call.id}`;
      const group = groupsByCell.get(callKey) ?? groupsByCell.get(itemKey);
      if (group) {
        titles = group.titles.length ? group.titles : [...group.tools].reverse();
        recordedCalls = {count:group.count, failed:group.failed};
        onlyOpensPanel = group.count === group.panelOpens;
      }
    }
    cells.push({cell:start, timestamp, ...(titles && {titles}), ...(recordedCalls && {recordedCalls}),
      ...(onlyOpensPanel && {onlyOpensPanel:true}),
      ...(openingCell && call.id === openingCell && {opensThisWidget:true})});
    if (cells.length === pageSize) break;
  }
  return {cells, ...(earlier > 0 && {before:earlier})};
}

function insideSurrogate(text, index) {
  return /[\uD800-\uDBFF]/.test(text.charAt(index - 1)) && /[\uDC00-\uDFFF]/.test(text.charAt(index));
}

function textEnd(text, offset, limit) {
  if (offset > text.length || insideSurrogate(text, offset)) throw Error('Invalid text offset');
  const end = Math.min(text.length, offset + limit);
  return insideSurrogate(text, end) ? end - 1 : end;
}

function turnId(payload) {
  return payload?.internal_chat_message_metadata_passthrough?.turn_id;
}

function matchingOutput(row, call) {
  const result = row?.payload;
  return row?.type === 'response_item' && result?.type === 'custom_tool_call_output'
    && result.call_id === call.call_id && turnId(result) === turnId(call) ? result : undefined;
}

function outputHeader(output) {
  if (typeof output === 'string') return output;
  return Array.isArray(output) && output[0]?.type === 'input_text' ? output[0].text : undefined;
}

function runningCell(output) {
  return /^Script running with cell ID ((?:g\d+:)?\d+)\r?\nWall time \d+(?:\.\d+)? seconds(?:\r?\n|$)/
    .exec(outputHeader(output))?.[1];
}

function finishedCell(output) {
  return /^Script (?:completed|failed|terminated)\r?\nWall time /.test(outputHeader(output));
}

function unconfirmedWait(output, cellId) {
  // Codex renders a missing cell and a script exception in the same error envelope.
  // This exact reply does not establish whether the script finished.
  return Array.isArray(output) && output.length === 2
    && /^Script failed\r?\nWall time \d+(?:\.\d+)? seconds\r?\nOutput:\r?\n$/.test(outputHeader(output))
    && output[1]?.type === 'input_text'
    && output[1].text === `Script error:\nexec cell ${cellId} not found`;
}

function waitsForCell(call, cellId) {
  if (call?.type !== 'function_call' || call.name !== 'wait' || call.namespace != null || typeof call.call_id !== 'string' ||
      typeof call.arguments !== 'string' || call.arguments.length > 1024) return false;
  try { return JSON.parse(call.arguments)?.cell_id === cellId; }
  catch { return false; }
}

function textExceedsRecordedLimit(blocks, metadata) {
  const limit = metadata?.history_truncation_token_limit ?? metadata?.fallback_token_limit_override;
  if (!Number.isSafeInteger(limit) || limit < 0 || metadata.tool_audio_budget_applied) return false;
  let tokens = 0;
  for (const item of blocks) {
    if (item?.type !== 'input_text' || typeof item.text !== 'string') continue;
    // Codex rounds the UTF-8 byte cost of each text block up to four bytes per token.
    tokens += Math.ceil(Buffer.byteLength(item.text) / 4);
    if (tokens > limit) return true;
  }
  return false;
}

function outputTokensBeforeTruncation(output) {
  if (!Array.isArray(output) || !cellOutputHeader.test(outputHeader(output))) return;
  const warning = output[1];
  if (warning?.type !== 'input_text' || typeof warning.text !== 'string') return;
  const match = /^Warning: truncated output \(original token count: ([1-9]\d*)\)\r?\nTotal output lines: \d+\r?\n\r?\n/.exec(warning.text);
  // The host writes the warning and an omission marker into the same block.
  // Text resembling either one in isolation can be ordinary tool output.
  if (!match || !/…[1-9]\d* (?:tokens|chars) truncated…/.test(warning.text.slice(match[0].length))) return;
  const count = Number(match[1]);
  if (Number.isSafeInteger(count)) return count;
}

const sessionOutputLimitNotice = /^\[Code Mode session output limit reached: (?:across this observation, )?omitted (\d+) text bytes; discarded (\d+) text segments, (\d+) images, (\d+) audio items\]$/;

function recordedCellOutputLimits(output) {
  if (!Array.isArray(output) || !cellOutputHeader.test(outputHeader(output))) return {};
  const outputTokens = outputTokensBeforeTruncation(output);
  const result = outputTokens === undefined ? {} : {outputTokensBeforeTruncation:outputTokens};
  const total = [0, 0, 0, 0];
  let notices = 0;
  for (let index = 1; index < output.length; index++) {
    const block = output[index];
    if (block?.type !== 'input_text' || typeof block.text !== 'string' || block.text.length > 256) continue;
    const match = sessionOutputLimitNotice.exec(block.text);
    if (!match || match[0] !== block.text) continue;
    const counts = match.slice(1).map(Number);
    // The runtime emits at most four standalone loss notices per observation.
    if (++notices > 4 || counts.some((count, i) => !Number.isSafeInteger(total[i] + count))) return result;
    counts.forEach((count, i) => { total[i] += count; });
  }
  if (total.some(count => count > 0)) {
    const [textBytes, textItems, images, audio] = total;
    result.recordedSessionOutputLoss = {textBytes, textItems, images, audio};
  }
  return result;
}

function resultReport(text, paged, lineLimit) {
  const report = readableRawText(text);
  if (report !== undefined || !paged || text.length > structuredPreviewMaxBytes) return report;
  const preview = rawReportPreview(text, lineLimit);
  return preview?.formatted ? preview.output : undefined;
}

function recordedVolume(blocks) {
  const volume = {textBlocks:0, textBytes:0, images:0, audio:0, resources:0, other:0};
  for (const block of blocks) {
    const type = block?.type;
    if ((type === 'text' || type === 'input_text') && typeof block.text === 'string') {
      volume.textBlocks++;
      volume.textBytes += Buffer.byteLength(block.text, 'utf8');
    } else if (type === 'image' || type === 'input_image') {
      volume.images++;
    } else if (type === 'audio' || type === 'input_audio') {
      volume.audio++;
    } else if (type === 'resource' || type === 'resource_link') {
      volume.resources++;
    } else {
      volume.other++;
    }
  }
  return volume;
}

function continuedResultEnd(text, offset, payloadBytes = archiveMediaChunkSize, maxUnits = payloadBytes) {
  let upper = Math.min(maxUnits, text.length - offset, payloadBytes);
  const fits = units => Buffer.byteLength(JSON.stringify(text.slice(offset, textEnd(text, offset, units)))) <= payloadBytes + 2;
  if (fits(upper)) return textEnd(text, offset, upper);
  // One code unit takes at most six bytes in a JSON string.
  let lower = Math.floor(payloadBytes / 6);
  while (lower < upper) {
    const middle = Math.ceil((lower + upper) / 2);
    if (fits(middle)) lower = middle;
    else upper = middle - 1;
  }
  return textEnd(text, offset, lower);
}

function largeArchiveMedia(item) {
  const image = item?.type === 'input_image';
  if (!image && item?.type !== 'input_audio') return;
  const src = image ? item.image_url : item.audio_url;
  if (typeof src !== 'string' || src.length <= archiveMediaChunkSize) return;
  if (archivedMediaInfo.has(item)) return archivedMediaInfo.get(item);
  if (!(image ? savedImage : savedAudio).test(src)) {
    archivedMediaInfo.set(item, undefined);
    return;
  }
  const separator = src.indexOf(',');
  const info = {
    type:'archive_media', mediaType:image ? 'image' : 'audio',
    mimeType:src.slice(5, separator - ';base64'.length),
    length:src.length - separator - 1, src, start:separator + 1,
  };
  archivedMediaInfo.set(item, info);
  return info;
}

function resultPage(output, block = 0, offset = 0, metadata, lineLimit, deferLargeMedia = false) {
  const parts = [];
  const reports = [];
  let remaining = sourcePageSize;
  const inlineMediaLimit = deferLargeMedia ? archiveMediaChunkSize : scanBytes;
  const blocks = typeof output === 'string' ? [{type:'input_text',text:output}] : output;
  if (!Array.isArray(blocks)) return {parts:[{type:'unavailable'}]};
  if (deferLargeMedia && offset > 0 && blocks[block]?.type !== 'input_text') {
    const media = largeArchiveMedia(blocks[block]);
    // Offset zero describes the attachment. Positive offsets read its Base64
    // data independently of navigation to the next result block.
    const from = offset - 1;
    if (!media || from >= media.length || from % archiveMediaChunkSize !== 0) throw Error('Invalid media offset');
    const end = Math.min(from + archiveMediaChunkSize, media.length);
    return {parts:[{type:'archive_media_chunk', data:media.src.slice(media.start + from, media.start + end)}],
      ...(end < media.length && {next:{block,offset:end + 1}})};
  }
  if ((block > 0 && block >= blocks.length) || (offset > 0 && blocks[block]?.type !== 'input_text')) {
    throw Error('Invalid output block');
  }
  const firstPage = block === 0 && offset === 0;
  const page = {
    parts,
    ...(firstPage && blocks.some(item => item?.type === 'native_page_reference' && item.incomplete) &&
      {recordedOmission:true}),
    ...(firstPage && textExceedsRecordedLimit(blocks, metadata) && {textOverLimit:true}),
  };
  while (block < blocks.length && parts.length < resultPageBlocks && remaining > 1) {
    const item = blocks[block];
    if (item?.type === 'input_text' && typeof item.text === 'string') {
      const end = offset > 0 ? continuedResultEnd(item.text, offset) : textEnd(item.text, offset, remaining);
      const text = item.text.slice(offset, end);
      const report = offset === 0 ? resultReport(item.text, end < item.text.length, lineLimit) : undefined;
      const part = {type:'text',text,...(item.label && {label:item.label}),
        ...(item.pagePreview && {pagePreview:true}),...(offset > 0 && {append:true})};
      if (!offset && item.fileUri && Buffer.byteLength(item.fileUri) + text.length <= remaining) {
        part.fileUri = item.fileUri;
        remaining -= Buffer.byteLength(item.fileUri);
      }
      parts.push(part);
      if (report !== undefined) reports.push({part, report});
      if (end < item.text.length) {
        offset = end;
        break;
      }
      remaining -= text.length;
    } else if (item?.type === 'input_image' && typeof item.image_url === 'string'
        && item.image_url.length <= inlineMediaLimit && savedImage.test(item.image_url)) {
      const bytes = item.image_url.length + Buffer.byteLength(item.fileUri ?? '');
      if (parts.length && bytes > remaining) break;
      parts.push({type:'image',src:item.image_url,...(item.fileUri && {fileUri:item.fileUri})});
      remaining -= bytes;
    } else if (item?.type === 'input_audio' && typeof item.audio_url === 'string'
        && item.audio_url.length <= inlineMediaLimit && savedAudio.test(item.audio_url)) {
      if (parts.length && item.audio_url.length > remaining) break;
      parts.push({type:'audio',src:item.audio_url});
      remaining -= item.audio_url.length;
    } else if (item?.type === 'native_page_reference' || item?.type === 'native_report_reference') {
      const bytes = item.src?.length ?? item.label.length;
      const reference = {type:item.type, label:item.label, ...(item.src && {src:item.src}),
        ...(item.incomplete && {incomplete:true})};
      if (parts.length && bytes > remaining) {
        // The Native preview and its saved page can travel together in the
        // widget response. Keep the larger allowance inside the wire budget.
        if (!deferLargeMedia || item.type !== 'native_page_reference' || !item.src ||
            !parts.some(part => part.pagePreview) ||
            Buffer.byteLength(JSON.stringify([...parts, reference])) > archiveResultBytes) break;
      }
      parts.push(reference);
      remaining -= bytes;
    } else {
      const media = deferLargeMedia && largeArchiveMedia(item);
      if (media) {
        const {type, mediaType, mimeType, length} = media;
        const bytes = Buffer.byteLength(item.fileUri ?? '');
        if (parts.length && bytes > remaining) break;
        parts.push({type, mediaType, mimeType, length, block, ...(item.fileUri && {fileUri:item.fileUri})});
        remaining -= bytes;
      } else {
        parts.push({type:'unavailable'});
      }
    }
    block++;
    offset = 0;
  }
  if (reports.length) {
    // A formatted copy can double the escaped wire size. Keep the exact
    // result and its cursor even when the optional report does not fit.
    let available = archiveResultBytes - Buffer.byteLength(JSON.stringify(parts));
    for (const {part, report} of reports) {
      const bytes = Buffer.byteLength(JSON.stringify({report}));
      if (bytes <= available) {
        part.report = report;
        available -= bytes;
      }
    }
  }
  return {...page,...(block < blocks.length && {next:{block,offset}})};
}

function cellResultPage(output, block = 0, offset = 0, metadata, lineLimit, activity, deferLargeMedia) {
  const page = resultPage(output, block, offset, metadata, lineLimit, deferLargeMedia);
  if (block !== 0 || offset !== 0) return page;

  // Codex writes a standalone header as the first block or as a string when
  // there is no output. Keep it in the journal page for exact reads.
  const header = outputHeader(output);
  const match = cellOutputHeader.exec(header);
  const hasHeader = match !== null && match[0] === header;
  if (hasHeader) page.executionHeader = true;
  const blocks = typeof output === 'string' ? (hasHeader ? [] : [{type:'input_text',text:output}])
    : Array.isArray(output) ? output.slice(hasHeader ? 1 : 0) : undefined;
  if (blocks) page.recordedVolume = recordedVolume(blocks);
  Object.assign(page, recordedCellOutputLimits(output));
  if (activity === 'unconfirmed') return {...page,execution:{state:'unconfirmed'}};
  if (!hasHeader) return page;
  const [, state, cellId, seconds] = match;
  const elapsedMs = Math.round(Number(seconds) * 1000);
  if (!Number.isSafeInteger(elapsedMs)) return page;
  return {...page,execution:{state:cellId ? 'running' : state, elapsedMs}};
}

function cellCallSearch(turn, before) {
  const marker = JSON.stringify(turn);
  let remainingBytes = cellCallRetainedBytes;
  let ranges = [];
  const mayMatch = data => data.includes(marker) && toolRecordMarkers.some(value => data.includes(value));
  return {
    mayMatch,
    capture({data, start, next}) {
      if (!ranges || next > before || !mayMatch(data)) return;
      if (ranges.length >= cellCallOffsetLimit) {
        ranges = undefined;
        return;
      }
      // Keep small records from the response scan. Large records retain
      // their exact file range without holding the reader's chunk buffers.
      const cached = data.length <= remainingBytes ? Buffer.from(data) : undefined;
      if (cached) remainingBytes -= cached.length;
      ranges.push({start, next, cached});
    },
    ranges:() => ranges,
  };
}

async function* cellResponses(file, start, limit, call, calls) {
  const turn = turnId(call);
  const callId = /^[\w-]+$/.test(call.call_id) ? JSON.stringify(call.call_id) : undefined;
  const mayEndTurn = data => turnEndMarkers.some(marker => data.includes(marker));
  const mayMatch = data => data.includes('"turn_context"') || data.includes('"response_item"') ||
    mayEndTurn(data) || calls?.mayMatch(data);
  const mayBeResponse = data => {
    if (data.includes('"turn_context"') || mayEndTurn(data)) return true;
    if (!data.includes('"response_item"')) return false;
    // JSON can spell the output type and a simple call ID with Unicode escapes.
    return data.includes('"custom_tool_call_output"') && (!callId || data.includes(callId)) || data.includes('\\u');
  };
  const mayMatchRecord = data => mayBeResponse(data) || calls?.mayMatch(data);
  for await (const line of recordedLines(file, start, limit, readChunkBytes, mayMatch, mayMatchRecord)) {
    calls?.capture(line);
    const {data} = line;
    if (!mayBeResponse(data)) continue;
    const row = record(data);
    const event = row?.payload;
    if (row?.type === 'event_msg' && event?.turn_id === turn &&
        (event.type === 'task_complete' || event.type === 'turn_aborted')) {
      yield {state:'missing', position:line.start, turnEnd:event.type === 'task_complete' ? 'completed' : 'aborted'};
      return;
    }
    if (row?.type === 'turn_context' && typeof row.payload?.turn_id === 'string'
        && row.payload.turn_id !== turn) {
      yield {state:'missing', position:line.start};
      return;
    }
    const reply = matchingOutput(row, call);
    if (!reply) continue;
    const cellId = runningCell(reply.output);
    yield {position:line.start, output:reply.output, metadata:row.metadata, timestamp:row.timestamp,
      ...(cellId && {background:true})};
    if (cellId) yield* backgroundResponses(file, line.next, limit, cellId, turn, calls);
    return;
  }
}

async function completeJournalPrefix(file, floor, end) {
  while (end > floor) {
    const start = Math.max(floor, end - readChunkBytes);
    const chunk = await readBytes(file, start, end - start);
    const newline = chunk.lastIndexOf(jsonLineEnd);
    if (newline !== -1) return start + newline + 1;
    end = start;
  }
}

// Only completed records advance the UI cursor. Skip unrelated journal writes,
// including view RPCs, without decoding tool output or re-reading old history.
async function watchCellList(file, rollout, after) {
  const controller = new AbortController();
  listWatches.get(rollout)?.abort();
  listWatches.set(rollout, controller);
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(listJournalWaitMs)]);
  const changes = watch(rollout, {signal, persistent:false});
  const nextChange = () => changes.next().catch(error => ({done:true, error}));
  let event = nextChange();
  let cursor = after, observed = after;
  try {
    while (!signal.aborted) {
      const end = (await file.stat()).size;
      if (end < observed) return {changed:true};
      if (end > observed) {
        const complete = await completeJournalPrefix(file, Math.max(observed, end - listWatchWindow), end);
        observed = end;
        if (complete !== undefined) {
          if (complete - cursor > listWatchWindow) return {changed:true};
          const bytes = await readBytes(file, cursor, complete - cursor);
          for (let start = 0, newline; (newline = bytes.indexOf(jsonLineEnd, start)) >= 0; start = newline + 1) {
            const header = bytes.toString('utf8', start, Math.min(newline, start + 1024));
            if (/"type":"response_item","payload":\{"type":"(?:custom_tool_call_output|function_call_output)"/u.test(header)
                && /"output":(?:\[\{"type":"input_text","text":)?"Script (?:completed|failed|running|terminated)\b/u.test(header)) {
              return {changed:true};
            }
          }
          cursor = complete;
        }
      }
      const change = await event;
      if (change.error && !signal.aborted) throw change.error;
      if (change.done) break;
      if (change.value.eventType === 'rename') return {changed:true};
      event = nextChange();
    }
    return {cursor, ...(controller.signal.aborted && {superseded:true})};
  } finally {
    controller.abort();
    await event;
    if (listWatches.get(rollout) === controller) listWatches.delete(rollout);
  }
}

async function waitForCellJournal(file, rollout, size, firstRecord, call) {
  const controller = new AbortController();
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(cellJournalWaitMs)]);
  const changes = watch(rollout, {signal, persistent:false});
  function nextChange() {
    return changes.next().catch(() => ({done:true}));
  }
  // Subscribe before reading the size so an append during that read cannot be missed.
  let notification = nextChange();
  try {
    let from = await completeJournalPrefix(file, firstRecord, size) ?? firstRecord;
    let observed = size;
    while (!signal.aborted) {
      const limit = (await file.stat()).size;
      if (limit < observed) return;
      if (limit > observed) {
        const complete = await completeJournalPrefix(file, observed, limit);
        if (complete !== undefined) {
          for await (const response of cellResponses(file, from, complete, call)) {
            if (response.state === 'missing' || response.output !== undefined) return complete;
          }
          from = complete;
        }
        observed = limit;
      }
      const event = await notification;
      if (event.done || event.value.eventType === 'rename') return;
      notification = nextChange();
    }
  } finally {
    controller.abort();
    await notification;
  }
}

async function* backgroundResponses(file, start, limit, cellId, turn, calls) {
  // A later turn can consume this result. A new launch of the same ID ends its association with this cell.
  const query = ['background', cellId, turn];
  const searchKey = !calls && await journalSearchKey(file, limit, start, limit, query);
  if (searchKey && emptyJournalSearches.has(searchKey)) return;
  const waits = new Map();
  let hasReply = false;
  const mayMatch = chunk => {
    if (calls?.mayMatch(chunk)) return true;
    if (waits.size && chunk.includes('"function_call_output"')) return true;
    // The ID can be escaped inside the serialized wait arguments.
    const escaped = chunk.includes('\\u');
    return (escaped || chunk.includes(cellId)) && (chunk.includes('Script running with cell ID')
      || chunk.includes('"function_call"') && (escaped || chunk.includes('"wait"')));
  };
  const mayBeResponse = data => data.includes('"response_item"') && (
    data.includes('Script running with cell ID') ||
    waits.size > 0 && data.includes('"function_call_output"') ||
    data.includes('"function_call"') && (data.includes('"wait"') || data.includes('\\u'))
  );
  const mayMatchRecord = data => mayBeResponse(data) || calls?.mayMatch(data);
  for await (const line of recordedLines(file, start, limit, exactSearchChunkBytes, mayMatch, mayMatchRecord)) {
    calls?.capture(line);
    const {data, start:position} = line;
    if (!mayBeResponse(data)) continue;
    const row = record(data);
    if (row?.type !== 'response_item') continue;
    const message = row?.payload;
    if (message?.type === 'custom_tool_call_output' && runningCell(message.output) === cellId) {
      yield {state:'background-boundary', position};
      return;
    }
    const waitTurn = turnId(message);
    if (typeof waitTurn !== 'string') continue;
    if (waitsForCell(message, cellId)) waits.set(message.call_id, waitTurn);
    if (message.type !== 'function_call_output' || waits.get(message.call_id) !== waitTurn) continue;
    waits.delete(message.call_id);
    let activity;
    if (unconfirmedWait(message.output, cellId)) activity = 'unconfirmed';
    else if (finishedCell(message.output)) activity = 'finished';
    else if (runningCell(message.output) === cellId) activity = 'waiting';
    hasReply = true;
    yield {position, output:message.output, metadata:row.metadata, timestamp:row.timestamp,
      via:'wait', activity, acrossTurns:waitTurn !== turn};
    if (activity === 'finished') return;
  }
  // Reuse only a negative search on the exact same file revision.
  if (!hasReply && searchKey && searchKey === await journalSearchKey(file, limit, start, limit, query)) {
    rememberEmptySearch(searchKey);
  }
}

async function findResult(file, size, start, call, {requested, calls, lineLimit, deferLargeMedia} = {}) {
  if (typeof turnId(call) !== 'string') return {state:'unlinked'};
  let selected;
  let earlier;
  let later;
  let backgroundBoundary;
  for await (const reply of cellResponses(file, start, size, call, calls)) {
    if (reply.state === 'background-boundary') {
      backgroundBoundary = reply.position;
      break;
    }
    if (reply.state === 'missing') {
      if (requested) throw Error('Output does not match this cell');
      return calls ? reply : {state:'missing', ...(reply.turnEnd && {turnEnd:reply.turnEnd})};
    }
    if (calls && reply.via && !reply.activity) continue;
    if (requested) {
      if (reply.position < requested.position) {
        earlier = reply.position;
        continue;
      }
      if (reply.position > requested.position) {
        if (selected) later = reply.position;
        break;
      }
    } else {
      earlier = selected?.position;
    }
    selected = reply;
  }
  if (requested && !selected) throw Error('Output does not match this cell');
  if (!selected) return {state:'missing', ...(calls && {position:size})};
  const {position, background, via, output, metadata, timestamp, activity, acrossTurns} = selected;
  if (calls) return {state:'available', position, timestamp, background, activity,
    terminalOutput:!background && (!via || activity === 'finished'),
    ...recordedCellOutputLimits(output),
    ...(background || activity === 'waiting' ? {activityEnd:backgroundBoundary ?? size} : {}), acrossTurns};
  return {state:'available', position, ...(background && {background}), ...(via && {via}), earlier, later,
    ...(backgroundBoundary !== undefined && {backgroundIdReused:true}),
    ...cellResultPage(output, requested?.block, requested?.offset, metadata, lineLimit, activity, deferLargeMedia)};
}

async function directCallIds(file, from, end, turn) {
  const ids = new Set();
  const records = previousRecords(file, end, Math.max(0, from - scanBytes), ['"function_call"', '"turn_context"']);
  for await (const {row} of records) {
    const call = row?.payload;
    if (row?.type === 'turn_context' && call?.turn_id !== turn) break;
    if (row?.type === 'response_item' && call?.type === 'function_call' &&
        turnId(call) === turn && typeof call.call_id === 'string') ids.add(call.call_id);
  }
  return ids;
}

async function readCellCalls(file, size, line, call, timestamp, before, thread,
  {confirmedOnly, savedArchives, retainedParents, readJobStatus, waitForJournal, pendingJobs, waitWatchKey}) {
  const turn = turnId(call);
  if (typeof turn !== 'string') return {cellCalls:{state:'unlinked', entries:[]}};
  const calls = cellCallSearch(turn, before ?? size);
  const result = await findResult(file, size, line.next, call, {calls});
  const journalPending = result.state === 'missing' && result.position === size;
  if (waitForJournal && journalPending) {
    const updatedSize = await waitForJournal(line.next, call);
    if (updatedSize !== undefined) return readCellCalls(file, updatedSize, line, call, timestamp, before, thread,
      {confirmedOnly, savedArchives, retainedParents, readJobStatus, pendingJobs, waitWatchKey});
  }
  // Keep confirmed children when the journal does not establish the final execution state.
  const pendingResult = result.state === 'missing' || result.activityEnd !== undefined;
  const exactOnly = confirmedOnly || pendingResult || result.acrossTurns || result.activity === 'unconfirmed';
  const activityEnd = result.activityEnd ?? result.position;
  const end = Math.min(before ?? activityEnd, activityEnd);
  async function* matchingCalls() {
    const ranges = calls.ranges();
    if (ranges) {
      // The response scan already found the candidate lines in this snapshot.
      // Read them in history order without walking unrelated turns again.
      for (const {start, next, cached} of ranges.reverse()) {
        if (next > end) continue;
        const data = cached ?? (await firstLine(file, start, next))?.data;
        const row = data && record(data);
        if (row?.payload?.turn_id === turn) yield {start,row};
      }
      return;
    }
    const records = previousRecords(file, end, line.start, toolRecordMarkers, JSON.stringify(turn),
      {matchingOnly:true});
    for await (const entry of records) {
      if (entry.row?.payload?.turn_id === turn) yield entry;
    }
  }
  const firstPage = before === undefined;
  const cellWindow = {itemId:call.id, callId:call.call_id, start:Date.parse(timestamp),
    end:pendingResult ? Infinity : Date.parse(result.timestamp),
    complete:result.terminalOutput && !pendingResult && !result.acrossTurns,
    directIds:exactOnly ? new Set() : await directCallIds(file, line.start, result.position, turn)};
  const page = await readRecordedToolActivity(matchingCalls(), thread, 0, end,
    {overview:firstPage, includeNativeReads:firstPage && (!confirmedOnly || savedArchives),
      includeArchives:savedArchives, pageExcerpts:confirmedOnly || savedArchives, cellWindow,
      confirmedOnly:exactOnly, retainedParents, readJobStatus, pendingJobs, waitWatchKey,
      resolveDispatch:waitWatchKey ? undefined : await desktopDispatch(thread)});
  return {cellCalls:{state:result.state, ...(result.background && {untilBackground:true}),
    ...(result.turnEnd && {turnEnd:result.turnEnd}),
     ...(firstPage && journalPending && {journalPending:true}),
    ...(firstPage && result.terminalOutput && {resultPosition:result.position}),
    ...(firstPage && result.outputTokensBeforeTruncation !== undefined &&
      {outputTokensBeforeTruncation:result.outputTokensBeforeTruncation}),
    ...(firstPage && result.recordedSessionOutputLoss &&
      {recordedSessionOutputLoss:result.recordedSessionOutputLoss}),
    ...(result.activity && {afterBackground:result.activity}), ...page}};
}

async function indexedCellWindow(home, thread, startedAt, size) {
  let db;
  try {
    const index = path.join(await sqliteDirectory(home), 'thread_history_1.sqlite');
    if (await realpath(index) !== index) return;
    db = new DatabaseSync(index, {readOnly:true, allowExtension:false, timeout:0});
    db.exec('PRAGMA trusted_schema=OFF');
    const second = Math.floor(startedAt / 1000);
    const turn = db.prepare(`
      SELECT rollout_byte_offset AS start, rollout_end_byte_offset AS end
      FROM thread_turns
      WHERE thread_id = ? AND started_at <= ? AND completed_at >= ?
        AND rollout_byte_offset IS NOT NULL AND rollout_end_byte_offset IS NOT NULL
      ORDER BY started_at DESC, rollout_ordinal DESC LIMIT 1
    `).get(thread, second, second);
    if (!turn) return;
    const {start, end} = turn;
    if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 ||
        end <= start || end > size || end - start > contextScanBytes) return;
    // Include the preceding newline and room for the final record in the range.
    return {from:Math.max(0, start - 1), before:Math.min(size, end + readChunkBytes)};
  } catch {
    // Older profiles and archived or actively written turns may lack the index.
  } finally {
    db?.close();
  }
}

// Look for an ordinary record near the tail before probing the middle of a
// multi-gigabyte file. The projection DB often trails an in-progress turn.
// An anchor is only a hint. A lookup always verifies the original call ID.
async function recentCellWindow(file,size,startedAt) {
  let before=size;
  for(let distance=scanBytes;distance<=contextScanBytes*4&&distance<size;distance*=2){
    const pos=size-distance;
    const sample=await readBytes(file,pos,readChunkBytes);
    const delimiter=sample.indexOf(jsonLineEnd);
    if(delimiter<0)continue;
    const header=sample.toString('ascii',delimiter+1,delimiter+82);
    const stamp=Date.parse(/^\{"timestamp":"([^"\r\n]+)"/.exec(header)?.[1]);
    if(!Number.isFinite(stamp))continue;
    if(stamp<=startedAt) {
      // Do not expand past a huge gap when sampling missed a compaction line.
      // The indexed fallback below can still continue behind this window.
      if(before-pos>contextScanBytes)return;
      return {before,from:Math.max(0,pos-scanBytes)};
    }
    before=Math.min(size,pos+readChunkBytes);
  }
}

async function linkedCellWindow(file, size, startedAt) {
  let lower = 0;
  let upper = size;
  while (upper - lower > contextScanBytes / 2) {
    const middle = lower + Math.floor((upper - lower) / 2);
    // A compaction record can cross a chunk boundary without a newline.
    const limit = Math.min(upper, middle + 2 * scanBytes);
    let start;
    let chunkBytes = readChunkBytes;
    for (let position = middle; position < limit;) {
      const sample = await readBytes(file, position, Math.min(chunkBytes, limit - position));
      if (sample.length === 0) break;
      const delimiter = sample.indexOf(jsonLineEnd);
      if (delimiter >= 0) {
        start = position + delimiter + 1;
        break;
      }
      position += sample.length;
      chunkBytes = scanBytes;
    }
    if (start === undefined || start >= upper) return;
    const header = await readBytes(file, start, Math.min(80, upper - start));
    const timestamp = /^\{"timestamp":"([^"\r\n]+)"/.exec(header.toString('ascii'))?.[1];
    const time = Date.parse(timestamp);
    if (!Number.isFinite(time)) return;
    if (time <= startedAt) lower = start;
    else upper = middle;
  }
  return {before:Math.min(size, upper + scanBytes), from:Math.max(0, lower - contextScanBytes)};
}

async function findCellPosition(file, before, from, itemId) {
  const records = previousRecords(file, before, from, '"custom_tool_call"', JSON.stringify(itemId), {matchingOnly:true});
  for await (const {start, row} of records) {
    if (codeCall(row)?.id === itemId) return start;
  }
}

function sameRollout(left, right) {
  return left.ino !== 0n && left.ino === right.ino && left.dev === right.dev &&
    left.birthtimeNs === right.birthtimeNs;
}

function unchangedRollout(left, right) {
  return left.size === right.size && left.ctimeNs === right.ctimeNs && left.mtimeNs === right.mtimeNs;
}

async function resumeCellMiss(file, size, key, stat) {
  const miss = linkedCellMisses.get(key);
  if (!miss) return;
  if (sameRollout(miss.stat, stat)) {
    if (size === miss.size && unchangedRollout(miss.stat, stat)) return size;
    // Live rollouts are append-only. Verify the old complete record boundary
    // before skipping the prefix, and read any previously partial record again.
    if (size > miss.size) {
      const bytes = await readBytes(file, miss.boundary - miss.tail.length, miss.tail.length);
      if (bytes.equals(miss.tail)) return miss.boundary - 1;
    }
  }
  if (linkedCellMisses.get(key) === miss) linkedCellMisses.delete(key);
}

async function rememberCellMiss(file, size, key, stat) {
  const from = size - readChunkBytes;
  const bytes = await readBytes(file, from, readChunkBytes);
  const end = bytes.lastIndexOf(jsonLineEnd) + 1;
  if (bytes.length !== readChunkBytes || end === 0) return;
  const after = await file.stat({bigint:true});
  if (!sameRollout(stat, after) ||
      (!unchangedRollout(stat, after) && after.size <= stat.size)) return;
  const tail = Buffer.from(bytes.subarray(Math.max(0, end - 128), end));
  linkedCellMisses.set(key, {size, boundary:from + end, tail, stat:after});
  if (linkedCellMisses.size > linkedCellCacheLimit) {
    linkedCellMisses.delete(linkedCellMisses.keys().next().value);
  }
}

async function indexLinkedRollout(file, size, rollout, itemId) {
  const stat = await file.stat({bigint:true});
  if (!stat?.ino || itemId.length > 128 || stat.size < BigInt(size)) return;
  const cached = linkedRolloutIndexes.get(rollout);
  let from = 0;
  if (cached && sameRollout(cached.stat, stat)) {
    if (size < cached.size) return;
    if (size === cached.size && unchangedRollout(cached.stat, stat)) {
      if (!cached.pending || cached.positions.has(itemId))return {position:cached.positions.get(itemId)};
      from = cached.through - 1;
    } else if (size > cached.size && (await readBytes(file, cached.through - cached.tail.length,
      cached.tail.length)).equals(cached.tail)) {
      from = cached.through - 1;
    }
  }

  const tailStart = size - readChunkBytes;
  const bytes = await readBytes(file, tailStart, readChunkBytes);
  const end = bytes.lastIndexOf(jsonLineEnd) + 1;
  const through = tailStart + end;
  if (bytes.length !== readChunkBytes || end === 0 || through <= from) return;

  const previous = from > 0 ? cached.positions : undefined;
  const additions = new Map();
  let count = previous?.size ?? 0;
  // Index newest-first. Keep a cursor at the start of the oldest complete
  // record seen. A hit does not require materialising the entire journal.
  // On append, finish the new suffix before consulting an older hit. That
  // preserves newest-wins semantics without creating a hole in the index.
  let pending=previous ? cached.pending : 0;
  const ranges=previous ? [[through,from],...(pending?[[pending,0]]:[])] : [[through,0]];
  for (const [endAt,begin] of ranges) {
    if (!begin && previous && (additions.has(itemId)||previous.has(itemId)))break;
    if (!begin)pending=0;
    if (endAt<=begin+1)continue;
    for await (const {start, row} of previousRecords(file,endAt,begin,'"custom_tool_call"',undefined,
      {matchingOnly:true})) {
      const id=codeCall(row)?.id;
      if(typeof id!=='string'||id.length>128||additions.has(id))continue;
      if(!begin && previous?.has(id))continue;
      if(!previous?.has(id)&&++count>linkedRolloutCellLimit)return;
      additions.set(id,start);
      if(!begin&&id===itemId){pending=start;break;}
    }
  }
  const after = await file.stat({bigint:true});
  if (!sameRollout(stat, after) ||
      (!unchangedRollout(stat, after) && after.size <= stat.size)) return;

  const positions = previous ?? additions;
  if (previous) for (const [id, position] of additions) positions.set(id, position);
  const tail = Buffer.from(bytes.subarray(Math.max(0, end - 128), end));
  linkedRolloutIndexes.delete(rollout);
  linkedRolloutIndexes.set(rollout, {positions, size, through, pending, tail, stat:after});
  if (linkedRolloutIndexes.size > linkedRolloutCacheLimit) {
    linkedRolloutIndexes.delete(linkedRolloutIndexes.keys().next().value);
  }
  return {position:positions.get(itemId)};
}

async function indexedLinkedFallback(file, size, rollout, itemId) {
  // Different widget tabs can miss on the same journal at the same time.
  // Share the progressive scan and revalidate the snapshot for each caller.
  while (linkedRolloutSearches.has(rollout)) {
    await linkedRolloutSearches.get(rollout).catch(() => {});
  }
  const search = indexLinkedRollout(file, size, rollout, itemId);
  linkedRolloutSearches.set(rollout, search);
  try {
    return await search;
  } finally {
    linkedRolloutSearches.delete(rollout);
  }
}

async function findLinkedCellPosition(file, size, key, rollout, itemId, startedAt, home, thread) {
  const cached = linkedCellPositions.get(key);
  if (cached !== undefined) {
    // A restored or shortened journal may have moved this record.
    if (cached > 0 && cached < size && (await readBytes(file, cached - 1, 1))[0] === jsonLineEnd) {
      const line = await firstLine(file, cached, size);
      if (line && codeCall(record(line.data))?.id === itemId) return cached;
    }
    if (linkedCellPositions.get(key) === cached) linkedCellPositions.delete(key);
  }

  const stat = size >= contextScanBytes ? await file.stat({bigint:true}) : undefined;
  const from = stat && await resumeCellMiss(file, size, key, stat);
  if (from === size) return;

  let start;
  if (from === undefined && startedAt !== undefined && size > 2 * contextScanBytes) {
    start = await findCellPosition(file, size, size - scanBytes, itemId);
    if (start === undefined) {
      const indexed = await indexedCellWindow(home, thread, startedAt, size);
      if (indexed) start = await findCellPosition(file, indexed.before, indexed.from, itemId);
    }
    if (start === undefined) {
      const window=await recentCellWindow(file,size,startedAt);
      if (window) start=await findCellPosition(file,window.before,window.from,itemId);
    }
    if (start === undefined) {
      // A clock adjustment or a long pause can put the source outside this window.
      // The timestamp only guides the search. The recorded source ID must still match.
      const window = await linkedCellWindow(file, size, startedAt);
      if (window) start = await findCellPosition(file, window.before, window.from, itemId);
    }
  }
  if (start === undefined) {
    const index = from === undefined && stat?.ino ? await indexedLinkedFallback(file, size, rollout, itemId) : undefined;
    if (index && index.position === undefined) return;
    start = index ? index.position : await findCellPosition(file, size, from ?? 0, itemId);
  }
  if (start === undefined) {
    if (stat?.ino) await rememberCellMiss(file, size, key, stat);
    return;
  }
  linkedCellMisses.delete(key);
  linkedCellPositions.set(key, start);
  if (linkedCellPositions.size > linkedCellCacheLimit) {
    linkedCellPositions.delete(linkedCellPositions.keys().next().value);
  }
  return start;
}

async function cellPosition(file, size, rollout, itemId, startedAt, home, thread) {
  const key = JSON.stringify([rollout, itemId]);
  // After an in-flight scan, recheck the cache against this reader's file.
  // The journal may have grown or been replaced while the reader waited.
  while (linkedCellSearches.has(key)) {
    await linkedCellSearches.get(key).catch(() => {});
  }
  const search = findLinkedCellPosition(file, size, key, rollout, itemId, startedAt, home, thread);
  linkedCellSearches.set(key, search);
  try {
    return await search;
  } finally {
    linkedCellSearches.delete(key);
  }
}

async function refreshRecordedJob(page, cursor, item, readJobOutput) {
  if (page.result?.state !== 'available' || !readJobOutput || cursor.block !== 0 || cursor.offset !== 0) return;
  const job = recordedJob(item);
  if (!job) return;
  if (job.state === 'running' || job.state === 'stopping') {
    const settled = await readJobOutput(job.job_id).catch(() => undefined);
    if (settled) page.result.settledJob = settled;
    return;
  }
  const presentation = page.result.presentation;
  const executable = typeof job.executable === 'string' && path.win32.basename(job.executable);
  if (!presentation?.launch || !/^(?:powershell|pwsh)(?:\.exe)?$/i.test(executable)) return;
  const launch = await readJobOutput(job.job_id, {launch:presentation.launch}).catch(() => undefined);
  if (typeof launch === 'string' && Buffer.byteLength(JSON.stringify(launch)) <= 4096) presentation.launch = launch;
}

async function readLinkedCell(file, size, rollout, home, thread,
  {linkedItem, cell, offset, before, startedAt, savedArchives, retainedParents, readJobStatus, readResult, readArchive,
    waitForResult, cellOutput, readJobOutput, watchCellJobs, waitWatchKey, sealed = false}) {
  const position = cell ?? await cellPosition(file, size, rollout, linkedItem, startedAt, home, thread);
  if (position === undefined) return;
  return readCell(file, size, position, offset, undefined, async (call, line, timestamp) => {
    if (call.id !== linkedItem || (before !== undefined && before <= position)) {
      throw Error('Cell does not match this link');
    }
    const page = {cell:position};
    if (waitWatchKey) {
      const {cellCalls} = await readCellCalls(file, size, line, call, timestamp, undefined, thread,
        {confirmedOnly:true, retainedParents, waitWatchKey});
      const {settledWaits = [], savedPageTitle, recoveredBranches} = cellCalls;
      return {...page, settledWaits, ...(savedPageTitle && {savedPageTitle}),
        ...(recoveredBranches?.length && {recoveredBranches})};
    }
    if (cellOutput) {
      const result = await readLinkedCellOutput(file, size, line.next, call, cellOutput, home, thread);
      return {cell:position, result};
    }
    if (readResult) {
      const {position:invocation} = readResult;
      if (invocation < line.next || invocation >= size ||
          (await readBytes(file, invocation - 1, 1))[0] !== jsonLineEnd) return;
      const saved = await firstLine(file, invocation, size);
      const row = saved && record(saved.data);
      const recorded = recordedToolInvocation(row, thread);
      const turn = turnId(call);
      const service = recorded?.item.type === 'McpToolCall' && recorded.item.server !== 'native_js';
      const dispatch = service && !recorded.item.codeMode && typeof call.call_id === 'string' &&
        (await desktopDispatch(thread))?.(row.payload) === call.call_id;
      const serviceCall = dispatch || (recorded?.item.type === 'McpToolCall' &&
        recordedCodeModeCallId(recorded.item) === call.call_id);
      if (typeof turn !== 'string' || !recorded ||
          (!recorded.native && !isNativePageRead(recorded.item) && !isNativeJobFollowUp(recorded.item) && !serviceCall) ||
          row.payload.turn_id !== turn ||
          (!dispatch && recordedCodeModeParent(recorded.item, retainedParents) !== linkedItem)) return;
      const page = await readToolInvocation(file, size, thread, invocation, 0, readResult,
        undefined, {line:saved, call:recorded, widget:true}, readArchive);
      await refreshRecordedJob(page, readResult, recorded.item, readJobOutput);
      return {cell:position, ...page};
    }
    if (before === undefined) {
      const end = textEnd(call.input, offset, sourcePageSize);
      page.source = call.input.slice(offset, end);
      if (end < call.input.length) page.offset = end;
    }
    if (offset === 0) {
      const liveJournal = !sealed && !path.relative(home, rollout).startsWith('archived_sessions' + path.sep);
      const waitForJournal = waitForResult && liveJournal
        ? (firstRecord, current) => waitForCellJournal(file, rollout, size, firstRecord, current) : undefined;
      const pendingJobs = liveJournal && watchCellJobs && before === undefined ? new Set() : undefined;
      const options = {confirmedOnly:true, savedArchives, retainedParents, readJobStatus, pendingJobs};
      let {cellCalls} = await readCellCalls(file, size, line, call, timestamp, before, thread,
        {...options, waitForJournal});
      let watch = pendingJobs?.size ? watchCellJobs(pendingJobs) : undefined;
      if (watch && waitForResult && !cellCalls.journalPending && await watch()) {
        pendingJobs.clear();
        const updatedSize = (await file.stat()).size;
        ({cellCalls} = await readCellCalls(file, updatedSize, line, call, timestamp, before, thread, options));
        watch = pendingJobs.size ? watchCellJobs(pendingJobs) : undefined;
      }
      const overlap = cellCalls.overview?.cellOverlap;
      page.calls = {state:cellCalls.state, before:cellCalls.before,
        ...(cellCalls.turnEnd && {turnEnd:cellCalls.turnEnd}),
         ...(liveJournal && cellCalls.journalPending && {journalPending:true}),
        resultPosition:cellCalls.resultPosition,
        ...(savedArchives && {
          archives:cellCalls.nativeReads?.sources.flatMap(
            ({number, kind, archive}) => kind === 'report' && archive ? [{number, ...archive}] : []) ?? [],
          savedStreams:cellCalls.nativeReads?.sources.flatMap(
            ({kind, archive}) => kind === 'job' && archive ? [archive] : []) ?? [],
        }),
        background:cellCalls.untilBackground || cellCalls.afterBackground === 'waiting',
        ...(cellCalls.overview?.outcomes.background && {pendingJobs:cellCalls.overview.outcomes.background}),
        ...(watch && {watchJobs:true}),
        outputTokensBeforeTruncation:cellCalls.outputTokensBeforeTruncation,
        ...(cellCalls.recordedSessionOutputLoss && {recordedSessionOutputLoss:cellCalls.recordedSessionOutputLoss}),
        ...(cellCalls.afterBackground === 'unconfirmed' && {unconfirmed:true}),
        ...(overlap && {overlapMs:overlap.ms, overlapCount:overlap.count,
          overlapTotalMs:overlap.totalMs, overlapWindows:overlap.windows,
          overlapStartMs:overlap.startedAtMs - Date.parse(timestamp)}),
        ...(cellCalls.overview?.cellSerial && {serial:true}),
        ...(cellCalls.overview?.backgroundOverlap && {backgroundOverlap:cellCalls.overview.backgroundOverlap}),
        entries:cellCalls.entries.map(({title, tool, status, outcome, durationMs, jobElapsedMs, jobState, exit,
            startedAfterMs, pageOffset, pageExcerpt, invocation, jobRelation, operation, alreadySettled}) => ({title, tool, status, durationMs, jobState, exit, startedAfterMs,
            pageOffset, ...(pageExcerpt && {pageExcerpt}),
            ...(operation && {operation}), ...(alreadySettled && {alreadySettled:true}),
            ...(jobRelation && {jobRelation}),
            ...(jobElapsedMs !== undefined && {jobElapsedMs}), ...(outcome !== undefined && {outcome}),
            ...(invocation !== undefined && {invocation})}))};
    }
    return page;
  });
}

async function readCell(file, size, cell, offset, result, details, lineLimit, archive) {
  if (cell >= size || (cell > 0 && (await readBytes(file, cell - 1, 1))[0] !== jsonLineEnd)) {
    throw Error('Invalid cell position');
  }
  const line = await firstLine(file, cell, size);
  const row = line && record(line.data);
  const call = codeCall(row);
  if (!call) throw Error('Invalid cell');

  if (details) return details(call, line, row.timestamp);

  if (result) {
    return {result:archive
      ? await readLinkedCellOutput(file, size, line.next, call, result, archive.home, archive.thread, lineLimit)
      : await readCellOutput(file, size, line.next, call, result, lineLimit)};
  }

  let firstResult;
  let end;
  if (offset === 0) {
    const journal = await findResult(file, size, line.next, call, {lineLimit, deferLargeMedia:Boolean(archive)});
    firstResult = archive
      ? await selectCellOutput(journal, {block:0, offset:0}, archive.home, archive.thread, call, lineLimit)
      : journal;
    // The source and the first result share the size limit of one MCP reply.
    const sourceBytes = Math.max(0, archiveReplyBytes - Buffer.byteLength(JSON.stringify(firstResult)));
    end = continuedResultEnd(call.input, offset, sourceBytes, sourcePageSize);
  } else {
    end = continuedResultEnd(call.input, offset, archiveReplyBytes, sourcePageSize);
  }
  return {source:call.input.slice(offset, end), ...(end < call.input.length && {offset:end}),
    ...(firstResult && {result:firstResult})};
}

function usesJournalCursor({source, block, offset}) {
  return source === 'journal' || (source === undefined && (block > 0 || offset > 0));
}

async function readLinkedCellOutput(file, size, start, call, cursor, home, thread, lineLimit) {
  const journalCursor = usesJournalCursor(cursor) ? cursor : {position:cursor.position, block:0, offset:0};
  const journal = await readCellOutput(file, size, start, call, journalCursor, lineLimit, true);
  return selectCellOutput(journal, cursor, home, thread, call, lineLimit);
}

async function selectCellOutput(journal, cursor, home, thread, call, lineLimit) {
  if (journal.state !== 'available') return journal;
  const {block, offset, source} = cursor;
  const {position, execution, via, earlier, later, backgroundIdReused} = journal;
  const ready = !journal.background && execution?.state !== 'running' && execution?.state !== 'unconfirmed' &&
    (via !== 'wait' || ['completed','failed','terminated'].includes(execution?.state));
  const journalLimited = journal.recordedSessionOutputLoss || journal.outputTokensBeforeTruncation !== undefined ||
    journal.textOverLimit;
  const archive = !usesJournalCursor(cursor) && ready && await (await import('./native-code-mode-output-archive.mjs'))
    .readCellOutputArchive(home, thread, turnId(call), call.call_id);
  const volume = journal.recordedVolume;
  const journalHasOutput = volume && (volume.textBytes || volume.images || volume.audio);
  // An incomplete archive can lose a tail that Codex kept in the journal.
  // Once chosen, the origin must remain fixed for every page of the result.
  if (!archive || (source === undefined && archive.status !== 'complete' &&
      journal.execution && journalHasOutput && !journalLimited && !journal.recordedOmission)) {
    if (source === 'archive') return {state:'missing',position};
    return {...journal, source:'journal',
      ...(ready && journalLimited && {archiveUnavailable:true}),
      ...(journal.next && {next:{...journal.next, source:'journal'}})};
  }

  const page = resultPage(archive.blocks, block, offset, undefined, lineLimit, true);
  const firstPage = block === 0 && offset === 0;
  return {...page, state:'available', position, source:'archive', archiveStatus:archive.status,
    execution, via, earlier, later, backgroundIdReused,
    ...(firstPage && {
      recordedVolume:recordedVolume(archive.blocks),
      ...(journalLimited && volume && {journalVolume:volume}),
      ...(journal.outputTokensBeforeTruncation !== undefined &&
        {outputTokensBeforeTruncation:journal.outputTokensBeforeTruncation}),
      ...(journal.recordedSessionOutputLoss && {recordedSessionOutputLoss:journal.recordedSessionOutputLoss}),
      ...(journal.textOverLimit && {journalTextOverLimit:true}),
    }),
    ...(page.next && {next:{...page.next, source:'archive'}})};
}

async function readCellOutput(file, size, start, call, result, lineLimit, deferLargeMedia) {
  const {position} = result;
  if (typeof turnId(call) !== 'string' || position < start || position >= size ||
      (await readBytes(file, position - 1, 1))[0] !== jsonLineEnd) throw Error('Invalid output position');
  const saved = await firstLine(file, position, size);
  const row = saved && record(saved.data);
  const output = matchingOutput(row, call);
  if (output && !runningCell(output.output)) {
    return {state:'available',position,
      ...cellResultPage(output.output,result.block,result.offset,row.metadata,lineLimit,undefined,deferLargeMedia)};
  }
  return findResult(file, size, start, call, {requested:result,lineLimit,deferLargeMedia});
}

function keepNumberSource(_key, value, context) {
  return typeof value === 'number' ? JSON.rawJSON(context.source) : value;
}

function sameStructuredText(text, structured) {
  if (typeof text !== 'string' || !/^[\s]*[\[{]/.test(text)) return false;
  try { return isDeepStrictEqual(JSON.parse(text, keepNumberSource), structured); }
  catch { return false; }
}

function savedMcpBlocks(block) {
  const text = (value, label) => ({type:'input_text',text:value,...(label && {label})});
  const media = (type, data, mime, uri) => {
    if (typeof mime !== 'string' || typeof data !== 'string') return {type:'unavailable'};
    const url = `data:${mime};base64,${data}`;
    return type === 'image' ? {type:'input_image',image_url:url,...(localImagePath(uri) && {fileUri:uri})}
      : {type:'input_audio',audio_url:url};
  };
  if (block?.type === 'text' && typeof block.text === 'string') return [text(block.text)];
  if (block?.type === 'image' || block?.type === 'audio') return [media(block.type, block.data, block.mimeType)];
  if (block?.type === 'resource_link' && typeof block.uri === 'string') {
    const lines = [block.name, block.uri, block.description].filter(value => typeof value === 'string' && value.length);
    const link = text(lines.join('\n'), 'Ссылка на ресурс');
    if ((!block.mimeType || /^image\/(png|jpeg|gif|webp)$/.test(block.mimeType)) && localImagePath(block.uri)) {
      link.fileUri = block.uri;
    }
    return [link];
  }
  if (block?.type === 'resource' && typeof block.resource?.uri === 'string') {
    const {uri, text:body, blob, mimeType} = block.resource;
    return [text(uri, 'Ресурс'), typeof body === 'string' ? text(body, 'Содержимое')
      : /^image\//.test(mimeType ?? '') ? media('image', blob, mimeType, uri)
      : /^audio\//.test(mimeType ?? '') ? media('audio', blob, mimeType)
      : {type:'unavailable'}];
  }
  return [{type:'unavailable'}];
}

function savedResourceBlocks(item, block) {
  if (block?.type !== 'text' || typeof block.text !== 'string') return savedMcpBlocks(block);
  const marker = /…[1-9]\d* (?:tokens|chars) truncated…/u;
  const savedLabel = (value, label) => marker.test(value)
    ? 'Сохранённая часть ответа · в тексте есть отметка о сокращении' : label;
  const literal = [{type:'input_text', text:block.text, label:savedLabel(block.text, 'Ответ MCP')}];
  if (item.tool !== 'read_mcp_resource') return literal;
  let resource;
  try { resource = JSON.parse(block.text, keepNumberSource); } catch { return literal; }
  if (resource?.server !== item.arguments.server || resource?.uri !== item.arguments.uri ||
      !Array.isArray(resource.contents) || !resource.contents.length) return literal;
  const {server, uri, contents, ...envelope} = resource;
  const parts = [];
  for (const entry of contents) {
    if (typeof entry?.uri !== 'string') return literal;
    const {text, blob, uri:location, ...attributes} = entry;
    if ((typeof text !== 'string' && typeof blob !== 'string') ||
        (text !== undefined && blob !== undefined)) return literal;
    if (location !== uri) parts.push({type:'input_text', text:location, label:'Адрес ресурса'});
    if (typeof text === 'string') {
      parts.push({type:'input_text', text, label:savedLabel(text, 'Содержимое ресурса')});
    } else {
      const {mimeType} = attributes;
      const src = typeof mimeType === 'string' && /^(?:image|audio)\//.test(mimeType) &&
        blob.length % 4 === 0 && 'data:' + mimeType + ';base64,' + blob;
      if (src && savedImage.test(src)) parts.push({type:'input_image',image_url:src,
        ...(localImagePath(location) && {fileUri:location})});
      else if (src && savedAudio.test(src)) parts.push({type:'input_audio',audio_url:src});
      else parts.push({type:'input_text', text:blob, label:savedLabel(blob, 'Бинарные данные · Base64')});
    }
    if (Object.keys(attributes).length) {
      parts.push({type:'input_text', text:JSON.stringify(attributes, null, 4), label:'Свойства ресурса'});
    }
  }
  if (Object.keys(envelope).length) {
    parts.push({type:'input_text', text:JSON.stringify(envelope, null, 4), label:'Свойства ответа'});
  }
  return parts;
}

function unwrapSavedNativePage(block) {
  // Older recordings wrapped a successful resource result in successive MCP text blocks.
  for (let depth = 0; depth < 2 && block?.type === 'text'; depth++) {
    const wrapper = savedNativePageResult(block);
    if (!wrapper) return;
    [block] = wrapper.content;
  }
  return block;
}

const clippedPageLink = /^data:application\/json;base64,([a-zA-Z0-9+/]+)…[1-9]\d* chars truncated…[a-zA-Z0-9+/]+={0,2}$/u;

function restoreArchivePage(item, content, position, cursor, readArchive) {
  const args = item.arguments;
  if (!readArchive || item.tool !== 'js_read_report' || args?.output_format !== 'raw' ||
      !/^report-[a-f0-9]{32}$/.test(args.report_id ?? '') ||
      (args.block ?? 0) !== 0 || cursor?.block > 0 || !Array.isArray(content)) return;
  for (const block of content) {
    const link = unwrapSavedNativePage(block);
    if (link?.type !== 'resource_link' || link.name !== 'native-js-report-page.json' ||
        typeof link.uri !== 'string' || link.uri.length > 64 * 1024) continue;
    const clipped = clippedPageLink.exec(link.uri);
    if (!clipped) continue;
    // Recover the receipt from the intact beginning of the recorded URL. The archive itself
    // must match its digest and range and be readable under the current request scope.
    const start = Buffer.from(clipped[1].slice(0, 1024), 'base64').toString('utf8');
    const boundary = start.indexOf(',"text":');
    if (boundary < 0) continue;
    let receipt;
    try { receipt = JSON.parse(start.slice(0, boundary) + '}'); }
    catch { continue; }
    const {offset, next_offset:nextOffset, total, sha256} = receipt;
    const end = nextOffset ?? total;
    const current = offset + (cursor?.offset ?? 0);
    if (receipt.format !== 'native-result-json-v1' || receipt.block !== 0 || receipt.blocks !== 1 ||
        offset !== (args.offset ?? 0) || ![current,end,total].every(Number.isSafeInteger) ||
        current < offset || current >= end || end > total || !/^[a-f0-9]{64}$/.test(sha256 ?? '')) continue;
    const archive = readArchive(args.report_id, current, Math.min(18 * 1024, end - current));
    if (!archive || archive.sha256 !== sha256 || archive.total !== total || archive.offset !== current ||
        archive.textFormat !== receipt.format || typeof archive.text !== 'string') continue;
    const after = current + Buffer.byteLength(archive.text);
    if (after <= current || after > end || (archive.next_offset ?? total) !== after) continue;
    return {state:'available', position,
      parts:[{type:'text',text:archive.text,...(current > offset && {append:true})}],
      ...(after < end && {next:{block:0,offset:after-offset}})};
  }
}

function savedNativeReadBlocks(item, content) {
  const pageName = item.tool === 'exec_output' ? item.arguments?.stream : 'native-js-report-page.json';
  const parts = [];
  const references = [];
  let hasFirstSavedPage = false;
  for (const [index, block] of content.entries()) {
    const page = unwrapSavedNativePage(block);
    if (typeof pageName === 'string' && page?.type === 'resource_link' && page.name === pageName &&
        typeof page.uri === 'string' && page.uri.length <= 64 * 1024) {
      const intact = /^data:application\/json;base64,[a-zA-Z0-9+/]+={0,2}$/u.test(page.uri);
      const incomplete = clippedPageLink.test(page.uri);
      if (intact || incomplete) {
        hasFirstSavedPage ||= index === 0 && intact;
        const title = typeof page.title === 'string' && page.title.length <= 300 ? page.title : 'Сохранённая страница';
        references.push({type:'native_page_reference', label:title,
          ...(incomplete ? {incomplete:true} : {src:page.uri})});
        continue;
      }
    }
    const saved = savedMcpBlocks(block);
    // Both Native page readers place their generated preview immediately
    // after the exact resource. Later text and media are independent blocks.
    if (hasFirstSavedPage && index === 1 && block.type === 'text' && saved[0]?.type === 'input_text') {
      saved[0].pagePreview = true;
    }
    parts.push(...saved);
  }
  return parts.concat(references);
}

// An older tab is reconstructed from the journal, without the live widget's output metadata.
// Only unwrap a single, complete Native text receipt. Keep all other blocks on their normal path.
function savedReportText(item, result, attachments) {
  if (item.server !== 'native_js' || item.tool !== 'js' ||
      ![undefined, 'report'].includes(item.arguments?.output_format) ||
      result?._meta?.['native-execution/report'] !== true || item.error || recordedInvocationFailed(item, result) ||
      result.structuredContent !== undefined || result._meta['native-execution/output'] !== undefined) return;
  const refs = attachments.filter(block => reportDataReference(block));
  if (refs.length !== 1 || refs[0].name !== 'native-js-original.json' ||
      attachments.some(block => block !== refs[0] && !['image','audio'].includes(block?.type))) return;
  const encoded = refs[0].uri.split(',')[1];
  try {
    const bytes = Buffer.from(encoded, 'base64');
    if (bytes.toString('base64') !== encoded) return;
    const data = JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(bytes));
    const text = data?.texts?.[0];
    if (typeof text !== 'string' || !text.isWellFormed() || !text.trim()) return;
    // The writer serializes exactly this object. Reject ambiguous JSON (including duplicate keys).
    if (bytes.equals(Buffer.from(JSON.stringify({texts:[text]}), 'utf8'))) return {text};
  } catch {
    // Leave the stored attachment and report intact if either cannot be decoded losslessly.
  }
}

function recordedMcpOutput(item, line, source, language, decoded) {
  const result = decoded || item.result;
  let content = result?.content;
  const first = content?.[0];
  if (source !== undefined && item.arguments?.output_format !== 'raw' &&
      first?.type === 'text' && typeof first.text === 'string') {
    const fullSource = codeBlock(source, language);
    const revision = item.result?._meta?.[revisionKey];
    // Strip only the exact patch that the bridge produced for this source.
    // A diff printed by the executed program is ordinary output.
    const patch = item.arguments?.edit && item.result?._meta?.['native-execution/report'] &&
      revision?.code === source && revisionReport(fullSource,revision);
    const displayedSource = patch && (first.text === patch || first.text.startsWith(patch + '\n\n')) ? patch : fullSource;
    if (first.text === displayedSource) content = content.slice(1);
    else if (first.text.startsWith(displayedSource + '\n\n')) {
      content = [{...first,text:first.text.slice(displayedSource.length + 2)}, ...content.slice(1)];
    }
  }
  const meta = result?._meta;
  const rawView = item.server === 'native_js' && item.arguments?.output_format === 'raw_view';
  const [preview, ...attachments] = Array.isArray(content) ? content : [];
  const output = language && (rawView || meta?.['native-execution/report']) &&
    (meta?.['native-execution/output'] ?? savedReportText(item, result, attachments));
  if (typeof output?.text === 'string' && !output.partial && preview?.type === 'text' &&
      !attachments.some(block => block?.type === 'text')) {
    // Both views can carry the full original separately from the formatted text in the feed.
    const other = attachments.filter(block => !(block?.name === 'native-js-original.json' && reportDataReference(block)));
    content = [{...preview,text:output.text}, ...other];
  }
  const blocks = !Array.isArray(content) ? [] : result?.isError !== true && isNativePageRead(item)
    ? savedNativeReadBlocks(item, content) : content.flatMap(block => {
      if (language && reportDataReference(block)) {
        return [{type:'native_report_reference', label:block.title || 'Исходные данные', src:block.uri}];
      }
      return isResourceOperation(item) ? savedResourceBlocks(item, block) : savedMcpBlocks(block);
    });
  if (isResourceOperation(item)) blocks.unshift({type:'input_text', label:'Запрос',
    text:item.tool + '(' + JSON.stringify(item.arguments, null, 4) + ')'});
  if (result?.structuredContent !== undefined) {
    // Keep exact numeric literals from the journal, including integers outside Number's safe range.
    const structured = decoded?.structuredContent ??
      record(line.data, keepNumberSource)?.payload?.item?.result?.structuredContent;
    if (structured !== undefined && !blocks.some(block => sameStructuredText(block.text, structured))) {
      blocks.push({type:'input_text',text:JSON.stringify(structured),label:'Данные'});
    }
  }
  const error = typeof item.error === 'string' ? item.error : item.error?.message;
  if (typeof error === 'string' && error.length && !blocks.some(block => block.text === error)) {
    blocks.push({type:'input_text',text:error,label:'Ошибка'});
  }
  return blocks;
}

function recordedJobArchive(archive, output, parent) {
  if (typeof archive?.job_id !== 'string' || !/^[a-f0-9-]{36}$/i.test(archive.job_id) ||
      typeof archive.key !== 'string' || !/^[a-f0-9]{48}$/.test(archive.key)) return;
  const streams = {};
  for (const [stream, value] of [['stdout', output], ['stderr', output.stderr]]) {
    if (value?.partial !== true) continue;
    const receipt = archive.streams?.[stream];
    if (!Number.isSafeInteger(receipt?.bytes) || receipt.bytes <= 0 || receipt.bytes > ARCHIVE_MAX_BYTES ||
        typeof receipt.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(receipt.sha256)) return;
    streams[stream] = {bytes:receipt.bytes, sha256:receipt.sha256};
  }
  return {job_id:archive.job_id, key:archive.key, streams, ...(parent && {savedCell:parent}),
    ...(Number.isSafeInteger(archive.expires) && archive.expires > 0 && {expires:archive.expires})};
}

// This is an on-demand copy of a presentation already saved by the caller.
// Never add UI metadata to the model's page, re-evaluate the operation, or
// transfer archive credentials, paging keys or path grants from the journal.
const tableOperations = new Set(['view', 'query', 'table.write', 'table.page']);
function savedTable(item, result, line) {
  if (item.tool !== 'js' || item.status !== 'completed' || result.isError || item.error ||
      !tableOperations.has(item.arguments?.op)) return;
  const display = result._meta?.['native-execution/workbench'];
  const view = display?.view;
  if (display?.op !== item.arguments.op || !['table','sql'].includes(view?.kind)) return;
  const data = view.data;
  if (!Array.isArray(data?.rows) || !Array.isArray(data.columns) ||
      data.columns.length > 1024 || !data.rows.every(row => row && typeof row === 'object' && !Array.isArray(row))) return;
  if (data.columns.some(c => typeof (c?.name ?? c) !== 'string')) return;
  const {start = 0, count = data.rows.length, total = start + count} = data;
  if (![start,count,total].every(n => Number.isSafeInteger(n) && n >= 0) ||
      count !== data.rows.length || start > total - count) return;
  // An int outside the safe range must remain a literal in the displayed cell.
  const saved = record(line.data, (_, value, ctx) =>
    typeof value === 'number' && (!Number.isFinite(value) ||
      (Number.isInteger(value) && !Number.isSafeInteger(value)) ||
      (ctx.source.length > 15 && String(value) !== ctx.source)) ? ctx.source : value);
  const rows = saved?.payload?.item?.result?._meta?.['native-execution/workbench']?.view?.data?.rows;
  if (!Array.isArray(rows) || rows.length !== count) return;
  return {kind:view.kind, data:{columns:data.columns.map(c=>c?.name ?? c), rows, start, count, total},
    ...(count !== total && {windowed:true})};
}


// One stored view can be larger than the host's normal message budget. The
// private continuation cursor uses an otherwise invalid block index. It is
// only resolved after all original thread, turn, parent and item checks.
const savedViewChunk = 36 * 1024;
function snapshotChannel(item, result, line, blocks) {
  const view = savedTable(item, result, line);
  if (!view) return;
  const bytes = Buffer.from(JSON.stringify(view));
  if (bytes.length > 128 * 1024) return;
  const ref = {block:blocks + 1, size:bytes.length, sha:createHash('sha256').update(bytes).digest('hex')};
  return {view, bytes, ref};
}
function readSnapshotChunk(snapshot, offset, position) {
  const {bytes,ref} = snapshot;
  if (!Number.isSafeInteger(offset) || offset < 0 || offset >= ref.size || offset % savedViewChunk) {
    throw Error('Invalid saved view offset');
  }
  const payload = bytes.subarray(offset,offset + savedViewChunk).toString('base64');
  return {result:{state:'available', position, parts:[], savedChunk:{...ref, offset, payload}}};
}

function recordedPresentation(item, result, page, widget, archivedWait, snapshot) {
  if (item.server !== 'native_js') return;
  const meta = result?._meta;
  const details = {};
  for (const [key, name] of [['launch', 'launch'], ['file-changes', 'fileChanges']]) {
    const value = meta?.['native-execution/' + key];
    if (typeof value === 'string' && value && Buffer.byteLength(JSON.stringify(value)) <= 4096) details[name] = value;
  }
  const job = meta?.['native-execution/job-output'];
  const output = meta?.['native-execution/output'];
  if (job && output && !page.next && !page.recordedOmission && !page.textOverLimit &&
      (typeof output.text === 'string' || typeof output.stderr?.text === 'string' || typeof output.status === 'string') &&
      page.parts.filter(part => part.type === 'text' && !part.label).length === 1 &&
      Buffer.byteLength(JSON.stringify(output)) <= 6144) {
    const partial = output.partial === true || output.stderr?.partial === true;
    // Only the app-only result readers relay the existing chat-bound receipt.
    const archive = widget && partial && recordedJobArchive(meta['native-execution/job-archive'], output,
      recordedCodeModeParent(item));
    if (!partial || archive) details.jobOutput = output;
    if (archive) details.jobArchive = archive;
  }
  const raw = meta?.['native-execution/raw'];
  const rawJob = (widget || archivedWait) && raw?.job === true && recordedJob(item, result);
  if (rawJob && rawJob === result.structuredContent && !page.next && !page.recordedOmission && !page.textOverLimit &&
      page.parts.length === 2 && page.parts[0].type === 'text' && !page.parts[0].label &&
      page.parts[1].type === 'text' && page.parts[1].label === 'Данные') {
    const missing = stream => Boolean(rawJob.streams?.[stream]?.bytes) &&
      typeof rawJob[stream]?.text !== 'string' && typeof rawJob[stream]?.base64 !== 'string';
    const archivedStreams = ['stdout', 'stderr'].filter(missing);
    const archive = archivedStreams.length && recordedJobArchive(meta['native-execution/job-archive'],
      {partial:missing('stdout'), stderr:{partial:missing('stderr')}}, recordedCodeModeParent(item));
    if (!archivedStreams.length || (archive?.job_id === rawJob.job_id && archivedStreams.every(stream =>
      archive.streams[stream].bytes === rawJob.streams[stream].bytes &&
      archive.streams[stream].sha256 === rawJob.streams[stream].sha256))) {
      const preview = {};
      for (const stream of archivedStreams) {
        const text = raw.preview?.[stream];
        if (typeof text === 'string' && Buffer.byteLength(text) <= 4096) preview[stream] = text;
      }
      const stderr = raw.preview?.stderrReport;
      if (result.isError === true && rawJob.stderr?.encoding === 'base64' &&
          stderr?.language === 'text' && typeof stderr.text === 'string' &&
          Buffer.byteLength(stderr.text) <= 1600) {
        preview.stderrReport = {text:stderr.text, language:'text', partial:stderr.partial === true};
      }
      details.rawJob = {language:raw.language, status:raw.status,
        ...(Object.keys(preview).length > 0 && {preview})};
      if (archive) details.jobArchive = archive;
    }
  }
  if (snapshot) {
    if (!page.next && Buffer.byteLength(JSON.stringify({page,details})) + snapshot.bytes.length < archiveResultBytes) {
      details.savedView = snapshot.view;
    } else details.savedViewRef = snapshot.ref;
  }
  return Object.keys(details).length ? details : undefined;
}

// The journal can also contain third-party payloads. Retain the same small
// descriptor as the live view, never the arguments, working directory or input.
function recordedFileCommand(result) {
  const descriptor = result?._meta?.['native-execution/file-command'];
  if (!descriptor || typeof descriptor !== 'object') return;
  const {runtime, file, argumentCount} = descriptor;
  if (!['Python','Node.js','Bun','PowerShell'].includes(runtime) ||
      typeof file !== 'string' || !file || file.length > 255 || /[\\/\p{C}]/u.test(file) ||
      !Number.isSafeInteger(argumentCount) || argumentCount < 0) return;
  return {runtime, file, argumentCount};
}

function recordedJobSource(result) {
  const meta = result?._meta;
  const job = meta?.['native-execution/job-output'];
  const detached = job?.sourceText ?? meta?.['native-execution/raw']?.source;
  const first = result?.content?.[0];
  const sourceBlock = job?.source === true && first?.type === 'text' ? first.text : undefined;
  const combined = detached === undefined && sourceBlock !== undefined && job.combined === true;
  const text = detached ?? sourceBlock;
  if (typeof text !== 'string') return;
  const header = /^(\x60{3,})([a-z0-9][a-z0-9_+-]{0,23})\n/u.exec(text);
  if (!header) return;
  const fence = '\n' + header[1];
  const inlineEnd = combined ? text.indexOf(fence + '\n\n', header[0].length - 1) : -1;
  const end = inlineEnd >= 0 ? inlineEnd : text.endsWith(fence) ? text.length - fence.length : -1;
  if (end < header[0].length) return;
  const fileCommand = header[2] === 'text' && recordedFileCommand(result);
  const argumentView = meta?.['native-execution/arguments'];
  return {language:header[2], code:text.slice(header[0].length, end), ...(fileCommand && {fileCommand}),
    ...(argumentView && {argumentView})};
}

async function nativeSourceAt(file, size, home, thread, id, invocation, offset, nativeResult, startedAt, readJobOutput,
  readArchive) {
  // A standalone tab can outlive its in-memory snapshot. Its journal key is
  // local to the authenticated thread. Never infer ownership from a title,
  // text, a neighbouring row or an approximate time.
  const tab = /^native_tab_(\d+(?:_\d+)?)-(\d+)$/.exec(id);
  // Old inline job snapshots retained the fenced command, but not its original
  // length. A job reference can only ask for that length in its own journal.
  const job = id.startsWith('native_job_') ? id.slice('native_job_'.length) : undefined;
  if (job !== undefined && (!contextId.test(job) || nativeResult || invocation !== undefined || offset || startedAt !== undefined)) return;
  const wave = tab && Number(tab[1].replace('_', '.'));
  const part = tab && Number(tab[2]);
  if (tab && (!Number.isFinite(wave) || wave <= 0 || !Number.isSafeInteger(part) ||
      String(wave).replace('.', '_') !== tab[1] || String(part) !== tab[2])) return;
  const matches = call => {
    if (!call || !(call.native || (nativeResult &&
        (isNativePageRead(call.item) || isNativeJobFollowUp(call.item))))) return false;
    if (job) return call.item.server === 'native_js' && typeof call.source === 'string' &&
      call.item.result?.structuredContent?.job_id === job &&
      call.item.result?._meta?.['native-execution/raw']?.job === true;
    if (!tab) return call.item.id === id;
    const meta = call.item.result?._meta;
    const batch = meta?.['native-execution/latest-batch'];
    return !meta?.['native-execution/code-mode-parent'] && batch?.waveId === wave &&
      batch.currentVersion === part && Number.isSafeInteger(batch.current) &&
      Array.isArray(batch.parts) && batch.parts[batch.current] === part;
  };
  async function page(call, position, line) {
    if (!matches(call)) return;
    if (job) {
      if (call.item.result._meta['native-execution/raw'].source !== codeBlock(call.source, call.native.language)) return;
      return {sourceUnits:call.source.length};
    }
    if (nativeResult) {
      const resultPage = await readToolInvocation(file, size, thread, position, 0, nativeResult, undefined,
        {line, call, widget:true}, readArchive);
      await refreshRecordedJob(resultPage, nativeResult, call.item, readJobOutput);
      if (!nativeResult.include_source) return resultPage;
      if (!call.native) {
        const source = isNativeJobFollowUp(call.item) && recordedJobSource(call.item.result);
        const fits = source &&
          Buffer.byteLength(JSON.stringify(source)) + Buffer.byteLength(JSON.stringify(resultPage)) <= archiveResultBytes;
        return fits ? {...resultPage, recordedSource:source} : resultPage;
      }
      const {source, native:{language, script}} = call;
      // Only the authorized, selected invocation may supply this display field.
      // Do not parse the parent cell or look up another call by source ref.
      const view = call.item.server === 'native_js' && argumentView(call.item.arguments);
      const withSource = recordedSource => {
        const page = {...resultPage,recordedSource};
        if (view && Buffer.byteLength(JSON.stringify(page)) + Buffer.byteLength(JSON.stringify(view)) + 24 <= archiveReplyBytes)
          page.recordedSource={...recordedSource,argumentView:view};
        return page;
      };
      const available = Math.max(0, archiveReplyBytes - Buffer.byteLength(JSON.stringify(resultPage)));
      let revision = call.revision;
      let used = revision ? Buffer.byteLength(JSON.stringify(revision)) + 20 : 0;
      if (used > available) {
        revision = undefined;
        used = 0;
      }
      if (typeof source === 'string') {
        // Text escaping and inline media share the host's 64 KiB reply limit.
        // Leave room for the source cursor and the MCP response envelope.
        const sourceBytes = available - used;
        const end = continuedResultEnd(source, 0, sourceBytes, sourcePageSize);
        return withSource({code:source.slice(0, end), language,revision,
          ...(end < source.length && {invocation:position, nextOffset:end})});
      }
      const fileCommand = typeof script === 'string' && recordedFileCommand(call.item.result);
      if (fileCommand) {
        const source = recordedJobSource(call.item.result);
        if (source?.fileCommand && Buffer.byteLength(JSON.stringify(source)) <= available) {
          return withSource(source);
        }
      }
      const command = call.item.result?._meta?.['native-execution/raw']?.source;
      return withSource({script,language,revision,...(fileCommand && {fileCommand}),
        ...(typeof command === 'string' && Buffer.byteLength(command) <= 4096 && {command})});
    }
    if (typeof call.source !== 'string') return;
    const end = textEnd(call.source, offset, sourcePageSize);
    return {source:call.source.slice(offset, end), invocation:position,
      ...(end < call.source.length && {offset:end})};
  }
  if (invocation !== undefined) {
    if (invocation <= 0 || invocation >= size ||
        (await readBytes(file, invocation - 1, 1))[0] !== jsonLineEnd) return;
    const line = await firstLine(file, invocation, size);
    return line && page(recordedToolInvocation(record(line.data), thread), invocation, line);
  }
  async function find(before, from) {
    const records = previousRecords(file, before, from, '"McpToolCall"',
      tab ? String(wave) : JSON.stringify(job || id), {matchingOnly:true});
    for await (const {start, row} of records) {
      const call = recordedToolInvocation(row, thread);
      if (!matches(call)) continue;
      const line = nativeResult ? await firstLine(file, start, size) : undefined;
      if (nativeResult && !line) return;
      const match = await page(call, start, line);
      if (match) return match;
    }
  }
  // This optional check must not search a long thread for a missing legacy job.
  if (job) return find(size, Math.max(0, size - scanBytes));
  if (startedAt !== undefined && size > contextScanBytes) {
    const recent = await find(size, size - scanBytes);
    if (recent) return recent;
    const indexWindow = await indexedCellWindow(home, thread, startedAt, size);
    if (indexWindow) {
      const indexed = await find(indexWindow.before, indexWindow.from);
      if (indexed) return indexed;
    }
    const timestampWindow = await linkedCellWindow(file, size, startedAt);
    if (timestampWindow && timestampWindow.from < size - contextScanBytes) {
      const saved = await find(timestampWindow.before, timestampWindow.from);
      if (saved) return saved;
    }
  }
  return find(size, Math.max(0, size - contextScanBytes));
}

async function readToolInvocation(file, size, thread, invocation, offset, result, lineLimit, confirmed, readArchive,
    recordedJobView = false) {
  if (!confirmed && (invocation >= size ||
      (invocation > 0 && (await readBytes(file, invocation - 1, 1))[0] !== jsonLineEnd))) {
    throw Error('Invalid invocation position');
  }
  const line = confirmed?.line ?? await firstLine(file, invocation, size);
  const call = confirmed?.call ?? (line && recordedToolInvocation(record(line.data), thread));
  if (!call) throw Error('Invalid invocation');
  const {item, command, native} = call;
  const jobSource = !result && isNativeJobFollowUp(item) && recordedJobSource(item.result);
  const source = call.source ?? (jobSource ? jobSource.code : undefined);
  const sourceDetails = native ?? (jobSource ? {language:jobSource.language} : undefined);
  const details = !result && offset === 0 ? {...(command && {command}),
    ...(sourceDetails && {native:sourceDetails})} : {};
  if (source === undefined && offset !== 0) throw Error('Invalid result offset');
  let saved;
  if (result || offset === 0) {
    let output;
    const decoded = native && truncatedNativeResult(item, {reviver:keepNumberSource});
    const raw = decoded || item.result;
    const failure = recordedInvocationFailed(item, raw) ? {failed:true} : {};
    const fileChanges = item.server === 'native_js' && raw?._meta?.['native-execution/file-changes'];
    if (!result && typeof fileChanges === 'string' && fileChanges && Buffer.byteLength(fileChanges) <= 4096) {
      details.fileChanges = fileChanges;
    }
    if (result && raw?.isError !== true && !item.error) {
      const original = restoreArchivePage(item, raw?.content, invocation, result, readArchive);
      if (original) return {...details,result:{...original,...failure}};
    }
    if (command) {
      if (typeof item.aggregated_output === 'string') output = item.aggregated_output || [];
    } else if (native) {
      if (item.result || item.error) output = recordedMcpOutput(item, line, source, native.language, decoded);
    } else if (source === undefined || item.result || item.error) {
      output = recordedMcpOutput(item, line);
    }
    const volume = (!result || (result.block === 0 && result.offset === 0)) && Array.isArray(raw?.content)
      ? {...recordedVolume(raw.content), structured:raw.structuredContent !== undefined} : undefined;
    if (output === undefined) saved = {state:'missing'};
    else {
      const firstPage = !result || (result.block === 0 && result.offset === 0);
      const snapshot = confirmed?.widget && native?.operation && Array.isArray(output) &&
        (firstPage || result?.block === output.length + 1) &&
        snapshotChannel(item, raw, line, output.length);
      if (!firstPage && snapshot) return readSnapshotChunk(snapshot, result.offset, invocation);
      const page = resultPage(output, result?.block, result?.offset, undefined, lineLimit, confirmed?.widget === true);
      const presentation = (volume || (firstPage && snapshot)) && recordedPresentation(item, raw, page, confirmed?.widget === true,
        recordedJobView && isNativeJobFollowUp(item), firstPage && snapshot);
      const envelope = firstPage && !command && !native && truncatedMcpEnvelope(item.result);
      const serverInfo = envelope?.decoded?._meta?.['io.modelcontextprotocol/serverInfo'];
      const clippedByHost = typeof serverInfo?.name === 'string' && serverInfo.name &&
        envelope.decoded.isError === item.result.isError && Number.isSafeInteger(envelope.omittedChars);
      saved = {state:'available', position:invocation, ...page, ...failure,
        ...(clippedByHost && {hostOmittedChars:envelope.omittedChars}),
        ...(volume && {recordedVolume:volume}), ...(presentation && {presentation})};
    }
    if (result || source === undefined) return {...details,result:saved};
  }
  if (offset > source.length || insideSurrogate(source, offset)) throw Error('Invalid invocation source offset');
  const end = jobSource
    ? continuedResultEnd(source, offset, Math.max(256, archiveReplyBytes - 128 -
        Buffer.byteLength(JSON.stringify({...details, ...(saved && {result:saved})}))), sourcePageSize)
    : textEnd(source, offset, sourcePageSize);
  return {...details,source:source.slice(offset, end), ...(end < source.length && {offset:end}), ...(saved && {result:saved})};
}

async function readFileChangeBody(file, size, thread, {position, block, offset}) {
  if (position >= size || position === 0 ||
      (await readBytes(file, position - 1, 1))[0] !== jsonLineEnd) return;
  const line = await firstLine(file, position, Math.min(size, position + contextScanBytes));
  const change = line && recordedFileChangeBody(record(line.data), thread, block);
  if (!change) return;
  const {file:changedFile, type, text} = change;
  let end = textEnd(text, offset, sourcePageSize);
  if (end < text.length && text[end - 1] !== '\n') {
    const lineBreak = text.lastIndexOf('\n', end - 1) + 1;
    if (lineBreak > offset + sourcePageSize / 2) end = lineBreak;
  }
  return {fileChange:{file:changedFile, type, text:text.slice(offset, end),
    ...(end < text.length && {offset:end})}};
}

export async function readCodeModeHistory(home, thread, options) {
  const {cell, invocation, result, diagnostics, view, linkedItem, startedAt, nativeSource, segment} = options;
  if (diagnostics && cell === undefined) return {diagnostics:await readCodeModeDiagnostics(home,thread)};
  const rollout = await findRollout(home, thread);
  if (!rollout) {
    if (linkedItem !== undefined || cell !== undefined || nativeSource !== undefined ||
        invocation !== undefined || result !== undefined) return;
    if (view === 'context') return {context:{state:'missing'}};
    if (view === 'file_changes') return {fileChanges:{entries:[]}};
    if (view === 'tool_activity') return {toolActivity:{entries:[]}};
    return {cells:[]};
  }
  const file = await open(rollout, 'r');
  try {
    const stat = await file.stat();
    if (!stat.isFile() || stat.nlink !== 1) throw Error('Invalid rollout file');
    const header = await firstLine(file, 0, Math.min(scanBytes, stat.size));
    const session = header && record(header.data);
    if (session?.type !== 'session_meta' || session.payload?.id !== thread) {
      throw Error('Rollout does not match the current chat');
    }
    if (segment !== undefined && session.ordinal !== segment) {
      if (!Number.isSafeInteger(segment) || segment < 0 || segment >= session.ordinal) return;
      for await (const parent of inheritedRollouts(home, thread, rollout, session)) {
        if (segment >= parent.meta.ordinal) return await readJournalPage(parent.handle, parent.limit,
          parent.name, parent.meta, home, thread, options, true);
      }
      return;
    }
    const earlierCell = linkedItem !== undefined && startedAt !== undefined && startedAt < Date.parse(session.timestamp);
    const outsideCurrent = cell !== undefined && cell >= stat.size;
    const continued = session.payload.history_base?.thread_id === thread;
    if (continued && nativeSource !== undefined && segment === undefined) {
      const readCurrent = () => readJournalPage(file, stat.size, rollout, session, home, thread, options);
      const segmentStarted = Date.parse(session.timestamp);
      // The widget polls for the latest invocation before its completion reaches
      // the journal. A call started after rotation only needs the active file.
      if (startedAt > segmentStarted) return await readCurrent();
      const historicalStart = startedAt < segmentStarted;
      if (!historicalStart) {
        const current = await readCurrent();
        if (current) return current;
      }
      for await (const parent of inheritedRollouts(home, thread, rollout, session)) {
        const saved = await readJournalPage(parent.handle, parent.limit, parent.name, parent.meta,
          home, thread, options, true);
        if (saved) return saved;
      }
      // A call begun before rotation may have completed in the active file.
      if (historicalStart) return await readCurrent();
      return;
    }
    const misplacedLink = continued && linkedItem && cell !== undefined && !earlierCell && !outsideCurrent &&
      (await storedCell(file, stat.size, cell))?.id !== linkedItem;
    if (segment === undefined && continued && (earlierCell || outsideCurrent || misplacedLink) && nativeSource === undefined &&
        invocation === undefined && (view === undefined || view === 'cell_calls' || view === 'context')) {
      return await readInheritedCell(home, thread, rollout, session, options);
    }
    return await readJournalPage(file, stat.size, rollout, session, home, thread, options);
  } finally {
    await file.close();
  }
}

// The session in the rollout header is a Codex session, not a live interpreter.
// Only project a few display fields from the same validated file as this cell.
const contextId = new RegExp('^' + uuid + '$', 'iu');
function cellSessionContext(header, thread) {
  const valid = value => typeof value === 'string' && value.length === 36 && contextId.test(value);
  if (!valid(thread) || header?.id !== thread) return;
  const spawn = header.source?.subagent?.thread_spawn;
  const parent = header.parent_thread_id ?? spawn?.parent_thread_id;
  const child = header.thread_source === 'subagent' || spawn !== undefined;
  const {session_id:session, cwd} = header;
  return {
    thread,
    ...(child ? {role:'subagent'} : !parent &&
      (header.thread_source === 'user' ||
       (header.thread_source === 'agent_created_thread' && session === thread)) && {role:'primary'}),
    ...(child && valid(parent) && parent !== thread &&
      (!spawn?.parent_thread_id || spawn.parent_thread_id === parent) && {parent}),
    ...(valid(session) && {session}),
    ...(typeof cwd === 'string' && cwd.length <= 1024 && path.isAbsolute(cwd) &&
      !/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(cwd) && {cwd}),
  };
}

async function readJournalPage(file, size, rollout, session, home, thread,
  {before, cell, invocation, offset = 0, result, diagnostics, view, lineLimit, openingCell, linkedItem, startedAt, nativeSource,
    savedArchives, retainedParents, readJobStatus, readResult, readArchive, nativeResult, waitForResult, cellOutput, readJobOutput,
    watchCellJobs, cellArchive, watchAfter, followList, waitWatchKey, recordedJobView}, sealed = false) {
  if (watchAfter !== undefined) return {watch:await watchCellList(file, rollout, watchAfter)};
  if (nativeSource !== undefined) {
    return await nativeSourceAt(file, size, home, thread, nativeSource, invocation, offset,
      nativeResult, startedAt, readJobOutput, readArchive);
  }
  if (linkedItem !== undefined) {
    const page = await readLinkedCell(file, size, rollout, home, thread,
      {linkedItem, cell, offset, before, startedAt, savedArchives, retainedParents, readJobStatus, readResult, readArchive,
        waitForResult:!sealed && waitForResult, cellOutput, readJobOutput, watchCellJobs:sealed ? undefined : watchCellJobs,
        waitWatchKey, sealed});
    if (page?.calls && typeof page.source === 'string' && !offset && !savedArchives) {
      const context = cellSessionContext(session.payload, thread);
      if (context) page.sessionContext = context;
    }
    return page;
  }
  if (invocation !== undefined) return await readToolInvocation(file, size, thread, invocation, offset, result,
    lineLimit, undefined, readArchive, recordedJobView);
  const end = Math.min(before ?? size, size);
  if (view === 'tool_activity') {
    const overview = before === undefined;
    const limit = Math.max(0, end - contextScanBytes);
    const records = previousRecords(file, end, limit, ['"McpToolCall"', '"CommandExecution"']);
    const toolActivity = await readRecordedToolActivity(records, thread, limit, end,
      {overview, includeNativeReads:overview, retainedParents, readJobStatus});
    if (overview) {
      const diagnostics = await readCodeModeDiagnostics(home, thread).catch(() => ({available:false}));
      toolActivity.omissions = diagnostics.events?.filter(event => event.kind === 'mcp_not_ready').slice(0, 6);
    }
    return {toolActivity};
  }
  if (view === 'file_changes') return result
    ? await readFileChangeBody(file, size, thread, result)
    : {fileChanges:await chatRecords(file, thread, end, view)};
  if (view === 'context' && cell === undefined) return {context:await chatRecords(file, thread, end, view)};
  let details;
  if (view === 'context') details = async () => ({context:await chatRecords(file, thread, cell, view)});
  if (view === 'cell_calls') details = (call, line, timestamp) =>
    readCellCalls(file, size, line, call, timestamp, before, thread, {retainedParents, readJobStatus});
  if (diagnostics) details = async call => ({
    diagnostics:await readCodeModeDiagnostics(home,thread,{turn:turnId(call), call:call.call_id}),
  });
  if (cell !== undefined) return await readCell(file, size, cell, offset, result, details, lineLimit,
    cellArchive ? {home, thread} : undefined);
  const list = await listCells(file, end, size, thread, openingCell, retainedParents);
  const base = session.payload.history_base;
  if (Number.isSafeInteger(session.ordinal) && (sealed || base || session.payload.history_mode === 'paginated')) {
    for (const cell of list.cells) cell.segment = session.ordinal;
    if (list.before !== undefined) list.beforeSegment = session.ordinal;
    else if (base?.thread_id === thread && base.end_ordinal_exclusive === session.ordinal && session.ordinal > 0 &&
        Number.isSafeInteger(base.end_byte_offset) && base.end_byte_offset > 0) {
      list.beforeSegment = session.ordinal - 1;
      list.before = base.end_byte_offset;
    }
  }
  if (!sealed && followList && before === undefined) {
    list.cursor = await completeJournalPrefix(file, Math.max(0, end - listWatchWindow), end) ?? Math.max(0, end - listWatchWindow);
  }
  return list;
}
