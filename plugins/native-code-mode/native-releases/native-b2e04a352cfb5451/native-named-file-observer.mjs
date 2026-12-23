import {AsyncLocalStorage} from 'node:async_hooks';
import fs from 'node:fs';
import {syncBuiltinESMExports} from 'node:module';
import path from 'node:path';
import {fileURLToPath, URL} from 'node:url';
import {isProxy} from 'node:util/types';

const localPath = /^[a-z]:\\/i;
const maxOperations = 12;
const maxKnownDescriptors = 1024;
const {O_CREAT, O_EXCL, O_TRUNC} = fs.constants;
const exclusiveCreateModes = new Set(['wx', 'xw', 'wx+', 'xw+', 'ax', 'xa', 'ax+', 'xa+']);
const truncateModes = new Set(['w', 'w+']);
const timeChange = 'Изменение времени';
const operations = new Map([
  ['writeFile', 'Запись'],
  ['appendFile', 'Дописывание'],
  ['truncate', 'Изменение размера'],
  ['mkdir', 'Создание папки'],
  ['unlink', 'Удаление'],
  ['rm', 'Удаление'],
  ['rmdir', 'Удаление папки'],
  ['rename', 'Переименование'],
  ['copyFile', 'Копирование'],
  ['cp', 'Копирование'],
  ['link', 'Создание жёсткой ссылки'],
  ['symlink', 'Создание символической ссылки'],
]);
const twoPaths = new Set(['rename', 'copyFile', 'cp', 'link']);
const then = Promise.prototype.then;

function openAction(flags) {
  if (typeof flags === 'number') {
    if ((flags & (O_CREAT | O_EXCL)) === (O_CREAT | O_EXCL)) return 'Создание файла';
    if (!(flags & O_TRUNC)) return;
    return flags & O_CREAT ? 'Открытие с очисткой или созданием' : 'Открытие с очисткой';
  }
  if (exclusiveCreateModes.has(flags)) return 'Создание файла';
  if (truncateModes.has(flags)) return 'Открытие с очисткой или созданием';
}

export function displayLocalFilePath(value) {
  if (value && typeof value === 'object' && !isProxy(value)) {
    if (Buffer.isBuffer(value)) {
      if (value.length > 4096) return;
      const decoded = Buffer.prototype.toString.call(value, 'utf8');
      if (!Buffer.prototype.equals.call(Buffer.from(decoded), value)) return;
      value = decoded;
    } else if (value instanceof URL) {
      value = fileURLToPath(value);
    }
  }
  if (typeof value !== 'string' || !value || value.length > 4096 || value.includes('\0')) return;
  // Cover local paths only. Never probe the target or traverse a directory.
  const absolute = path.resolve(value);
  if (localPath.test(absolute)) return /[\x00-\x1f\x7f]/.test(absolute) ? JSON.stringify(absolute) : absolute;
}

