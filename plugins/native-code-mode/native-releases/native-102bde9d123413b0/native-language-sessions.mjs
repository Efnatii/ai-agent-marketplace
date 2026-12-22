import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { PassThrough } from 'node:stream';

// App Server can multiplex several chats on one stdio connection. A chat's
// quota for different directories/interpreters must not also cap other chats.
const THREAD_LIMIT = 12;
export const CONNECTION_CAPACITY = 32;
const OBSERVATION_BYTES = 22 * 1024;
const FILE_CHANGES_BYTES = 4 * 1024;
const PROCESS_DETAILS_BYTES = 6 * 1024;
const PROCESS_LIMIT = 8;
const CHANNELS = ['stdout', 'stderr'];
const FAILURE = 'Сеанс завершился. Его переменные больше недоступны.';
const PYTHON_LIBRARY_UNAVAILABLE = 'Сеанс Python потерял доступ к стандартной библиотеке. Сеанс остаётся открытым.';
const idle = () => Buffer.alloc(0);

export function sessionPathKey(value) {
  // Only drive letters are always case-insensitive. Keep directory names intact.
  return value?.replace(/^[a-z]:/, drive => drive.toUpperCase());
}

// The language driver flushes both raw streams before writing the per-call
// boundary. The token is fresh and kept outside the user namespace.
// Traffic after a boundary belongs to detached work, outside this call.
function split(lane, chunk, marker, pipe) {
  if (lane.status !== null) return;
  const input = lane.tail.length ? Buffer.concat([lane.tail, chunk]) : chunk;
  let index = 0;
  let keep = marker.length + 1;
  let cursor = 0;
  const raw = [];
  lane.pendingObservation = false;
  for (;;) {
    const found = input.indexOf(marker, index);
    if (found < 0 || found + marker.length + 2 > input.length) break;
    const flagIndex = found + marker.length;
    const flag = input[flagIndex];
    const tag = input[flagIndex + 1];
    index = found + 1;
    if (flag !== 48 && flag !== 49) continue;
    if (tag === 5 && flag === 48 && lane.explicitExit) {
      // PowerShell sends this before running user code so a killed cell can
      // still own the observed processes it started.
      const start = flagIndex + 2;
      const end = input.indexOf(0, start);
      if (end === -1 && input.length - start <= 29) {
        keep = input.length - found;
        lane.pendingObservation = true;
        break;
      }
      if (end === -1 || end - start > 29) continue;
      const frame = /^(\d{1,10}) (\d{17,18})$/.exec(input.toString('ascii', start, end));
      if (!frame) continue;
      lane.processStart = {pid:frame[1], start:frame[2]};
      if (found > cursor) raw.push(input.subarray(cursor, found));
      cursor = index = end + 1;
      continue;
    }
    if ((tag === 3 || tag === 4) && flag === 48 && lane.progress) {
      // An observed effect can be recorded even if its cell is later interrupted.
      const start = flagIndex + 2;
      const end = input.indexOf(0, start);
      if (end === -1 && input.length - start <= OBSERVATION_BYTES) {
        keep = input.length - found;
        lane.pendingObservation = true;
        break;
      }
      if (end === -1 || end - start > OBSERVATION_BYTES) continue;
      let detail;
      try { detail = JSON.parse(input.toString('utf8', start, end)); } catch {}
      const [position, line] = tag === 4 && Array.isArray(detail) ? detail : [undefined, detail];
      if (typeof line !== 'string' || !line || /[\r\n\0]/.test(line)) continue;
      if (tag === 4) {
        if (!Number.isInteger(position) || position < 0 || position >= PROCESS_LIMIT) continue;
        if (Buffer.byteLength(line) <= PROCESS_DETAILS_BYTES) lane.progress.launches[position] = line;
      } else {
        const size = Buffer.byteLength(line) + Number(lane.progress.lines.length > 0);
        if (lane.progress.bytes + size <= FILE_CHANGES_BYTES) {
          lane.progress.bytes += size;
          lane.progress.lines.push(line);
        }
      }
      if (found > cursor) raw.push(input.subarray(cursor, found));
      cursor = index = end + 1;
      continue;
    }
    if (tag === 2 && lane.observeEffects) {
      // Language drivers place bounded display details after stderr, outside the original bytes.
      const start = flagIndex + 2;
      const end = input.indexOf(0, start);
      if (end === -1 && input.length - start <= OBSERVATION_BYTES) {
        keep = input.length - found;
        lane.pendingObservation = true;
        break;
      }
      if (end === -1 || end - start > OBSERVATION_BYTES) continue;
      try {
        const { launches, fileChanges, workingDirectory, exitCode, processWindow, libraryUnavailable } =
          JSON.parse(input.toString('utf8', start, end));
        if (lane.explicitExit && flag === 49 && Number.isInteger(exitCode) &&
            exitCode >= -2147483648 && exitCode <= 2147483647 && exitCode !== 0) {
          lane.exitCode = exitCode;
        }
        const absolute = value => typeof value === 'string' && path.isAbsolute(value);
        if (lane.explicitExit) lane.processWindow = processWindow;
        lane.observations = {
          launches: typeof launches === 'string' ? launches : undefined,
          fileChanges: typeof fileChanges === 'string' ? fileChanges : undefined,
          ...(lane.python && flag === 49 && libraryUnavailable === true && { error: PYTHON_LIBRARY_UNAVAILABLE }),
          workingDirectory: absolute(workingDirectory?.start) && absolute(workingDirectory?.end)
            ? { start: workingDirectory.start, end: workingDirectory.end } : undefined,
        };
      } catch {
        // Presentation metadata is optional. The execution status and streams are still valid.
      }
    } else if (tag !== 0) {
      continue;
    }
    if (found > cursor) raw.push(input.subarray(cursor, found));
    for (const bytes of raw) lane.output.write(bytes);
    lane.tail = idle();
    lane.status = flag - 48;
    return;
  }
  const end = Math.max(cursor, input.length - keep);
  lane.tail = end ? Buffer.from(input.subarray(end)) : input;
  if (end > cursor) raw.push(input.subarray(cursor, end));
  let drain = false;
  for (const bytes of raw) if (!lane.output.write(bytes)) drain = true;
  if (drain) {
    pipe.pause();
    lane.output.once('drain', () => pipe.resume());
  }
}

