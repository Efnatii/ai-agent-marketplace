// Drive Bun's built-in REPL over the existing per-cell protocol, without a terminal or history.
import { dlopen, FFIType, ptr } from 'bun:ffi';
import { AsyncLocalStorage } from 'node:async_hooks';
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';
import path from 'node:path';
import { Recoverable, start } from 'node:repl';
import { PassThrough, Readable, Writable } from 'node:stream';
import { isProxy } from 'node:util/types';

const stdout = process.stdout, stderr = process.stderr;
const writeObservation = stderr.write.bind(stderr);
// The script input channel is not the session's transport.
Object.defineProperty(process, 'stdin', { configurable: true, value: Readable.from([]) });
const file = path.join(process.cwd(), 'native-bun-cell.js');
const managedModules = process.env.NODE_PATH;
let resolveImports;
const contextError = new AsyncLocalStorage();
const launchLimit = 8;
const own = Object.getOwnPropertyDescriptor;
let processImageQuery;

function readBunProcessImage(pid) {
  if (process.platform !== 'win32') return;
  processImageQuery ??= dlopen('kernel32.dll', {
    OpenProcess: { args: [FFIType.u32, FFIType.i32, FFIType.u32], returns: FFIType.ptr },
    QueryFullProcessImageNameW: {
      args: [FFIType.ptr, FFIType.u32, FFIType.ptr, FFIType.ptr], returns: FFIType.i32,
    },
    CloseHandle: { args: [FFIType.ptr], returns: FFIType.i32 },
  });
  const { OpenProcess, QueryFullProcessImageNameW, CloseHandle } = processImageQuery.symbols;
  const handle = OpenProcess(0x1000, 0, pid); // PROCESS_QUERY_LIMITED_INFORMATION
  if (!handle) return;
  try {
    const image = Buffer.alloc(65536);
    const length = new Uint32Array([image.length / 2]);
    if (QueryFullProcessImageNameW(handle, 0, ptr(image), ptr(length))) {
      return image.toString('utf16le', 0, length[0] * 2);
    }
  } finally {
    CloseHandle(handle);
  }
}

function describeBunLaunch([input, options]) {
  const arrayForm = Array.isArray(input);
  const settings = arrayForm ? options : input;
  if (settings != null) {
    if (typeof settings !== 'object' || isProxy(settings)) return;
    const prototype = Object.getPrototypeOf(settings);
    if (prototype !== null && (isProxy(prototype) || Object.getPrototypeOf(prototype) !== null ||
      own(prototype,'cmd') || own(prototype,'cwd'))) return;
  }
  // Read descriptors only. Bun reads getters and proxies itself.
  const cmd = arrayForm ? input : own(settings ?? {}, 'cmd')?.value;
  const cwd = own(settings ?? {}, 'cwd');
  if (cwd && (!Object.hasOwn(cwd,'value') ||
      (cwd.value !== undefined && (typeof cwd.value !== 'string' || !cwd.value)))) return;
  if (!Array.isArray(cmd) || isProxy(cmd)) return;
  const args = [];
  for (let index = 0; index < Math.min(cmd.length, 14); index++) {
    const value = own(cmd,index)?.value;
    if (typeof value !== 'string') return;
    args.push(value);
  }
  if (args[0]) return describeLaunch(args[0], args, cwd?.value);
}

function publishBunLaunch(cell, position, row) {
  try {
    const detail = renderObservedProcesses({records:[row]}, {plain:true});
    writeObservation(cell.processPrefix + JSON.stringify([position, detail]) + '\0', () => {});
  } catch { /* Keep process observation separate from user execution. */ }
}