// Observe fulfilled operations with a known local path. Other writes and the eventual
// state after external changes are outside the scope of these receipts.
export function observeNamedFiles(currentKey, emit, runtime) {
  const wholeFileOperation = runtime === 'Node.js' ? new AsyncLocalStorage() : null;
  const observedOperations = wholeFileOperation
    ? new Map([...operations, ['utimes', timeChange], ['lutimes', timeChange]])
    : operations;
  const partialNotice = 'Показана часть файловых операций ' + runtime + '.';
  let lastKey;
  let lines = new Set();
  let bytes = 0;
  let partial = false;

  function record(key, line) {
    if (key !== lastKey) {
      lastKey = key;
      lines = new Set();
      bytes = 0;
      partial = false;
    }
    if (partial || lines.has(line)) return;
    const size = Buffer.byteLength(line) + 1;
    partial = lines.size >= maxOperations || bytes + size + Buffer.byteLength(partialNotice) > 4096;
    if (!partial) {
      lines.add(line);
      bytes += size;
    }
    emit(key, partial ? partialNotice : line);
  }

  function wrap(target, property, style, describe, completed = () => true, ownsOpen = false) {
    if (typeof target[property] !== 'function') return;
    target[property] = new Proxy(target[property], {
      apply(method, receiver, args) {
        let key, line, source;
        try {
          key = currentKey();
          if (key) line = describe(args, receiver);
          if (line && ownsOpen && wholeFileOperation) source = displayLocalFilePath(args[0]);
        } catch {}
        if (!line) return Reflect.apply(method, receiver, args);
        const enclosingOperation = source ? wholeFileOperation.getStore() : undefined;
        const complete = value => {
          try {
            if (currentKey() !== key || !completed(value)) return;
            const description = typeof line === 'function' ? line(value) : line;
            if (description) record(key, description);
          } catch {}
        };
        if (style === 'callback') {
          const callback = args.at(-1);
          if (typeof callback === 'function') {
            args[args.length - 1] = new Proxy(callback, {
              apply(handler, self, params) {
                if (!params[0]) complete(params[1]);
                if (source) {
                  return wholeFileOperation.run(enclosingOperation, Reflect.apply, handler, self, params);
                }
                return Reflect.apply(handler, self, params);
              },
            });
          }
        }
        const result = source
          ? wholeFileOperation.run({
            source, opened:false, onStreamOpen:style === 'writeStream' ? complete : undefined,
          }, Reflect.apply, method, receiver, args)
          : Reflect.apply(method, receiver, args);
        if (style === 'sync') complete(result);
        if (style === 'promise') {
          // Forward the value or original rejection from the fresh file-operation promise.
          return Reflect.apply(then, result, [value => {
            complete(value);
            return value;
          }]);
        }
        if (style === 'writeStream' && result.fd === null && result.path !== undefined) {
          result.once('finish', () => {
            if (result.bytesWritten > 0) complete();
          });
        }
        return result;
      },
    });
  }

  function observeNumericDescriptors() {
    const paths = new Map();
    const wroteBytes = bytes => typeof bytes === 'number' && bytes > 0;
    function remember(fd, file) {
      paths.delete(fd);
      if (!file) return;
      if (paths.size >= maxKnownDescriptors) paths.delete(paths.keys().next().value);
      paths.set(fd, file);
    }
    function sourcePath(args) {
      try {
        if (!currentKey()) return;
        const file = displayLocalFilePath(args[0]);
        const operation = wholeFileOperation.getStore();
        if (file && operation?.source === file && !operation.opened) {
          // The enclosing operation owns the receipt. Opening a stream can
          // change the file before any bytes are written.
          operation.opened = true;
          return operation.onStreamOpen && {onStreamOpen:operation.onStreamOpen};
        }
        if (file) return {file};
      } catch {}
    }
    function descriptorOpened(fd, observation, key, flags) {
      remember(fd, observation?.file);
      if (observation?.onStreamOpen && openAction(flags)) observation.onStreamOpen();
      if (observation?.file) reportOpen(key, observation.file, flags);
    }
    fs.openSync = new Proxy(fs.openSync, {
      apply(method, receiver, args) {
        const observation = sourcePath(args);
        const key = observation?.file && currentKey();
        const fd = Reflect.apply(method, receiver, args);
        descriptorOpened(fd, observation, key, args[1]);
        return fd;
      },
    });
    fs.open = new Proxy(fs.open, {
      apply(method, receiver, args) {
        const callback = args.at(-1);
        if (typeof callback === 'function') {
          const observation = sourcePath(args);
          const key = observation?.file && currentKey();
          const flags = args[1];
          args[args.length - 1] = new Proxy(callback, {
            apply(handler, self, params) {
              const [error, fd] = params;
              if (!error && typeof fd === 'number') {
                descriptorOpened(fd, observation, key, flags);
              }
              return Reflect.apply(handler, self, params);
            },
          });
        }
        return Reflect.apply(method, receiver, args);
      },
    });
    for (const methodName of ['close', 'closeSync']) {
      fs[methodName] = new Proxy(fs[methodName], {
        apply(method, receiver, args) {
          // Stop attributing writes as soon as close is submitted. The
          // system can recycle the number before an async close callback.
          const result = Reflect.apply(method, receiver, args);
          paths.delete(args[0]);
          return result;
        },
      });
    }
    const describe = action => ([fd]) => {
      const file = paths.get(fd);
      if (file) return action + ' через дескриптор (путь при открытии) · ' + file;
    };
    for (const methodName of ['write', 'writev']) {
      const write = describe('Запись');
      wrap(fs, methodName, 'callback', write, wroteBytes);
      wrap(fs, methodName + 'Sync', 'sync', write, wroteBytes);
    }
    const resize = describe('Изменение размера');
    wrap(fs, 'ftruncate', 'callback', resize);
    wrap(fs, 'ftruncateSync', 'sync', resize);
    const setTimes = describe(timeChange);
    wrap(fs, 'futimes', 'callback', setTimes);
    wrap(fs, 'futimesSync', 'sync', setTimes);
  }

  function reportOpen(key, file, flags) {
    if (!key) return;
    try {
      const action = openAction(flags);
      if (action && currentKey() === key) record(key, action + ' · ' + file);
    } catch {}
  }

  function observeFileHandles() {
    const paths = new WeakMap();
    const observed = new WeakSet();
    const hasBytes = value => value.bytesWritten > 0;
    function observeHandle(handle, file) {
      const prototype = Object.getPrototypeOf(handle);
      if (!observed.has(prototype)) {
        observed.add(prototype);
        const write = describeHandle('Запись');
        wrap(prototype, 'write', 'promise', write, hasBytes);
        wrap(prototype, 'writev', 'promise', write, hasBytes);
        wrap(prototype, 'writeFile', 'promise', write);
        wrap(prototype, 'appendFile', 'promise', describeHandle('Дописывание'));
        wrap(prototype, 'truncate', 'promise', describeHandle('Изменение размера'));
        wrap(prototype, 'utimes', 'promise', describeHandle(timeChange));
      }
      paths.set(handle, file);
    }
    function describeHandle(action) {
      return (_args, handle) => {
        const file = paths.get(handle);
        if (file) return action + ' через дескриптор (путь при открытии) · ' + file;
      };
    }
    fs.promises.open = new Proxy(fs.promises.open, {
      apply(method, receiver, args) {
        let key, file;
        const flags = args[1];
        try {
          key = currentKey();
          if (key) file = displayLocalFilePath(args[0]);
        } catch {}
        const result = Reflect.apply(method, receiver, args);
        if (!file) return result;
        return Reflect.apply(then, result, [handle => {
          try { observeHandle(handle, file); } catch {}
          reportOpen(key, file, flags);
          return handle;
        }]);
      },
    });
  }
  for (const [name, action] of observedOperations) {
    const describe = args => {
      const first = displayLocalFilePath(args[name === 'symlink' ? 1 : 0]);
      const second = twoPaths.has(name) ? displayLocalFilePath(args[1]) : '';
      if (first && second !== undefined) {
        return action + ' · ' + first + (second ? ' → ' + second : '');
      }
    };
    const ownsOpen = name === 'writeFile' || name === 'appendFile' || name === 'truncate';
    wrap(fs, name, 'callback', describe, undefined, ownsOpen);
    wrap(fs, name + 'Sync', 'sync', describe, undefined, ownsOpen);
    wrap(fs.promises, name, 'promise', describe);
  }
  if (runtime === 'Node.js') {
    observeFileHandles();
    observeNumericDescriptors();
    const describeTempDirectory = result => {
      const directory = displayLocalFilePath(result);
      if (directory) return 'Создание временной папки · ' + directory;
    };
    wrap(fs, 'mkdtemp', 'callback', () => describeTempDirectory);
    wrap(fs, 'mkdtempSync', 'sync', () => describeTempDirectory);
    wrap(fs.promises, 'mkdtemp', 'promise', () => describeTempDirectory);
    wrap(fs.promises, 'mkdtempDisposable', 'promise', () => result => describeTempDirectory(result.path));
    wrap(fs, 'createWriteStream', 'writeStream', ([file, options]) => {
      // A custom filesystem can finish a stream without touching this path.
      if (options && typeof options === 'object' && (isProxy(options) || 'fs' in options)) return;
      const target = displayLocalFilePath(file);
      if (target) return 'Изменение файла потоком · ' + target;
    }, undefined, true);
  }
  syncBuiltinESMExports();
  return wrap;
}
