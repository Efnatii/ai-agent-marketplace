// A job may have two simultaneous producers. Each stream gets at most
// inlineBytes of owned memory. Never retain a slice of a larger pipe chunk.
// The existing encrypted result archive is populated before sending a job ID.
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

async function writeAll(file,chunk,position) {
  for (let written=0;written<chunk.length;) {
    const {bytesWritten}=await file.write(chunk,written,chunk.length-written,position+written);
    if (!bytesWritten) throw Error('Не удалось записать весь исходный вывод.');
    written+=bytesWritten;
  }
}

export function createStreamStore(temp,inlineBytes,io=fs,warm) {
  const handles={}, files=[];
  let opening,dir,total=0;
  async function spill(stream) {
    // Never unlink paths we didn't create, including a failed exclusive open.
    dir=await (opening??=io.mkdtemp(path.join(temp,'codex-native-output-')));
    const name=path.join(dir,stream);
    const file=await io.open(name,'wx+',0o600);
    files.push({name,file});
    return file;
  }
  async function capture(stream,readable) {
    let bytes=0,buffer,file;
    const hash=createHash('sha256');
    for await (const item of readable) {
      const chunk=typeof item==='string'?Buffer.from(item,'utf8'):item;
      if (!chunk.length) continue;
      if (warm && warm(total+=chunk.length)) warm=undefined;
      if (!file && bytes+chunk.length<=inlineBytes) {
        // A one-line response does not reserve an entire inline page.
        if (!buffer || buffer.length<bytes+chunk.length) {
          const next=Buffer.alloc(Math.min(inlineBytes,Math.max(bytes+chunk.length,buffer ? buffer.length*2 : 128)));
          if (bytes) next.set(buffer.subarray(0,bytes));
          buffer=next;
        }
        buffer.set(chunk,bytes);
      } else {
        if (!file) {
          file=await spill(stream);
          if (bytes) await writeAll(file,buffer.subarray(0,bytes),0);
          buffer=undefined;
        }
        await writeAll(file,chunk,bytes);
      }
      hash.update(chunk);
      bytes+=chunk.length;
    }
    handles[stream]=file??buffer?.subarray(0,bytes)??Buffer.alloc(0);
    return {bytes,sha256:hash.digest('hex')};
  }
  // Called only after both captures settle, even when a write failed.
  async function close() {
    if (!dir) return;
    await Promise.allSettled(files.map(async ({name,file})=>{
      try { await file.close(); } finally { await io.unlink(name); }
    }));
    await io.rmdir(dir).catch(()=>{});
    dir=undefined;
  }
  return {handles,capture,close};
}