function interruptedLaunchDetails(progress) {
  const lines = progress?.launches.filter(Boolean) ?? [];
  let omitted = 0;
  while (Buffer.byteLength(lines.join('\n')) > PROCESS_DETAILS_BYTES - 128) {
    lines.pop();
    omitted++;
  }
  if (omitted) lines.push('Записей о запуске вне отчёта: ' + omitted);
  return lines.join('\n') || undefined;
}

export function createLanguageSessions(spawnSession, connectionLimit = CONNECTION_CAPACITY) {
  if (!Number.isSafeInteger(connectionLimit) || connectionLimit < THREAD_LIMIT)
    throw Error('Неверный предел языковых сеансов подключения.');
  const kernels = new Map();
  const keyFor = (scope, name, interpreter, directory) =>
    JSON.stringify([scope, name, sessionPathKey(interpreter), sessionPathKey(directory)]);

  function finish(item, status) {
    item.finishedAt = performance.now();
    for (const lane of Object.values(item.lanes)) {
      if (lane.tail.length && !lane.pendingObservation) lane.output.write(lane.tail);
      lane.output.end();
    }
    clearTimeout(item.timer);
    item.resolve(status);
  }

  function closeKernel(kernel, reason) {
    if (kernel.closing) return false;
    kernel.closing = true;
    kernel.reason = reason;
    kernel.child.stdin?.end();
    return true;
  }

  function advance(kernel) {
    if (kernel.active || kernel.closing) return;
    const job = kernel.queue.shift();
    if (!job) return;
    kernel.active = job;
    const token = randomBytes(16).toString('hex');
    job.marker = Buffer.from('\0codex-cell:' + token + ':', 'ascii');
    const frame = JSON.stringify({ token, code: job.args.code, source_type: job.args.source_type, args: job.args.args ?? [] }) + '\n';
    job.dispatchedAt = performance.now();
    job.timer = setTimeout(() => closeKernel(kernel, 'timeout'), job.args.timeout_ms ?? 60000);
    kernel.child.stdin.write(frame, 'utf8', error => {
      if (error && !kernel.closing) closeKernel(kernel, 'transport');
    });
  }

  function boot(id, argv, auth, directory, name) {
    let owned = 0;
    for (const kernel of kernels.values()) if (kernel.owner === auth.thread) owned++;
    // Never evict an idle kernel. Its bindings may be the only copy of a value.
    // The limit is checked before spawn and only for a new key. Existing
    // sessions, reads, cancellation and reset remain available at capacity.
    if (owned >= THREAD_LIMIT) throw Error('В этом чате уже открыто ' + THREAD_LIMIT +
      ' языковых сеансов. Код не выполнялся. Используйте открытый сеанс или mode: "isolated" для разовой задачи.');
    if (kernels.size >= connectionLimit) throw Error('В этом подключении заняты все ' + connectionLimit +
      ' языковых сеансов. Код не выполнялся. Открытые сеансы сохранены. Для отдельной задачи без их переменных используйте mode: "isolated".');
    const { child, processObserver } = spawnSession(argv, auth, directory, name);
    let resolveClose;
    const closed = new Promise(resolve => { resolveClose = resolve; });
    const streams = { stdout: child.stdout, stderr: processObserver?.stream(child.stderr) ?? child.stderr };
    const kernel = { child, streams, closed, owner: auth.thread, scope: auth.scope, active: null, queue: [], closing: false };
    kernels.set(id, kernel);
    child.stdin.on('error', () => { closeKernel(kernel, 'transport'); });
    child.on('error', error => {
      kernel.error = 'Не удалось запустить Codex sandbox: ' + (error.code ?? error.name);
      closeKernel(kernel, 'transport');
    });

    for (const channel of CHANNELS) {
      const stream = streams[channel];
      stream.on('data', chunk => {
        const job = kernel.active;
        if (!job) return;
        split(job.lanes[channel], chunk, job.marker, stream);
        const [out, err] = CHANNELS.map(name => job.lanes[name].status);
        if (out === null || err === null || kernel.closing) return;
        if (out !== err) {
          closeKernel(kernel, 'transport');
          return;
        }
        kernel.active = null;
        const stderr = job.lanes.stderr;
        job.processReport = processObserver?.register(stderr.processWindow);
        finish(job, { code: stderr.exitCode ?? out, signal: null, ...stderr.observations });
        // Let both streams finish processing this packet before the next cell.
        setImmediate(() => advance(kernel));
      });
      stream.on('error', () => closeKernel(kernel, 'transport'));
    }
    child.once('close', async (code, signal) => {
      if (kernels.get(id) === kernel) kernels.delete(id);
      processObserver?.close();
      const stop = ['cancelled', 'timeout'].includes(kernel.reason) ? kernel.reason : undefined;
      const error = kernel.error ?? (stop ? undefined : FAILURE);
      if (kernel.active) {
        const stderr = kernel.active.lanes.stderr;
        kernel.active.processReport = processObserver?.register(
          stderr.processWindow ?? stderr.processStart, !stderr.processWindow);
        const fileChanges = stderr.observations?.fileChanges ?? stderr.progress?.lines.join('\n') ?? undefined;
        const launches = stderr.observations?.launches ?? interruptedLaunchDetails(stderr.progress);
        finish(kernel.active, { code, signal, stop, error, session_lost: true, ...stderr.observations,
          fileChanges:fileChanges || undefined, launches });
      }
      for (const job of kernel.queue) finish(job, { code: null, signal: null, error: 'Код не выполнялся. ' + FAILURE, session_lost: true });
      resolveClose();
    });
    return kernel;
  }

  return {
    async authorize(auth) {
      const previous = [...kernels.values()].filter(k => k.owner === auth.thread && k.scope !== auth.scope);
      for (const kernel of previous) closeKernel(kernel, 'cancelled');
      if (previous.length) await Promise.all(previous.map(kernel => kernel.closed));
    },
    run(name, args, argv, auth, interpreter, directory) {
      const id = keyFor(auth.scope, name, interpreter, directory);
      const kernel = kernels.get(id) ?? boot(id, argv, auth, directory, name);
      if (kernel.closing) throw Error('Предыдущий сеанс ещё закрывается. Дождитесь его завершения.');
      const lanes = Object.fromEntries(CHANNELS.map(channel => {
        const output = new PassThrough();
        output.on('error', () => kernel.streams[channel].resume());
        const observeEffects = channel === 'stderr' && ['python', 'bun', 'powershell'].includes(name);
        const progress = channel === 'stderr' && ['bun', 'python'].includes(name)
          ? {lines:[], bytes:0, launches:[]} : undefined;
        return [channel, { output, tail: idle(), status: null, observeEffects, progress,
          explicitExit: channel === 'stderr' && name === 'powershell', python: name === 'python' }];
      }));
      let resolve;
      const done = new Promise(ok => { resolve = ok; });
      const job = { lanes, args, resolve, enqueuedAt:performance.now() };
      kernel.queue.push(job);
      advance(kernel);
      return {
        stdout: lanes.stdout.output, stderr: lanes.stderr.output, done,
        readProcessReport: settle => job.processReport?.read(settle),
        followProcessReport: update => job.processReport?.follow(update),
        get executionWindow() {
          const {dispatchedAt, finishedAt} = job;
          if (dispatchedAt === undefined || finishedAt === undefined) return;
          return {
            kind:'session',
            started_at_ms:Math.round(performance.timeOrigin + dispatchedAt),
            finished_at_ms:Math.round(performance.timeOrigin + finishedAt),
          };
        },
        get timing() {
          const {enqueuedAt, dispatchedAt, finishedAt} = job;
          const end = finishedAt ?? performance.now();
          return {
            dispatch: dispatchedAt !== undefined ? 'dispatched' : finishedAt !== undefined ? 'not_dispatched' : 'queued',
            queued_ms: Math.round((dispatchedAt ?? end) - enqueuedAt),
            ...(dispatchedAt !== undefined && {after_dispatch_ms:Math.round(end - dispatchedAt)}),
          };
        },
        cancel(reason) {
          if (kernel.active === job) return closeKernel(kernel, reason);
          else {
            const index = kernel.queue.indexOf(job);
            if (index >= 0) {
              kernel.queue.splice(index, 1);
              finish(job, { code: null, signal: null, stop: reason });
              return true;
            }
          }
          return false;
        },
      };
    },
    async reset(scope, name, interpreter, directory) {
      const kernel = kernels.get(keyFor(scope, name, interpreter, directory));
      if (!kernel) return false;
      closeKernel(kernel, 'cancelled');
      await kernel.closed;
      return true;
    },
    async close() {
      const active = [...kernels.values()];
      for (const kernel of active) closeKernel(kernel, 'cancelled');
      await Promise.all(active.map(kernel => kernel.closed));
    },
  };
}
