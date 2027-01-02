import {processCallKey,renderObservedNodeProcesses} from "./native-node-process-observer.mjs";
import {requestMarker} from "./native-node-receipt-wire.mjs";
import { addInlineLanguageOptions, inlineServerInstructions, nativeDisplayTitle } from './native-inline-routing.mjs';
import {describeTransfer} from './native-shared-values.mjs';
import {sessionField} from './native-inline-routing.mjs';
import {codeModeResultMetadata, requestCodeModeParent} from './native-code-mode-parent.mjs';
// MCP presentation for local Native execution.
import { Transform } from 'node:stream';
import { stripVTControlCharacters } from 'node:util';
import { ARCHIVE_MAX_BYTES } from './native-retained-output.mjs';
import { formatCount, hasBracketedLogHeading, hasWideReportLine, isPlainReportLog, languageSessionScope, outputPagePreview, previewLiteralText, previewReportText, reportCards, reportReadTool, reportScope, reportTailPreview } from './native-repl-card-budget.mjs';
import { attachNodeOutputView, attachReportView, attachRawResultView, attachRawView, codeBlock, reportCodeBlock, descriptiveTitle, historyResultBytes, inlineImageBytes, mediaBlock,
  layoutSource, markupOutputLanguage, nodeDiagnostic, outputLanguage, rawCardByteLimit, readableOutputByteLimit, rawViewResourceList, rawViewUri } from './native-raw-view.mjs';

export {codeBlock};

const outputFormat = 'output_format';
const nodeControlTitles = new Map([
  ['js_reset', 'Сбросить сеанс Node.js'],
  ['js_add_node_module_dir', 'Добавить каталог модулей Node.js'],
]);
const hasId = id => typeof id === 'string' || typeof id === 'number';
const maxReplyBytes = 15 * 1024 * 1024; // Keep below the installed App Server's 16 MiB line limit.
const maxLineBytes = ARCHIVE_MAX_BYTES + 4096;
const wireBytes = value => Buffer.byteLength(JSON.stringify(value));

const archiveReadTool = {
  name:'native_view_archive',
  description:'Read a page of the original output shown in a Native card.',
  inputSchema:{type:'object',properties:{
    report_id:{type:'string',pattern:'^report-[a-f0-9]{32}$'},
    job_id:{type:'string',format:'uuid'},
    stream:{enum:['stdout','stderr']},
    key:{type:'string',pattern:'^[a-f0-9]{48}$'},
    offset:{type:'integer',minimum:0},
    workbench:{const:true},sort:{type:'string',maxLength:160},desc:{type:'boolean'},count:{type:'integer',minimum:1,maximum:100},
  },required:['key','offset'],oneOf:[
    {required:['report_id'],not:{anyOf:[{required:['job_id']},{required:['stream']}]}},
    {required:['job_id','stream'],not:{required:['report_id']}},
    {required:['workbench'],not:{anyOf:[{required:['job_id']},{required:['report_id']},{required:['stream']}]}},
  ],additionalProperties:false},
  annotations:{readOnlyHint:true,openWorldHint:false},
  _meta:{ui:{resourceUri:rawViewUri,visibility:['app']}},
};

async function readArchiveCard(params, retained, readJobCard) {
  const args = params.arguments ?? {};
  const thread = params._meta?.threadId;
  const {report_id,job_id,stream,key,offset} = args;
  const page = report_id !== undefined && job_id === undefined && stream === undefined
    ? retained?.getArchiveForCard(thread,key,report_id,offset)
    : report_id === undefined && job_id !== undefined ? await readJobCard?.(thread,args) : undefined;
  if (!page) return {isError:true,content:[{type:'text',text:'Архив недоступен или срок хранения истёк.'}]};
  if (job_id !== undefined) return {content:[],_meta:{'native-execution/archive-page':page}};
  const {next_offset,total,sha256,text,view} = page;
  return {content:[],_meta:{'native-execution/archive-page':{report_id,offset,next_offset,total,sha256,text,view}}};
}

// Render only complete JSON documents. Keep a conservative rendering budget;
// on overflow the entire original text is retained.
const maxJsonTextChars = 1024 * 1024;
const maxJsonDepth = 40;

class JsonNumber {
  constructor(source) { this.source = source; }
}

const reportLineBreaks = text => text.replace(/\r\n?/g, '\n');

function isScalar(value) {
  return value === null || typeof value !== 'object' || value instanceof JsonNumber;
}

function isRecord(value) {
  return !isScalar(value) && !Array.isArray(value);
}

function displayScalar(value) {
  if (value instanceof JsonNumber) return value.source;
  if (typeof value !== 'string') return String(value);
  const quote = !value || value.trim() !== value || /[\x00-\x1f\x7f]/.test(value) ||
    /^(?:true|false|null|\{\}|\[\]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)$/.test(value);
  return quote ? JSON.stringify(value) : value;
}

function reportList(root, limit) {
  const lines = [];
  let length = 0;
  const add = line => {
    length += line.length + (lines.length ? 1 : 0);
    if (length > limit) return false;
    lines.push(line);
    return true;
  };

  // App's generic MCP card renders text literally. Use readable labels and
  // indentation rather than Markdown tables or escaped file paths.
  const visit = (value, indent, label, index) => {
    const marker = index === undefined || isScalar(value) ? '-' : (index + 1) + '.';
    const item = indent + marker;
    const lead = label === undefined ? item : item + ' ' + displayScalar(label) + ':';
    const inner = indent + ' '.repeat(marker.length + 1);
    if (typeof value === 'string' && /[\r\n]/.test(value)) {
      return add(lead) && reportLineBreaks(value).split('\n').every(line =>
        add(line ? inner + (/[\x00-\x08\x0b-\x1f\x7f]/.test(line) ? JSON.stringify(line) : line) : ''));
    }
    if (isScalar(value)) return add(lead + ' ' + displayScalar(value));
    if (index !== undefined && isRecord(value)) {
      const cells = Object.entries(value);
      if (cells.length > 1 && cells.length <= 6 && cells.every(([, cell]) =>
        isScalar(cell) && (typeof cell !== 'string' || !/[\r\n\t]/.test(cell)))) {
        const row = cells.map(([key, cell]) => displayScalar(key) + ': ' + displayScalar(cell)).join(' · ');
        if (row.length <= 96) return add(lead + ' ' + row);
      }
    }

    const array = Array.isArray(value);
    const entries = Object.entries(value);
    if (!entries.length) return add(lead + ' ' + (array ? '[]' : '{}'));
    return add(lead) && entries.every(([key, child], i) =>
      visit(child, inner, array ? undefined : key, array ? i : undefined));
  };
  const array = Array.isArray(root);
  const entries = Object.entries(root);
  if (!entries.length) return array ? '[]' : '{}';
  return entries.every(([key, value], i) =>
    visit(value, '', array ? undefined : key, array ? i : undefined)) ? lines.join('\n') : undefined;
}

const isJsonSpace = char => char === ' ' || char === '\t' || char === '\r' || char === '\n';
const skipJsonSpace = (text, start) => {
  while (isJsonSpace(text[start])) start++;
  return start;
};

// Read one complete candidate. JSON.parse below still decides validity.
function jsonDocumentAt(text, start, budget) {
  let depth = 0, keys = 0;
  for (let end = start; end < text.length; end++) {
    if (--budget.left < 0) throw new RangeError();
    const char = text[end];
    if (char === '"') {
      for (end++; end < text.length && text[end] !== '"'; end++) {
        if (--budget.left < 0) throw new RangeError();
        if (text[end] === '\\') end++;
      }
      if (text[skipJsonSpace(text, end + 1)] === ':') keys++;
    } else if (char === '{' || char === '[') {
      if (++depth > maxJsonDepth) throw new RangeError();
    } else if (char === '}' || char === ']') {
      if (--depth === 0) return { text: text.slice(start, end + 1), keys, end: end + 1 };
    }
  }
  throw new SyntaxError();
}

const isJsonStart = char => char === '{' || char === '[';

function parseDocument(document) {
  let keys = 0;
  const value = JSON.parse(document.text, (_key, item, context) => {
    if (typeof item === 'number') {
      if (!context?.source) throw new Error('Cannot preserve the original numeric literal');
      return new JsonNumber(context.source);
    }
    if (isRecord(item)) keys += Object.keys(item).length;
    return item;
  });
  if (keys !== document.keys) throw new SyntaxError();
  return value;
}

function renderReportValue(value, limit, compact) {
  const shown = reportList(value, limit);
  return compact && (shown === undefined || hasWideReportLine(shown)) ? compactDocument(value) ?? shown : shown;
}

// A compact view of one complete, bounded document. The caller must keep
// the original reachable before replacing any visible text.
export const structuredPreviewMaxBytes = 256 * 1024;
const previewSize = (n, unit) => '… (' + formatCount(n) + ' ' + unit + ')';