function observeBunLaunch(target, receiver, args, sync) {
  const cell = contextError.getStore();
  if (!cell?.reject) return Reflect.apply(target,receiver,args);
  let row;
  try { row = describeBunLaunch(args); } catch {}
  if (!row) return Reflect.apply(target,receiver,args);
  if (cell.launches.length === launchLimit) {
    cell.omitted = Math.min(maxCountedOmissions,cell.omitted+1);
    return Reflect.apply(target,receiver,args);
  }
  const position = cell.launches.length;
  cell.launches.push(row);
  let child;
  try {
    child = Reflect.apply(target,receiver,args);
  } catch (error) {
    row.state = 'launch_failed';
    publishBunLaunch(cell, position, row);
    throw error;
  }
  row.state = 'started';
  try {
    if (sync) {
      row.exitCode = own(child,'exitCode')?.value ?? null;
      row.signal = own(child,'signalCode')?.value ?? null;
      row.state = 'exited';
    } else {
      const prototype = Object.getPrototypeOf(child);
      const getExitCode = own(prototype, 'exitCode')?.get;
      const getSignal = own(prototype, 'signalCode')?.get;
      // Sample the native getters at the cell boundary. Do not wait for a detached child.
      row.readStatus = () => {
        row.exitCode = getExitCode?.call(child) ?? null;
        row.signal = getSignal?.call(child) ?? null;
        if (getExitCode) row.state = row.exitCode === null && row.signal === null ? 'running' : 'exited';
      };
      // Query a live subprocess before the user can await it. Synchronous children have already exited.
      const image = readBunProcessImage(child.pid);
      if (image) {
        const observed = describeLaunch(image, [image], row.cwd);
        row.executable = observed.executable;
        row.target = observed.target;
      }
    }
  } catch {}
  publishBunLaunch(cell, position, row);
  return child;
}

for (const name of ['spawn','spawnSync']) {
  Bun[name] = new Proxy(Bun[name], {
    apply(target, receiver, args) { return observeBunLaunch(target, receiver, args, name === 'spawnSync'); },
  });
}

const observeBunFile = observeNamedFiles(() => {
  const cell = contextError.getStore();
  if (cell?.reject) return cell;
}, (cell, line) => {
  cell.fileChanges.push(line);
  writeObservation(cell.progressPrefix + JSON.stringify(line) + '\0', () => {});
}, 'Bun');
const bunFilePrototype = Object.getPrototypeOf(Bun.file(file));
const bunFileName = own(bunFilePrototype, 'name')?.get;

function describeBunFile(operation, target) {
  if (target && typeof target === 'object' && !isProxy(target) &&
      Object.getPrototypeOf(target) === bunFilePrototype) {
    target = bunFileName?.call(target);
  }
  const location = displayLocalFilePath(target);
  if (location) return operation + ' · ' + location;
}

observeBunFile(Bun, 'write', 'promise', ([target]) => describeBunFile('Запись', target));
observeBunFile(bunFilePrototype, 'delete', 'promise', (_, file) => describeBunFile('Удаление', file));

function observedBoundary(boundary, observation) {
  try {
    for (const row of observation.launches) {
      try { row.readStatus?.(); } catch {}
    }
    const launches = renderObservedProcesses({records:observation.launches, omitted:observation.omitted}, {plain:true});
    const fileChanges = observation.fileChanges.join('\n');
    if (launches || fileChanges || observation.exitCode || observation.exported) {
      const metadata = Buffer.from(JSON.stringify({launches, fileChanges: fileChanges || undefined, exitCode:observation.exitCode, exported:observation.exported}), 'utf8');
      return Buffer.concat([boundary.subarray(0,-1),Buffer.from([2]), metadata,Buffer.from([0])]);
    }
  } catch {}
  return boundary;
}

const replInput = new PassThrough();
const replOutput = new Writable({ write(_chunk, _encoding, done) { done(); } });
const repl = start({
  input: replInput, output: replOutput, prompt: '', terminal: false,
  handleError(error) {
    const reject = contextError.getStore()?.reject;
    if (!reject) return 'unhandled';
    reject(error);
    return 'ignore';
  },
});
Object.assign(repl.context, {
  console, require: createRequire(file), __filename: file, __dirname: path.dirname(file),
});
for (const ctx of new Set([globalThis,repl.context]))exposeNativeInputs(ctx,()=>ctx.nativeValues);
const transpiler = new Bun.Transpiler({ loader: 'ts', target: 'bun' });

const javascriptParser = new Bun.Transpiler({ loader: 'js', target: 'bun' });
function bunReplSource(code) {
  if (!code.trimStart().startsWith('{')) return code;
  try {
    // Keep expressions accepted by the REPL's implicit object-literal syntax.
    javascriptParser.transformSync('(' + code.trimEnd() + '\n)');
    return code;
  } catch {
    // A leading semicolon selects statement parsing. Never retry evaluation.
    return ';' + code;
  }
}
const write = (stream, value) => new Promise((resolve, reject) => stream.write(value, error => error ? reject(error) : resolve()));
const evaluate = async (code, cell) => {
  try {
    return await new Promise((resolve, reject) => {
      cell.reject = error => reject(error instanceof Recoverable ? (error.err ?? error) : error);
      contextError.run(cell, () => repl.eval(code, repl.context, file, (error, result) => {
        if (error) cell.reject?.(error);
        else resolve(result);
      }));
    });
  } finally {
    cell.reject = undefined;
  }
};

