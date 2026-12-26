// Load with await import(the file URL from op api). Works in Node and Bun.
// Transfer verified, typed data on disk: no object interpolation into JS source.
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import {createReadStream} from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import os from 'node:os';
import {createRequire} from 'node:module';
const root=()=>path.join(process.env.CODEX_HOME||path.join(os.homedir(),'.codex'),'packages/native');
async function checksum(file) {
  const hash=createHash('sha256');
  for await(const block of createReadStream(file))hash.update(block);
  return hash.digest('hex');
}
function span(start,count,total){
  if(![start,count,total].every(Number.isSafeInteger)||start<0||count<0||start>total)throw Error('Недопустимый диапазон строк.');
  return Math.min(start+count,total);
}
export function nativeTables(packages=root()){
  const base=path.join(packages,'analytics','1.0.21');
  const require=createRequire(path.join(base,'package.json'));
  const load=async name=>import(pathToFileURL(require.resolve(name)).href);
  let codecs;
  async function validate(item){
    const {ref,path:file,kind,bytes}=item;
    if(!['parquet','arrow'].includes(kind)||!path.isAbsolute(file)||!/^[a-f0-9]{64}$/.test(ref?.hash)||
      path.basename(file)!==ref.hash+'.'+kind||(await fs.stat(file)).size!==bytes)
      throw Error('Нужна проверенная ссылка Native на столбцовую таблицу.');
    if(await checksum(file)!==ref.hash)throw Error('Неверная контрольная сумма таблицы.');
  }
  async function open(item){
    await validate(item);
    if(item.kind==='arrow'){
      const {tableFromIPC}=require('apache-arrow');
      const table=tableFromIPC(await fs.readFile(item.path));
      const total=table.numRows;
      return {total,table,columns:table.schema.fields.map(x=>x.name),ref:item.ref,async page({start=0,count=100,columns}={}){
        const end=span(start,count,total);
        let part=table.slice(start,end);
        if(columns){
          if(columns.some(k=>!part.getChild(k)))throw Error('Нет такого столбца.');
          part=part.select(columns);
        }
        return {rows:part.toArray().map(r=>r.toJSON()),table:part,total,next:end<total?end:null};
      }};
    }
    codecs??=Promise.all([load('hyparquet'),load('hyparquet-compressors')]);
    const [{asyncBufferFromFile,parquetReadObjects,parquetMetadataAsync},{compressors}]=await codecs;
    const file=await asyncBufferFromFile(item.path);
    const metadata=await parquetMetadataAsync(file),total=Number(metadata.num_rows);
    const columns=item.meta?.columns||metadata.schema.slice(1).map(x=>x.name);
    return {total,columns,ref:item.ref,async page({start=0,count=100,columns:select}={}){
      const end=span(start,count,total);
      if(select?.some(k=>!columns.includes(k)))throw Error('Нет такого столбца.');
      const rows=end===start?[]:await parquetReadObjects({file,metadata,compressors,columns:select,rowStart:start,rowEnd:end});
      if(rows.length!==end-start)throw Error('Неполный диапазон Parquet.');
      return {rows,total,next:end<total?end:null};
    }};
  }
  async function saveArrow(filename,columns){
    if(!path.isAbsolute(filename)||!filename.toLowerCase().endsWith('.arrow'))throw Error('Нужен абсолютный путь к новому .arrow.');
    const {tableFromArrays,tableToIPC}=require('apache-arrow');
    const table=tableFromArrays(columns);
    const payload=tableToIPC(table,'file');
    await fs.writeFile(filename,payload,{flag:'wx'});
    return {path:filename,rows:table.numRows,bytes:payload.byteLength,hash:createHash('sha256').update(payload).digest('hex')};
  }
  return {open,saveArrow};
}