function previewValue(value, depth = 0) {
  if (typeof value === 'string') {
    if (value.length <= 220 && value.split(/\r\n?|\n/, 6).length <= 5) return value;
    const {text} = previewLiteralText(reportLineBreaks(value), 220, 5);
    const prefix = text.trimEnd();
    const size = previewSize(value.length, 'знаков');
    if (!prefix) return size;
    return prefix + (prefix.includes('\n') ? '\n' : ' ') + size;
  }
  if (isScalar(value)) return value;
  const list = Array.isArray(value);
  const entries = Object.entries(value);
  if (depth >= 2 && entries.length) return previewSize(entries.length, list ? 'элементов' : 'полей');
  const limit = depth === 0 ? 6 : 3;
  const kept = entries.slice(0, limit).map(([key, item]) => [
    key, previewValue(item, depth + 1)
  ]);
  if (entries.length > kept.length) {
    let key = '…';
    while (Object.hasOwn(value, key)) key += '…';
    kept.push([key, previewSize(entries.length - kept.length, list ? 'элементов' : 'полей')]);
  }
  return list ? kept.map(([, item]) => item) : Object.fromEntries(kept);
}

function compactDocument(input) {
  const list = Array.isArray(input);
  const entries = Object.entries(input);
  for (const keep of list ? [6, 3, 1] : [16, 8, 3]) {
    const prefix = entries.slice(0, keep).map(([key, value]) => [key, previewValue(value)]);
    const view = list ? prefix.map(([, value]) => value) : Object.fromEntries(prefix);
    const shown = reportList(view, 6 * 1024);
    if (shown === undefined) continue;
    const rest = entries.length - prefix.length;
    return shown + (rest ? '\n\nЕщё ' + formatCount(rest) + (list ? ' элементов.' : ' полей.') : '');
  }
}

export function structuredReportPreview(text) {
  if (typeof text !== 'string' || text.length > structuredPreviewMaxBytes ||
      Buffer.byteLength(text) > structuredPreviewMaxBytes) return;
  try {
    const start = skipJsonSpace(text, 0);
    if (!isJsonStart(text[start])) return;
    const doc = jsonDocumentAt(text, start, {left: text.length});
    if (skipJsonSpace(text, doc.end) !== text.length) return;
    return compactDocument(parseDocument(doc));
  } catch { /* An invalid or ambiguous JSON document stays in the normal path. */ }
}

const inspectArrayOmission = /\.\.\. ([1-9]\d{0,14}) more items?/u;
const inspectStringOmission = /\.\.\. ([1-9]\d{0,14}) more characters?/u;
const inspectCollapsed = /\[(?:Array|Object|(?:Weak)?Map|(?:Weak)?Set|Promise|WeakRef|(?:Shared)?ArrayBuffer|DataView|(?:Int|Uint|Float|BigInt|BigUint)\d+(?:Clamped)?Array)\]/;
const inspectDate = /(?:\d{4}|[+-]\d{6})-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z|Invalid Date/;
const inspectErrorTrace = /((?:Error|(?:Eval|Range|Reference|Syntax|Type|URI|Aggregate)Error)(?: \[[A-Z][A-Z\d_]*\])?(?:: [^\r\n]*)?)(?:\n[ \t]+at [^\r\n]+)+/y;
const inspectToken = new RegExp([
  inspectCollapsed,
  inspectDate,
  /[{}\[\],:+]/,
  inspectArrayOmission,
  inspectStringOmission,
  /"(?:\\[^\r\n]|[^"\\\x00-\x1f])*"/,
  /'(?:\\[^\r\n]|[^'\\\x00-\x1f])*'/,
  /`(?:\\[^\r\n]|[^`\\\x00-\x1f])*`/,
  /-Infinity(?![$\u200c\u200d\p{ID_Continue}])|-?(?:\d+n|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/u,
  /[$_\p{ID_Start}][$\u200c\u200d\p{ID_Continue}]*/u,
].map(part => part.source).join('|'), 'uy');
const inspectIdentifier = /^[$_\p{ID_Start}][$\u200c\u200d\p{ID_Continue}]*$/u;
const inspectQuote = /^["'`]/;
const inspectEscapes = new Map([
  ['\\', '\\'], ['"', '"'], ["'", "'"], ['`', '`'],
  ['b', '\b'], ['f', '\f'], ['n', '\n'], ['r', '\r'], ['t', '\t'], ['v', '\v'],
]);

function decodeInspectedString(token) {
  return token.slice(1, -1).replace(/\\(?:x([\da-f]{2})|u([\da-f]{4})|([^\r\n]))/gi,
    (_match, byte, codeUnit, escape) => {
      if (byte || codeUnit) return String.fromCharCode(parseInt(byte ?? codeUnit, 16));
      if (!inspectEscapes.has(escape)) throw new SyntaxError();
      return inspectEscapes.get(escape);
    });
}

function readInspectedDocuments(text, start, budget) {
  // The stock Node REPL writes util.inspect text. Recognize only its literal data syntax.
  let end = start;
  const pattern = new RegExp(inspectToken);
  const tracePattern = new RegExp(inspectErrorTrace);
  let distinguished = false;
  let next;
  const peek = () => {
    if (!next) {
      pattern.lastIndex = skipJsonSpace(text, end);
      const match = pattern.exec(text);
      if (match) {
        budget.left -= pattern.lastIndex - end;
        if (budget.left < 0) throw new RangeError();
        next = {token: match[0], end: pattern.lastIndex};
      }
    }
    return next?.token;
  };
  const take = expected => {
    const token = peek();
    if (token === undefined || (expected !== undefined && token !== expected)) throw new SyntaxError();
    end = next.end;
    next = undefined;
    return token;
  };
  const readString = token => {
    if (!inspectQuote.test(token)) throw new SyntaxError();
    distinguished ||= token[0] !== '"';
    return decodeInspectedString(token);
  };
  const readValue = depth => {
    const error = depth > 0 && readError(depth);
    if (error) return error;
    const token = take();
    if (depth > 0 && token[0] === '[' && token.length > 1) {
      // The REPL already omitted this subtree before returning its text.
      distinguished = true;
      return '… ' + token + ' (сокращено при печати)';
    }
    if (isJsonStart(token)) {
      if (depth >= maxJsonDepth) throw new RangeError();
      const array = token === '[';
      const close = array ? ']' : '}';
      const result = array ? [] : Object.create(null);
      if (peek() !== close) {
        do {
          if (array) {
            const nextToken = peek();
            const omission = nextToken?.startsWith('... ') && inspectArrayOmission.exec(nextToken);
            if (omission) {
              take();
              distinguished = true;
              result.push('… Пропущено при печати массива в Node.js — ' + omission[1]);
              break;
            }
            result.push(readValue(depth + 1));
          } else {
            const label = take();
            const bare = inspectIdentifier.test(label);
            distinguished ||= bare;
            const key = bare ? label : readString(label);
            if (Object.hasOwn(result, key)) throw new SyntaxError();
            take(':');
            result[key] = readValue(depth + 1);
          }
          if (peek() !== ',') break;
          take(',');
        } while (true);
      }
      take(close);
      return result;
    }
    if (inspectQuote.test(token)) {
      const segments = [readString(token)];
      while (peek() === '+') {
        take('+');
        distinguished = true;
        segments.push(readString(take()));
      }
      const value = segments.join('');
      const omission = text.startsWith('...', end) && inspectStringOmission.exec(peek() ?? '');
      if (!omission) return value;
      take();
      distinguished = true;
      const printed = reportLineBreaks(value);
      const preview = previewLiteralText(printed, 120, 2).text;
      const count = formatCount(Number(omission[1]));
      return [preview.trimEnd(), preview.length < printed.length ? '…' : '',
        'Пропущено знаков при печати Node.js — ' + count + '.'].filter(Boolean).join('\n');
    }
    if (inspectDate.test(token)) {
      if (token !== 'Invalid Date') {
        const date = new Date(token);
        if (!Number.isFinite(date.getTime()) || date.toISOString() !== token) throw new SyntaxError();
      }
      distinguished = true;
      return token;
    }
    if (token === 'null') return null;
    if (token === 'true' || token === 'false') return token === 'true';
    if (/^(?:undefined|NaN|-?Infinity|-?\d+n)$/.test(token)) distinguished = true;
    else if (!/^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(token)) throw new SyntaxError();
    return new JsonNumber(token);
  };

  function readError(depth) {
    const offset = skipJsonSpace(text, end);
    tracePattern.lastIndex = offset;
    const trace = tracePattern.exec(text);
    if (!trace) return;
    if (depth >= maxJsonDepth) throw new RangeError();

    // An inspected error may end with its enumerable properties or an outer
    // comma on the last stack frame. Leave those tokens for the data parser.
    const hasProperties = trace[0].endsWith(' {');
    const suffixLength = hasProperties ? 2 : Number(trace[0].endsWith(','));
    const traceEnd = tracePattern.lastIndex - suffixLength;
    budget.left -= traceEnd - (next?.end ?? end);
    if (budget.left < 0) throw new RangeError();
    const message = trace[1];
    const frames = text.slice(offset + message.length + 1, traceEnd).replace(/^[ \t]+(?=at )/gm, '');
    end = traceEnd;
    next = undefined;
    distinguished = true;
    const value = { Сообщение: message, Стек: frames };
    if (hasProperties) value.Свойства = readValue(depth);
    return value;
  }

  try {
    const values = [];
    // Stock Node REPL can concatenate adjacent writes into one MCP text block.
    let candidate;
    do {
      values.push(readValue(0));
      candidate = skipJsonSpace(text, end);
    } while (isJsonStart(text[candidate]) && !text.slice(end, candidate).includes('\n'));
    if (distinguished) return {end, values};
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
  }
}

