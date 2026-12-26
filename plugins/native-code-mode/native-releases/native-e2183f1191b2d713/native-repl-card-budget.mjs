// Keep oversized text reports out of the App Server's serialized MCP preview.
// Full raw calls and non-text results continue through the stock transport.
import { createHash, randomBytes } from 'node:crypto';
import { attachReadPageView, outputLanguage } from './native-raw-view.mjs';
import { PAGED_ARCHIVE_LIFETIME } from './native-retained-output.mjs';

const cardBytes = 48 * 1024; // The App Server limits the serialized item to 64 KiB.
const previewBytes = 8 * 1024;
const previewLines = 80;
const pageBytes = 12 * 1024;
const linkedPageBytes = 40 * 1024; // JSON encoded once as base64 stays below the MCP item preview limit.
const visibleArchivePageBytes = 18 * 1024; // Leave room for a second layer of JSON escaping and widget metadata.
const reportPageFormats = ['report', 'raw', 'raw_view'];
const inlineDataBytes = 4 * 1024;
const cacheBytes = 32 * 1024 * 1024;
const cacheCount = 32;
const cacheMs = 60 * 60 * 1000;
const isText = block => block?.type === 'text' && typeof block.text === 'string';
const wireBytes = value => Buffer.byteLength(JSON.stringify(value));
const escapedBytes = value => wireBytes(value) - 2;
export function decodeOutputPage(data, offset, more) {
  // Byte ranges can start or end inside a valid UTF-8 character.
  let start = 0;
  if (offset) while (start < 3 && (data[start] & 0xc0) === 0x80) start++;
  try {
    return new TextDecoder('utf-8', {fatal:true}).decode(data.subarray(start), {stream:more});
  } catch {
    return undefined;
  }
}

const jsonResource = (name, title, payload) => ({
  type:'resource_link', name, title, mimeType:'application/json',
  uri:'data:application/json;base64,' + Buffer.from(payload, 'utf8').toString('base64'),
});
const lines = value => {
  let n = 0;
  for (let pos = 0; pos < value.length; n++) {
    const nl = value.indexOf('\n', pos);
    pos = nl < 0 ? value.length : nl + 1;
  }
  return n;
};
let localized;
export const formatCount = value => (localized ??= new Intl.NumberFormat('ru-RU')).format(value);

export function outputPageRange(start, end, total) {
  if (end > start) return formatCount(start + 1) + '–' + formatCount(end) + ' из ' + formatCount(total) + ' байт';
  return total ? 'конец · ' + formatCount(total) + ' байт' : '0 байт';
}

const canonical = value => Array.isArray(value)
  ? value.map(canonical)
  : value !== null && typeof value === 'object'
    ? Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]))
    : value;

// Only the App Server's request metadata determines who can recover output.
// Never accept a thread id, a permission profile or a scope in tool arguments.
export function reportScopeFailure(meta) {
  const state = meta?.['codex/sandbox-state'];
  const alternate = meta?.['codex/sandbox-state-meta'];
  const current = state ?? alternate;
  const executable = meta?.['codex/sandbox-launcher']?.codexExecutable;
  if (typeof meta?.threadId !== 'string' || !meta.threadId) return 'Не указан чат вызова.';
  if (typeof meta?.sessionId !== 'string' || !meta.sessionId) return 'Не указан сеанс вызова.';
  if (typeof executable !== 'string' || !executable) return 'Не передан путь к средству запуска Codex.';
  if (!current) return 'Не передана политика песочницы.';
  if (typeof current.sandboxCwd !== 'string' || !current.sandboxCwd) return 'Не указан рабочий каталог песочницы.';
  if (typeof current.permissionProfile?.type !== 'string') return 'Не указан тип профиля прав.';
  if (state && alternate && JSON.stringify(canonical(state)) !== JSON.stringify(canonical(alternate)))
    return 'Переданы две несовпадающие политики песочницы.';
}

export function reportScope(meta) {
  if (reportScopeFailure(meta)) return;
  const current = meta['codex/sandbox-state'] ?? meta['codex/sandbox-state-meta'];
  const launcher = meta['codex/sandbox-launcher'];
  return createHash('sha256').update(JSON.stringify(canonical({
    thread: meta.threadId, session: meta.sessionId, state: current, launcher
  }))).digest('hex');
}

export function languageSessionScope(meta, exactScope) {
  const state = meta['codex/sandbox-state'] ?? meta['codex/sandbox-state-meta'];
  const profile = state.permissionProfile;
  const fileSystem = profile.file_system;
  if (profile.type !== 'managed' || fileSystem?.type !== 'restricted' || !Array.isArray(fileSystem.entries))
    return exactScope;

  // Desktop can repeat the same literal grant within a run of ordinary write grants.
  // Preserve order across every other rule and give the launcher the original policy.
  const writes = new Set();
  const entries = fileSystem.entries.filter(entry => {
    if (entry?.access !== 'write' || Object.keys(entry).length !== 2 || entry.path?.type !== 'path' ||
        typeof entry.path.path !== 'string' || Object.keys(entry.path).length !== 2) {
      writes.clear();
      return true;
    }
    if (writes.has(entry.path.path)) return false;
    writes.add(entry.path.path);
    return true;
  });
  if (entries.length === fileSystem.entries.length) return exactScope;

  const sessionState = {...state, permissionProfile:{...profile, file_system:{...fileSystem, entries}}};
  return reportScope({...meta, 'codex/sandbox-state':sessionState, 'codex/sandbox-state-meta':undefined});
}

