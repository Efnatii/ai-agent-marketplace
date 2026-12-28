// A stock Node REPL accepts inline JavaScript only. File execution uses a
// separate, scoped Node worker with the same framed protocol as the other runtimes.
import {createInterface} from 'node:readline';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {Readable} from 'node:stream';
import {isAbsolute} from 'node:path';
import {bindNativeExchange,exposeNativeInputs} from './native-value-codec.mjs';
const input = createInterface({input:process.stdin, terminal:false, crlfDelay:Infinity});
Object.defineProperty(process, 'stdin', {configurable:true, value:Readable.from([])});
const write = stream => {
  const send = stream.write.bind(stream);
  return bytes => new Promise((resolve,reject) => send(bytes, error => error ? reject(error) : resolve()));
};
const out = write(process.stdout), err = write(process.stderr);
const require = createRequire(import.meta.url);
exposeNativeInputs(globalThis,()=>globalThis.nativeValues);
for await (const line of input) {
  const {token,script,args,exchange} = JSON.parse(line);
  if (!/^[a-f0-9]{32}$/.test(token) || !isAbsolute(script)) throw Error('Invalid script frame');
  const previous = process.argv;
  const previousExitCode = process.exitCode;
  const binding=bindNativeExchange(exchange);
  let code = 0;
  try {
    Object.assign(globalThis,{nativeValues:binding.nativeValues,nativeSend:binding.nativeSend});
    process.argv = [process.execPath,script,...args];
    process.exitCode = 0;
    // Reload the main file for every invocation. Dependencies remain warm.
    delete require.cache[require.resolve(script)];
    const entry = pathToFileURL(script);
    entry.searchParams.set('native_run',token);
    await import(entry.href);
    code = process.exitCode ?? 0;
  } catch (error) {
    code = 1;
    await err(String(error?.stack ?? error)+'\n');
  } finally {
    process.argv = previous;
    process.exitCode = previousExitCode;
  }
  const end = '\0codex-cell:'+token+':'+(code ? '1' : '0');
  const meta=code?{exitCode:code}:binding.exported()?{exported:binding.exported()}:undefined;
  await Promise.all([out(end+'\0'),err(end+(meta?'\x02'+JSON.stringify(meta):'')+'\0')]);
}
