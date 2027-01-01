// Runs inside the sandboxed Node kernel. Each lookup opens the file under
// current OS permissions. No path, content or handle survives a kernel reset.
import {open} from 'node:fs/promises';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {TextDecoder} from 'node:util';

const MiB=1024*1024;
const sizeOf=(n,max)=>Number.isSafeInteger(n)&&n>=0&&n<=max;
const changed=()=>Error('Файл изменился при чтении. Повторите чтение новой версии.');
const same=(a,b)=>a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs&&a.ino===b.ino&&a.dev===b.dev;
const decoder=new TextDecoder('utf-8',{fatal:true});
async function exact(file,offset,length) {
  const bytes=Buffer.allocUnsafe(length);
  let n=0;
  while(n<length){
    const {bytesRead}=await file.read(bytes,n,length-n,offset+n);
    if(!bytesRead)throw changed();
    n+=bytesRead;
  }
  return bytes;
}
async function hashFile(file,length){
  const hash=createHash('sha256');
  const buf=Buffer.allocUnsafe(Math.min(length,256*1024));
  for(let pos=0;pos<length;){
    const {bytesRead}=await file.read(buf,0,Math.min(buf.length,length-pos),pos);
    if(!bytesRead)throw changed();
    hash.update(buf.subarray(0,bytesRead));pos+=bytesRead;
  }
  return hash.digest('hex');
}
async function read(file,fn){
  if(typeof file!=='string'||!file.trim())throw TypeError('Нужен путь к локальному файлу.');
  const key=resolve(file);
  const handle=await open(key,'r');
  try{
    const meta=await handle.stat({bigint:true});
    if(!meta.isFile()||meta.size>BigInt(Number.MAX_SAFE_INTEGER))throw TypeError('Нужен обычный файл.');
    const value=await fn(handle,key,Number(meta.size));
    if(!same(meta,await handle.stat({bigint:true})))throw changed();
    return value;
  }finally{await handle.close()}
}
// A tiny JSON spelling can expand into millions of individual allocations.
// Budget structural work before JSON.parse. Commas and braces in strings,
// including escaped quotes, are data. This is a guard, not a JSON validator.
function checkShape(bytes) {
  let string=false,depth=0,objects=0,fields=0;
  for(let i=0;i<bytes.length;i++){
    const c=bytes[i];
    if(string){
      if(c===92)i++;
      else if(c===34)string=false;
    }else if(c===34)string=true;
    else if(c===91||c===123){
      if(++depth>512 || ++objects>500000)throw RangeError('Слишком много вложенных структур JSON. Используйте потоковый разбор.');
    }else if(c===93||c===125)depth--;
    else if((c===44||c===58)&&++fields>3200000)throw RangeError('Слишком много элементов JSON. Прочитайте только нужный диапазон.');
  }
}
function freeze(value) {
  // Freeze the tree once rather than cloning it for every lookup. No globals
  // or callbacks are retained. Callers copy only the slice they want to edit.
  if(!value||typeof value!=='object')return value;
  const stack=[value];
  while(stack.length){
    const obj=stack.pop();
    if(Array.isArray(obj)){
      for(let i=0;i<obj.length;i++)if(obj[i]&&typeof obj[i]==='object')stack.push(obj[i]);
    }else for(const key of Object.keys(obj)){
      const x=obj[key];
      if(x&&typeof x==='object')stack.push(x);
    }
    Object.freeze(obj);
  }
  return value;
}
export function makeJSONReader({budget=20*MiB,entries=3}={}){
  const cache=new Map();
  let used=0,hits=0,parses=0,epoch=0;
  // Serialize reads within this kernel to cap transient memory. A selector
  // can still start new reads and is never held by the queue.
  let last=Promise.resolve();
  function enqueue(work){
    const job=last.then(work);
    last=job.then(()=>{},()=>{});
    return job;
  }
  function drop(key){
    const item=cache.get(key);
    if(item){used-=item.size;cache.delete(key)}
  }
  async function load(file) {
    const token=epoch;
    const entry=await read(file,async (h,key,n)=>{
      if(n>budget)throw RangeError('JSON превышает бюджет сеанса. Используйте nativeJSON.range для диапазона или потоковый разбор.');
      const old=cache.get(key);
      if(old&&old.size===n&&old.sha256===await hashFile(h,n)){
        hits++;
        return old;
      }
      drop(key);
      while(cache.size&&(cache.size>=entries||used+n>budget))drop(cache.keys().next().value);
      const bytes=await exact(h,0,n);
      checkShape(bytes);
      const sha256=createHash('sha256').update(bytes).digest('hex');
      const value=freeze(JSON.parse(decoder.decode(bytes)));parses++;
      return {key,value,sha256,size:n};
    });
    if(epoch===token){
      drop(entry.key);cache.set(entry.key,entry);used+=entry.size;
    }
    return entry;
  }
  async function nativeJSON(file,select){
    if(select!==undefined&&typeof select!=='function')throw TypeError('Второй параметр — функция выбора данных.');
    const {value,sha256,size}=await enqueue(()=>load(file));
    return select?select(value,{sha256,bytes:size}):value;
  }
  nativeJSON.range=async(file,offset=0,length=65536)=>{
    if(!sizeOf(offset,Number.MAX_SAFE_INTEGER)||!sizeOf(length,MiB))throw RangeError('Диапазон — от 0 до 1 МиБ, смещение в байтах.');
    return enqueue(()=>read(file,async (h,_key,n)=>{
      if(offset>n)throw RangeError('Смещение за пределами файла.');
      const data=await exact(h,offset,Math.min(length,n-offset));
      return {data,offset,bytes:n,next_offset:offset+data.length<n?offset+data.length:null};
    }));
  };
  nativeJSON.clear=()=>{epoch++;cache.clear();used=0};
  nativeJSON.stats=()=>({entries:cache.size,sourceBytes:used,budget,hits,parses});
  return Object.freeze(nativeJSON);
}