export const pagePreviewField = {
  type: 'boolean',
  description: 'Include a text preview in the tool result. By default it has up to three lines on the first page and one on later pages. Set false to skip the text preview in the result; the app can still show a short preview.',
};

export function outputPagePreview(text, more = false, maxLines = 3, startsWithinLine = false) {
  const rows = text.replace(/\r\n?/g, '\n')
    .replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, '')
    .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, '�').split('\n');
  // Byte and character offsets stay exact; only the visible excerpt selects whole lines.
  const completeFrom = startsWithinLine ? 1 : 0;
  const completeUntil = rows.length - (more ? 1 : 0);
  const complete = rows.findIndex((row, index) => index >= completeFrom && index < completeUntil && row.trim());
  const first = complete >= 0 ? complete : rows.findIndex(row => row.trim());
  if (first < 0) return 'В этом фрагменте нет видимого текста.';
  let end = complete >= 0 ? completeUntil : first + 1;
  while (end > first + 1 && !rows[end - 1].trim()) end--;
  const shown = rows.slice(first, Math.min(first + maxLines, end)).map((row, index) => {
    const skippedStart = complete < 0 && index === 0 && first === 0 && startsWithinLine;
    const points = [...((skippedStart ? '…' : '') + row.trimEnd())];
    return points.length > 100 ? points.slice(0, 99).join('') + '…' : points.join('');
  });
  if ((more || end > first + maxLines) && !shown.at(-1).endsWith('…')) {
    shown[shown.length - 1] = [...shown.at(-1)].slice(0, 99).join('') + '…';
  }
  return shown.join('\n');
}

// Match the property order and escaping of the original JSON archive.
function archivedFieldOffset(object, name) {
  const entries = Object.entries(object);
  const preceding = JSON.stringify(Object.fromEntries(entries.slice(0, entries.findIndex(([key]) => key === name))));
  return Buffer.byteLength(preceding) - 1 + (preceding === '{}' ? 0 : 1) + wireBytes(name) + 1;
}

function* archivedTextFragments(result) {
  const blocks = result.content;
  if (!Array.isArray(blocks)) return;
  const visible = block => {
    const audience = block?.annotations?.audience;
    return isText(block) && (audience === undefined || (Array.isArray(audience) && audience.includes('user')));
  };
  const last = blocks.findLastIndex(visible);
  if (last < 0) return;
  let blockOffset = archivedFieldOffset(result, 'content') + 1;
  for (let index = 0; index <= last; index++) {
    const block = blocks[index];
    if (visible(block)) {
      const textOffset = blockOffset + archivedFieldOffset(block, 'text') + 1;
      let start = textOffset;
      for (let cursor = 0; cursor < block.text.length;) {
        let next = Math.min(cursor + 512, block.text.length);
        if (next < block.text.length && /[\uD800-\uDBFF]/.test(block.text[next - 1]) &&
            /[\uDC00-\uDFFF]/.test(block.text[next])) next++;
        const text = block.text.slice(cursor, next);
        const end = start + escapedBytes(text);
        yield {index, start, end, text, startsWithinLine: cursor > 0 && !/[\r\n]/.test(block.text[cursor - 1])};
        start = end;
        cursor = next;
      }
      if (index < last) blockOffset += wireBytes({...block,text:''}) + (start - textOffset) + 1;
    } else {
      const data = block?.data;
      const base64 = typeof data === 'string' && !/[^A-Za-z0-9+/=]/.test(data);
      blockOffset += (base64 ? wireBytes({...block,data:''}) + data.length : wireBytes(block)) + 1;
    }
  }
}

function clipArchivedFragment(fragment, start, end) {
  if (fragment.start >= start && fragment.end <= end) return fragment;
  let text = '';
  let startsWithinLine = fragment.startsWithinLine;
  let offset = fragment.start;
  let first = start;
  for (const point of fragment.text) {
    const next = offset + escapedBytes(point);
    if (next > end) break;
    if (offset >= start) {
      if (!text) first = offset;
      text += point;
    }
    else startsWithinLine = !/[\r\n]/.test(point);
    offset = next;
  }
  return {...fragment, text, startsWithinLine, start:first, end:offset};
}

function archivedPagePreview(result) {
  const fragments = archivedTextFragments(result);
  let current = fragments.next().value;
  return (start, end, part) => {
    while (current && current.end <= start) current = fragments.next().value;
    let excerpt = '';
    let fromIndex;
    let startsWithinLine = false;
    while (current && current.start < end && excerpt.length < 1024) {
      if (fromIndex !== undefined && current.index !== fromIndex) break;
      const piece = clipArchivedFragment(current, start, end);
      if (!excerpt && piece.text.trim()) {
        fromIndex = piece.index;
        startsWithinLine = piece.startsWithinLine;
      }
      if (fromIndex !== undefined) excerpt += piece.text;
      if (current.end > end) break;
      current = fragments.next().value;
    }
    if (excerpt.trim()) return outputPagePreview(excerpt, current?.index === fromIndex, part === 1 ? 3 : 1, startsWithinLine);
  };
}

