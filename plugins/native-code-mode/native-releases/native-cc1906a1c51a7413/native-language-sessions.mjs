import { randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { PassThrough } from 'node:stream';

// On Windows the interpreter command line already carries the bootstrap.
// Send only our two immutable helpers on stdin, once per Bun process, when
// there is actually an import. User paths are resolved in Bun, never here.
let cachedBunImports;
function bunImportPayload() {
  try {
    return cachedBunImports ??= ['native-bun-imports.mjs','es-module-lexer.minimal.mjs'].map(file=>
      'data:text/javascript;base64,' + readFileSync(new URL(file,import.meta.url),'base64'));
  } catch {
    // A damaged optional helper must not stall the session queue.
    return undefined;
  }
}

// App Server can multiplex several chats on one stdio connection. A chat's
// quota for different directories/interpreters must not also cap other chats.
import {VALUE_BYTES} from './native-value-codec.mjs';
import {nameForSession} from './native-inline-routing.mjs';
export const THREAD_LIMIT = 12;
export const CONNECTION_CAPACITY = 32;
// One stdio server can serve many threads. The job ledger limits concurrent
// jobs, not the number of inactive contexts kept under their own leases.
// Budget 256 MiB per process for each of the two runtime pools. Extend the
// baseline only with enough actual headroom. Never reclaim another owner's
// idle state early or evict a busy kernel to satisfy a new request.
export function residentCapacity(total=os.totalmem(),available=process.availableMemory?.()??os.freemem()) {
  const MiB=1024*1024;
  if(!Number.isFinite(total)||!Number.isFinite(available)||available<Math.max(2048*MiB,total/10)+256*MiB)
    return CONNECTION_CAPACITY;
  return Math.max(CONNECTION_CAPACITY,Math.floor(total/(512*MiB)));
}
// A soft limit only for auto-scheduled work. Keep live, named and main
// sessions untouched, including if a burst of other apps uses their headroom.
export function automaticCapacity(language,free=Math.min(os.freemem(),process.availableMemory?.()??Infinity),
    cpus=os.availableParallelism(),active=0,hot=0){
  const mib=Math.max(0,Math.floor(free/1048576));
  const reserve=language==='powershell'?288:language==='python'?384:192;
  const memLimit=Number.isFinite(mib)?Math.max(1,Math.floor((mib-768)/reserve)):1;
  const cpuLimit=Math.max(1,Math.floor(cpus/2)-Math.floor(active/3));
  return Math.max(1,Math.min(THREAD_LIMIT,memLimit,cpuLimit,Math.max(2,2+Math.ceil(Math.log2(1+hot)))));
}
const OBSERVATION_BYTES = 22 * 1024;
const FILE_CHANGES_BYTES = 4 * 1024;
const PROCESS_DETAILS_BYTES = 6 * 1024;
const PROCESS_LIMIT = 8;
const CHANNELS = ['stdout', 'stderr'];
const FAILURE = 'Сеанс завершился. Его переменные больше недоступны.';
export const IDLE_MS = 300_000;
export function recoveryNotice(reason, language) {
  const label = ({js:'Node.js', python:'Python', powershell:'PowerShell', bun:'Bun'})[language] ?? language;
  const cause = reason === 'idle' ? 'после 300 секунд простоя' :
    reason === 'repl_idle' ? 'после штатного сброса REPL до исполнения' :
    reason === 'memory' ? 'после исчерпания памяти ядра' :
    reason === 'timeout' ? 'после превышения времени выполнения' :
    reason === 'cancelled' ? 'после отмены' : 'после потери связи с ядром';
  return label + ' · новый сеанс ' + cause + '. Прежние переменные и импорты утрачены. Предыдущий код не повторялся.';
}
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
      const limit=OBSERVATION_BYTES+(lane.expectValue?VALUE_BYTES:0)+(lane.python?92*1024:0);
      if (end === -1 && input.length - start <= limit) {
        keep = input.length - found;
        lane.pendingObservation = true;
        break;
      }
      if (end === -1 || end - start > limit) continue;
      try {
        const { launches, fileChanges, workingDirectory, exitCode, processWindow, libraryUnavailable, exported, presentation } =
          JSON.parse(input.toString('utf8', start, end));
        if (lane.explicitExit && flag === 49 && Number.isInteger(exitCode) &&
            exitCode >= -2147483648 && exitCode <= 2147483647 && exitCode !== 0) {
          lane.exitCode = exitCode;
        }
        const absolute = value => typeof value === 'string' && path.isAbsolute(value);
        if (lane.explicitExit) lane.processWindow = processWindow;
        lane.observations = {
          ...(lane.expectValue && flag===48 && exported && {exported}),
          ...(lane.python && flag===48 && presentation && {presentation}),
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
    if (raw.length) lane.hasData = true;
    for (const bytes of raw) lane.output.write(bytes);
    lane.tail = idle();
    lane.status = flag - 48;
    return;
  }
  const end = Math.max(cursor, input.length - keep);
  lane.tail = end ? Buffer.from(input.subarray(end)) : input;
  if (end > cursor) raw.push(input.subarray(cursor, end));
  let drain = false;
  if (raw.length) lane.hasData = true;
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

export function createLanguageSessions(spawnSession, connectionLimit, clock = globalThis) {
  const capacity=()=>connectionLimit??residentCapacity();
  if (connectionLimit!==undefined && (!Number.isSafeInteger(connectionLimit) || connectionLimit < THREAD_LIMIT))
    throw Error('Неверный предел языковых сеансов подключения.');
  const kernels = new Map();
  const restarts = new Map();
  function noteLoss(id, reason) {
    restarts.delete(id);
    restarts.set(id, reason);
    if (restarts.size > capacity() * 2) restarts.delete(restarts.keys().next().value);
  }
  function clearIdle(kernel) {
    if (kernel.idleTimer !== undefined) clock.clearTimeout(kernel.idleTimer);
    kernel.idleTimer = undefined;
  }
  function armIdle(kernel) {
    if (kernel.active || kernel.queue.length || kernel.closing || kernel.idleTimer !== undefined) return;
    kernel.idleTimer = clock.setTimeout(() => {
      kernel.idleTimer = undefined;
      if (kernel.active || kernel.queue.length || kernel.closing || kernels.get(kernel.id) !== kernel) return;
      noteLoss(kernel.id, 'idle');
      closeKernel(kernel, 'idle');
    }, IDLE_MS);
    kernel.idleTimer.unref?.();
  }
  const keyFor = (scope, name, interpreter, directory, slot='main') =>
    JSON.stringify([scope, name, sessionPathKey(interpreter), sessionPathKey(directory),slot]);
  // A kernel's FIFO begins at run(). Preserve wire order through asynchronous
  // preparation too. Release on enqueue, never on exit or while a client polls.
  const dispatchTails = new Map();
  async function acquireDispatch(scope, name, interpreter, directory, slot) {
    const id = keyFor(scope, name, interpreter, directory, slot);
    const previous = dispatchTails.get(id);
    let unlock;
    const tail = new Promise(resolve => { unlock = resolve; });
    dispatchTails.set(id, tail);
    if (previous) await previous;
    return () => {
      if (dispatchTails.get(id) === tail) dispatchTails.delete(id);
      unlock();
    };
  }
  // An implicit inline call must always see its previous variables. Concurrent
  // files can spill to an idle worker. Explicit "auto" never uses the interactive
  // main session. Pinned names queue behind the same owner, never a different PID.
  function chooseSlot(args,get) {
    const primary=nameForSession(args);
    const free=k=>!k||(!k.active&&!k.queue.length&&!k.closing);
    if(primary!=='auto'&&(args.session_id!==undefined||!args.script_path||free(get(primary))))return primary;
    // Keep the guest dispatcher separate from general-purpose Python workers.
    const prefix=args[Symbol.for('native-execution/guest-pool')]?'lab-guest-':'worker-';
    let vacant,shortest,lanes=0,recent=0;
    for(let n=1;n<=THREAD_LIMIT;n++){
      const label=prefix+n;
      const k=get(label);
      if(!k){vacant??=label;continue;}
      if(free(k))return label;
      lanes++;recent+=k.calls??0;
      if(!k.closing&&(!shortest||k.queue.length<get(shortest).queue.length))shortest=label;
    }
    let owned=0;
    for(const k of kernels.values())if(k.owner===args.owner)owned++;
    const budget=automaticCapacity(args.engine,undefined,undefined,kernels.size-owned,recent);
    if(vacant&&owned<THREAD_LIMIT&&kernels.size<capacity()&&(lanes<budget||!shortest))return vacant;
    if(shortest)return shortest;
    if(primary!=='auto'&&get(primary))return primary;
    return vacant??prefix+'1';
  }

  function finish(item, status) {
    // Cancellation can happen before dispatch. Completed jobs retain timing
    // and effects, never the queue's reference to executable input or values.
    item.args = undefined;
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
    clearIdle(kernel);
    kernel.closing = true;
    kernel.reason = reason;
    kernel.child.stdin?.end();
    return true;
  }

  function advance(kernel) {
    if (kernel.active || kernel.closing) return;
    const job = kernel.queue.shift();
    if (!job) return armIdle(kernel);
    clearIdle(kernel);
    kernel.active = job;
    const token = randomBytes(16).toString('hex');
    job.marker = Buffer.from('\0codex-cell:' + token + ':', 'ascii');
    // The kernel also compares the exact inline source. A diagnostic of any
    // kind, even a successful compile warning, requires a fresh parse.
    const bunImports = kernel.language==='bun' && !kernel.sentImports &&
      typeof job.args.code==='string' && job.args.code.includes('import') ? bunImportPayload() : undefined;
    if (bunImports) kernel.sentImports=true;
    const frame = JSON.stringify({ token, bunImports, code: job.args.code, script:job.args.script_path, source_type: job.args.source_type,
      args: job.args.args ?? [], exchange:job.args.exchange,
      ...(kernel.language==='bun'&&job.args[Symbol.for('native-execution/bun-rerun')]&&{rerun:true}),
      ...(kernel.clean && job.args.exchange && {reusePrepared:true}) }) + '\n';
    job.dispatchedAt = performance.now();
    job.timer = setTimeout(() => closeKernel(kernel, 'timeout'), job.args.timeout_ms ?? 60000);
    job.args = undefined;
    // Feed the fixed session module before the first cell, exactly once for
    // each kernel, including a restart. Only the cell counts as a user job.
    const packet = kernel.bootFrame ? kernel.bootFrame + frame : frame;
    kernel.bootFrame = undefined;
    kernel.child.stdin.write(packet, 'utf8', error => {
      if (error && !kernel.closing) closeKernel(kernel, 'transport');
    });
  }

  function boot(id, argv, auth, directory, name) {
    let owned = 0;
    for (const kernel of kernels.values()) if (kernel.owner === auth.thread) owned++;
    // Capacity must never evict a kernel before its own idle deadline.
    // The limit is checked before spawn and only for a new key. Existing
    // sessions, reads, cancellation and reset remain available at capacity.
    if (owned >= THREAD_LIMIT) throw Error('В этом чате уже открыто ' + THREAD_LIMIT +
      ' языковых сеансов. Код не выполнялся. Используйте открытый сеанс или mode: "isolated" для разовой задачи.');
    if (kernels.size >= capacity()) throw Error('В этом подключении уже открыто ' + kernels.size +
      ' языковых сеансов. Для нового процесса недостаточно свободного резерва. Код не выполнялся. Открытые сеансы сохранены. Дождитесь освобождения или используйте существующий сеанс.');
    const { child, processObserver } = spawnSession(argv, auth, directory, name);
    let resolveClose;
    const closed = new Promise(resolve => { resolveClose = resolve; });
    const streams = { stdout: child.stdout, stderr: processObserver?.stream(child.stderr) ?? child.stderr };
    const kernel = { id, bootFrame:argv.bootFrame, language:name, child, streams, closed, owner: auth.thread, scope: auth.scope, active: null, queue: [], closing: false,
      restart:restarts.get(id) };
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
        kernel.ready = true;
        restarts.delete(id);
        const stderr = job.lanes.stderr;
        kernel.clean = out === 0 && !stderr.hasData;
        job.processReport = processObserver?.register(stderr.processWindow);
        finish(job, { code: stderr.exitCode ?? out, signal: null, ...stderr.observations,
          ...(kernel.restart && {recovery:kernel.restart}) });
        kernel.restart = undefined;
        // Let both streams finish processing this packet before the next cell.
        if(kernel.oneShot)closeKernel(kernel,'completed');
        else setImmediate(() => advance(kernel));
      });
      stream.on('error', () => closeKernel(kernel, 'transport'));
    }
    child.once('close', async (code, signal) => {
      clearIdle(kernel);
      if (kernels.get(id) === kernel) {
        kernels.delete(id);
        if (!kernel.expectedClose && (kernel.ready || kernel.active || kernel.restart)) {
          noteLoss(id, kernel.reason ?? 'connection');
        }
      }
      processObserver?.close();
      const stop = ['cancelled', 'timeout'].includes(kernel.reason) ? kernel.reason : undefined;
      const error = kernel.error ?? (stop ? undefined : FAILURE + ' Следующий вызов получит новое ядро. Код мог выполниться частично и не повторялся.');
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
    acquireDispatch,
    async waitForIdleClose(scope, name, interpreter, directory, slot) {
      const kernel = kernels.get(keyFor(scope, name, interpreter, directory,slot));
      if (kernel?.closing && kernel.reason === 'idle') await kernel.closed;
    },
    async authorize(auth) {
      const previous = [...kernels.values()].filter(k => k.owner === auth.thread && k.scope !== auth.scope);
      for (const kernel of previous) {
        kernel.expectedClose = true;
        closeKernel(kernel, 'cancelled');
      }
      if (previous.length) await Promise.all(previous.map(kernel => kernel.closed));
    },
    run(name, args, argv, auth, interpreter, directory, admissionMs) {
      const key=slot=>keyFor(auth.scope,name,interpreter,directory,slot);
      // A one-off guest needs the full framed protocol but must not share a
      // named, automatic or persistent kernel. The private slot is not a valid
      // user session name and is never exposed as a reusable session.
      const oneShot=args[Symbol.for('native-execution/guest-once')]===true;
      const slot=oneShot?'!once-'+randomBytes(16).toString('hex'):
        chooseSlot({...args,owner:auth.thread,engine:name},s=>kernels.get(key(s)));
      const id = key(slot);
      const cold=!kernels.has(id);
      const bootAt=performance.now();
      const kernel = kernels.get(id) ?? boot(id, argv, auth, directory, name);
      if(oneShot){kernel.oneShot=true;kernel.expectedClose=true;}
      const launchMs=Math.round((performance.now()-bootAt)*100)/100;
      kernel.calls=Math.min((kernel.calls??0)+1,1000000);
      if (kernel.closing) throw Error('Предыдущий сеанс ещё закрывается. Дождитесь его завершения.');
      const lanes = Object.fromEntries(CHANNELS.map(channel => {
        const output = new PassThrough();
        output.on('error', () => kernel.streams[channel].resume());
        const observeEffects = channel === 'stderr' && ['python', 'bun', 'powershell', 'js'].includes(name);
        const progress = channel === 'stderr' && ['bun', 'python'].includes(name)
          ? {lines:[], bytes:0, launches:[]} : undefined;
        return [channel, { output, tail: idle(), status: null, observeEffects, progress,
          expectValue:channel==='stderr'&&args.exchange?.save===true,
          explicitExit: channel === 'stderr', python: name === 'python' }];
      }));
      let resolve;
      const done = new Promise(ok => { resolve = ok; });
      const job = { lanes, args, resolve, enqueuedAt:performance.now() };
      clearIdle(kernel);
      kernel.queue.push(job);
      advance(kernel);
      return {
        stdout: lanes.stdout.output, stderr: lanes.stderr.output, done,sessionId:oneShot?undefined:slot,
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
            ...(admissionMs !== undefined && {admission_ms:admissionMs}),
            ...(cold&&{spawn_ms:launchMs}),kernel:cold?'new':'warm',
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
    async reset(scope, name, interpreter, directory,slot) {
      const id = keyFor(scope, name, interpreter, directory,slot);
      restarts.delete(id);
      const kernel = kernels.get(id);
      if (!kernel) return false;
      kernel.expectedClose = true;
      closeKernel(kernel, 'cancelled');
      await kernel.closed;
      return true;
    },
    async close() {
      const active = [...kernels.values()];
      for (const kernel of active) {
        kernel.expectedClose = true;
        closeKernel(kernel, 'cancelled');
      }
      restarts.clear();
      await Promise.all(active.map(kernel => kernel.closed));
    },
  };
}
