// Cold starts include resolution and loading the dispatcher. Warm includes MCP result creation.
import {readFile,readdir} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {performance} from 'node:perf_hooks';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const folder=resolve(process.argv[2]);
const [release,...extra]=await readdir(join(folder,'native-releases'));
assert.equal(extra.length,0);
const dir=join(folder,'native-releases',release);
const tasks=JSON.parse(await readFile(process.argv[3],'utf8')).rows;
const version=JSON.parse(await readFile(join(folder,'plugin.json'),'utf8')).version;
const start=performance.now();
const {workbench}=await import(pathToFileURL(join(dir,'native-workbench.mjs')));
const n=+process.argv[4];
const args=tasks.map(({prompt})=>({title:'Найти способ выполнения',op:'help',inputs:{query:prompt},output_format:'raw'}));
const run=async i=>{
 const {result}=await workbench(args[i%args.length],{});
 if(result.isError||result.structuredContent?.version!==version)throw Error('Bad answer');
 return Buffer.byteLength(result.content[0].text);
};
const b=await run(n);
const cold=performance.now()-start;
for(let i=0;i<4*args.length;i++)await run(i+n);
const begin=performance.now();
const repetitions=24;
let bytes=0;
for(let i=0;i<repetitions*args.length;i++)bytes+=await run(n+i);
console.log(JSON.stringify({version,cold,first:b,warm:(performance.now()-begin)/repetitions,bytes:bytes/repetitions,tasks:args.length,repetitions}));
