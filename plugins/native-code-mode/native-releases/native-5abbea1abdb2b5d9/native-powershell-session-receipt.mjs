import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { Transform } from 'node:stream';
import { setTimeout as delay } from 'node:timers/promises';
import { describeLaunchArguments, renderObservedProcesses } from './native-process-launch-details.mjs';

const maxFrameBytes = 8192;
const rememberedWindows = 1024;
const displayLimit = 12;
const consoleHost = path.win32.join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', 'conhost.exe').toLowerCase();
const fileTime = value => /^\d{17,18}$/.test(value) ? BigInt(value) : undefined;
const processId = value => /^[1-9]\d{0,9}$/.test(value) && Number(value) <= 0xffffffff;

// Only the supervisor's private event stream may supply a sample. A value from
// the child's stdout, stderr or arguments is never evidence of its directory.
function sampledDirectory(value) {
  if (!value || value.length > 5464 || !/^[A-Za-z0-9+/]+={0,2}$/.test(value)) return;
  const bytes = Buffer.from(value, 'base64');
  if (bytes.toString('base64') !== value) return;
  let directory;
  try { directory = new TextDecoder('utf-8', {fatal:true}).decode(bytes); } catch { return; }
  if (directory.length > 1024 || /[\p{C}\u0060\u2028\u2029]/u.test(directory)) return;
  if (!/^(?:[a-z]:\\|\\\\[^\\?.][^\\]*\\[^\\]+(?:\\|$))/i.test(directory)) return;
  if (directory.slice(2).includes(':')) return;
  if (/(?:^|\\)\.{1,2}(?:\\|$)|[<>|"/*?]/.test(directory)) return;
  return directory;
}

function readArguments(encoded, executable) {
  if (!encoded || encoded.length > 1800 || !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) return undefined;
  const tokens = Buffer.from(encoded, 'base64').toString('utf8').split('\0');
  if (tokens[0] !== 'argv' || tokens.length > 14) return undefined;
  return describeLaunchArguments(executable, tokens);
}

export function observePowerShellSession({ isolated = false } = {}) {
  const nonce = randomUUID();
  const greeting = Buffer.from('\0native-windows-job-session-v2 ' + nonce + '\0', 'ascii');
  const records = new Map(), windows = [], listeners = new Map();
  let closed = false, limit = false, root, lastEnd;

  function parse(line) {
    if (line === 'limit') {
      limit = true;
      return;
    }
    const [kind, id, third, fourth, encoded, argumentsField] = line.split(' ');
    if (!processId(id)) return;
    if (kind === 'start' && !records.has(id) && records.size < 512) {
      const start = fileTime(fourth);
      if (!start || !processId(third) || !encoded || encoded.length > 5600 ||
          !/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) return;
      const target = Buffer.from(encoded, 'base64').toString('utf8');
      if (!path.win32.isAbsolute(target) || target.length > 1024) return;
      const display = target.replace(/[\p{C}\u0060]/gu, '·');
      const executable = path.win32.basename(display).slice(0, 300);
      const args = readArguments(argumentsField, executable);
      records.set(id, {start, parent:third, executable, target:display, args, system:path.win32.normalize(target).toLowerCase() === consoleHost});
    } else if (kind === 'cwd' && records.has(id)) {
      const record = records.get(id);
      if (encoded !== undefined || record.end !== undefined || record.system ||
          fileTime(third) !== record.start || record.cwd !== undefined) return;
      record.cwd = sampledDirectory(fourth);
    } else if (kind === 'exit' && records.has(id)) {
      const record = records.get(id);
      const end = fileTime(third);
      if (end === undefined || end < record.start) return;
      record.end = end;
      record.code = /^\d{1,10}$/.test(fourth) && Number(fourth) <= 0xffffffff ? Number(fourth) : null;
    }
  }

  function assign(record) {
    if (record.owner) return record.owner;
    if (record.parent === root) {
      record.owner = windows.find(window => window.start <= record.start &&
        (window.end === undefined || record.start <= window.end));
    } else {
      const parent = records.get(record.parent);
      // Handles are held by the supervisor so a recorded PID is never recycled.
      if (parent && parent.start <= record.start && (!parent.end || parent.end >= record.start) && parent !== record) {
        record.owner = assignAncestor(parent, new Set([record]));
      }
    }
    return record.owner;
  }

  function assignAncestor(record, visited) {
    if (record.owner || record.parent === root) return assign(record);
    const parent = records.get(record.parent);
    if (!parent || visited.has(parent) || parent.start > record.start || parent.end && parent.end < record.start) return;
    visited.add(parent);
    return assignAncestor(parent, visited);
  }

  function stream(source) {
    let tail = Buffer.alloc(0);
    let started = false, finished = false;
    const decoder = new Transform({
      transform(chunk, _encoding, done) {
        if (finished) return done(null, chunk);
        const data = tail.length ? Buffer.concat([tail, chunk]) : chunk;
        tail = Buffer.alloc(0);
        let cursor = 0;
        if (!started) {
          const found = data.indexOf(greeting);
          if (found < 0) {
            // Preserve launcher diagnostics, buffering only a possible split greeting.
            const first = Math.max(0, data.length - greeting.length + 1);
            cursor = data.length;
            for (let at = data.indexOf(0, first); at >= 0; at = data.indexOf(0, at + 1)) {
              if (!greeting.subarray(0, data.length - at).equals(data.subarray(at))) continue;
              cursor = at;
              tail = Buffer.from(data.subarray(at));
              break;
            }
            return done(null, data.subarray(0, cursor));
          }
          if (found) this.push(data.subarray(0, found));
          cursor = found + greeting.length;
          started = true;
        }
        let observed = false;
        while (data.length - cursor >= 3) {
          const kind = data[cursor], size = data.readUInt16LE(cursor + 1);
          if (size > maxFrameBytes || kind > 2 || (kind === 2 && size !== 0))
            return done(Error('Некорректный поток наблюдений PowerShell.'));
          const end = cursor + 3 + size;
          if (data.length < end) break;
          if (kind === 2) {
            finished = true;
            close();
            return done(null, data.subarray(end));
          }
          const body = data.subarray(cursor + 3, end);
          if (kind === 0) this.push(body);
          else {
            parse(body.toString('ascii'));
            observed = true;
          }
          cursor = end;
        }
        if (observed) publish();
        tail = Buffer.from(data.subarray(cursor));
        done();
      },
      flush(done) {
        if (!started && tail.length) this.push(tail);
        close();
        done();
      },
    });
    source.once('error', error => decoder.destroy(error));
    return source.pipe(decoder);
  }

  function snapshot(children) {
    const rows = children.slice(0, displayLimit).map(child => ({
      executable:child.executable, ...(child.target !== child.executable && {target:child.target}),
      args:child.args ?? [], cwd:child.cwd ?? null,
      state:child.end ? 'exited' : closed ? 'started' : 'exit_pending',
      exitCode:child.code ?? null,
    }));
    const sections = [];
    if (children.length) {
      sections.push('Дочерние процессы PowerShell',
        renderObservedProcesses({ records:rows, omitted:children.length - rows.length }, { plain:true, sampled:true }));
      if (!rows.some(row => row.cwd)) sections.push('Рабочая папка дочерних процессов недоступна.');
      if (children.slice(0, displayLimit).some(child => child.args === undefined))
        sections.push('Для некоторых запусков аргументы недоступны.');
    }
    if (limit) sections.push('Достигнут предел наблюдения за процессами этого сеанса.');
    return {
      text:sections.join('\n') || undefined,
      running:children.some(child => child.end === undefined),
    };
  }

  function publish() {
    if (!listeners.size) return;
    const groups = new Map([...listeners.keys()].map(window => [window, []]));
    for (const record of records.values()) {
      if (!record.system) groups.get(assign(record))?.push(record);
    }
    for (const [window, listener] of listeners) {
      const {text, running} = snapshot(groups.get(window));
      if (text !== listener.last && listener.update(text)) listener.last = text;
      if (!running && text === listener.last) listeners.delete(window);
    }
  }

  function follow(window, update) {
    const {text, running} = readWindow(window);
    const saved = update(text);
    if (closed || (!running && saved)) return;
    listeners.set(window, {update,last:saved ? text : undefined});
  }

  function readWindow(window) {
    return snapshot([...records.values()].filter(record => !record.system && assign(record) === window));
  }

  function close() {
    closed = true;
    publish();
    listeners.clear();
  }

  if (isolated) {
    return {
      option:['--process-stream-receipt', nonce],
      stream,
      readJob:() => snapshot([...records.values()].filter(record => !record.system)).text,
      close,
    };
  }
  return {
    option:['--session-receipt', nonce],
    stream,
    register(frame, interrupted = false) {
      const start = fileTime(frame?.start), end = fileTime(frame?.end), pid = frame?.pid;
      if (!start || (interrupted ? end !== undefined : !end || end < start) ||
          !processId(pid) || (root && pid !== root) || (lastEnd && lastEnd >= start)) return;
      root = pid;
      lastEnd = end;
      const window = {start, end};
      windows.push(window);
      if (windows.length > rememberedWindows) windows.shift();
      return {
        async read(settle = false) {
          // A synchronous program can terminate just before the cell frame.
          // Give its independent supervisor one bounded chance to publish.
          if (settle && !closed && readWindow(window).running) {
            await delay(20);
          }
          publish();
          return readWindow(window);
        },
        follow:update => follow(window, update),
      };
    },
    close,
  };
}
