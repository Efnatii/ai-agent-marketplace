// Exercise discovery while the importing Node process remains alive.
// All mutations are restricted to a fresh test-owned directory.
import {mkdtemp,writeFile,mkdir,rename,stat,utimes,realpath,rm} from 'node:fs/promises';
import {join,resolve,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const {lookupTasks,searchPackages}=await import(pathToFileURL(join(resolve(process.argv[2]),'native-package-catalog.mjs')));
const parent=await realpath(tmpdir());
const root=await mkdtemp(join(parent,'native-search-139-'));
assert.equal(dirname(root),parent);
const records=[];
async function put(relative,content){
  const file=join(root,relative);
  await mkdir(dirname(file),{recursive:true});
  await writeFile(file,content,{flag:'wx'});
}
async function swap(relative,content){
  const file=join(root,relative);
  const {mtime,atime}=await stat(file);
  await put(relative+'.next',content);
  await utimes(file+'.next',atime,mtime);
  await rename(file+'.next',file);
}
const summary=row=>row?.usage?[row.name,row.version]:null;
async function compare(caseId,args){
  const query=args.map(([language,query])=>({query,language}));
  const result=await lookupTasks(root,query);
  for (const [i,item] of result.entries()){
    const [language,q,name,version]=args[i];
    const {data}=await searchPackages(root,{catalog:{language,query:q,limit:1}});
    const expected=name?[name,version]:null;
    assert.deepEqual(summary(item),expected,caseId+' fast '+q+' '+JSON.stringify(item));
    assert.deepEqual(summary(data.items[0]),expected,caseId+' exhaustive '+q);
    records.push({caseId,language,query:q,expected,observed:summary(item),full:summary(data.items[0])});
  }
}
try {
  const sem='Проверить диапазон версий пакета ^2.3.0 в TypeScript';
  const units='Конвертировать физические единицы kW в W';
  const semfile='bun/node_modules/semver/package.json';
  const pth='python/Lib/site-packages/active.pth';
  const npm=(name,version)=>JSON.stringify({name,version});
  await compare('empty',[['bun',sem],['python',units]]);
  await put(semfile,npm('semver','7.0.1'));
  await put('node/node_modules/semver/package.json',npm('semver','7.0.3'));
  for (const [key,v] of [['a','0.24'],['b','0.25']]){
    const base='python/NativePacks/'+key+'/';
    await put(base+'pint/__init__.py','');
    await put(base+'pint-'+v+'.dist-info/METADATA','Name: pint\nVersion: '+v+'\n');
  }
  await put(pth,'../../NativePacks/a\n');
  await put('powershell/Modules/ImportExcel/7.1/ImportExcel.psm1','');
  await compare('added',[['bun',sem,'semver','7.0.1'],['python',units,'pint','0.24'],
    ['node','semver','semver','7.0.3'],['powershell','ImportExcel','ImportExcel','7.1']]);
  await swap(semfile,npm('semver','7.0.2'));
  await swap(pth,'../../NativePacks/b\n');
  await put('powershell/Modules/ImportExcel/7.10/ImportExcel.psm1','');
  await compare('replaced',[['bun',sem,'semver','7.0.2'],['python',units,'pint','0.25'],
    ['powershell','ImportExcel','ImportExcel','7.10']]);
  await swap(pth,'import sys; sys.exit(1)\n');
  await swap(semfile,npm('wrong1','7.0.2'));
  await compare('invalid',[['bun',sem],['python',units],['node','semver','semver','7.0.3']]);
  await swap(pth,'../../NativePacks/a\n');
  await put('bun/node_modules/@local/meter/package.json',npm('@local/meter','1.0.1'));
  await compare('scoped',[['bun','@local/meter','@local/meter','1.0.1'],['python',units,'pint','0.24']]);
  await rename(join(root,'python/NativePacks/a'),join(root,'saved'));
  await rename(join(root,'bun/node_modules'),join(root,'saved-js'));
  await compare('inactive',[['bun','@local/meter'],['python',units],['node','semver','semver','7.0.3']]);
  await rename(join(root,'saved-js'),join(root,'bun/node_modules'));
  await rename(join(root,'saved'),join(root,'python/NativePacks/a'));
  await compare('restored',[['bun','@local/meter','@local/meter','1.0.1'],['python',units,'pint','0.24']]);
  console.log(JSON.stringify({ok:records.length,records}));
} finally {
  assert.equal(await realpath(root),root);
  assert.equal(dirname(root),parent);
  await rm(root,{recursive:true,force:false});
}