function readJsonDocuments(text, start, budget) {
  try {
    const values = [];
    let candidate = start, end;
    do {
      const document = jsonDocumentAt(text, candidate, budget);
      values.push(parseDocument(document));
      end = document.end;
      candidate = skipJsonSpace(text, end);
    } while (isJsonStart(text[candidate]) && !text.slice(end, candidate).includes('\n'));
    return {end, values};
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
  }
}

const powershellDiagnosticHeader = /^\uFEFF?#< CLIXML(?:\r\n?|\n)/m;
export const hasPowerShellDiagnostic = text => powershellDiagnosticHeader.test(text);

// Redirected child stderr can arrive between a parent's CLIXML header and its
// own envelope. Preserve the text between envelopes in the same stream order.
// A bounded preview may end mid-record. The original stream remains pageable.
export function powershellDiagnosticText(text, inlineSource, partial = false) {
  if (text.length > structuredPreviewMaxBytes) return;
  const document = reportLineBreaks(text);
  const header = powershellDiagnosticHeader.exec(document);
  if (!header) return;
  const opener = /<Objs Version="[\d.]+" xmlns="http:\/\/schemas\.microsoft\.com\/powershell\/2004\/04">/g;
  const headers = /^[ \t]*\uFEFF?#< CLIXML\n/gm;
  const closeTag = '</Objs>';
  let cursor = header.index + header[0].length;
  let prefix = document.slice(0, header.index);
  const parts = [];
  const append = text => {
    const part = text.trimEnd();
    if (part) parts.push(part);
  };
  opener.lastIndex = cursor;
  let open = opener.exec(document);
  if (!open) return;
  while (open) {
    const plain = document.slice(cursor, open.index)
      .replace(headers, '')
      .replace(/^\n/, '');
    append(prefix + plain);
    prefix = '';
    const start = opener.lastIndex;
    const end = document.indexOf(closeTag, start);
    const closed = end !== -1;
    if (!closed && !partial) return;
    const records = document.slice(start, closed ? end : undefined);
    const diagnostics = powershellEnvelopeText(records, inlineSource, closed);
    if (diagnostics === undefined) return;
    append(diagnostics);
    if (!closed) return parts.join('\n');
    cursor = end + closeTag.length;
    opener.lastIndex = cursor;
    open = opener.exec(document);
  }
  append(document.slice(cursor).replace(/^\n/, ''));
  return parts.join('\n');
}

// Complete error records can be decoded independently of the rest of stderr.
// This also works on an excerpt that starts in the middle of an envelope.
export function powershellErrorExcerpt(records, inlineSource) {
  let lastError;
  for (const [group] of records.matchAll(/(?:<S S="Error">[^<]*<\/S>\s*)+/gi)) {
    const error = powershellEnvelopeText(group, inlineSource, true)?.trim();
    if (error) lastError = error;
  }
  return lastError;
}

function powershellEnvelopeText(records, inlineSource, closed) {
  const line = /<S S="(Error|Warning|Verbose|Debug|Information)">([^<]*)/iy;
  const progress = /<Obj S="progress" RefId="\d+">(?:(?!<\/?Obj\b|<S\b)[\s\S])*<\/Obj>/y;
  const space = /\s*/y;
  const entities = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };
  const labels = { warning: 'Предупреждение: ', verbose: 'Подробно: ', debug: 'Отладка: ' };

  const decode = input => input.replace(/&([^&;\s]+);|&/g, (_ref, name) => {
    if (Object.hasOwn(entities, name)) return entities[name];
    if (/^#(?:x[\da-f]+|\d+)$/i.test(name ?? '')) {
      return String.fromCodePoint(name[1].toLowerCase() === 'x'
        ? parseInt(name.slice(2), 16) : Number(name.slice(1)));
    }
    throw new SyntaxError('Invalid XML entity');
  }).replace(/_x([\da-f]{4})_/gi, (_escape, hex) => String.fromCharCode(parseInt(hex, 16)));
  const rows = [];
  const echo = inlineSource === undefined ? null : '\n' + reportLineBreaks(inlineSource).trimEnd() + ' : ';
  let errors = [];
  const flushErrors = () => {
    if (!errors.length) return;
    // EncodedCommand can repeat the complete submitted script before the
    // diagnostic. Remove only that exact echo, leaving the error and its context.
    const joined = '\n' + errors.join('\n');
    rows.push((echo ? joined.replaceAll(echo, '\n') : joined).slice(1));
    errors = [];
  };
  try {
    for (let at = 0; at < records.length;) {
      space.lastIndex = at;
      space.exec(records);
      at = space.lastIndex;
      if (at === records.length) break;
      line.lastIndex = progress.lastIndex = at;
      const row = line.exec(records);
      if (!row) {
        const event = progress.exec(records);
        if (!event && !closed) break;
        const record = event && /<PR N="Record">([\s\S]*)<\/PR>/.exec(event[0])?.[1];
        const activity = record && /<AV>([^<]*)<\/AV>/.exec(record)?.[1];
        const status = record && /<SD>([^<]*)<\/SD>/.exec(record)?.[1];
        if (activity === undefined || status === undefined || !record) return;
        const name = decode(activity);
        const message = decode(status).trim();
        const percent = /<PC>(\d{1,3})<\/PC>/.exec(record)?.[1];
        if (/[\x00-\x1f\x7f]/.test(name + message)) return;
        if (name !== 'Подготовка модулей к первому использованию.' && name !== 'Preparing modules for first use.') {
          flushErrors();
          rows.push(name + (message ? ': ' + message : '') + (percent !== undefined ? ' (' + percent + '%)' : ''));
        }
        at = progress.lastIndex;
        continue;
      }
      const type = row[1].toLowerCase();
      const recordEnd = line.lastIndex;
      const closedRecord = records.startsWith('</S>', recordEnd);
      if (!closedRecord && (closed || !'</S>'.startsWith(records.slice(recordEnd)))) return;
      const value = closedRecord ? row[2] : row[2].replace(/(?:&[^&;\s]*|_x[\da-f]{0,4})$/i, '');
      const view = reportLineBreaks(decode(value)).replace(/\n$/, '');
      if (/[\x00-\x08\x0b-\x1f\x7f]/.test(view)) return;
      if (type === 'error') errors.push(view);
      else {
        flushErrors();
        if (view) rows.push((labels[type] ?? '') + view);
      }
      at = closedRecord ? recordEnd + '</S>'.length : records.length;
    }
    flushErrors();
    return rows.join('\n');
  } catch { return; }
}

