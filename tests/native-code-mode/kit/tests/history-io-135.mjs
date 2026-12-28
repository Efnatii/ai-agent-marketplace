// This diagnostic runs only in its own Node process. Record counts, never file names or contents.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
const {open,realpath,readdir}=fs;
const counts={opens:0,realpaths:0,readdirs:0,reads:0,bytes:0};
fs.open=async (...args)=>{
 const file=await open(...args);
 counts.opens++;
 const read=file.read.bind(file);
 file.read=async (...args)=>{
   const reply=await read(...args);
   counts.reads++; counts.bytes+=reply.bytesRead;
   return reply;
 };
 return file;
};
fs.realpath=async(...args)=>{counts.realpaths++;return realpath(...args)};
fs.readdir=async(...args)=>{counts.readdirs++;return readdir(...args)};
syncBuiltinESMExports();
try{
 await import('./history-bench-135.mjs');
 assert.ok(counts.opens && counts.reads && counts.bytes);
 console.log(JSON.stringify(counts));
}finally{
 Object.assign(fs,{open,realpath,readdir});syncBuiltinESMExports();
}
