// The runtime is Node. Only minification is performed in Bun (see minify-widget.mjs).
// Different engines are allowed to implement Function#toString differently.
assert.notEqual(process.versions.node,undefined);
import assert from 'node:assert/strict';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {readFile,writeFile,realpath,readdir,mkdir,lstat,rename,access} from 'node:fs/promises';
const root=path.dirname(import.meta.dirname);
const plug=path.join(root,'plugins/native-code-mode');
const releases=path.join(plug,'native-releases');
const [name,...others]=await readdir(releases);
assert(name&&others.length===0);
const src=path.join(releases,name);
const scratch=path.join(root,'build');
const stash=path.join(scratch,'past-widget-builds');
const hash=data=>createHash('sha256').update(data).digest('hex');
const ensure=async file=>{
  const canonical=await realpath(file);
  assert.equal(canonical,file);
  assert(path.relative(root,canonical).split(path.sep)[0]!=='..');
  assert(!path.isAbsolute(path.relative(root,canonical)));
};
const exists=async file=>{try{await access(file);return true;}catch(error){if(error.code!=='ENOENT')throw error;return false;}};
const save=async (target,data)=>{
  if(await exists(target)){assert.equal(hash(await readFile(target)),hash(data));return;}
  await writeFile(target,data,{flag:'wx'});
};
await ensure(src);
await mkdir(scratch,{recursive:true});
await ensure(scratch);
await mkdir(stash,{recursive:true});
await ensure(stash);
const {nativeWidgetScript,nativeViewPage}=await import(pathToFileURL(path.join(src,'native-raw-view.mjs')).href);
const html=await nativeViewPage('raw');
const {source,asset}=nativeWidgetScript(html);
const out=fileURLToPath(asset);
assert.equal(path.dirname(out),src);
const from=path.join(scratch,'browser-'+hash(source)+'.js');
await save(from,source);
assert(!process.versions.bun,'Build the source with Node.js');
const handoff=path.join(scratch,'widget-input.json');
if(process.argv[2]==='source'){
  await writeFile(handoff,JSON.stringify({name:path.basename(from),source:hash(source)}));
  console.log('Исходник для Bun',hash(source));
  process.exit(0);
}
assert.equal(process.argv[2],'verify');
const result=JSON.parse(await readFile(path.join(scratch,'widget-output.json'),'utf8'));
assert.equal(result.source,hash(source));
const compact=await readFile(from+'.min.js','utf8');
assert.equal(result.sha256,hash(compact));
assert(compact.trim().length>0&&!/<\/script/i.test(compact));
assert(Buffer.byteLength(compact)<Buffer.byteLength(source));
await save(out,compact);
const snapshot=await nativeViewPage('raw','javascript',{compiled:true});
assert.equal(nativeWidgetScript(snapshot).source,compact);
const previous=[];
for(const entry of await readdir(src)){
  if(!/^native-widget-client-[a-f0-9]{64}\.js$/.test(entry)||entry===path.basename(out))continue;
  const old=path.join(src,entry);
  await ensure(old);
  const info=await lstat(old);
  assert(info.isFile()&&!info.isSymbolicLink());
  const digest=hash(await readFile(old));
  const destination=path.join(stash,entry);
  assert.equal(path.dirname(destination),stash);
  assert(!await exists(destination),'Earlier build already present in build/past-widget-builds');
  previous.push({entry,sha256:digest,bytes:info.size});
}
// Keep superseded compilation outputs in the build tree. They have no matching
// source fingerprint at runtime. Compatibility is determined by the URI handler.
for(const saved of previous){
  const from=path.join(src,saved.entry),to=path.join(stash,saved.entry);
  assert.equal(saved.sha256,hash(await readFile(from)));
  await rename(from,to);
  assert.equal(saved.sha256,hash(await readFile(to)));
}
const proof={bun:result.bun,node:process.versions.node,source:hash(source),emitted:path.basename(out),sha256:hash(compact),html:hash(snapshot),
  sourceBytes:Buffer.byteLength(source),emittedBytes:Buffer.byteLength(compact),standaloneBytes:Buffer.byteLength(snapshot)};
if(previous.length)await save(path.join(scratch,'past-'+hash(source).slice(0,20)+'.json'),JSON.stringify(previous));
const version=JSON.parse(await readFile(path.join(plug,'plugin.json'),'utf8')).version;
const release=/^1\.0\.(\d+)$/.exec(version);
assert(release,'Expected 1.0.x version for the widget build');
await writeFile(path.join(root,'evidence','widget-build-1'+release[1]+'.json'),JSON.stringify(proof,null,2)+'\n');
console.log('Клиент',proof.sourceBytes,'→',proof.emittedBytes,'байт. Предыдущие сборки сохранены отдельно',previous.length);