function archivedPageSpans(result, limit = 48) {
  const fragments = archivedTextFragments(result);
  let current = fragments.next().value;
  return (start, end) => {
    const spans = [];
    while (current && current.end <= start) current = fragments.next().value;
    while (current && current.start < end) {
      const piece = clipArchivedFragment(current, start, end);
      if (piece.text) {
        const from = piece.start - start;
        const to = piece.end - start;
        const previous = spans.at(-1);
        if (previous?.[1] === from) previous[1] = to;
        else if (spans.length < limit) spans.push([from, to]);
        else break; // Keep optional metadata bounded for output with many tiny blocks.
      }
      if (current.end > end) break;
      current = fragments.next().value;
    }
    return spans;
  };
}

function archivedStringExcerpt(bytes, [spanStart, spanEnd], start, end) {
  let from = Math.max(start, spanStart);
  let to = Math.min(end, spanEnd, from + 4096);
  if (from >= to) return;
  while (to > from && (bytes[to] & 0xc0) === 0x80) to--;
  let startsWithinLine = from > spanStart;
  // The span starts at a complete JSON token. Find escape boundaries at
  // the requested cursor and don't interpret escaped backslashes twice.
  for (let slash = bytes.indexOf(92, spanStart); slash >= 0 && slash < to;) {
    const letter = bytes[slash + 1];
    const after = slash + (letter === 117 ? 6 : 2);
    if (slash < from && after >= from) {
      from = after;
      startsWithinLine = letter !== 110 && letter !== 114;
    }
    if (after > to) to = slash;
    else slash = bytes.indexOf(92, after);
  }
  if (from >= to) return;
  try {
    const text = JSON.parse('"' + bytes.toString('utf8', from, to) + '"');
    if (text.trim()) return {text, more:to < spanEnd, startsWithinLine};
  } catch { /* An incomplete span cannot supply a reliable preview. */ }
}

function indexLegacyArchive(read, offset, end) {
  const archive = read();
  if (!archive) return {};
  try {
    const source = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(archive.bytes);
    const result = JSON.parse(source);
    // The span calculations use the byte offsets of canonical JSON.stringify output.
    if (JSON.stringify(result) !== source) return {};
    const maxSpans = 2048;
    const nextSpans = archivedPageSpans(result, maxSpans + 1);
    const index = new Map();
    let remaining = maxSpans;
    for (const [part, start] of archive.offsets.entries()) {
      const spans = nextSpans(start, archive.offsets[part + 1] ?? archive.bytes.length);
      remaining -= spans.length;
      if (remaining < 0) return {excerpt:archivedPagePreview(result)(offset, end, offset ? 2 : 1)};
      index.set(start, spans);
    }
    return {index};
  } catch { return {}; }
}

function visibleArchiveExcerpt({bytes, spans, pageOffset, offset, end, complete, preview, legacy}, legacyIndexes) {
  if (!spans) {
    if (complete) {
      // Older single-page archives have no span index.
      try { return archivedPagePreview(JSON.parse(bytes.toString('utf8')))(offset, end, offset ? 2 : 1); }
      catch { return undefined; }
    }
    if (preview || !legacy) return preview;
    let index = legacyIndexes.get(legacy.key);
    if (!index) {
      const restored = indexLegacyArchive(legacy.read, offset, end);
      if (!restored.index) return restored.excerpt;
      index = restored.index;
      if (legacyIndexes.size >= 4) legacyIndexes.delete(legacyIndexes.keys().next().value);
      legacyIndexes.set(legacy.key, index);
    }
    spans = index.get(pageOffset) ?? [];
  }
  for (const span of spans) {
    const excerpt = archivedStringExcerpt(bytes, span, offset - pageOffset, end - pageOffset);
    if (excerpt) return outputPagePreview(excerpt.text, excerpt.more, offset ? 1 : 3, excerpt.startsWithinLine);
  }
}

export const reportReadTool = {
  name: 'js_read_report',
  title: 'Прочитать исходные данные',
  description: 'Read the original text of a shortened Native JS report, without running the code again. In Code Mode pass delivery: "link" to keep each page in a data link with a short text preview. Set preview: false for internal loops. Find the resource_link content block, split its data:application/json;base64 URI at the first comma, then decode Base64 as UTF-8 and parse {text,block,blocks,offset,next_offset}. Continue from next_offset until null, starting at block 0, and process the result in JavaScript. Omit delivery for legacy clients that read content[0].text and structuredContent. A native-js-report-reference.json link gives the report_id. For format native-result-json-v1, join all text pages in cursor order and parse the single JSON object to recover original content (including media), metadata and error flags. Offsets are opaque cursors. Reading requires the original chat, session and sandbox scope. Paged archives can be read for up to 24 hours. Short retained copies can be read for up to one hour.',
  annotations: { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false },
  inputSchema: {
    type: 'object',
    properties: {
      title: { type: 'string', description: 'Short visible title naming the task and the part being read, e.g. Расчёт · часть 2.' },
      report_id: { type: 'string', description: 'The complete report-… ID from native-js-report-reference.json or the end of a shortened Node.js report. Use exec_output for the UUID in native-job.json.' },
      block: { type: 'integer', minimum: 0, description: 'Original text block index, zero-based. Defaults to 0.' },
      offset: { type: 'integer', minimum: 0, description: 'Offset returned as next_offset by the previous read. Defaults to 0.' },
      preview: pagePreviewField,
      output_format: { type: 'string', enum: reportPageFormats, description: 'Report keeps the standard activity row. Raw omits the text preview by default. Raw View opens the page in the Native widget.' },
      delivery: { type: 'string', enum: ['link'], description: 'Inline data link for Code Mode. The desktop card displays the title and a preview by default; JavaScript receives the original text and pagination in the data URI. Omit for the legacy response.' }
    },
    required: ['report_id'],
    additionalProperties: false
  }
};

