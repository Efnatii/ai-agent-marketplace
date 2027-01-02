// Advisory only. Never copy user instructions, paths or hashes to the widget.
import {createHash} from 'node:crypto';
import {openSync, fstatSync, lstatSync, readSync, closeSync} from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const template = fileURLToPath(new URL('../../skills/native-execution/references/agents-fragment.md',import.meta.url));
const maxBytes = 128 * 1024;
const hash = text => createHash('sha256').update(text).digest('hex');
const legacy = new Set(['8a08115355525ee768e40a3797e009c6722430231265402b84a5c34fdcf8998e']);
const start = /^<!-- native-code-mode:begin v([1-9]\d{0,5}) -->$/;
const end = '<!-- native-code-mode:end -->';
const marker = /native-code-mode\s*:\s*(?:begin|end)/i;
const custom = /(?:native_js\b|\bnative-code-mode\b|\$native-[a-z]+\b|\bNative\b)/i;
const oldFragment = '600929d3b95c64785d4c8633a3b3a41a6f070cbce2b54a5add85f7be8b661616';

function readLocal(file) {
  const stat = lstatSync(file,{throwIfNoEntry:false});
  if (!stat) return '';
  if (!stat.isFile() || stat.nlink !== 1 || stat.size > maxBytes) throw Error('Review file');
  const fd = openSync(file,'r');
  try {
    const current = fstatSync(fd);
    if (!current.isFile() || current.ino !== stat.ino || current.dev !== stat.dev ||
        current.nlink !== 1 || current.size !== stat.size) throw Error('Review file');
    const data = Buffer.alloc(stat.size + 1);
    let used = 0;
    while (used < data.length) {
      const n = readSync(fd,data,used,data.length-used,null);
      if (!n) break;
      used += n;
    }
    if (used !== stat.size) throw Error('Changed during read');
    const value = new TextDecoder('utf-8',{fatal:true}).decode(data.subarray(0,used));
    if (value.includes('\0')) throw Error('Not text');
    return value.replace(/\r\n?/g,'\n');
  } finally { closeSync(fd); }
}

function inspect(text, block, revision) {
  const lines = text.split('\n');
  const marks = [];
  for (const [i,line] of lines.entries()) if (marker.test(line)) marks.push(i);
  if (!marks.length) {
    const pos = lines.findIndex(line => line === '## Native и Code Mode');
    if (pos >= 0 && hash(lines.slice(pos,pos+7).join('\n')) === oldFragment) {
      return lines.some((line,i)=>(i < pos || i >= pos+7) && custom.test(line)) ? 'review' : 'update';
    }
    const related = lines.filter(line => custom.test(line));
    if (!related.length) return 'add';
    return related.length === 1 && legacy.has(hash(related[0].trim())) ? 'update' : 'review';
  }
  const [a,b] = marks;
  if (marks.length !== 2 || lines[b] !== end) return 'review';
  const v = Number(start.exec(lines[a])?.[1]);
  if (!v || v > revision || lines.some((line,i)=>(i < a || i > b) && custom.test(line))) return 'review';
  if (v < revision) {
    // A local edit to an older block must be kept for human review.
    return v===1 && hash(lines.slice(a,b+1).join('\n'))==='c2610d99105d25f375b3fdc1506c735c4af1a611d4b57650d515dda16fae43bb' ? 'update' : 'review';
  }
  return lines.slice(a,b+1).join('\n') === block ? 'current' : 'review';
}

export function agentRules(home) {
  let block, revision;
  try {
    block = readLocal(template).trim();
    revision = Number(start.exec(block.split('\n',1)[0])?.[1]);
    if (!revision || !block.endsWith('\n' + end)) return {state:'unavailable'};
  } catch { return {state:'unavailable'}; }
  let state = 'review';
  try {
    const stat = lstatSync(home);
    if (!path.isAbsolute(home) || !stat.isDirectory() || path.resolve(home) === path.parse(home).root)
      return {state,revision,block};
    if (lstatSync(path.join(home,'native-agent-profile.json'),{throwIfNoEntry:false})) return;
    if (readLocal(path.join(home,'AGENTS.override.md')).trim()) state = 'override';
    else state = inspect(readLocal(path.join(home,'AGENTS.md')),block,revision);
  } catch { /* Unreadable, linked or unusual files need a manual review. */ }
  return {state,revision,block};
}

// The installer uses the same inspector as the widget. Ignore arbitrary MCP argv.
if (process.argv[2] === '--inspect-native-rules' && process.argv[1] === fileURLToPath(import.meta.url)) {
  const advice = agentRules(process.argv[3]);
  process.stdout.write(JSON.stringify({state:advice?.state ?? 'external',revision:advice?.revision}));
}

// One successful claim per home and recommendation. No retries on the hot
// path and no dependency on a writable database for execution or settings.
export function firstRulesNotice(home,open) {
  let checked = false;
  return function claim() {
    if (checked) return;
    checked = true;
    try {
      const advice = agentRules(home);
      if (!advice?.block || advice.state === 'current') return;
      const key = hash(advice.block);
      const db = open();
      try {
        db.exec('CREATE TABLE IF NOT EXISTS native_rules_notice(id INTEGER PRIMARY KEY CHECK(id=1), edition TEXT NOT NULL) STRICT');
        const result = db.prepare('INSERT INTO native_rules_notice(id,edition) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET edition=excluded.edition WHERE edition <> excluded.edition').run(key);
        if (result.changes === 1) return advice.state;
      } finally { db.close(); }
    } catch { /* A busy profile must not delay or break a call. */ }
  };
}
