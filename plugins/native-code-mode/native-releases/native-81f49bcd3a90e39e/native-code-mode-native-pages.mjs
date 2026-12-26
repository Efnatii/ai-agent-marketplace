import {createHash} from 'node:crypto';
import {decodeOutputPage, formatCount, outputPagePreview, outputPageRange} from './native-repl-card-budget.mjs';

const dataLink = 'data:application/json;base64,';
const base64 = /^[a-zA-Z0-9+/]*={0,2}$/u;
const digest = /^[a-f0-9]{64}$/u;
const jobId = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/iu;
const reportId = /^report-[a-f0-9]{32}$/u;
const isIndex = value => Number.isSafeInteger(value) && value >= 0;
const isDigest = value => typeof value === 'string' && digest.test(value);
const resultBlocks = result => Array.isArray(result.content) ? result.content : [];

function linkedPage(result, name) {
  const uri = resultBlocks(result).find(block => block?.type === 'resource_link' && block.name === name)?.uri;
  if (typeof uri !== 'string' || uri.length > 64 * 1024 || !uri.startsWith(dataLink)) return;
  const encoded = uri.slice(dataLink.length);
  if (!encoded || encoded.length % 4 || !base64.test(encoded)) return;
  try { return JSON.parse(Buffer.from(encoded, 'base64').toString('utf8')); }
  catch { return undefined; }
}

function pageRange(page, offset, length, total) {
  if (!page || page.offset !== offset || !isIndex(length)) return;
  const end = offset + length;
  if (!isIndex(end)) return;
  if (total !== undefined && (!isIndex(total) || end > total)) return;
  if (page.next_offset === null) {
    if (total !== undefined && end !== total) return;
    return {offset, end, total:end};
  }
  if (end > offset && page.next_offset === end && (total === undefined || end < total)) {
    return {offset, end, total};
  }
}

function jobRange(result, stream, offset, args) {
  const page = linkedPage(result, stream);
  const data = page?.base64;
  if (typeof data !== 'string' || data.length % 4 || !base64.test(data) ||
      !isIndex(page.bytes) || !isDigest(page.sha256)) return;
  const bytes = Buffer.from(data, 'base64');
  const {tail_bytes:tail,limit_bytes:limit} = args;
  if (tail !== undefined) {
    if (!isIndex(tail) || !tail || tail > 32768 || Object.hasOwn(args,'offset') || limit !== undefined ||
        page.next_offset !== null || bytes.length !== Math.min(tail,page.bytes)) return;
    offset = page.bytes - bytes.length;
  }
  if (limit !== undefined && (!isIndex(limit) || !limit || limit > 32768 ||
      bytes.length !== Math.min(limit,page.bytes-offset))) return;
  const range = pageRange(page, offset, bytes.length, page.bytes);
  if (range) return {...range, unit:'bytes', hash:page.sha256, data:bytes,
    ...(page.line_start === true && {lineStart:true})};
}

function reportRange(result, block, offset, delivery) {
  const linkName = 'native-js-report-page.json';
  const hasLink = delivery === 'link' || resultBlocks(result).some(part =>
    part?.type === 'resource_link' && part.name === linkName);
  const page = hasLink ? linkedPage(result, linkName) : result.structuredContent;
  const value = hasLink ? page?.text : resultBlocks(result).find(part => part?.type === 'text')?.text;
  if (typeof value !== 'string' || page?.block !== block || !isIndex(page.blocks) || block >= page.blocks) return;
  const archive = page.format === 'native-result-json-v1';
  if (!archive && page.format !== undefined) return;
  if (archive && (!isIndex(page.total) || !isDigest(page.sha256))) return;
  const evidence = archive ? page : result._meta?.['native-execution/report-integrity'];
  if (evidence !== undefined && (!isIndex(evidence?.total) || !isDigest(evidence?.sha256))) return;
  const data = archive ? Buffer.from(value, 'utf8') : value;
  const range = pageRange(page, offset, data.length, evidence?.total);
  if (!range) return;
  const preview = archive && resultBlocks(result)[1];
  const heading = archive && outputPageRange(range.offset, range.end, range.total) + '\n\n';
  return {...range, unit:archive ? 'bytes' : 'utf16', blocks:page.blocks, hash:evidence?.sha256, data,
    ...(archive && {archive:true,
      decodedPreview:preview?.type === 'text' && typeof preview.text === 'string' && preview.text.startsWith(heading)
        ? preview.text.slice(heading.length) : undefined})};
}

export function recordedNativePage(item, status) {
  if (item.server !== 'native_js') return;
  const args = item.arguments;
  const offset = args?.offset ?? 0;
  if (!isIndex(offset)) return;
  let source, range;
  const result = status === 'completed' ? item.result : undefined;
  if (item.tool === 'exec_output' && typeof args?.job_id === 'string' && jobId.test(args.job_id) &&
      (args.stream === 'stdout' || args.stream === 'stderr')) {
    source = {kind:'job', id:args.job_id.toLowerCase(), stream:args.stream};
    if (result) range = jobRange(result, args.stream, offset, args);
  } else if (item.tool === 'js_read_report' && typeof args?.report_id === 'string' && reportId.test(args.report_id)) {
    const block = args.block ?? 0;
    if (!isIndex(block)) return;
    source = {kind:'report', id:args.report_id, block};
    if (result) range = reportRange(result, block, offset, args.delivery);
  }
  if (source) return {source, range, failed:status !== 'completed'};
}

