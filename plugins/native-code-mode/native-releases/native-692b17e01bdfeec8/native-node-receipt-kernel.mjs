import { observeNodeProcesses, processCallKey } from "./native-node-process-observer.mjs";
import { observeNamedFiles } from "./native-named-file-observer.mjs";
import { encodeReceipt, requestMarker } from "./native-node-receipt-wire.mjs";
import {bindNativeExchange,exposeNativeInputs} from './native-value-codec.mjs';
import {makeJSONReader} from './native-json-session.mjs';

const installations = new WeakSet();

export function installNodeReceiptChannel(repl, secret, token) {
  if (installations.has(repl)) return;
  const current = () => {
    const meta=repl.requestMeta;
    return meta?.[requestMarker]===token ? meta : null;
  };
  // Bind values to the active invocation, never to code from another language.
  let active;
  const binding=()=>{
    const meta=current();
    const key=meta&&processCallKey(meta);
    if (!meta || !key) throw Error("Нет доступного вызова Native.");
    if (!active || active.key!==key) active={key,...bindNativeExchange(meta['native-js/transfer'])};
    return active;
  };
  exposeNativeInputs(globalThis,()=>current()?.['native-js/transfer']?binding().nativeValues:undefined);
  Object.defineProperties(globalThis,{
    nativeJSON:{configurable:true,value:makeJSONReader()},
    nativeValues:{configurable:true,get:()=>binding().nativeValues},
    nativeSend:{configurable:true,value(value){
      const box=binding();
      box.nativeSend(value);
      const frame=encodeReceipt(secret,box.key,{exported:box.exported()});
      if(!frame) throw Error("Не удалось передать значение.");
      repl.write(frame,secret);
    }},
  });
  const queued = new Map();
  // The banner runs exactly once per kernel, including when the stock REPL
  // silently starts a replacement. Keep the signal separate from user output.
  try {
    const key = processCallKey(current());
    if (key) repl.write(encodeReceipt(secret,key,{kernelStarted:true}),secret);
  } catch {}
  const queuedFiles = new Map();
  observeNodeProcesses(current,(key,receipt,includeRecords)=>{
    if (queued.has(key)) {
      if (includeRecords) queued.set(key,true);
      return;
    }
    queued.set(key,includeRecords);
    queueMicrotask(()=>{
      const withRecords = queued.get(key);
      queued.delete(key);
      try {
        if(processCallKey(current())!==key) return;
        const snapshot = withRecords ? receipt : {omitted:receipt.omitted};
        const text=encodeReceipt(secret,key,snapshot);
        if(text) repl.write(text,secret);
      } catch {}
    });
  });
  observeNamedFiles(() => processCallKey(current()), (key, line) => {
    const pending = queuedFiles.get(key);
    if (pending) {
      pending.push(line);
      return;
    }
    const lines = [line];
    queuedFiles.set(key, lines);
    queueMicrotask(() => {
      queuedFiles.delete(key);
      try {
        if (processCallKey(current()) !== key) return;
        const text = encodeReceipt(secret, key, {fileChanges:lines.join('\n')});
        if (text) repl.write(text, secret);
      } catch {}
    });
  }, 'Node.js');
  installations.add(repl);
}
