// Node's parser is used before launch. These inputs must never run in the bridge.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=join(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const dirs=readdirSync(base);
assert.equal(dirs.length,1);
const {inlineNodeType}=await import(pathToFileURL(join(base,dirs[0],'native-execution.mjs')));
const cases=[
  ['built-in',"const fs = require('fs'); console.log(typeof fs.stat)"],
  ['protocol',"const fs = require('node:fs');"],
  ['destructure',"let { readFile: read } = require('node:fs')"],
  ['first instruction',"require('node:fs').readFileSync('absent.txt')"],
  ['require.resolve',"var p = require.resolve('some-module')"],
  ['logging',"console.log(require('node:os').platform())"],
  ['write',"process.stdout.write(require('node:path').sep)"],
  ['comment CRLF',"// require vs import\r\nconst fs=require('fs')"],
  ['block before line',"/* require */\n// use it\nconst path=require('node:path')"],
  ['shebang',"#!/usr/bin/env node\nconst fs=require('node:fs')"],
  ['dynamic import inside function',"const fs=require('node:fs'); async function read(){await import('node:path')}"],
  ['BOM',"\ufeff const z=require('node:zlib')"],
  ['binding',"const [x] = require('example')"],
];
for(const [label,code]of cases)test('CommonJS · '+label,()=>assert.equal(inlineNodeType(code),'commonjs'));
const modules=[
 ['empty',''], ['await import',"const fs=await import('node:fs')"],
 ['declaration',"import {readFile} from 'node:fs'"],
 ['own binding',"import {createRequire} from 'node:module'; const require=createRequire(import.meta.url)"],
 ['top level await',"const path=require('node:path'); await Promise.resolve()"],
 ['static import after code',"let a=require('a'); import z from 'z'"],
 ['meta after code',"var b=require('b');console.log(import.meta.url)"],
 ['comment only',"// const fs=require('fs')"],
 ['block only',"/* require('fs') */"],
 ['string',"const q=\"require('a')\";console.log(q)"],
 ['regexp',"const x = /require\\(/g;console.log(x)"],
 ['other name',"const f=required('a')"],
 ['member',"const f=loader.require('x')"],
 ['conditional documentation',"if(typeof require==='function'){require('x')}"],
 ['without closure',"const m=require("],
 ['undefined input',"require is not valid syntax"],
 ['nested scope',"function parse(s){return require(s)}"],
 ['slash comment and top-level await',"// require\nawait import('node:path')"],
 ['path literal',"const p=\"C:\\\\lib\\\\require(\""],
];
for(const [label,code]of modules)test('ESM · '+label,()=>assert.equal(inlineNodeType(code),'module'));
test('parser never evaluates code',()=>{
  const k='__nativeParserMustNeverExecute';
  globalThis[k]=0;
  try{
    for(const code of ["const fs=require('node:fs');", "const ignored=1;"]){
      inlineNodeType(code+'globalThis.'+k+'++;throw Error("refuse")');
    }
    assert.equal(globalThis[k],0);
  }finally{delete globalThis[k]}
});
test('bounded comment prefix and a long line',()=>{
  assert.equal(inlineNodeType('//'+'a'.repeat(11900)+'\nconst z=require("zlib")'),'commonjs');
  assert.equal(inlineNodeType('/**/'.repeat(2900)+'console.log("require(")'),'module');
});
