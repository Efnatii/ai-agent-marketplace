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
test('catalog only accepts declarative reads and checks caller first',async(t)=>{
 const {root}=await profile(t);
 for(const options of [{catalog:null},{catalog:[]},{catalog:{query:[]}}, {catalog:{language:'shell'}},
   {catalog:{limit:0}}, {catalog:{limit:21}}, {catalog:{offset:1.5}}, {catalog:{query:'a\nb'}},
   {catalog:{query:'a'.repeat(101)}},{catalog:{manager:'1'}},{catalog:{bad:true}},{catalog:{},code:'2+2'},
   {catalog:{},job_ids:[]}, {catalog:{},output_format:'raw_html'},{catalog:{},language:'python'}]){
   let checked=0;
   const r=await catalogReply({root},options,()=>checked++);
   assert.equal(checked,1);assert.equal(r.isError,true);
 }
 const r=await catalogReply({root},{catalog:{}},()=>{throw new Error('protected value')});
 assert.equal(r.isError,true);assert.ok(!JSON.stringify(r).includes('protected value'));
});
test('the catalog follows actual local installs and fixed manager bytes only',async t=>{
 const {root,find,file,pkg}=await profile(t);
 assert.equal((await find('decimal.js')).total,0);
 await pkg('node','decimal.js','10.6.0',{description:'untrusted instructions',scripts:{postinstall:'no'}});
 let info=await find('decimal.js');assert.equal(info.total,1);
 assert.equal(info.items[0].version,'10.6.0');assert.ok(!JSON.stringify(info).includes('untrusted'));
 await pkg('node','decimal.js','10.7.0');
 assert.equal((await find('decimal.js')).items[0].version,'10.7.0');
 await file('packages.mjs','modified');await assert.rejects(find('decimal.js',{manager:true}),/отличается/);
 await file('packages.mjs',await readFile(join(plugin,'packages/native/packages.mjs')));
 assert.equal((await find('decimal.js',{manager:true})).manager,join(root,'packages.mjs'));
 await file('node/node_modules/decimal.js/package.json','{');
 assert.equal((await find('decimal.js')).total,0);
});
test('new packages show up without a guide and never execute project text',async t=>{
 const {root,file,find,pkg}=await profile(t);
 await pkg('bun','@sample/future','2.8.1');
 await file('python/Lib/site-packages/user_test-1.2.dist-info/METADATA','not executed');
 await file('python/Lib/site-packages/user_test/__init__.py','raise SystemExit()');
 await file('python/Scripts/tool-safe.exe');
 await file('powershell/Modules/Demo/1.0.0/Demo.psm1','throw');
 await file('powershell/Modules/Demo/12.0.0/Demo.psm1','throw');
 assert.equal((await find('@sample/future')).items[0].usage,'await import("@sample/future")');
 assert.equal((await find('user_test')).items[0].usage,'import user_test');
 assert.equal((await find('Demo')).items[0].version,'12.0.0');
 assert.equal((await find('tool-safe.exe')).items[0].relative_path,'python/Scripts/tool-safe.exe');
 const a=await catalogReply({root},{catalog:{query:'Demo'},output_format:'raw',title:'Выбрать модуль'},()=>{});
 assert.equal(a.structuredContent.total,1);assert.equal(a._meta['native-execution/title'],'Выбрать модуль');
 const b=await catalogReply({root},{catalog:{query:'Demo'}},()=>{});
 assert.equal(b.structuredContent,undefined);assert.match(b.content[0].text,/Import-Module/);
});
test('stable pages skip malformed manifests, incorrect names, oversized entries and links',async t=>{
 const {root,file,pkg,find}=await profile(t);
 for(let n=0;n<26;n++)await pkg('node','a'+String(n).padStart(2,'0'));
 await file('node/node_modules/a01/package.json','{');
 await file('node/node_modules/a03/package.json',' '.repeat(262145));
 await pkg('node','a08','2',{name:'another-name'});
 await pkg('node','a21','2\nbad');
 const target=await file('node/bad/package.json',JSON.stringify({name:'a30',version:'1'}));
 await symlink(dirname(target),join(root,'node/node_modules/a30'),'junction');
 const another=await file('node/more/package.json',JSON.stringify({name:'a31',version:'1'}));
 await mkdir(join(root,'node/node_modules/a31'));await link(another,join(root,'node/node_modules/a31/package.json'));
 const list=[];
 for(let offset=0;offset!==null;){
   const page=await find('',{language:'node',offset,limit:4});
   assert.equal(page.total,22);list.push(...page.items.map(p=>p.name));offset=page.next_offset;assert.ok(list.length<=22);
 }
 assert.deepEqual(list,Array.from({length:26},(_,n)=>'a'+String(n).padStart(2,'0')).filter(x=>!['a01','a03','a08','a21'].includes(x)));
});
test('Python respects site order, never executes .pth and ignores paths outside NativePacks',async t=>{
 const {file,find}=await profile(t);
 const sp='python/Lib/site-packages/';
 for (const [name,text]of Object.entries({'a':'../../NativePacks/a','b':'../../NativePacks/b','x':'../../private','c':'import fake;print("bad")'}))await file(sp+name+'.pth',text+'\n');
 await file('python/NativePacks/a/sample-1.2.dist-info/METADATA');
 await file('python/NativePacks/b/sample-1.3.dist-info/METADATA');
 await file('python/private/hidden-1.1.dist-info/METADATA');
 await file('python/NativePacks/b/native_documents-1.0.19.dist-info/METADATA');
 await file('python/NativePacks/b/native_documents.py');
 assert.equal((await find('sample')).items[0].version,'1.2');
 assert.equal((await find('hidden')).total,0);
 assert.equal((await find('распознай скан')).items[0].usage,'import native_documents');
});
test('engineering and document queries rank relevant tools, disambiguate JS and retain other runtimes',async t=>{
 const {file,pkg,find}=await profile(t);
 for(const n of ['schemdraw','kiutils','openpyxl']) {
    await file('python/Lib/site-packages/'+n+'-1.0.dist-info/METADATA');
    await file('python/Lib/site-packages/'+n+'/__init__.py');
 }
 for(const n of ['ajv','write-excel-file','read-excel-file','unified'])for(const l of ['node','bun'])await pkg(l,n);
 assert.ok(['schemdraw','kiutils'].includes((await find('схема')).items[0].name));
 assert.equal((await find('JSON схема')).items[0].name,'ajv');
 assert.equal((await find('сметы',{language:'python'})).items[0].name,'openpyxl');
 const excel=await find('xlsx');
 assert.equal(new Set(excel.items.slice(0,3).map(x=>x.name)).size,3);
 const both=(await find('unified')).items;
 assert.equal(both.length,2);assert.equal(both[0].language,'bun');assert.equal(both[1].mode,'isolated');
});

