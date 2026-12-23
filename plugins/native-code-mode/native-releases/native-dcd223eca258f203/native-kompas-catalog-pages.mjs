const catalogTool = 'kompas3d/kompas3d_read_catalog';
const pageHeader = /^- `([^`\r\n]+)` · revision (\d+) · `catalog_source_page` · source SHA-256 `([a-f0-9]{64})`\.\n  Символ `([^`\r\n]+)` · строки области (\d+)-(\d+) из (\d+); offset=(\d+); limit=\d+; показано=(\d+)\/(\d+); visible_chars=(\d+); max_chars=\d+; next_offset=(None|\d+); complete_scope=(?:True|False); end_reached=(True|False)\.\n```python\n/gm;
const closingFence = /^\u0060{3}$/gm;

function matchesBody(body, lines, chars) {
  // A separator LF ends the fenced block. The remaining characters belong to the source.
  const source = body.replace(/\n$/, '');
  let characters = 0;
  let lineFeeds = 0;
  for (const character of source) {
    characters++;
    if (character === '\n') lineFeeds++;
  }
  const actualLines = lineFeeds + Number(source.length > 0 && !source.endsWith('\n'));
  return actualLines === lines && characters === chars;
}

export function* kompasCatalogPages(item, tool) {
  if (tool !== catalogTool || item.result?.isError) return;
  const requests = item.arguments?.source_requests;
  if (!Array.isArray(requests) || !requests.length) return;
  const matched = new Set();
  for (const block of item.result?.content ?? []) {
    if (block.type !== 'text' || typeof block.text !== 'string') continue;
    const text = block.text.replace(/\r\n/g, '\n');
    const headers = new RegExp(pageHeader);
    const fences = new RegExp(closingFence);
    let match;
    while (matched.size < requests.length && (match = headers.exec(text))) {
      const [, source, rev, sha, symbol, scopeFirst, scopeLast, moduleLines, start, shown, scopeLines,
        visibleChars, next, endReached] = match;
      fences.lastIndex = headers.lastIndex;
      const fence = fences.exec(text);
      if (!fence) break;
      const body = text.slice(headers.lastIndex, fence.index);
      headers.lastIndex = fences.lastIndex;
      const [revision, first, last, moduleTotal, offset, count, total, chars] =
        [rev, scopeFirst, scopeLast, moduleLines, start, shown, scopeLines, visibleChars].map(Number);
      if (![revision, first, last, moduleTotal, offset, count, total, chars].every(Number.isSafeInteger) ||
          first < 1 || last > moduleTotal || total !== last - first + 1 || total < 1) continue;
      const end = offset + count;
      const terminal = next === 'None' && endReached === 'True';
      if (end > total || (terminal ? end !== total : end >= total || next !== String(end))) continue;
      const index = requests.findIndex((request, i) => !matched.has(i) && request?.item_id === source &&
        (request.offset ?? 0) === offset && (request.symbol ?? '<module>') === symbol &&
        (request.revision == null || request.revision === revision) &&
        (request.expected_source_sha256 == null || request.expected_source_sha256.toLowerCase?.() === sha));
      if (index < 0 || !matchesBody(body, count, chars)) continue;
      matched.add(index);
      yield {source, revision, sha, symbol, first, total, offset, end, terminal};
    }
  }
}
