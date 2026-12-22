// Optional, read-only Desktop diagnostics. No exporter, process, polling, file writes or configuration changes.
// Only host-issued identifiers survive decoding. Neither tool output nor title nor timestamps establish a link.
import {open, readdir, realpath} from 'node:fs/promises';
import {homedir} from 'node:os';
import path from 'node:path';

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/u;
const stamp = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z /u;
const marker = 'debug [AppServerConnection] Codex CLI stderr message=';
const spawn = 'info [StdioConnection] stdio_transport_spawned ';
const nested = 'codex.code_mode.nested_tool_dispatched';
const completed = 'codex.code_mode.host_timing';
const cell = /^(?:g[1-9]\d{0,14}:)?[1-9]\d{0,15}$/u;
const call = /^call_[\w-]{1,123}$/u;
const name = /^[\w.-]{1,128}$/u;
const maxTail = 2 * 1024 * 1024;
const maxFirst = 48 * 1024;

function unique(map, key, value) {
  map.set(key, map.has(key) ? null : value);
}

// A chunk can be one JSON record, or a quoted string of several JSON lines.
// Reject incomplete chunks. Never scan an arbitrary log message for matching substrings.
export function desktopDispatchIndex(lines, thread) {
  if (!uuid.test(thread)) return;
  const parents = new Map(), reverse = new Map(), children = new Map(), runtime = new Map();
  function take(record) {
    const f = record?.fields;
    if (record?.level !== 'INFO' || !uuid.test(f?.turn_id)) return;
    if (record.target === 'codex_code_mode::timing' && f['event.name'] === completed &&
        f.tool_name === 'exec' && f.conversation_id === thread && typeof f.cell_id === 'string' &&
        cell.test(f.cell_id) && call.test(f.call_id)) {
      const key = f.turn_id + '/' + f.cell_id;
      unique(parents, key, f.call_id);
      unique(reverse, f.call_id, key);
    } else if (record.target === 'codex_otel.trace_safe' && f['event.name'] === nested &&
        f.tool_source === 'code_mode' && f['conversation.id'] === thread &&
        typeof f['cell.id'] === 'string' && cell.test(f['cell.id']) &&
        f.call_id?.startsWith?.('exec-') && uuid.test(f.call_id.slice(5)) &&
        ((typeof f.tool_namespace === 'string' && f.tool_namespace.startsWith('mcp__') &&
          name.test(f.tool_namespace.slice(5))) ||
         (f.tool_namespace === 'functions' && f.tool_name === 'exec_command')) &&
        typeof f.tool_name === 'string' && name.test(f.tool_name) && /^tool-\d+$/u.test(f.runtime_tool_call_id)) {
      const key = f.turn_id + '/' + f['cell.id'];
      const handle = key + '/' + f.runtime_tool_call_id;
      unique(runtime, handle, f.call_id);
      unique(children, f.call_id, {key, handle, turn:f.turn_id, namespace:f.tool_namespace, tool:f.tool_name});
    }
  }
  for (const line of lines) {
    if (line.length > 131072 || !stamp.test(line) || !line.startsWith(marker, 25) ||
        !line.includes(thread) || (!line.includes(nested) && !line.includes(completed))) continue;
    try {
      const chunk = JSON.parse(line.slice(25 + marker.length));
      if (typeof chunk !== 'string') take(chunk);
      else for (const row of chunk.split('\n')) {
        if (row.includes(nested) || row.includes(completed)) take(JSON.parse(row));
      }
    } catch { /* A partial diagnostic record cannot authorize a link. */ }
  }
  for (const [id, link] of children) {
    const parent = link && parents.get(link.key);
    if (!parent || reverse.get(parent) !== link.key || runtime.get(link.handle) !== id) children.delete(id);
    else link.parent = parent;
  }
  if (!children.size) return;
  return event => {
    const item = event?.item;
    if (event?.type !== 'item_completed' || event.thread_id !== thread || !item || item.codeMode != null) return;
    const link = children.get(item.id);
    if (!link || link.turn !== event.turn_id) return;
    if (link.namespace === 'functions') {
      if (item.type === 'CommandExecution' && item.source === 'unified_exec_startup' &&
          item.server == null && item.tool == null && Array.isArray(item.command) &&
          item.command.length && item.command.every(arg => typeof arg === 'string') &&
          item.command[0].length) return link.parent;
      return;
    }
    if (item.type === 'McpToolCall' && typeof item.server === 'string' && item.server !== 'native_js' &&
        link.namespace === 'mcp__' + item.server && link.tool === item.tool) return link.parent;
  };
}

async function bytes(fd, start, length) {
  const block = Buffer.alloc(length);
  const {bytesRead} = await fd.read(block, 0, length, start);
  if (bytesRead !== length) throw Error('Desktop journal changed');
  return block.toString('utf8');
}
async function owner(fd, size, pid) {
  const first = (await bytes(fd, 0, Math.min(size, maxFirst))).split('\n');
  const line = first.find(s => stamp.test(s) && s.startsWith(spawn, 25));
  return line && line.match(/ pid=(\d+) /u)?.[1] === String(pid);
}
async function locate(pid) {
  const date = new Date().toISOString().slice(0, 10).split('-');
  const dir = path.join(homedir(), 'AppData', 'Local', 'Codex', 'Logs', ...date);
  if (await realpath(dir) !== dir) return;
  const names = (await readdir(dir, {withFileTypes:true})).filter(e => e.isFile() &&
    /^codex-desktop-[a-f0-9-]{36}-\d+-t0-i1-\d{6}-0\.log$/u.test(e.name))
    .map(e => e.name).sort((a,b) => b.slice(-12).localeCompare(a.slice(-12))).slice(0, 12);
  for (const name of names) {
    const file = path.join(dir,name);
    let fd;
    try {
      if (await realpath(file) !== file) continue;
      fd = await open(file, 'r');
      const stat = await fd.stat();
      if (stat.isFile() && await owner(fd,stat.size,pid)) return {file,ino:stat.ino,birth:stat.birthtimeMs};
    } catch { /* A rotated file is not a trusted source. */ }
    finally { await fd?.close(); }
  }
}

let source, retryAt = 0, last;
export async function desktopDispatch(thread) {
  // Opt in per Native process. No discovery, directory reads or timer on a standard installation.
  if (process.platform !== 'win32' || process.env.NATIVE_DESKTOP_EVENTS !== '1' || !uuid.test(thread)) return;
  let fd;
  try {
    if (!source && Date.now() >= retryAt) {
      retryAt = Date.now() + 30000;
      source = await locate(process.ppid);
    }
    if (!source) return;
    if (last?.thread === thread && Date.now() - last.at < 125) return last.read;
    const {file,ino,birth} = source;
    if (await realpath(file) !== file) return;
    fd = await open(file,'r');
    const info = await fd.stat();
    if (info.ino !== ino || info.birthtimeMs !== birth || !info.isFile()) return;
    if (last?.thread === thread && last.size === info.size && last.mtime === info.mtimeMs) return last.read;
    const start = Math.max(0,info.size - maxTail);
    const lines = (await bytes(fd,start,info.size-start)).split('\n');
    if (start) lines.shift();
    const read = desktopDispatchIndex(lines,thread);
    last = {thread,read,size:info.size,mtime:info.mtimeMs,at:Date.now()};
    return read;
  } catch { return; }
  finally { await fd?.close().catch(()=>{}); }
}