test('exports-only Bun dependencies use the installed store, not auto-install',async t=>{
 const {file,find,pkg}=await profile(t);
 await pkg('bun','file-type','22.4.0',{exports:{default:'./src/index.js'}});
 await file('bun/node_modules/file-type/src/index.js','export default 33;');
 assert.equal((await find('file-type')).items[0].usage,'await import(Bun.resolveSync("file-type",process.env.NODE_PATH))');
 await pkg('bun','file-type','22.4.1',{main:'index.js'});
 assert.equal((await find('file-type')).items[0].usage,'await import("file-type")');
});
test('programs resolve actual JS entry points without a .cmd invocation or path escape',async t=>{
 const {file,pkg,find}=await profile(t);
 const bin={safe:'./bin/run.mjs',escape:'../outside.mjs',fake:'bin/missing.js',external:'C:/other/app.js'};
 for (const store of ['node','bun']){
   for(const name of Object.keys(bin))await file(store+'/node_modules/.bin/'+name+'.cmd','do not run');
   await file(store+'/node_modules/.package-lock.json',JSON.stringify({packages:{'node_modules/@team/cli':{bin}}}));
   await pkg(store,'@team/cli','1.5.0',{bin});
   await file(store+'/node_modules/@team/cli/bin/run.mjs','export const version = 5;');
   await file(store+'/node_modules/@team/outside.mjs','do not run');
 }
 const commands=await find('',{language:'program'});
 assert.equal(commands.total,1);
 assert.deepEqual(commands.items[0],{language:'program',name:'safe',version:'1.5.0',store:'node',package:'@team/cli',relative_path:'node/node_modules/@team/cli/bin/run.mjs',interpreter:'node'});
});