// A report may contain ordinary text, JSON, and literals printed by Node.js.
// Keep Markdown code blocks and incomplete documents unchanged.
export function formatResultText(text, allowEnvelope = true, compact = false, language) {
  text = reportLineBreaks(stripVTControlCharacters(text));
  if (text.length > maxJsonTextChars || nodeDiagnostic(text)) return text;
  // A complete program printed as output uses the same source renderer as
  // the call. Never interpret explicit text, terminal positions or raw data.
  if (!compact && text.length <= 49152 && (language || /[;=,{}]/u.test(text) || /\n[ \t]+\S/u.test(text))) {
    const lang = !language || language==='auto' ? outputLanguage(text) : language;
    if (/^(?:javascript|typescript|js|ts|bun|node(?:\.?js)?|python|py|powershell|ps1|pwsh|sql|c|cpp|cs|csharp|rust|matlab|octave|jl|julia|r|lua|wat|wasm)$/iu.test(lang)) {
      return layoutSource(text,lang).text;
    }
  }

  // A program may JSON-encode one multiline message rather than writing its
  // lines. Only decode a complete string; never replace literal \n in paths,
  // terminal output or code snippets.
  const trimmed = text.trim();
  if (trimmed[0] === '"' && /\\[nr]/.test(trimmed)) {
    try {
      const message = JSON.parse(trimmed);
      if (typeof message === 'string' && /[\r\n]/.test(message) &&
          !/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(message)) return reportLineBreaks(message);
    } catch {}
  }

  // Callers occasionally serialize the whole MCP result. Only unwrap a
  // text-only envelope with no separate data, errors, or annotations.
  if (allowEnvelope && /^\s*\{/.test(text) && text.includes('"content"') && text.includes('"isError"')) {
    try {
      const envelope = JSON.parse(text);
      if (typeof envelope?.isError === 'boolean' && !envelope.isError &&
          Object.keys(envelope).every(key => key === 'content' || key === 'isError') &&
          Array.isArray(envelope.content) && envelope.content.length &&
          envelope.content.every(block => block?.type === 'text' && typeof block.text === 'string' &&
            Object.keys(block).every(key => key === 'type' || key === 'text'))) {
        return envelope.content.map(block => formatResultText(block.text, false)).join('\n\n');
      }
    } catch {}
  }

  try {
    let remaining = Math.max(8 * 1024, text.length * 2);
    const budget = { left: text.length * 3 };
    const allowInspect = text.length <= structuredPreviewMaxBytes && Buffer.byteLength(text) <= structuredPreviewMaxBytes;
    const parts = [];
    let copyFrom = 0, lineStart = 0, fence;
    while (lineStart < text.length) {
      const newline = text.indexOf('\n', lineStart);
      const lineEnd = newline < 0 ? text.length : newline;
      const line = text.slice(lineStart, lineEnd);
      const fenceMatch = /^ {0,3}(\x60{3,}|~{3,})(.*)$/.exec(line);
      if (fenceMatch) {
        const [, run, rest] = fenceMatch;
        if (!fence) fence = run;
        else if (run[0] === fence[0] && run.length >= fence.length && !rest.trim()) fence = undefined;
      }
      let start = lineStart;
      let caption = false;
      if (!fence && !fenceMatch && !/^(?: {4}|\t)/.test(line)) {
        start += /^ {0,3}/.exec(line)[0].length;
        if (!isJsonStart(text[start])) {
          // An opening bracket may end the caption line, with the first
          // key or item on the next line. The parser still checks the whole document.
          const glued = /^(\p{L}|[\p{L}\p{N}][^{}\[\]\x60=<>\r\n]{0,159}?[\p{L}\p{N}:])(?=\{\s*(?:["'\x60]|[$_\p{ID_Start}][$\u200c\u200d\p{ID_Continue}]*\s*:)|\[\s*[{'\x60]|(?:\{|\[)[ \t]*$)/u.exec(line);
          if (glued) {
            start = lineStart + glued[1].length;
            caption = true;
          }
        }
        if (isJsonStart(text[start])) {
          const nextToken = skipJsonSpace(text, start + 1);
          // Skip ordinary Markdown links and prose such as [Вид].
          const canStart = text[start] === '{'
            ? /^["}]$/.test(text[nextToken] ?? '')
            : /^(?:[\[{"\]0-9-]|true|false|null)/.test(text.slice(nextToken, nextToken + 5));
          const json = canStart ? readJsonDocuments(text, start, budget) : undefined;
          const inspected = !json && allowInspect ? readInspectedDocuments(text, start, budget) : undefined;
          const documents = json ?? inspected;
          if (!documents && canStart) {
            // Progress and timestamps can begin with a bracketed number. A
            // closed label followed by log text leaves later records independent.
            const label = /^\[[^\[\]{}"'\x60]+\][ \t]+\S/.test(text.slice(start, lineEnd));
            if (!label) return text;
          }
          if (documents) {
            const {end, values} = documents;
            const after = text.indexOf('\n', end);
            const tail = text.slice(end, after < 0 ? text.length : after);
            // The REPL can append a plain-text write directly after a complete document.
            const gluedTail = /^[\p{L}\p{N}]/u.test(tail);
            if (gluedTail || /^[ \t\r]*$/.test(tail)) {
              const prefix = text.slice(copyFrom, caption ? start : lineStart);
              if (prefix) parts.push(prefix.replace(/[ \t]*(?:\r?\n[ \t]*)*$/, ''));
              for (const value of values) {
                const view = renderReportValue(value, remaining, compact);
                if (view === undefined) return text;
                parts.push(view);
                remaining -= view.length + 2;
                if (remaining < 0) return text;
              }
              lineStart = after < 0 ? text.length : after + 1;
              copyFrom = gluedTail ? end : lineStart;
              continue;
            }
          }
        }
      }
      lineStart = lineEnd + 1;
    }
    if (!parts.length) {
      return text;
    }
    if (copyFrom < text.length) parts.push(text.slice(copyFrom).replace(/^(?:[ \t]*\r?\n)+/, ''));
    return parts.filter(part => part.length).join('\n\n');
  } catch { return text; }
}

// Use only with a retained original. The view can abbreviate a large JSON
// document within the text, while preserving the captions and following lines.
export function reportTextPreview(text) {
  if (typeof text !== 'string' || text.length > structuredPreviewMaxBytes ||
      Buffer.byteLength(text) > structuredPreviewMaxBytes) return;
  const structured = structuredReportPreview(text);
  if (structured !== undefined) return structured;
  const result = formatResultText(text, false, true);
  if (result !== reportLineBreaks(text)) return result;
}

export const nativeOutputFormat = {
  type: 'string',
  enum: ['report', 'raw', 'raw_view'],
  description: 'Omit for profile default (initially report). raw_view separates code and literal output. For analysis use raw. Node REPL keeps content (js_read_report for archives). Otherwise use structuredContent.stdout or stderr (text or base64). If absent, call js with job_id, stream and title.',
};

export const resultLanguageField = {
  type: 'string', maxLength: 24, pattern: '^[a-zA-Z0-9][a-zA-Z0-9_+-]{0,23}$',
  description: 'Optional output language in raw_view, e.g. json, diff, xml, python or text. Omit to detect the format.',
};

const plainText = block => block?.type === 'text' && typeof block.text === 'string';
const unannotatedText = block => plainText(block) && Object.keys(block).every(key => key === 'type' || key === 'text');

function hasJsonlOutput(result) {
  if (result.isError || result.structuredContent !== undefined || !Array.isArray(result.content)) return false;
  const texts = result.content.filter(block => plainText(block) && block.text);
  if (texts.length !== 1 || !unannotatedText(texts[0])) return false;
  const {text} = texts[0];
  return text.length <= 2 * 1024 * 1024 && /^\s*[\[{]/.test(text) &&
    text.includes('\n') && outputLanguage(text) === 'jsonl';
}

function nodeCallTitle(title, receipt) {
  const description = descriptiveTitle(title);
  if (description) return description;
  const record = receipt?.records[0];
  if (receipt?.records.length === 1 && !receipt.omitted) {
    const program = record.executable.replace(/\.exe$/i, '').toLowerCase();
    if (program === 'rg') return 'Поиск по файлам через ' + record.executable;
    if (['git', 'python', 'node', 'bun', 'pwsh', 'powershell'].includes(program))
      return 'Запустить ' + record.executable + ' из Node.js';
    return 'Запустить программу из Node.js';
  }
  return record ? 'Запустить программы из Node.js' : 'Выполнить JavaScript в Node.js';
}

function formatReport(result, request, cards, receipt, originalResult) {
  if (!Array.isArray(result?.content)) return false;
  const {code, scope, title, kind, resultLanguage, lineLimit} = request;
  const literal = kind === 'raw_view';
  const processes = literal ? '' : renderObservedNodeProcesses(receipt);
  const failed = result.isError === true;
  // The JS REPL has its own scope. Give the caller one actionable hint only
  // on the actual reference error. Never evaluate or forward nested code.
  const misplaced = kind === 'report' && failed && typeof code === 'string' &&
    result.content.some(b => unannotatedText(b) && /^(?:ReferenceError:\s*)?tools is not defined\s*$/u.test(b.text)) &&
    /\btools\s*\.\s*mcp__native_js__js\s*\(/u.test(code);
  const scopeHint = misplaced
    ? 'Вызовите tools.mcp__native_js__js во внешней ячейке Code Mode. Для поиска передайте title, op="help" и inputs.query. В code поместите только исходник выбранного языка.'
    : '';
  const jsonl = hasJsonlOutput(result);
  if (jsonl && scope && result.content.some(block => unannotatedText(block) &&
      (block.text.length > readableOutputByteLimit || hasWideReportLine(block.text)))) return 'archive';

  const blocks = [];
  const textSources = new WeakMap();
  let changedText = false;
  for (const block of result.content) {
    if (!unannotatedText(block)) {
      blocks.push(block);
      continue;
    }
    const shown = failed || literal || jsonl ? block.text : formatResultText(block.text,true,false,resultLanguage);
    const last = blocks.at(-1);
    const pair = [block.text, shown];
    if (unannotatedText(last)) {
      changedText = true;
      last.text = [last.text, shown].filter(Boolean).join('\n\n');
      textSources.get(last).push(pair);
    } else {
      changedText ||= shown !== block.text;
      const rendered = { ...block, text: shown };
      blocks.push(rendered);
      textSources.set(rendered, [pair]);
    }
  }
  const source = reportCodeBlock(code, 'javascript',literal);
  // The App can render structuredContent as an extra JSON panel.
  // Keep small fields inline. Larger ones use the same viewer as full output.
  const structure = cards.structured(result.structuredContent);
  if (result.structuredContent !== undefined && !structure) return 'archive';
  const structuredOnly = structure && blocks.every(b => unannotatedText(b) && b.text === '');
  if (structure) {
    if (structuredOnly) {
      const json = JSON.stringify(result.structuredContent, null, 4);
      const body = literal ? previewLiteralText(json, 4096, lineLimit).text
        : structuredReportPreview(json) ?? (json.length <= 4096 ? formatResultText(json) : '');
      if (body) blocks.push({type:'text', text:body});
    }
    delete result.structuredContent;
  }
  const empty = blocks.every(b => unannotatedText(b) && b.text === '');
  const missing = structure || !empty || processes ? '' : failed ? 'Вызов завершился ошибкой без текста.' : 'Нет вывода.';
  const completeHint = literal && structuredOnly ? 'json' : literal && blocks.filter(b => unannotatedText(b) && b.text).length === 1
    ? outputLanguage(blocks.find(b => unannotatedText(b) && b.text).text) : undefined;
  const addSource = (body, notice = '') => {
    const [first, ...rest] = literal
      ? body.map(block => unannotatedText(block) && block.text
        ? {...block,text:codeBlock(block.text, resultLanguage ?? completeHint ?? outputLanguage(block.text))}
        : block)
      : body;
    const append = (text, suffix) => text + (suffix ? '\n\n' + suffix : '');
    const visible = literal
      ? [
          {type:'text',text:source},
          ...(missing ? [{type:'text',text:failed ? missing : codeBlock(missing, 'text')}] : []),
          ...[first, ...rest].filter(block => block && (!unannotatedText(block) || block.text)),
        ]
      : unannotatedText(first)
        ? [{ ...first, text: append(source, first.text || missing) }, ...rest]
        : [{ type: 'text', text: append(source, missing) }, ...(first ? [first, ...rest] : [])];
    const details = [scopeHint, processes, notice].filter(Boolean).join('\n\n');
    if (details) {
      const last = visible.at(-1);
      if (!literal && unannotatedText(last)) last.text = append(last.text, details);
      else visible.push({type:'text',text:details});
    }
    if (structure) visible.push(structure);
    return visible;
  };
  const full = addSource(blocks);
  const summarize = block => {
    let changed = false;
    const pieces = textSources.get(block)?.map(([original, formatted]) => {
      const preview = reportTextPreview(original);
      if (preview !== undefined && preview !== formatted) {
        changed = true;
        return preview;
      }
      return formatted;
    });
    return changed ? pieces.filter(Boolean).join('\n\n') : undefined;
  };
  const view = cards.compact(result, blocks, full, addSource, scope, title, failed || literal || jsonl ? undefined : summarize,
    {literal, original:originalResult, lineLimit, viewerThread:request.thread});
  if (!failed && !literal && (!view || (changedText && view === full))) {
    const original = view && cards.originalText(result, view, scope, title,
      {original:originalResult, viewerThread:request.thread});
    if (original) view.splice(1, 0, original);
    else {
      // The full original is already in the response. A full retention
      // store need not disable formatting for a result that fits the card.
      const inline = {...result, content:addSource(result.content.map(block => ({...block})))};
      const parts = blocks.filter(unannotatedText).map(block => (!view && summarize(block)) || block.text);
      const readable = [...parts, processes].filter(Boolean).join('\n\n');
      const shown = attachReportView(inline, undefined, title, readable, !view);
      if (shown || view) {
        Object.assign(result, inline);
        return true;
      }
    }
  }
  if (!view) return 'archive';
  result.content = view;
  return true;
}


function responseHeadId(line, used = Math.min(1024,line.length)) {
  const match = /^\s*\{\s*"jsonrpc"\s*:\s*"2\.0"\s*,\s*"id"\s*:\s*("(?:\\.|[^"\\])*"|-?\d+)\s*,\s*"(?:result|error)"\s*:/.exec(line.toString('utf8',0,used));
  try { return match ? JSON.parse(match[1]) : undefined; } catch { return undefined; }
}

function oversizedHeadId(parts, part) {
  const prefix = Buffer.allocUnsafe(1024);
  let used = 0;
  for (const chunk of [...parts,part]) {
    const count = Math.min(chunk.length,prefix.length-used);
    chunk.copy(prefix,used,0,count);
    used += count;
    if (used === prefix.length) break;
  }
  return responseHeadId(prefix,used);
}
const wire = message => Buffer.from(JSON.stringify(message)+'\n');

export function wireNativeReply(message, parent, originalWire, retainParent, viewOrder) {
  const currentMeta = message.result?._meta;
  if (viewOrder && currentMeta?.ui?.resourceUri === rawViewUri) {
    const linked = parent ? codeModeResultMetadata(currentMeta, parent) : currentMeta;
    const result = {...message.result, _meta:{...linked, 'native-execution/view-order':viewOrder}};
    const encoded = wire({...message, result});
    // Older saved results have a 64 KiB limit. Optional UI state must not cross it.
    if (encoded.length <= historyResultBytes) return encoded;
  }
  if (!parent || !message.result) return originalWire ?? wire(message);
  const result = {...message.result, _meta:codeModeResultMetadata(message.result._meta,parent)};
  const linked = wire({...message,result});
  if (linked.length > historyResultBytes) retainParent?.();
  // The ASCII parent and its metadata key use at most this many extra bytes.
  const additionalBytes = parent.length + 64;
  if (linked.length <= historyResultBytes ||
      (linked.length <= maxReplyBytes && linked.length > historyResultBytes + additionalBytes)) return linked;
  const original = originalWire ?? wire(message);
  return linked.length <= maxReplyBytes && original.length > historyResultBytes ? linked : original;
}

export function readableRawText(text, preferredFormat = 'report') {
  const inputLimit = 24 * 1024;
  if (preferredFormat !== 'report' || typeof text !== 'string' || text.length > inputLimit ||
      Buffer.byteLength(text) > inputLimit) return;

  // Keep compact single-field receipts. Short tables and records with several
  // fields still benefit from the same report as longer data.
  if (text.length <= 160 && !/[\r\n]/.test(text) && text.trimStart()[0] === '{') {
    try {
      const document = jsonDocumentAt(text, skipJsonSpace(text, 0), {left:text.length});
      if (skipJsonSpace(text, document.end) === text.length) {
        const fields = Object.values(parseDocument(document));
        if (fields.length <= 1 && fields.every(field => isScalar(field) &&
            (typeof field !== 'string' || !/[\r\n]/.test(field)))) return;
      }
    } catch { /* Try the ordinary report for non-JSON output. */ }
  }

  const shown = formatResultText(text, false);
  if (shown !== reportLineBreaks(text) && Buffer.byteLength(shown) <= readableOutputByteLimit) return shown;
}

function formattedRawPreview(text, bytes, lineLimit) {
  if (bytes <= readableOutputByteLimit || bytes > structuredPreviewMaxBytes) return;
  const shown = reportTextPreview(text);
  if (shown === undefined) return;
  const {text:output} = previewReportText(shown, readableOutputByteLimit, lineLimit);
  if (output.trim()) return {output, formatted:true};
}

export function rawReportPreview(text, lineLimit) {
  if (typeof text !== 'string') return;
  const bytes = Buffer.byteLength(text);
  const formatted = formattedRawPreview(text, bytes, lineLimit);
  if (formatted) return formatted;
  if (bytes <= readableOutputByteLimit) return;
  const start = skipJsonSpace(text, 0);
  const firstLineEnd = text.indexOf('\n', start);
  if (firstLineEnd < 0) return;
  // Keep unknown structured output literal, but allow complete headings such as [Section: A].
  if (isJsonStart(text[start]) && !hasBracketedLogHeading(text.slice(start, firstLineEnd))) return;
  const {text:output} = previewLiteralText(text, readableOutputByteLimit, lineLimit);
  if (output.trim()) return {output};
}

function readableRawOutput(result) {
  const parts = [];
  let bytes = 0, changed = false;
  for (const block of result.content ?? []) {
    if (!unannotatedText(block)) continue;
    const shown = readableRawText(block.text);
    const text = shown ?? block.text;
    bytes += Buffer.byteLength(text) + (parts.length ? 2 : 0);
    if (bytes > readableOutputByteLimit) return;
    parts.push(text);
    changed ||= shown !== undefined;
  }
  if (changed) return parts.join('\n\n');
}

function visibleTextBlocks(result) {
  return (result.content ?? []).filter(block => plainText(block) && /\S/.test(block.text)
    && (!Array.isArray(block.annotations?.audience) || block.annotations.audience.includes('user')));
}

function archivedFailurePreview(result) {
  const blocks = visibleTextBlocks(result);
  if (!blocks.length) return '';
  const first = blocks[0].text;
  const prefix = first.slice(0, 4800).replace(/[\uD800-\uDBFF]$/, '');
  const previews = [outputPagePreview(prefix, prefix.length < first.length, 3)];
  const last = blocks.at(-1).text;
  if (blocks.length === 1 && last.length <= prefix.length && last.trimEnd().split(/\r?\n/).length <= 3) return previews[0];
  if (last !== first) {
    const outputStart = last.slice(0, 2048).replace(/[\uD800-\uDBFF]$/, '');
    previews.push(outputPagePreview(outputStart, outputStart.length < last.length, 2));
  }
  // Tracebacks and process diagnostics commonly end with the cause.
  const end = last.trimEnd().length;
  const start = Math.max(0, end - 4800);
  const suffix = last.slice(start, end).replace(/^[\uDC00-\uDFFF]/, '');
  const rows = suffix.split(/\r\n?|\n/).filter(row => row.trim());
  const startsWithinLine = start > 0 && !/[\r\n]/.test(last[start - 1]) && rows.length <= 2;
  const tail = outputPagePreview(rows.slice(-2).join('\n'), false, 2, startsWithinLine);
  if (tail && !previews.some(part => part.includes(tail))) previews.push(tail);
  return previews.filter(Boolean).join('\n\n');
}

function rawTextPreview(result, report, oversized, lineLimit) {
  if (!Array.isArray(result?.content)) return;
  const texts = result.content.filter(unannotatedText);
  if (!oversized) {
    // A complete document can exceed the readable budget before the wire limit.
    // Do not hide adjacent text blocks behind the preview of one document.
    if (!report || texts.length !== 1) return;
    return rawReportPreview(texts[0].text, lineLimit);
  }
  if (result.isError) {
    const output = archivedFailurePreview(result);
    return output ? {output} : undefined;
  }
  const text = texts.find(block => /\S/.test(block.text))?.text;
  if (!text) return;
  if (report) {
    const shown = readableRawText(text);
    if (shown) return {output:outputPagePreview(shown, false, 6), formatted:true};
    const formatted = formattedRawPreview(text, Buffer.byteLength(text), 6);
    if (formatted) return formatted;
  }
  const prefix = text.slice(0, 4800).replace(/[\uD800-\uDBFF]$/, '');
  return {output:outputPagePreview(prefix, text.length > prefix.length || texts.length > 1, 3)};
}

function sizedFailure(id, request, reason) {
  const source = request?.kind === 'report' || request?.kind === 'raw_view' ? reportCodeBlock(request.code,'javascript',request.kind==='raw_view') + '\n\n' : '';
  const envelope = {jsonrpc:'2.0', id, result:{isError:true,content:[{type:'text',text:source+reason}]}};
  const encoded = wireNativeReply(envelope, request?.parent);
  return encoded.length <= maxReplyBytes ? encoded
    : wireNativeReply({jsonrpc:'2.0',id,result:{isError:true,content:[{type:'text',text:reason}]}},request?.parent);
}

function archiveReply(message, request, original, cards, receipt) {
  const scope = request.kind === 'raw' ? reportScope(request.meta) : request.scope;
  if (!scope) return;
  const first = visibleTextBlocks(original)[0];
  const visible = request.kind === 'report' || request.kind === 'raw_view';
  const text = first?.text ?? (visible ? JSON.stringify(original.structuredContent) : '') ?? '';
  const prefix = text.slice(0,4800);
  const failure = original.isError ? archivedFailurePreview(original) : '';
  const jsonl = visible && hasJsonlOutput(original);
  const plainReport = request.kind === 'report' && isPlainReportLog(prefix);
  const structured = !plainReport && /^\s*[\[{]/.test(prefix);
  const readable = request.kind === 'report' && !original.isError && !jsonl ? reportTextPreview(text) : undefined;
  const formatted = readable !== undefined ? previewReportText(readable, readableOutputByteLimit, request.lineLimit).text : undefined;
  const head = !failure && !jsonl && prefix &&
    (formatted || (structured && structuredReportPreview(text)) || outputPagePreview(prefix, text.length > prefix.length, 3));
  const tail = plainReport && (request.lineLimit ?? 5) >= 5 && !formatted && head && text.length > prefix.length
    ? reportTailPreview(text) : '';
  let preview = tail && !head.includes(tail) ? head + '\n\n…\n\n' + tail : head;
  if (jsonl) {
    const records = text.trim().split(/\r?\n/).filter(line => line.trim());
    const selected = records.length > 3 ? [...records.slice(0, 2), '…', records.at(-1)] : records;
    preview = selected.map(line => outputPagePreview(line)).join('\n');
  }
  const excerpt = failure || (structured && !jsonl && preview ? outputPagePreview(preview) : preview);
  const codeAvailable = typeof request.code === 'string';
  const launch = codeAvailable ? renderObservedNodeProcesses(receipt, {plain:true}) : undefined;
  const sourceLanguage = request.resultLanguage ?? (jsonl ? 'jsonl' : visible && prefix !== text ? markupOutputLanguage(text) : undefined);
  const abbreviatedSource = visible && codeAvailable && wireBytes(request.code) > historyResultBytes / 2;
  const archived = abbreviatedSource ? {...original, source:{language:'javascript',text:request.code}} : original;
  const rawView = request.kind === 'raw' && codeAvailable
    ? {source:request.code,language:request.resultLanguage,launch,callId:request.meta?.callId} : undefined;
  const link = cards.archive(archived,scope,request.title,excerpt,codeAvailable ? request.thread : undefined,rawView);
  if (!link) return;
  if (abbreviatedSource) link.title = link.title.replace('Полный вывод', 'Полный код и вывод');
  const content = [];
  if (visible) {
    const source = abbreviatedSource
      ? request.code.slice(0, 2048).replace(/[\uD800-\uDBFF\r]$/, '')
        + '\n// … (полный код в приложении к отчёту)\n'
        + request.code.slice(-2048).replace(/^[\uDC00-\uDFFF\n]/, '')
      : request.code;
    const sourceBlock = reportCodeBlock(source,'javascript',request.kind==='raw_view');
    const literal = request.kind === 'raw_view';
    let shown = preview;
    if (failure) {
      shown = literal ? codeBlock(failure,request.resultLanguage ?? 'text') : failure;
    } else if (literal && prefix) {
      shown = codeBlock(jsonl ? preview : outputPagePreview(prefix,text.length>prefix.length,3),sourceLanguage ?? outputLanguage(prefix));
    } else if (!jsonl && abbreviatedSource && text === prefix) {
      shown = (original.isError ? text : formatResultText(text)) ||
        (original.isError ? 'Вызов завершился ошибкой без текста.' : 'Нет вывода.');
    }
    const processes = literal || jsonl ? '' : renderObservedNodeProcesses(receipt);
    const resultText = [shown,processes].filter(Boolean).join('\n\n');
    if (literal) content.push({type:'text',text:sourceBlock}, ...(resultText?[{type:'text',text:resultText}]:[]));
    else content.push({type:'text',text:sourceBlock+(resultText?'\n\n'+resultText:'')});
    // Keep small attachments on the original card. All media stays in the archive.
    let remaining = 20 * 1024;
    for (const block of original.content ?? []) {
      const ordinaryMedia = (block.type === 'image' || block.type === 'audio') && typeof block.data === 'string';
      const size = block.data?.length ?? block.resource?.blob?.length ?? block.uri?.length;
      if (!(size <= remaining) || (!ordinaryMedia && !mediaBlock(block))) continue;
      const cost = wireBytes(block);
      if (cost <= remaining) { content.push(block); remaining -= cost; }
    }
  }
  content.push(link);
  const result = {content, ...(original.isError === true && {isError:true}),
    ...(receipt?.fileChanges && {_meta:{'native-execution/file-changes':receipt.fileChanges}})};
  const saved=original._meta?.['native-execution/source-file'];
  if(saved) {
    const meta=result._meta??={};
    meta['native-execution/source-file']=saved;
    meta['native-execution/file-changes']=original._meta['native-execution/file-changes']??saved.note;
    if(!saved.ok)result.isError=true;
    if(request.kind==='raw')result.structuredContent={source_file:saved};
    if(request.kind==='report')content.push({type:'text',text:saved.note});
  }
  const archiveGrant = cards.archiveGrant(result);
  const markup = !failure && (sourceLanguage === 'xml' || sourceLanguage === 'html');
  const grant = archiveGrant && {...archiveGrant, ...(abbreviatedSource && {source:true}),
    ...((jsonl || markup) && {language:sourceLanguage})};
  if (request.kind === 'raw_view') attachRawView(result, renderObservedNodeProcesses(receipt, {plain:true}), grant, request.title);
  if (request.kind === 'report') {
    if (jsonl && launch && Buffer.byteLength(launch) <= 8 * 1024) {
      result._meta = {...result._meta, 'native-execution/launch':launch};
    }
    attachReportView(result, grant, request.title);
  }
  if (request.kind === 'raw' && codeAvailable) {
    if (grant) attachRawResultView(result, codeBlock(request.code,'javascript'), {
      language:request.resultLanguage, preview:rawTextPreview(original, false, true), archive:grant,
      launch, title:request.title,
    });
  }
  // The formatted error already contains the diagnostic from the end of the output.
  // A prefix of the original payload must not replace it in the widget.
  if (jsonl && result._meta?.ui) {
    result._meta['native-execution/output'] = {text:preview, language:sourceLanguage, partial:true};
  } else if (!failure) {
    attachNodeOutputView(result, original, sourceLanguage, launch);
  }
  const encoded = wireNativeReply({jsonrpc:'2.0',id:message.id,result},request.parent,undefined,undefined,request.viewOrder);
  return encoded.length <= maxReplyBytes ? encoded
    : wireNativeReply({jsonrpc:'2.0',id:message.id,result:{...result,content:[link]}},request.parent,undefined,undefined,request.viewOrder);
}

function unretainedReply(message, request, original, receipt, fallback) {
  const source = reportCodeBlock(request.code,'javascript',request.kind==='raw_view');
  const reason = request.scope
    ? 'хранилище заполнено или недоступно'
    : 'Codex не передал проверенный профиль чата';
  const notice = `Копия полного вывода не сохранена: ${reason}.`;
  const body = original.content ?? [];
  const content = request.kind === 'raw_view'
    ? [{type:'text',text:source}, ...body.map(block => unannotatedText(block) && block.text
      ? {...block,text:codeBlock(block.text,request.resultLanguage ?? outputLanguage(block.text))} : block), {type:'text',text:notice}]
    : [{type:'text',text:[source,renderObservedNodeProcesses(receipt),notice].filter(Boolean).join('\n\n')}, ...body];
  const encoded = wireNativeReply({jsonrpc:'2.0',id:message.id,result:{...original,content}},request.parent);
  return encoded.length <= maxReplyBytes ? encoded : fallback;
}

export function nativePresentation(extraTools = [], retained, readReceipt, release,
  {resources, previewLineCount, preferredFormat, readJobCard, retainCodeModeParent, presentReply,
    onReplReady, observeKernel, rounds, localRuntimeInfo} = {}) {
  const pending = new Map();
  const cards = reportCards(text => formatResultText(text, false), retained);
  const track = (id, request) => {
    if (pending.size < 2048) pending.set(id, request);
    else request.finishView?.();
  };
  const finish = id => {
    const request = pending.get(id);
    pending.delete(id);
    request?.finishView?.();
    return request;
  };
  return {
    async localResponse(message) {
      if (!hasId(message.id) || message.method !== 'tools/call') return;
      const {params} = message;
      let result;
      if (params?.name === reportReadTool.name) {
        const meta = params._meta;
        const exactScope = reportScope(meta);
        const scope = exactScope && languageSessionScope(meta, exactScope);
        result = cards.read(params.arguments, scope, Boolean(requestCodeModeParent(meta)), exactScope);
      } else if (params?.name === archiveReadTool.name) {
        result = await readArchiveCard(params, retained, readJobCard);
      }
      if (result) return {jsonrpc:'2.0', id:message.id, result};
    },
    request(message, viewOrder, finishView, options={}) {
      if (!hasId(message.id)) {
        if (message.method === 'notifications/cancelled') finish(message.params?.requestId);
        return finishView?.();
      }
      if (message.method === 'initialize' || message.method === 'server/discover') {
        track(message.id, {kind: message.method});
        return;
      }
      if (message.method === 'tools/list') {
        track(message.id, { kind: 'catalog' });
        return;
      }
      if (message.method === 'resources/list' && !message.params?.cursor) {
        track(message.id, { kind: 'resources' });
        return;
      }
      if (message.method !== 'tools/call') return finishView?.();
      if (nodeControlTitles.has(message.params?.name)) {
        // Keep kernel controls out of execution tabs. Link their original reply
        // only when the host identified both the child and its Code Mode cell.
        const meta = message.params._meta;
        const parent = requestCodeModeParent(meta);
        if (parent) track(message.id, {kind:'raw', parent, meta});
        return finishView?.();
      }
      if (message.params?.name !== 'js') return finishView?.();
      const args = message.params.arguments;
      if (!args) return finishView?.();
      const format = args[outputFormat] === undefined ? 'report' : args[outputFormat];
      if (![...nativeOutputFormat.enum, 'data'].includes(format)) return finishView?.();
      // Cached schemas can still send 'data'. Relay it unchanged as raw;
      // the live Code Mode runtime does not deliver private result metadata.
      if (typeof args.code === 'string') {
        const kind = format === 'data' ? 'raw' : format;
        const meta = message.params._meta;
        const request = {...options,kind, title:args.title, parent:requestCodeModeParent(meta), viewOrder, finishView};
        if (rounds) request.forwarded=message.params;
        if (kind === 'raw' || request.parent) request.meta = meta;
        if (request.transfer || request.routed || kind !== 'raw' || (format === 'raw' && args.code.length <= rawCardByteLimit)) {
          request.code = args.code;
          request.resultLanguage = args.result_language;
          request.thread = meta?.threadId;
          if (readReceipt && (kind !== 'raw' || meta?.[requestMarker])) request.processKey = processCallKey(meta);
        }
        if (kind !== 'raw') {
          const exactScope = reportScope(meta);
          // Use the language-session equivalence only for Report storage. Keep
          // the original scope for RAW View and all launcher authorization.
          request.scope = kind === 'report' && exactScope ? languageSessionScope(meta, exactScope) : exactScope;
          request.lineLimit = previewLineCount?.();
        }
        track(message.id, request);
      } else {
        finishView?.();
      }
      delete args[outputFormat];
      delete args.result_language;
    },
    resume(message) {
      if (!hasId(message.id) || pending.has(message.id) || pending.size>=2048)
        throw Error('Недопустимый номер продолжения Node. Код не выполнялся.');
      const request=rounds.take(message);
      pending.set(message.id,request);
      return request;
    },
    abandon(id) { finish(id); },
    output(acknowledge) {

      let parts = [], bytes = 0, oversized = false, oversizedId;
      const relay = (line, push, saved, packet) => {
        const large = line.length > maxReplyBytes;
        const headId = responseHeadId(line);
        if (!packet && acknowledge?.(headId,line)) return;
        if (!large) {
          const rawId = pending.size ? headId : undefined;
          const rawRequest = pending.get(rawId);
          if (!pending.size || (rawRequest?.kind === 'raw' && !rawRequest.saveSource && !rawRequest.processKey && !rawRequest.original &&
              rawRequest.code === undefined && !rawRequest.parent)) {
            const request = rawId !== undefined && finish(rawId);
            push(request && presentReply ? presentReply(rawId, line) : line);
            return;
          }
        }
        let message, request;
        try {
          message = packet ?? JSON.parse(line.toString('utf8'));
          if (message.method || !pending.has(message.id)) {
            if (!large) push(line);
            return;
          }
          if (message.result?.resultType==='input_required' && rounds && pending.get(message.id)?.original) {
            const live=pending.get(message.id);
            if (!large && rounds.pause(message.id,live,message.result)) {
              pending.delete(message.id);
              push(line);
            } else {
              finish(message.id);
              const failure=wire({jsonrpc:'2.0',id:message.id,result:{isError:true,
                content:[{type:'text',text:'Не удалось сохранить запрос проверки Node. Код не выполнялся.'}]}});
              push(presentReply ? presentReply(message.id,failure) : failure);
            }
            return;
          }
          const writer=pending.get(message.id)?.saveSource;
          if(writer&&!packet&&message.result)return writer().then(file=>relay(line,push,file,message));
          request = finish(message.id);
          if (presentReply) {
            const send = push;
            push = (data, result, archiveReport) => send(presentReply(message.id, data, result, archiveReport));
          }
          if (request.kind === 'initialize' || request.kind === 'server/discover') {
            const discovery = request.kind === 'server/discover';
            if (discovery && message.result?.resultType !== 'complete') {
              push(large ? sizedFailure(message.id,request,'Ответ объявления сервера слишком велик для MCP.') : line);
              return;
            }
            const capabilities = message.result?.capabilities;
            if (!capabilities || typeof capabilities !== 'object' || Array.isArray(capabilities)) {
              push(large ? sizedFailure(message.id,request,'Ответ инициализации слишком велик для MCP.') : line);
              return;
            }
            onReplReady?.();
            capabilities.experimental ??= {};
            capabilities.experimental['codex/sandbox-state'] ??= {};
            capabilities.resources ??= {};
            if (localRuntimeInfo) capabilities.experimental['native-execution/runtime'] = localRuntimeInfo();
            const serverInfo = discovery
              ? message.result._meta?.['io.modelcontextprotocol/serverInfo']
              : message.result.serverInfo;
            if (typeof serverInfo?.name === 'string') serverInfo.title = nativeDisplayTitle;
            if (release && typeof serverInfo?.version === 'string') {
              const separator = serverInfo.version.includes('+') ? '.' : '+';
              serverInfo.version += separator + release;
            }
            const prior = message.result.instructions;
            if (prior == null || typeof prior === 'string') {
              const next = inlineServerInstructions(prior, extraTools);
              if (next !== prior) message.result.instructions = next;
            }
            const encoded = wire(message);
            push(encoded.length <= maxReplyBytes ? encoded : sizedFailure(message.id,request,'Ответ инициализации слишком велик для MCP.'));
            return;
          }
           if (request.kind === 'resources') {
             if (large) { push(sizedFailure(message.id,request,'Список ресурсов превышает предел MCP.')); return; }
              const encoded = wire(rawViewResourceList(message, resources));
             push(encoded.length <= maxReplyBytes ? encoded : line);
             return;
           }
           if (request.kind !== 'catalog') {
            const retainParent = request.parent && (() => retainCodeModeParent?.(request.meta));
            const encode = (response, original) => wireNativeReply(response,request.parent,original,retainParent,request.viewOrder);
            let receipt;
            if (request.processKey) {
              try { receipt = readReceipt(request.processKey, message.result); } catch {}
            }
            const restart = request.code !== undefined && observeKernel?.(message.result,receipt,request.lane);
            const laneName=request.routed?request.lane.name:undefined;
            let transfer;
            if(request.transfer&&message.result&&!message.result.isError){
              try {transfer=request.transfer.finish(receipt?.exported);}
              catch(e){
                message.result.isError=true;
                message.result.content=[{type:'text',text:e.message},...(message.result.content??[])];
              }
            }
            if(receipt?.exported)delete receipt.exported;
            const changed=saved||receipt||restart||request.transfer||laneName;
            if((laneName||transfer)&&message.result){
              const details={...(laneName&&{session_id:laneName}),...(transfer&&{transfer})};
              (message.result._meta??={})['native-execution/session']=details;
              if(request.kind==='raw')message.result.structuredContent={...message.result.structuredContent,...details};
            }
            if (restart) {
              const result = message.result;
              (result._meta ??= {})['native-execution/recovery'] = restart;
              // RAW text, media and the old archive stay exact. Code Mode
              // normally receives no private MCP metadata.
              if (request.kind === 'raw' && (!result.structuredContent||laneName||transfer))
                result.structuredContent = {...result.structuredContent,native_recovery:restart};
            }
            if(saved){
              (message.result._meta??={})['native-execution/source-file']=saved;
              if(request.kind==='raw'){
                message.result.structuredContent={...message.result.structuredContent,source_file:saved};
                if(!saved.ok)message.result.isError=true;
              }
            }
            if (receipt?.fileChanges||saved) {
              message.result._meta = {...message.result._meta, 'native-execution/file-changes':[saved?.note,receipt?.fileChanges].filter(Boolean).join('\n')};
            }
            request.title = nodeCallTitle(request.title, receipt);
            // result_language describes the requested output. A failed REPL call
            // can return an unrelated diagnostic, even before execution starts.
            if (message.result?.isError === true) request.resultLanguage = undefined;
            if (request.kind === 'raw' && !large) {
              if (request.code !== undefined) {
                try {
                  const shown = {...message.result};
                  const launch = renderObservedNodeProcesses(receipt, {plain:true});
                  if (line.length > historyResultBytes) {
                    // Keep the live RAW reply intact. A sibling widget can open the
                    // retained result without embedding it in the tab snapshot.
                    const report = !shown.isError && !request.resultLanguage && (preferredFormat?.() ?? 'report') === 'report';
                    const oversized = line.length - inlineImageBytes(shown.content ?? []) > rawCardByteLimit;
                    const readable = report && !oversized ? readableRawOutput(shown) : undefined;
                    const preview = readable === undefined
                      ? rawTextPreview(shown, report, oversized, report && !oversized ? previewLineCount?.() : undefined)
                      : undefined;
                    const link = cards.archive(message.result, reportScope(request.meta), request.title, preview?.output,
                      request.thread, {source:request.code,language:request.resultLanguage,launch,
                        callId:request.meta?.callId,historyOnly:true});
                    if (link) shown.content = [...shown.content, link];
                    const grant = link && cards.archiveGrant(shown);
                    shown._meta = {...shown._meta,
                      'native-execution/title':request.title,
                      ...(launch && {'native-execution/launch':launch}),
                      ...(grant && {'native-execution/archive':grant})};
                    push(encode(message, changed ? undefined : line), shown);
                    return;
                  }
                   // The live widget reads text and images from the original content.
                   const source = codeBlock(request.code, 'javascript');
                   const attached = attachRawResultView(shown, source, {
                     language:request.resultLanguage, launch, title:request.title,
                   });
                   const rendered = attached ? encode({...message,result:shown}) : undefined;
                   if (rendered?.length > historyResultBytes && line.length <= historyResultBytes) {
                     // The tool declaration opens the widget and the host supplies the source.
                     // Keep the entire saved result when only its presentation exceeds the limit.
                       push(encode(message,changed ? undefined : line));
                     return;
                   }
                  if (rendered && rendered.length <= maxReplyBytes) { push(rendered, shown); return; }
                } catch { /* An optional card cannot replace the original result. */ }
              }
               push(encode(message,changed ? undefined : line), message.result);
              return;
            }
            if (message.result?.structuredContent !== undefined &&
                (request.kind === 'report' || request.kind === 'raw_view')) {
              const exact = JSON.parse(line.toString('utf8'), (_key, value, context) =>
                typeof value === 'number' && JSON.stringify(value) !== context.source
                  ? JSON.rawJSON(context.source) : value);
              message.result.structuredContent = exact.result.structuredContent;
            }
            const original = message.result ? {...message.result}
              : {isError:true, content:[], rpc_error:message.error};
            if (!large) {
              const formatted = formatReport(message.result, request, cards, receipt, original);
              if(saved&&!saved.ok)message.result.isError=true;
              if(saved&&request.kind==='report'&&Array.isArray(message.result?.content))
                message.result.content=[...message.result.content,{type:'text',text:saved.note}];
              if (restart && request.kind==='report' && Array.isArray(message.result?.content)) {
                message.result.content = [...message.result.content,{type:'text',text:restart.message}];
              }
              if((laneName||transfer)&&request.kind==='report'&&Array.isArray(message.result?.content)){
                const note=[laneName&&'Сеанс «'+laneName+'».',describeTransfer(transfer)].filter(Boolean).join('\n');
                if(note)message.result.content.push({type:'text',text:note});
              }
               if (!formatted && !changed) { push(encode(message,line)); return; }
              if (formatted !== 'archive') {
                const grant = cards.archiveGrant(message.result);
                if (request.kind === 'raw_view') {
                  const launch = renderObservedNodeProcesses(receipt, {plain:true});
                  attachRawView(message.result, launch, grant, request.title);
                }
                if (request.kind === 'report') {
                  const originalText = grant && !original.isError && visibleTextBlocks(original)[0]?.text;
                  const language = originalText && (request.resultLanguage ?? markupOutputLanguage(originalText));
                  const reportGrant = language === 'xml' || language === 'html' ? {...grant, language} : grant;
                  attachReportView(message.result, reportGrant, request.title);
                }
                attachNodeOutputView(message.result, original, request.resultLanguage, renderObservedNodeProcesses(receipt, {plain:true}));
                 const encoded = encode(message);
                 const boundedCard = request.kind === 'report' || request.kind === 'raw_view';
                 const limit = boundedCard ? historyResultBytes : maxReplyBytes;
                 if (encoded.length <= limit) {
                    const archiveReport = boundedCard
                     ? () => archiveReply(message, request, original, cards, receipt) : undefined;
                   push(encoded, message.result, archiveReport);
                   return;
                 }
              }
            }
            const archive = archiveReply(message,request,original,cards,receipt);
            push(archive ?? (large
              ? sizedFailure(message.id,request,'Ответ превышает предел MCP, и полный вывод не удалось сохранить.')
              : unretainedReply(message,request,original,receipt,line)));
            return;
          }
          if (large) { push(sizedFailure(message.id,request,'Список инструментов превышает предел MCP.')); return; }
          if (!Array.isArray(message.result?.tools)) { push(line); return; }
          const tool = message.result.tools.find(t => t.name === 'js');
          if (tool) tool.title = nativeDisplayTitle;
          for (const entry of message.result.tools) {
            const title = nodeControlTitles.get(entry.name);
            if (title) entry.title = title;
            if(entry.name==='js_reset' && entry.inputSchema?.properties)entry.inputSchema.properties.session_id=sessionField;
          }
          if (tool?.inputSchema?.properties && !Object.hasOwn(tool.inputSchema.properties, outputFormat)) {
            if (typeof tool.description === 'string') tool.description += " Reuse only top-level Node bindings. Variables inside blocks, functions, or functions.exec are separate. After a timeout or reconnect, verify the binding or reload its source.";
            tool.inputSchema.properties[outputFormat] = nativeOutputFormat;
            tool.inputSchema.properties.result_language = resultLanguageField;
          }
          const unifiedAliases = addInlineLanguageOptions(tool, extraTools) ?? [];
          for (const item of [reportReadTool, archiveReadTool, ...extraTools]) {
            if (!unifiedAliases.includes(item.name) && !message.result.tools.some(t => t.name === item.name)) {
              message.result.tools.push(item);
            }
          }
          push(Buffer.from(JSON.stringify(message) + '\n'));

        } catch {
           if (!large && (request?.kind === 'raw' || !request?.processKey)) push(line);
          else if (hasId(message?.id)) push(sizedFailure(message.id,request,'Не удалось передать полный ответ REPL.'));
        }
      };
      return new Transform({
        transform(chunk, _encoding, done) {
          let exports;
          for (let start = 0; start < chunk.length;) {
            const next = chunk.indexOf(10, start);
            const end = next < 0 ? chunk.length : next + 1;
            const part = chunk.subarray(start, end);
            if (!oversized && bytes + part.length > maxLineBytes) {
              oversizedId = oversizedHeadId(parts,part);
              parts = [];
              bytes = 0;
              oversized = true;
            } else if (!oversized) {
              parts.push(part);
              bytes += part.length;
            }
            if (next >= 0) {
              if (!oversized) {
                const writing=relay(parts.length === 1 ? parts[0] : Buffer.concat(parts, bytes), data => this.push(data));
                if(writing)(exports??=[]).push(writing);
              }
              else if (pending.has(oversizedId)) {
                 acknowledge?.(oversizedId);
                const req = finish(oversizedId);
                 const failure = sizedFailure(oversizedId,req,'Ответ REPL больше 64 МиБ. Полный вывод не сохранён.');
                 this.push(presentReply ? presentReply(oversizedId, failure) : failure);
              }
              parts = [];
              bytes = 0;
              oversized = false;
              oversizedId = undefined;
            }
            start = end;
          }
          if(exports)Promise.all(exports).then(()=>done(),done);else done();
        },
        flush(done) {
          // A partial final frame is not an MCP reply.
          done();
        }
      });
    }
  };
}
