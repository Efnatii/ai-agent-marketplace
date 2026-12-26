import {kompasCatalogPages} from './native-kompas-catalog-pages.mjs';

const maxSources = 16;
const maxCursors = 128;

function isCursor(value) {
  return value === null || Number.isSafeInteger(value) ||
    (typeof value === 'string' && value.length <= 512);
}

function sortObjectKeys(_key, value) {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return value;
  return Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]]));
}

export function recordServicePage(coverage, item, tool, relation) {
  const {sources} = coverage;
  for (const page of kompasCatalogPages(item, tool)) {
    recordCatalogPage(coverage, page, tool, relation);
  }
  const data = item.result?.structuredContent;
  const {cursor = null, ...selection} = item.arguments ?? {};
  if (!data || !isCursor(cursor) || data.cursor !== cursor) return;
  const nextField = Object.hasOwn(data, 'next_cursor') ? 'next_cursor' : 'nextCursor';
  const next = data[nextField];
  if (!Object.hasOwn(data, nextField) || !isCursor(next)) return;
  if (Object.hasOwn(data, 'nextCursor') && data.nextCursor !== next) return;
  if (JSON.stringify(selection).length > 4096) {
    coverage.limited = true;
    return;
  }
  const query = JSON.stringify(selection, sortObjectKeys);
  const key = JSON.stringify([tool, relation, query]);
  let source = sources.get(key);
  if (!source) {
    if (sources.size >= maxSources) {
      coverage.limited = true;
      return;
    }
    source = {tool, relation, cursors:new Map(), conflicting:false, limited:false};
    sources.set(key, source);
  }
  const {cursors} = source;
  if (cursors.has(cursor)) {
    if (cursors.get(cursor) !== next) source.conflicting = true;
  } else if (cursors.size < maxCursors) {
    cursors.set(cursor, next);
  } else {
    source.limited = true;
  }
}

function recordCatalogPage(coverage, page, tool, relation) {
  const {sources} = coverage;
  const {source, revision, sha, symbol, first, total, offset, end, terminal} = page;
  const key = JSON.stringify([tool, relation, source, revision, sha, symbol, first, total]);
  let entry = sources.get(key);
  if (!entry) {
    if (sources.size >= maxSources) {
      coverage.limited = true;
      return;
    }
    entry = {tool, relation, source, revision, sha, symbol, first, total, ranges:new Map(), terminal:false, limited:false};
    sources.set(key, entry);
  }
  const rangeKey = `${offset}:${end}`;
  if (entry.ranges.has(rangeKey)) return;
  if (entry.ranges.size >= maxCursors) {
    entry.limited = true;
    return;
  }
  entry.ranges.set(rangeKey, [offset, end]);
  entry.terminal ||= terminal;
}

function chainState({cursors, conflicting, limited}) {
  if (limited) return 'limited';
  if (conflicting) return 'ambiguous';
  const destinations = new Set();
  let missing = false;
  for (const next of cursors.values()) {
    if (next === null) continue;
    if (destinations.has(next)) return 'ambiguous';
    destinations.add(next);
    if (!cursors.has(next)) missing = true;
  }
  if (missing) return 'missing_next';
  const roots = [...cursors.keys()].filter(cursor => !destinations.has(cursor));
  if (roots.length !== 1) return 'ambiguous';
  const visited = new Set();
  const [start] = roots;
  let cursor = start;
  while (cursors.has(cursor) && !visited.has(cursor)) {
    visited.add(cursor);
    cursor = cursors.get(cursor);
    if (cursor !== null) continue;
    if (visited.size !== cursors.size) return 'ambiguous';
    if (start === null) return 'terminal';
    if (start === 0) return 'terminal_from_zero';
    return 'terminal_without_start';
  }
  return 'ambiguous';
}

function summarizeCatalogPage({tool, relation, source, revision, sha, symbol, first, total, ranges, terminal, limited}) {
  let covered = 0;
  let cursor = 0;
  let firstMissing;
  for (const [start, end] of [...ranges.values()].sort(([left], [right]) => left - right)) {
    if (start > cursor && firstMissing === undefined) firstMissing = first + cursor;
    covered += Math.max(0, end - Math.max(start, cursor));
    cursor = Math.max(cursor, end);
  }
  if (cursor < total && firstMissing === undefined) firstMissing = first + cursor;
  const state = limited ? 'limited' : covered === total && terminal ? 'lines_complete' : 'lines_missing';
  return {tool, relation, source, revision, sha, symbol, pages:ranges.size, coveredLines:covered, totalLines:total,
    firstLine:first, lastLine:first + total - 1, firstMissingLine:firstMissing, state};
}

export function summarizeServicePages(sources) {
  return [...sources.values()].map(source => source.ranges ? summarizeCatalogPage(source) : ({
    tool:source.tool, relation:source.relation, pages:source.cursors.size, state:chainState(source),
  }));
}