export const hasWideReportLine = text => /^[^\r\n]{401}/m.test(text);

const bracketedLogHeading = /^\[(?!(?:true|false|null)[ \t]*\])(?:\p{L}[\p{L}\p{N}_. -]*(?::[ \t]+[^\[\]\r\n"'\x60{}]+)?|\d+\/\d+)\](?:[ \t]*\r?$|[ \t]+\S)/u;
export const hasBracketedLogHeading = text => bracketedLogHeading.test(text.split('\n', 1)[0]);

export function isPlainReportLog(text) {
  const prefix = text.slice(0, 4096).trimStart();
  return prefix.includes('\n') &&
    (!/^[\[{<]/.test(prefix) || hasBracketedLogHeading(prefix)) &&
    outputLanguage(prefix) === 'text';
}

export function reportTailPreview(text) {
  const end = text.trimEnd().length;
  const start = Math.max(0, end - 4800);
  let suffix = text.slice(start, end);
  if (start > 0 && !/[\r\n]/.test(text[start - 1])) {
    const firstBreak = /\r\n?|\n/.exec(suffix);
    if (!firstBreak) return '';
    suffix = suffix.slice(firstBreak.index + firstBreak[0].length);
  }
  const rows = suffix.split(/\r\n?|\n/).filter(row => row.trim());
  return rows.length ? outputPagePreview(rows.slice(-2).join('\n'), false, 2) : '';
}

export function stderrTailPreview(text, bytes = 500) {
  const lines = text.trimEnd().split(/\r\n?|\n/);
  const reason = lines.findLastIndex(line => /^\s*(?:error|[\w.$]*(?:Error|Exception))(?: \[[\w.-]+\])?:\s+\S/.test(line));
  const lastLines = lines.slice(Math.max(lines.length - 2, reason));
  if (reason >= 0 && reason < lines.length - 2) lastLines.unshift(lines[reason]);
  const sample = lastLines.join('\n');
  const preview = previewLiteralText(sample, bytes, 3).text;
  return reason >= 0 || preview === sample ? preview : previewLiteralText(lines.at(-1), bytes, 1).text;
}

export function previewReportText(text, bytes = previewBytes, count = previewLines) {
  let pos = 0, kept = 0, used = 0, fence;
  let beforeFence;
  while (pos < text.length && kept < count) {
    const nl = text.indexOf('\n', pos);
    const end = nl === -1 ? text.length : nl + 1;
    if (end - pos > bytes - used) break;
    const line = text.slice(pos, end);
    const lineBytes = escapedBytes(line);
    if (used + lineBytes > bytes) break;

    const mark = /^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)/.exec(line);
    if (mark) {
      if (!fence) {
        fence = mark[1];
        beforeFence = {pos, kept, used};
      } else if (mark[1][0] === fence[0] && mark[1].length >= fence.length && !mark[2].trim()) {
        fence = undefined;
      }
    } else if (!fence && /^ {0,3}(?:\{\s*(?:["}]|$)|\[\s*(?:[\[{"\]0-9-]|true|false|null|$))/.test(line.trimEnd())) {
      // Never present a fragment of an unformatted JSON object as a preview.
      break;
    }
    pos = end;
    used += lineBytes;
    kept++;
  }
  if (fence) ({pos, kept, used} = beforeFence);
  let shown = text.slice(0, pos).replace(/\r?\n$/, '');
  if (pos < text.length) {
    // Do not leave a bullet or a heading whose indented children were omitted.
    const rows = shown ? shown.split('\n') : [];
    while (rows.length) {
      const last = rows.at(-1);
      if (!/^[ \t]*$|^\s*(?:[-*+]|\d+\.)\s*$|^\s*(?:[-*+]|\d+\.)\s+[^\r\n]+:\s*$/.test(last)) break;
      rows.pop();
    }
    if (rows.length === 1 && /^ *\|.+\| *$/.test(rows[0]) && /^ *\| *:?-{3,}/.test(text.slice(pos))) rows.pop();
    if (rows.length === 2 && /^ *\|.+\| *$/.test(rows[0]) && /^ *\| *:?-{3,}/.test(rows[1]) && /^ *\|/.test(text.slice(pos))) rows.length = 0;
    kept -= (shown ? shown.split('\n').length : 0) - rows.length;
    shown = rows.join('\n');
  }
  return {text: shown, kept, used};
}

// A literal preview keeps the start of the output even when the first
// line does not fit. The exact bytes remain available through the receipt.
export function previewLiteralText(text, bytes = previewBytes, count = previewLines) {
  if (count < 1 || bytes < 1) return {text:'',kept:0,used:0};
  let pos = 0, kept = 0, used = 0;
  while (pos < text.length && kept < count) {
    const newline = text.indexOf('\n', pos);
    const end = newline < 0 ? text.length : newline + 1;
    if (end - pos > bytes - used) break;
    const cost = escapedBytes(text.slice(pos,end));
    if (cost > bytes - used) break;
    pos = end;
    used += cost;
    kept++;
  }
  if (!pos && text.length) {
    let low = 0, high = Math.min(text.length, bytes);
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if (escapedBytes(text.slice(0, middle)) <= bytes) low = middle;
      else high = middle - 1;
    }
    pos = atCodePoint(text, low) ? low : low - 1;
    used = escapedBytes(text.slice(0,pos));
  }
  return {text:text.slice(0,pos),kept,used};
}

function failure(text) {
  return { content: [{ type:'text', text }], isError: true };
}

function atCodePoint(text, offset) {
  const n = text.charCodeAt(offset);
  return n < 0xdc00 || n > 0xdfff || offset === 0 || !(text.charCodeAt(offset - 1) >= 0xd800 && text.charCodeAt(offset - 1) <= 0xdbff);
}

function escapedPageEnd(text, offset, limit) {
  let low = offset;
  let high = Math.min(text.length, offset + limit);
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (escapedBytes(text.slice(offset, middle)) <= limit) low = middle;
    else high = middle - 1;
  }
  return atCodePoint(text, low) ? low : low - 1;
}

export function reportCards(formatCompletePage = text => text, retained) {
  const saved = new Map();
  const legacyIndexes = new Map();
  const cardGrants = new WeakMap();
  let bytesInCache = 0;

  function forget(id) {
    const entry = saved.get(id);
    if (!entry) return;
    bytesInCache -= entry.bytes;
    saved.delete(id);
  }

  function expire() {
    const now = Date.now();
    for (const [id, entry] of saved) if (entry.expires <= now) forget(id);
  }

  function cache(id, texts, scope, title, expires) {
    if (!scope || !Array.isArray(texts) || !texts.length || !texts.every(text => typeof text === 'string') ||
        typeof title !== 'string' || !(expires > Date.now())) return false;
    const sizes = texts.map(text => Buffer.byteLength(text));
    const bytes = sizes.reduce((sum, size) => sum + size, 0);
    if (bytes > cacheBytes) return false;
    expire();
    while (saved.size >= cacheCount || bytesInCache + bytes > cacheBytes) forget(saved.keys().next().value);
    saved.set(id, { texts, bytes, scope, title, positions:new Map(), legacyPositions:new Map(), sizes, hashes:new Map(), expires });
    bytesInCache += bytes;
    return true;
  }

  function remember(id, texts, scope, title) {
    const caption = typeof title === 'string' && title.trim()
      ? title.trim().replace(/\s+/g, ' ').slice(0, 100) : 'Результат Native JS';
    const expires = Date.now() + cacheMs;
    if (retained && !retained.put('report', scope, id, expires, {texts, title:caption})) return false;
    return cache(id, texts, scope, caption, expires);
  }

  function archive(result, scope, title, preview, viewerThread, rawView) {
    if (!retained?.putArchive || !scope) return;
    const id = 'report-' + randomBytes(16).toString('hex');
    const caption = typeof title === 'string' && title.trim() ? title.trim().replace(/\s+/g,' ').slice(0,100) : 'Результат Native JS';
    const bytes = Buffer.from(JSON.stringify(result),'utf8');
    const viewer = typeof viewerThread === 'string' && /^[a-f0-9-]{36}$/i.test(viewerThread)
      ? {thread:viewerThread,key:randomBytes(24).toString('hex')} : undefined;
    const pagePreview = archivedPagePreview(result);
    const lifetime = rawView?.historyOnly || rawView?.original ? cacheMs : PAGED_ARCHIVE_LIFETIME;
    const expires = Date.now() + lifetime;
    const receipt = retained.putArchive(scope,id,expires,bytes,caption,preview,viewer,rawView,
      pagePreview, archivedPageSpans(result)) ||
      retained.putArchive(scope,id,expires,bytes,caption,preview,viewer,rawView, archivedPagePreview(result));
    if (!receipt) return;
    const imageCount = result.content?.filter(block => block?.type === 'image' &&
      /^image\/(?:png|jpeg|gif|webp)$/.test(block.mimeType) && typeof block.data === 'string').length;
    const imageOnly = imageCount > 0 && !result.isError && result.structuredContent === undefined &&
      result.content.filter(block => !isText(block) || block.text.trim()).length === imageCount;
    const payload = {report_id:id,block:0,offset:0,format:'native-result-json-v1',...receipt,
      ...(imageCount > 0 && {image_count:imageCount}), ...(imageOnly && {image_only:true})};
    const link = jsonResource('native-js-report-reference.json',
      'Полный вывод · ' + formatCount(receipt.bytes) + ' байт', JSON.stringify(payload));
    if (viewer) cardGrants.set(link, {report_id:id, key:viewer.key, expires, ...(rawView?.original && {original:true})});
    return link;
  }

  return {
    archive,
    archiveGrant: result => result?.content?.map(block => cardGrants.get(block)).find(Boolean),
    structured(value) {
      const original = JSON.stringify(value);
      if (original === undefined || Buffer.byteLength(original) > inlineDataBytes) return;
      return jsonResource('native-structured-output.json', 'Исходные данные', original);
    },
    originalText(result, display, scope, title, {original, viewerThread} = {}) {
      const texts = result.content.filter(isText).map(block => block.text);
      const bytes = texts.reduce((total, text) => total + Buffer.byteLength(text), 0);
      const visible = display.filter(block => isText(block) || block?.type === 'resource_link');
      const fits = link => wireBytes({...result, content:[...visible, link]}) <= cardBytes;
      if (bytes <= inlineDataBytes) {
        const payload = JSON.stringify({texts});
        if (Buffer.byteLength(payload) <= inlineDataBytes) {
          const link = jsonResource('native-js-original.json', 'Исходный вывод', payload);
          if (fits(link)) return link;
        }
      }
      if (!scope) return;

      // A regular Report can use the existing archive viewer for the original.
      // Leave room for the receipt and the widget metadata in the MCP item.
      if (original && typeof viewerThread === 'string' && /^[a-f0-9-]{36}$/i.test(viewerThread)
          && wireBytes({...result, content:visible}) <= cardBytes - 1500) {
        const link = archive(original, scope, title, undefined, viewerThread, {historyOnly:true,original:true});
        if (link) return link;
      }

      const id = 'report-' + randomBytes(16).toString('hex');
      const label = 'Исходный вывод · ' + formatCount(bytes) + ' байт';
      const link = jsonResource('native-js-original-reference.json', label,
        JSON.stringify({report_id:id, block:0, offset:0}));
      if (fits(link) && remember(id, texts, scope, title)) return link;
    },
    compact(result, blocks, full, addSource, scope, title, getStructuredPreview, {literal = false, original = result, lineLimit = previewLines, viewerThread} = {}) {
      if (!scope) return full;
      const textWireBytes = content => wireBytes({...result, content:content.filter(isText)});
      // Keep short failures verbatim. Archive the entire original result for a long failure.
      if (result.isError === true && !literal) return textWireBytes(full) <= cardBytes ? full : undefined;

      // Stock REPL includes a duration on successful plain-text calls.
      // Keep it through previews; unknown metadata may carry machine data.
      const metadata = result._meta;
      const stockTiming = metadata && Object.keys(metadata).length === 1 &&
        Number.isFinite(metadata['codex/nodeReplExecutionDurationMs']);
      if (result.structuredContent !== undefined || (metadata !== undefined && !stockTiming) ||
          result.content.some(b => isText(b) && Object.keys(b).some(k => k !== 'type' && k !== 'text'))) return full;
      const projections = new WeakMap();
      if (textWireBytes(full) <= cardBytes) {
        for (const block of blocks) {
          if (!isText(block) || !hasWideReportLine(block.text)) continue;
          const view = getStructuredPreview?.(block);
          if (view !== undefined && view !== block.text && !hasWideReportLine(view)) projections.set(block, view);
        }
        if (!blocks.some(block => projections.has(block))) return full;
      }

      const originals = result.content.filter(isText).map(block => block.text);
      const hasOtherBlocks = original.content.some(block => !isText(block));
      if (!originals.length || (!hasOtherBlocks && originals.reduce((sum, text) => sum + Buffer.byteLength(text), 0) > cacheBytes)) return full;

      const id = 'report-' + randomBytes(16).toString('hex');
      const total = blocks.reduce((sum, b) => sum + (isText(b) ? lines(b.text) : 0), 0);
      const note = (kept, textReference) => [
        kept > 0 ? 'Показано ' + formatCount(kept) + ' из ' + formatCount(total) + ' строк.' : '',
        textReference ? (hasOtherBlocks ? 'Полный текст: ' : 'Полный вывод: ') + String.fromCharCode(96) + id + String.fromCharCode(96) + '.' : '',
      ].filter(Boolean).join(' ');
      const blank = blocks.map(b => isText(b) ? {...b, text: ''} : b);
      const minimalLayout = textReference => {
        const minimalNote = note(0, textReference);
        return literal || !minimalNote ? addSource(blank, minimalNote)
          : addSource([...blank, {type:'text',text:minimalNote}]);
      };
      const minimal = textWireBytes(minimalLayout(!hasOtherBlocks));
      // Keep source, errors and metadata; independently bound the text shown
      // alongside media without counting or modifying the media bytes.
      if (minimal > cardBytes) return full;

      let remainingBytes = Math.min(previewBytes, Math.max(0, cardBytes - minimal - 120));
      let remainingLines = lineLimit;
      let summarized = false;
      const shortened = blocks.map(b => {
        if (!isText(b)) return b;
        const projected = projections.get(b) ?? getStructuredPreview?.(b);
        let piece = (literal ? previewLiteralText : previewReportText)(projected ?? b.text, remainingBytes, remainingLines);
        if (!literal && projected === undefined && remainingLines >= 5 && piece.kept &&
            piece.text.length < b.text.trimEnd().length && isPlainReportLog(b.text)) {
          const head = previewReportText(b.text, Math.min(remainingBytes, 1200), Math.min(4, remainingLines - 2));
          const end = reportTailPreview(b.text);
          if (head.text && end && !head.text.includes(end)) {
            const text = head.text + '\n\n…\n\n' + end;
            const used = escapedBytes(text);
            if (used <= remainingBytes) {
              piece = {text, used, kept:head.kept + lines(end)};
              summarized = true;
            }
          }
        }
        if (!literal && !piece.text && remainingLines > 0 && remainingBytes > 120 &&
            hasWideReportLine(b.text) && !/^\s*[\[{\x60~]/.test(b.text)) {
          const first = previewLiteralText(b.text, Math.min(remainingBytes, 640), 1).text;
          if (first.trim()) {
            const excerpt = outputPagePreview(first, true);
            const used = escapedBytes(excerpt);
            if (used <= remainingBytes) { piece = {text:excerpt,kept:1,used}; summarized = true; }
          }
        }
        if (projected !== undefined && piece.kept > 0) summarized = true;
        remainingBytes -= piece.used;
        remainingLines -= piece.kept;
        return {...b, text:piece.text};
      });
      const body = shortened.filter(b => !isText(b) || b.text || Object.keys(b).some(k => k !== 'type' && k !== 'text'));
      const preview = shortened.find(block => isText(block) && block.text)?.text;
      const preferArchive = literal || hasOtherBlocks || viewerThread;
      const archiveReport = () => archive(
        original, scope, title, preview ? outputPagePreview(preview) : undefined, viewerThread,
      );
      let link = preferArchive ? archiveReport() : undefined;
      if (!link && !remember(id, originals, scope, title)) {
        // Keep a compact Report when the short-output store is full.
        if (preferArchive) return;
        link = archiveReport();
        if (!link) return;
      }

      const notice = note(summarized ? 0 : lineLimit - remainingLines, !link);
      if (!literal && notice) {
        const tail = body.findLast(b => isText(b) && Object.keys(b).every(k => k === 'type' || k === 'text'));
        if (tail) tail.text += '\n\n' + notice;
        else body.unshift({type:'text',text:notice});
      }
      let compact = addSource(body, literal ? notice : undefined);
      if (textWireBytes(compact) > cardBytes) {
        compact = minimalLayout(!link);
        if (textWireBytes(compact) > cardBytes) return;
      }
      if (link) compact.push(link);
      return compact;
    },

    read(args, scope, codeModePage = false, exactScope) {
      const linked = args?.delivery === 'link';
      if (args?.delivery !== undefined && !linked) return failure('Неизвестный способ чтения исходного текста.');
      if (args?.preview !== undefined && typeof args.preview !== 'boolean') return failure('Для предпросмотра укажите true или false.');
      const outputFormat = args?.output_format ?? 'report';
      if (!reportPageFormats.includes(outputFormat)) return failure('Неизвестный формат чтения исходного отчёта.');
      const rawView = outputFormat === 'raw_view';
      const showPreview = args?.preview ?? (outputFormat !== 'raw');
      const requestedTitle = typeof args?.title === 'string' && args.title.trim()
        ? args.title.trim().replace(/\s+/g, ' ').slice(0, 100) : null;
      const id = args?.report_id;
      const block = args?.block ?? 0;
      const offset = args?.offset ?? 0;
      if (typeof id !== 'string' || !/^report-[a-f0-9]{32}$/.test(id)) {
        return failure('Укажите номер отчёта Node.js с префиксом «report-». Для чтения по UUID запуска используйте exec_output.');
      }
      if (!Number.isSafeInteger(block) || block < 0 || !Number.isSafeInteger(offset) || offset < 0) {
        return failure('Укажите корректную позицию чтения исходного отчёта.');
      }
      expire();
      if (!scope) return failure('Codex не подтвердил доступ к исходному выводу.');
      const scopes = exactScope && exactScope !== scope ? [scope, exactScope] : [scope];
      let entry = saved.get(id);
      if (!entry) {
        for (const owner of scopes) {
          const restored = retained?.get('report', owner, id);
          if (restored && cache(id, restored.metadata.texts, owner, restored.metadata.title, restored.expires)) {
            entry = saved.get(id);
            break;
          }
        }
      }

      if (!entry && block === 0) {
        // Keep every archived link intact in saved activity, including pages
        // that do not open a widget.
        const machineRead = linked && args.preview === false && !rawView;
        const windowBytes = outputFormat === 'raw' || machineRead ? linkedPageBytes : visibleArchivePageBytes;
        const describe = (showPreview || rawView) ? page => visibleArchiveExcerpt(page, legacyIndexes) : undefined;
        let archive, archiveOwner;
        for (const owner of scopes) {
          archive = retained?.getArchive?.(owner, id, offset, windowBytes, describe);
          if (archive) {
            archiveOwner = owner;
            break;
          }
        }
        if (archive) {
          const {title,part,total,textFormat,sha256} = archive;
          let {next_offset,text} = archive;
          if (escapedBytes(text) > linkedPageBytes) {
            text = text.slice(0, escapedPageEnd(text, 0, linkedPageBytes));
            next_offset = offset + Buffer.byteLength(text);
          }
          const end = next_offset ?? total;
          const range = outputPageRange(offset, end, total);
          const caption = part ? title + ' · часть ' + part : title;
          const label = caption + ' · ' + range;
          const data = {block:0,blocks:1,offset,next_offset,format:textFormat,total,sha256,text};
          const excerpt = archive.previewAt?.(end);
          const preview = excerpt ? range + '\n\n' + excerpt : range;
          const result = {content:[{
            type:'resource_link', name:'native-js-report-page.json',
            title: requestedTitle ? requestedTitle + ' · ' + range : label,
            description: label, mimeType:'application/json',
            uri:'data:application/json;base64,' + Buffer.from(JSON.stringify(data),'utf8').toString('base64')
          }, ...(showPreview ? [{type:'text',text:preview}] : [])],isError:false};
          if (!rawView) {
            if (codeModePage) {
              result._meta = {'native-execution/page':{range, previewOnly:true,
                ...(showPreview && excerpt && {excerpt})}};
            }
            return result;
          }
          attachReadPageView(result, requestedTitle ?? caption, range, excerpt);
          const grant = result._meta && retained.getArchiveGrant?.(archiveOwner,id);
          if (grant) {
            result._meta['native-execution/page'].original = {report_id:id,bytes:total,sha256};
            result._meta['native-execution/archive'] = grant;
          }
          return result;
        }
      }
      if (!entry || !scopes.includes(entry.scope)) return failure('Полный вывод недоступен: отчёт отсутствует, срок хранения истёк или профиль вызова изменился.');
      const text = entry.texts[block];
      if (text === undefined || offset > text.length || !atCodePoint(text, offset)) {
        return failure('Указанная позиция выходит за границы исходного текста.');
      }

      const pageLimit = linked ? linkedPageBytes : pageBytes;
      const end = escapedPageEnd(text, offset, pageLimit);
      const page = {block, blocks:entry.texts.length, offset, next_offset:end < text.length ? end : null};
      const original = text.slice(offset, end);
      if (!entry.hashes.has(block)) {
        entry.hashes.set(block, createHash('sha256').update(text, 'utf16le').digest('hex'));
      }
      const _meta = {'native-execution/report-integrity':{total:text.length, sha256:entry.hashes.get(block)}};
      const plainResult = !linked ? {content:[{type:'text',text:original}],structuredContent:page,isError:false,_meta} : null;

      const positionCache = linked ? entry.positions : entry.legacyPositions;
      let positions = positionCache.get(block);
      if (!positions) { positions = new Map([[0, {part:1, startBytes:0}]]); positionCache.set(block, positions); }
      const position = positions.get(offset);
      const part = position?.part;
      const startBytes = position?.startBytes ?? Buffer.byteLength(text.slice(0, offset));
      const lengthBytes = Buffer.byteLength(original);
      if (end < text.length) positions.set(end, {part:part ? part + 1 : undefined, startBytes:startBytes + lengthBytes});
      if (plainResult && !rawView) return plainResult;

      const range = outputPageRange(startBytes, startBytes + lengthBytes, entry.sizes[block]);
      const blockLabel = entry.texts.length > 1 ? ' · блок ' + (block + 1) + ' из ' + entry.texts.length : '';
      const pageTitle = entry.title + blockLabel + ' · ' + (part ? 'часть ' + part : 'фрагмент');
      const viewTitle = requestedTitle ? requestedTitle + blockLabel : pageTitle;
      const generatedLabel = pageTitle + ' · ' + range;
      let excerpt;
      if (rawView || showPreview) {
        const shown = offset === 0 && end === text.length ? formatCompletePage(original) : original;
        excerpt = original
          ? outputPagePreview(shown, end < text.length, args?.preview === true || offset === 0 ? 3 : 1, offset > 0 && !/[\r\n]/.test(text[offset - 1]))
          : offset ? 'На этой позиции вывод закончился.' : 'Сохранённый вывод пуст.';
      }
      if (plainResult) return attachReadPageView(plainResult, viewTitle, range, excerpt);
      const label = requestedTitle ? requestedTitle + blockLabel + ' · ' + range : generatedLabel;
      const encoded = Buffer.from(JSON.stringify({...page,text:original}), 'utf8').toString('base64');
      const content = [{
        type:'resource_link',
        name:'native-js-report-page.json',
        title:label,
        ...(requestedTitle ? {description:generatedLabel} : {}),
        mimeType:'application/json',
        uri:'data:application/json;base64,' + encoded
      }];
      if (showPreview) {
        const paged = lengthBytes && (offset > 0 || page.next_offset !== null);
        content.push({type:'text', text:paged ? range + '\n\n' + excerpt : excerpt});
      }
      const result = {content,isError:false,_meta};
      return rawView ? attachReadPageView(result, viewTitle, range, excerpt) : result;
    }
  };
}
