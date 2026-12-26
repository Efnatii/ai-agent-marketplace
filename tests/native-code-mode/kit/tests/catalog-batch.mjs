// Test an installed engine with a private, expendable package store.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,readFile,readdir,realpath,rm,symlink,writeFile,link,mkdir} from 'node:fs/promises';
import {basename,join,resolve,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const dirs=await readdir(join(plugin,'native-releases'));assert.equal(dirs.length,1);
const {searchPackages,catalogReply}=await import(pathToFileURL(join(plugin,'native-releases',dirs[0],'native-package-catalog.mjs')));
async function profile(t) {
 const tmp=await realpath(tmpdir()), base=await mkdtemp(join(tmp,'native-catalog-'));
 assert.equal(dirname(await realpath(base)),tmp);assert.ok(basename(base).startsWith('native-catalog-'));
 t.after(async()=>{assert.equal(await realpath(base),base);await rm(base,{recursive:true,force:true})});
 const root=join(base,'packages/native');await mkdir(root,{recursive:true});
 const file=async(path,value='')=>{let p=join(root,path);await mkdir(dirname(p),{recursive:true});await writeFile(p,value);return p};
 const pkg=(runtime,name,v='1.0.0',extra={})=>file(runtime+'/node_modules/'+name+'/package.json',JSON.stringify({name,version:v,...extra}));
 const find=async(query,options={})=>(await searchPackages(root,{catalog:{query,...options}})).data;
 return {root,file,pkg,find};
}
async function seed(t) {
 const info=await profile(t);
 for(const n of ['openpyxl','native_documents','rapidocr','kiutils','schemdraw','pdfplumber','pymupdf4llm','trimesh','rapidfuzz']){
   await info.file('python/Lib/site-packages/'+n+'-2.0.dist-info/METADATA');
   await info.file('python/Lib/site-packages/'+n+'/__init__.py');
 }
 for(const l of ['node','bun'])
   for(const n of ['write-excel-file','read-excel-file','decimal.js','ml-matrix','markdown-it','marked','turndown','pixelmatch'])
     await info.pkg(l,n,'1.2.0',{description:'This string must not affect ranking or be evaluated'});
 await info.file('powershell/Modules/ImportExcel/7.8.10/ImportExcel.psd1');
 return info;
}
const raw=(root,catalog)=>catalogReply({root},{catalog,output_format:'raw'},()=>{});
test('one authorization and stable indices with duplicate, missing and exact searches',async t=>{
 const {root,find}=await seed(t);
 let n=0;
 const queries=['Python формулы Excel','not-real-9999','Bun прочитать XLSX','decimal.js','decimal.js'];
 const r=await catalogReply({root},{catalog:{queries,limit:3},output_format:'raw'},()=>n++);
 assert.equal(n,1);assert(!r.isError);
 const rows=r.structuredContent.results;
 assert.equal(rows.length,queries.length);assert.equal(rows[1].total,0);
 for(const [i,q]of queries.entries())assert.deepEqual(rows[i],{query:q,...await find(q,{limit:3})});
 assert.equal(rows[0].items[0].name,'openpyxl');assert.equal(rows[2].items[0].language,'bun');
 assert(!r.content[0].text.includes('await import'));assert(!JSON.stringify(r).includes('affect ranking'));
});
test('bounded keys and input rejection before any result',async t=>{
 const {root}=await profile(t);
 for(const arg of [{queries:null},{queries:{}},{queries:[]},{queries:[4]},{queries:[false]},{queries:[null]},
     {queries:new Array(1)},{queries:['  ']},{queries:['a\nb']},{queries:['\u200F']},{queries:['a'.repeat(101)]},
     {queries:['a'],query:''},{queries:Array(13).fill('x')},{queries:['a','b'],limit:11},{queries:['a'],offset:-1}]){
    const r=await raw(root,arg);
    assert.equal(r.isError,true,JSON.stringify(arg));assert.equal(r.structuredContent,undefined);
 }
 const denied=await catalogReply({root},{catalog:{queries:['a','b']}},()=>{throw Error('unrelated secret')});
 assert(denied.isError);assert(!JSON.stringify(denied).includes('unrelated secret'));
});
test('format direction, naming and language do not mix',async t=>{
 const {find}=await seed(t);
 for(const [q,yes,no]of [['Bun прочитать XLSX','read-excel-file','write-excel-file'],
    ['записать таблицу в XLSX на Bun','write-excel-file','read-excel-file'],
    ['HTML в Markdown','turndown','marked'],
    ['Markdown → HTML','marked','turndown']]){
   let names=(await find(q)).items.map(x=>x.name);
   assert(names.includes(yes)&&!names.includes(no),q+' '+names.join(','));
 }
 const ps=(await find('PowerShell Excel')).items;assert.equal(ps.length,1);
 assert.equal(ps[0].name,'ImportExcel');
 const node=(await find('Node.js матрицы')).items;assert.equal(node[0].name,'ml-matrix');
 assert(node.every(x=>x.language==='node'));assert.equal(node[0].mode,'isolated');
 assert.equal((await find('открыть DWG')).total,0);
});
test('one batch, no stale results after a new local installation or a changed manifest',async t=>{
 const {root,pkg}=await profile(t),name='scope-demo-only';
 const read=async()=>(await raw(root,{queries:['openpyxl',name]})).structuredContent.results[1];
 assert.equal((await read()).total,0);
 await pkg('node',name,'8.4.0');
 assert.equal((await read()).items[0].version,'8.4.0');
 await pkg('node',name,'13.2.0');
 assert.equal((await read()).items[0].version,'13.2.0');
 await pkg('node',name,'9.0.0',{name:'other'});
 assert.equal((await read()).total,0);
});
test('single and grouped pages visit the same data with an independent next_offset',async t=>{
 const {root,find,pkg}=await profile(t);
 for(const k of ['alpha','beta'])for(let i=0;i<(k==='alpha'?7:3);i++)await pkg('bun',k+'-'+i);
 for (const offset of [0,2,4,6,8]) {
   const {results}= (await raw(root,{queries:['alpha','beta'],offset,limit:2})).structuredContent;
   for(const [i,q]of ['alpha','beta'].entries())
     assert.deepEqual(results[i],{query:q,...await find(q,{offset,limit:2})});
 }
});
test('default caps the aggregate but a single operation still accepts twenty',async t=>{
 const {root,pkg,find}=await profile(t);
 for(let i=0;i<24;i++)await pkg('node','package-demo-'+i);
 assert.equal((await find('package-demo',{limit:20})).items.length,20);
 for (const n of [1,2,6,8,12]){
   const {results}=(await raw(root,{queries:Array(n).fill('package-demo')})).structuredContent;
   assert.equal(results.length,n);assert(results.flatMap(r=>r.items).length<=20);
   for(let r of results)assert(r.next_offset>0&&r.total===24);
 }
});
test('report supplies usable imports, binary versions and separate result boundaries',async t=>{
 const {root}=await seed(t);
 const r=await catalogReply({root},{catalog:{queries:['PowerShell Excel','Node.js матрицы','ничего-9999'],limit:1}},()=>{});
 assert.equal(r.structuredContent,undefined);
 assert.match(r.content[0].text,/1\. PowerShell Excel[\s\S]*Import-Module 'ImportExcel'[\s\S]*2\. Node\.js матрицы[\s\S]*mode=isolated[\s\S]*3\. ничего-9999/);
});