export function nativePageExcerpt({data, offset, end, total, unit, lineStart, archive, decodedPreview}, maxLines) {
  const range = unit === 'bytes' && total !== undefined ? outputPageRange(offset, end, total)
    : offset === end ? 'Позиция ' + formatCount(offset)
      : formatCount(offset + 1) + '–' + formatCount(end) + ' ед. UTF-16';
  const more = end !== total;
  if (archive) return {range, ...(decodedPreview && {excerpt:outputPagePreview(decodedPreview, more, maxLines)})};
  const text = typeof data === 'string' ? data : decodeOutputPage(data, offset, more);
  if (text === undefined || (typeof data !== 'string' && text.includes('\0'))) {
    return {range, excerpt:outputPagePreview(data.subarray(0, 78).toString('base64'),
      more || data.length > 78, maxLines), language:'base64'};
  }
  // Older records lack line boundaries, so their first line may be partial.
  return {range, excerpt:outputPagePreview(text, more, maxLines, offset > 0 && !lineStart)};
}

function equalData(left, right) {
  return typeof left === 'string' ? left === right : left.equals(right);
}

function checkData(parts, expected) {
  const hash = expected && createHash('sha256');
  let tail;
  for (const part of parts) {
    const overlap = tail ? Math.min(tail.end, part.end) - part.offset : 0;
    if (overlap > 0) {
      const startInTail = part.offset - tail.offset;
      if (!equalData(part.data.slice(0, overlap), tail.data.slice(startInTail, startInTail + overlap))) return 'mismatch';
    }
    if (!tail || part.end > tail.end) {
      if (hash) {
        const data = part.data.slice(Math.max(0, overlap));
        hash.update(data, typeof data === 'string' ? 'utf16le' : undefined);
      }
      tail = part;
    }
  }
  if (hash) return hash.digest('hex') === expected ? 'verified' : 'mismatch';
}

function summarizeGroup({source, number, pages, failed, unrecorded, conflicting}, includeArchives) {
  const {kind, stream, block} = source;
  const parts = [...pages.values()].sort((a,b) => a.offset - b.offset || b.end - a.end);
  const unit = parts[0]?.unit;
  const blocks = parts[0]?.blocks;
  const total = parts.find(part => part.total !== undefined)?.total;
  const hash = parts.find(part => part.hash !== undefined)?.hash;
  const consistent = parts.every(part => part.unit === unit && part.blocks === blocks &&
    (part.hash === undefined || part.hash === hash) &&
    (total === undefined || (part.end <= total && (part.total === undefined || part.total === total))));
  let through = 0, received = 0, end = 0;
  for (const part of parts) {
    received += Math.max(0, part.end - Math.max(end, part.offset));
    end = Math.max(end, part.end);
    if (part.offset <= through) through = Math.max(through, part.end);
  }
  const complete = through === total;
  const integrity = conflicting || !consistent ? 'mismatch' : checkData(parts, complete ? hash : undefined);
  const state = !parts.length || integrity === 'mismatch' ? 'unknown' : complete ? 'complete' : 'partial';
  let archive;
  // Only an exact, contiguous sequence of intact archived MCP pages can replace the original.
  if (includeArchives && (kind === 'job' || (kind === 'report' && block === 0)) && unit === 'bytes' &&
      total > 0 && integrity === 'verified' && complete) {
    const nextPage = new Map([[total, null]]);
    for (const part of parts.slice().reverse()) {
      if (part.end > part.offset && isIndex(part.position) && nextPage.has(part.end)) {
        nextPage.set(part.offset, part);
      }
    }
    if (nextPage.has(0)) {
      const positions = [];
      for (let page = nextPage.get(0); page; page = nextPage.get(page.end)) positions.push(page.position);
      archive = {total, sha256:hash, positions, ...(kind === 'job' && {job_id:source.id, stream})};
    }
  }
  return {kind, number, stream, block, blocks, pages:parts.length, failed, unrecorded, state,
    ...(integrity && {integrity}),
    ...(archive && {archive}),
    ...(state !== 'unknown' && {unit, total, through, received})};
}

export function summarizeNativePages(records, numbers, includeArchives = false) {
  const groups = new Map();
  for (const {source, range, failed, position} of records) {
    const {kind, id, stream, block} = source;
    const ids = numbers[kind];
    if (!ids.has(id)) ids.set(id, ids.size + 1);
    const key = `${id}/${stream ?? block}`;
    if (!groups.has(key)) groups.set(key, {source, number:ids.get(id), pages:new Map(), failed:0, unrecorded:0});
    const group = groups.get(key);
    if (failed) group.failed++;
    else if (!range) group.unrecorded++;
    else {
      const {data, lineStart, ...span} = range;
      const key = JSON.stringify(span);
      const previous = group.pages.get(key);
      if (!previous) group.pages.set(key, includeArchives ? {...range, position} : range);
      else if (!equalData(data, previous.data)) group.conflicting = true;
    }
  }
  if (!groups.size) return;
  const limit = 12;
  return {sources:[...groups.values()].slice(0,limit).map(group => summarizeGroup(group, includeArchives)),
    more:Math.max(0,groups.size-limit)};
}
