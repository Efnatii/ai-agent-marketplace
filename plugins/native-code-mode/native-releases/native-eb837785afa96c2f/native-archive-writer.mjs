// Large stream writes use the same authenticated SQLite transaction as small
// results. Send only retained descriptors. A file path from an MCP input is
// never used here. The execution owner keeps the handles open through ack.
import {isMainThread,parentPort,workerData,Worker} from 'node:worker_threads';
import {readSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {retainedOutput,JOB_OUTPUT_PAGE,COOPERATIVE_LIMIT as workerThreshold} from './native-retained-output.mjs';

const threshold = 1024*1024;
const tag = 'native-archive-v1';
const names = ['stdout','stderr'];
function* slices(io,streams,read=readSync) {
  const scratch = Buffer.allocUnsafe(JOB_OUTPUT_PAGE);
  for (let i=0;i<names.length;i++) {
    const stream=names[i],{bytes,sha256}=streams[stream];
    const {fd,buffer}=io[i];
    const hash=createHash('sha256');
    if (buffer && buffer.byteLength!==bytes) throw Error('incomplete stream');
    for (let offset=0;offset<bytes;offset+=JOB_OUTPUT_PAGE) {
      const length=Math.min(JOB_OUTPUT_PAGE,bytes-offset);
      if (buffer) scratch.set(buffer.subarray(offset,offset+length),0);
      else for (let n=0;n<length;) {
        const got=read(fd,scratch,n,length-n,offset+n);
        if (!got) throw Error('short read');
        n+=got;
      }
      const part=scratch.subarray(0,length);
      hash.update(part);
      yield [stream,offset,part];
    }
    // A truncated or changed temporary stream rolls back the entire job.
    if (hash.digest('hex')!==sha256) throw Error('stream changed');
  }
}

if (!isMainThread && workerData?.tag===tag) {
  const db=retainedOutput(workerData.root,Date.now,{reuseMs:1500});
  parentPort.on('message',({seq,io,scope,id,expires,metadata,busy})=>{
    const stores=new Set(busy ? ['archive'] : []);
    let saved=false;
    try {
      saved=db.putJobPages(scope,id,expires,metadata,slices(io,metadata.streams),stores);
    } catch { /* The live owner still has the stream. */ }
    parentPort.postMessage({seq,saved,locked:stores.has('archive')});
  });
  parentPort.once('close',()=>db.close());
}

export function createArchiveWriter(root, make=options=>new Worker(new URL(import.meta.url),options),local) {
  let current,seq=0,timer;
  let closed=false,staging=false;
  function park(instance,requests) {
    clearTimeout(timer);
    timer=setTimeout(()=>{
      if (current?.instance===instance && !requests.size) {
        current=undefined;
        instance.terminate().catch(()=>{});
      }
    },1800);
    timer.unref();
  }
  function start() {
    const instance=make({workerData:{tag,root},env:{},execArgv:[],stdout:true,stderr:true});
    instance.stdout?.resume();
    instance.stderr?.resume();
    const requests=new Map();
    const stop=()=>{
      if (current?.instance===instance) current=undefined;
      // On an unexpected exit the owning connection can retry the original
      // write path. Never close an input handle while the worker still reads.
      for (const finish of requests.values()) finish();
      requests.clear();
    };
    instance.once('error',()=>{}); // exit follows error, after all reads stop.
    instance.once('exit',stop);
    instance.on('message',reply=>{
      const finish=requests.get(reply.seq);
      if (!finish) return;
      requests.delete(reply.seq);
      finish(reply);
      if (!requests.size && current?.instance===instance) park(instance,requests);
    });
    return {instance,requests};
  }
  return {
    warm(bytes) {
      if (bytes<(local ? workerThreshold : threshold)) return false;
      if (!closed && !current) {
        try {
          current=start();
          park(current.instance,current.requests);
        } catch { /* Leave the synchronous path available. */ }
      }
      return true;
    },
    write(job,expires,metadata,busyStores) {
      if (closed || metadata.streams.stdout.bytes+metadata.streams.stderr.bytes<threshold) return;
      const io=names.map(stream=>{
        const h=job.handles[stream];
        return Buffer.isBuffer(h) ? {buffer:Uint8Array.from(h)} : {fd:h?.fd};
      });
      if (io.some(item=>!item.buffer && !(Number.isInteger(item.fd)&&item.fd>=0))) return;
      // On a cold connection, do not start a thread for a medium response.
      // Cap preparation at one such response. Concurrent and larger streams
      // go through the single worker without buffering a second result.
      if(local && !current && !staging && metadata.streams.stdout.bytes+metadata.streams.stderr.bytes<workerThreshold){
        staging=true;
        return Promise.resolve().then(()=>local.putJobPages(job.scope,job.id,expires,metadata,
          slices(io,metadata.streams),busyStores,true)).catch(()=>false).finally(()=>{staging=false;});
      }
      try {
        const {instance,requests}=current??=start();
        const n=++seq;
        instance.postMessage({seq:n,io,scope:job.scope,id:job.id,expires,metadata,busy:busyStores.has('archive')});
        clearTimeout(timer);
        return new Promise(resolve=>requests.set(n,reply=>{
          if (reply?.locked) busyStores.add('archive');
          resolve(reply?.saved);
        }));
      } catch {
        if (current && !current.requests.size) park(current.instance,current.requests);
        // No worker support. Use the normal archive path.
      }
    },
    async close() {
      closed=true;
      clearTimeout(timer);
      const writer=current;
      current=undefined;
      if (writer) await writer.instance.terminate();
    }
  };
}
