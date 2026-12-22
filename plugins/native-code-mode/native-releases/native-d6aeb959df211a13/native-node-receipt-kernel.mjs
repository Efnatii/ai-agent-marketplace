import { observeNodeProcesses, processCallKey } from "./native-node-process-observer.mjs";
import { observeNamedFiles } from "./native-named-file-observer.mjs";
import { encodeReceipt, requestMarker } from "./native-node-receipt-wire.mjs";

const installations = new WeakSet();

export function installNodeReceiptChannel(repl, secret, token) {
  if (installations.has(repl)) return;
  const current = () => {
    const meta=repl.requestMeta;
    return meta?.[requestMarker]===token ? meta : null;
  };
  const queued = new Map();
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