// Cache only transformed TypeScript text. Never reuse an evaluation or its output.
const prepared=new Map();
// Remember only exact source fingerprints in this live REPL. A rerun of a
// cell that already declared local bindings can read outer state and assign
// it, but must not redeclare its const/let/class in the same lexical scope.
// Never retry after eval: a script may have performed an effect before throwing.
const evaluated=new Set();
function replaySource(code,program,ts,rerun){
  if(!/\b(?:const|let|class|import)\b/u.test(program))return program;
  const id=createHash('sha256').update(ts?'ts:':'js:').update(code,'utf16le').digest('hex');
  const repeat=rerun&&evaluated.has(id);
  evaluated.delete(id);
  if(evaluated.size>=256)evaluated.delete(evaluated.keys().next().value);
  evaluated.add(id);
  // The first line number stays unchanged. The final newline also supports
  // a source ending in a single-line comment. Preserve the immutable source.
  return repeat?';{'+program+'\n}':program;
}
export async function runNativeSession(control, sessionUrl) {
  try {
    for await (const line of control) {
      const cell = JSON.parse(line);
      if (!/^[0-9a-f]{32}$/.test(cell.token)) throw Error('Invalid cell token');
      let status = 0;
      const observation = {
        launches:[], omitted:0, fileChanges:[],
        progressPrefix:'\0codex-cell:' + cell.token + ':0\x03',
        processPrefix:'\0codex-cell:' + cell.token + ':0\x04',
      };
      const previousArgv = process.argv;
      const previousExitCode = process.exitCode;
      try {
        const transfer=bindNativeExchange(cell.exchange);
        const fields={nativeValues:transfer.nativeValues,nativeSend:transfer.nativeSend};
        Object.assign(globalThis,fields);
        Object.assign(repl.context,fields);
        if(!cell.reusePrepared || cell.script)prepared.clear();
        if (cell.script) {
          process.argv = [process.execPath, cell.script, ...cell.args];
          process.exitCode = 0;
          await contextError.run(observation, () => runFile(cell));
          if (process.exitCode) {
            status = 1;
            observation.exitCode = process.exitCode;
          }
        } else {
          process.argv = [process.execPath, ...cell.args];
          if (cell.bunImports) {
            const [resolver, lexer] = await Promise.all(cell.bunImports.map(url => import(url)));
            const locate=await resolver.makeResolver(lexer,managedModules);
            resolveImports=program=>resolver.cellImports(lexer,locate(program));
          }
          const ts=cell.source_type==='typescript';
          const mayReuse=cell.exchange && ts && cell.code.length<=6000;
          if(!mayReuse)prepared.clear();
          const program=prepared.get(cell.code) ?? bunReplSource(ts ? transpiler.transformSync(cell.code) : cell.code);
          // Keep the prepared source independent of packages added between calls.
          const resolved=resolveImports && program.includes('import') ? resolveImports(program) : program;
          await evaluate(replaySource(cell.code,resolved,ts,cell.rerun), observation);
          if(mayReuse && program.length<=32768) {
            prepared.delete(cell.code);
            if(prepared.size>=4) prepared.delete(prepared.keys().next().value);
            prepared.set(cell.code,program);
          }
        }
        observation.exported=transfer.exported();
        // Values travel only in the final protocol frame.
      } catch (error) {
        status = 1;
        prepared.clear();
        // Never echo the inline transport bundle as a 30 KiB filename.
        // Match only this module, preserving the user's own stack and message.
        const stack = String(error?.stack ?? error).replaceAll(sessionUrl, 'native-bun-session.mjs');
        await write(stderr, stack + '\n');
        if(error?.name==='SyntaxError'&&/Can't create duplicate variable|has already been declared/.test(error.message))
          await write(stderr,'В сеансе Bun уже есть это имя. Для самостоятельного скрипта повторите edit.action="rerun" с ref и mode:"isolated". Для зависимого расчёта используйте прежнее значение или локальный блок { … }.\n');
      } finally {
        process.argv = previousArgv;
        if (cell.script) process.exitCode = previousExitCode;
      }
      const boundary = Buffer.from('\0codex-cell:' + cell.token + ':' + status + '\0', 'ascii');
      await Promise.all([write(stdout, boundary), write(stderr, observedBoundary(boundary, observation))]);
    }
  } finally {
    repl.close();
    replInput.destroy();
  }
}
